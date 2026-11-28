"""Authentication module for Kicktipp login functionality.

Kicktipp protects its login form with Cloudflare Turnstile. A headless
browser usually does not get a Turnstile token, so the bot logs in with the
"login" cookie of a browser session first and uses the form only as a
fallback.
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Iterator, Optional, Tuple

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException, WebDriverException

from ..config import Config
from ..utils.selenium_utils import SeleniumUtils

logger = logging.getLogger(__name__)

LOGIN_COOKIE_NAME = "login"

# Kicktipp sends logged-out visitors to /info/profil/login or
# /<competition>/profil/login.
LOGIN_PATH_MARKER = "/profil/login"

# True once the Turnstile widget has produced a token, or if the page has
# no widget at all.
TURNSTILE_DONE_SCRIPT = """
const widget = document.querySelector('.cf-turnstile');
if (!widget) { return true; }
if (widget.getAttribute('success') === 'true') { return true; }
const token = document.querySelector('input[name="cf-turnstile-response"]');
return Boolean(token && token.value);
"""

COOKIE_HINT = ("Log in to kicktipp.de in a browser and set KICKTIPP_LOGIN_COOKIE "
               "to the value of the 'login' cookie.")


class AuthenticationError(Exception):
    """Custom exception for authentication failures."""
    pass


def parse_login_cookie(raw: Optional[str]) -> Optional[str]:
    """Return the value of the Kicktipp "login" cookie from user input.

    Accepts the bare value, "login=<value>", or a copied Set-Cookie line
    such as "login=<value>; Path=/".
    """
    if raw is None:
        return None
    value = raw.strip()
    if value.startswith(f"{LOGIN_COOKIE_NAME}="):
        value = value[len(LOGIN_COOKIE_NAME) + 1:]
    value = value.split(";", 1)[0].strip()
    return value or None


class SessionStore:
    """Keeps the latest Kicktipp login cookie in a JSON file between runs."""

    def __init__(self, path: Optional[str]):
        self.path = path

    def load(self) -> Optional[str]:
        """Return the stored login cookie, or None."""
        if not self.path:
            return None
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as e:
            logger.warning(f"Could not read session file {self.path}: {e}")
            return None
        value = data.get(LOGIN_COOKIE_NAME) if isinstance(data, dict) else None
        return value if isinstance(value, str) and value else None

    def save(self, value: str) -> None:
        """Store the login cookie, readable only by the owner."""
        if not self.path:
            return
        tmp_path = f"{self.path}.tmp"
        try:
            directory = os.path.dirname(self.path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({
                    LOGIN_COOKIE_NAME: value,
                    "saved_at": datetime.now(timezone.utc).isoformat(),
                }, f)
            os.replace(tmp_path, self.path)
            logger.debug(f"Saved login cookie to {self.path}")
        except OSError as e:
            logger.warning(f"Could not write session file {self.path}: {e}")


class Authenticator:
    """Handles user authentication for Kicktipp."""

    def __init__(self, driver: WebDriver, session_store: Optional[SessionStore] = None):
        self.driver = driver
        self.session_store = session_store or SessionStore(Config.SESSION_FILE)

    def login(self) -> None:
        """Log in to Kicktipp, with a login cookie first and the form second."""
        if not Config.has_credentials():
            raise AuthenticationError(
                "Set KICKTIPP_LOGIN_COOKIE or KICKTIPP_EMAIL and KICKTIPP_PASSWORD")

        logger.info("Starting login process...")

        try:
            for source, cookie in self._cookie_candidates():
                if self._login_with_cookie(cookie):
                    logger.info(f"Logged in with the login cookie from {source}")
                    self._remember_session()
                    logger.info("Login completed successfully")
                    return
                logger.warning(f"Login cookie from {source} was rejected")

            if not (Config.EMAIL and Config.PASSWORD):
                raise AuthenticationError(
                    f"Login cookie was rejected and KICKTIPP_EMAIL/KICKTIPP_PASSWORD "
                    f"are not set. {COOKIE_HINT}")

            self._login_with_form()
            self._remember_session()
            logger.info("Login completed successfully")

        except AuthenticationError:
            raise
        except WebDriverException as e:
            raise AuthenticationError(f"WebDriver error during login: {e}")
        except Exception as e:
            raise AuthenticationError(f"Unexpected error during login: {e}")

    def _cookie_candidates(self) -> Iterator[Tuple[str, str]]:
        """Yield (source, value) for each login cookie worth trying."""
        stored = self.session_store.load()
        configured = parse_login_cookie(Config.LOGIN_COOKIE)
        if stored:
            yield "session file", stored
        if configured and configured != stored:
            yield "KICKTIPP_LOGIN_COOKIE", configured

    def _login_with_cookie(self, value: str) -> bool:
        """Set the login cookie and check whether Kicktipp accepts it."""
        logger.debug("Trying login cookie")
        # Selenium only sets cookies for the domain of the current page.
        self.driver.get(Config.BASE_URL)
        self.driver.delete_cookie(LOGIN_COOKIE_NAME)
        self.driver.add_cookie({
            "name": LOGIN_COOKIE_NAME,
            "value": value,
            "path": "/",
            "secure": True,
        })
        return self._is_logged_in()

    def _is_logged_in(self) -> bool:
        """Open the tipping page and check that Kicktipp does not ask for a login."""
        self.driver.get(Config.get_tipp_url())
        SeleniumUtils.wait_for_page_load(self.driver)
        return LOGIN_PATH_MARKER not in self.driver.current_url

    def _login_with_form(self) -> None:
        """Log in with email and password through the login form."""
        logger.debug("Navigating to login page")
        self.driver.get(Config.LOGIN_URL)

        if not SeleniumUtils.wait_for_page_load(self.driver):
            raise AuthenticationError("Login page failed to load")

        self._enter_credentials()
        self._wait_for_turnstile()
        self._submit_login()
        self._verify_login()

    def _enter_credentials(self) -> None:
        """Enter email and password in the login form."""
        logger.debug("Entering login credentials")

        # Find email field
        email_field = SeleniumUtils.safe_find_element(
            self.driver, By.ID, "kennung")
        if not email_field:
            raise AuthenticationError("Could not find email input field")

        # Find password field
        password_field = SeleniumUtils.safe_find_element(
            self.driver, By.ID, "passwort")
        if not password_field:
            raise AuthenticationError("Could not find password input field")

        # Enter credentials
        if not SeleniumUtils.safe_send_keys(email_field, Config.EMAIL, "email field"):
            raise AuthenticationError("Failed to enter email")

        if not SeleniumUtils.safe_send_keys(password_field, Config.PASSWORD, "password field"):
            raise AuthenticationError("Failed to enter password")

        logger.debug("Credentials entered successfully")

    def _wait_for_turnstile(self) -> None:
        """Wait until the Cloudflare Turnstile widget has issued a token."""
        timeout = Config.TURNSTILE_TIMEOUT
        logger.debug(f"Waiting up to {timeout}s for the Turnstile check")
        try:
            WebDriverWait(self.driver, timeout).until(
                lambda d: d.execute_script(TURNSTILE_DONE_SCRIPT))
        except TimeoutException:
            raise AuthenticationError(
                f"Cloudflare Turnstile check on the login form did not pass "
                f"within {timeout}s. {COOKIE_HINT}")

    def _submit_login(self) -> None:
        """Submit the login form."""
        logger.debug("Submitting login form")

        submit_button = SeleniumUtils.safe_find_element(
            self.driver, By.NAME, "submitbutton")
        if not submit_button:
            raise AuthenticationError("Could not find login submit button")

        if not SeleniumUtils.safe_click(submit_button, "login submit button"):
            raise AuthenticationError("Failed to click login submit button")

    def _verify_login(self) -> None:
        """Wait for Kicktipp to leave the login page after submitting the form."""
        logger.debug("Verifying login success")

        try:
            WebDriverWait(self.driver, Config.LOGIN_REDIRECT_TIMEOUT).until(
                lambda d: LOGIN_PATH_MARKER not in d.current_url)
            logger.info("Login verification successful")
        except TimeoutException:
            raise AuthenticationError(
                f"Login failed - still on {self.driver.current_url}. Either "
                f"KICKTIPP_EMAIL/KICKTIPP_PASSWORD are wrong or Kicktipp "
                f"rejected the Turnstile check. {COOKIE_HINT}")
        except WebDriverException as e:
            raise AuthenticationError(f"Could not verify login status: {e}")

    def _remember_session(self) -> None:
        """Store the current login cookie so the next run can reuse it."""
        if not self.session_store.path:
            return
        cookie = self.driver.get_cookie(LOGIN_COOKIE_NAME)
        if cookie and cookie.get("value"):
            self.session_store.save(cookie["value"])
        else:
            logger.warning("Logged in, but Kicktipp set no 'login' cookie to keep")

    def accept_terms_and_conditions(self) -> None:
        """Accept terms and conditions if the dialog appears."""
        logger.debug("Checking for terms and conditions dialog")

        # Try to find and click the accept button
        accept_button = SeleniumUtils.safe_find_element(
            self.driver,
            By.XPATH,
            '//*[@id="qc-cmp2-ui"]/div[2]/div/button[2]',
            timeout=3  # Short timeout since this may not exist
        )

        if accept_button:
            if SeleniumUtils.safe_click(accept_button, "terms and conditions accept button"):
                logger.info("Accepted terms and conditions")
            else:
                logger.warning(
                    "Found terms dialog but failed to click accept button")
        else:
            logger.debug("No terms and conditions dialog found")
