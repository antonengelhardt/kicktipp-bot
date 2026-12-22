"""Tests for the Kicktipp login (cookie first, form with Turnstile second)."""

import json
import os
import sys

import pytest
from selenium.common.exceptions import NoSuchElementException

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from kicktipp_bot.config import Config  # noqa: E402
from kicktipp_bot.core import authentication  # noqa: E402
from kicktipp_bot.core.authentication import (  # noqa: E402
    AuthenticationError,
    Authenticator,
    SessionStore,
    TURNSTILE_DONE_SCRIPT,
    parse_login_cookie,
)

COMPETITION = "test-runde"
TIPP_URL = f"https://www.kicktipp.de/{COMPETITION}/tippabgabe"
COMPETITION_LOGIN_URL = f"https://www.kicktipp.de/{COMPETITION}/profil/login"
INFO_LOGIN_URL = "https://www.kicktipp.de/info/profil/login"


class FakeElement:
    def __init__(self, driver, name):
        self.driver = driver
        self.name = name
        self.value = ""

    def clear(self):
        self.value = ""

    def send_keys(self, keys):
        self.value += keys

    def click(self):
        self.driver.submit_login()


class FakeKicktipp:
    """Fake WebDriver that behaves like the parts of kicktipp.de the bot uses."""

    def __init__(self, valid_cookies=(), turnstile_passes=True,
                 email="bot@example.com", password="pa$$word",
                 issued_cookie="fresh-cookie"):
        self.valid_cookies = set(valid_cookies)
        self.turnstile_passes = turnstile_passes
        self.email = email
        self.password = password
        self.issued_cookie = issued_cookie
        self.cookies = {}
        self.current_url = "about:blank"
        self.visited = []
        self.on_login_form = False
        self.fields = {}

    # WebDriver API used by the bot
    def get(self, url):
        self.visited.append(url)
        self.on_login_form = False
        if url == TIPP_URL:
            logged_in = self.cookies.get("login") in self.valid_cookies
            self.current_url = TIPP_URL if logged_in else COMPETITION_LOGIN_URL
        elif url == Config.LOGIN_URL:
            # Kicktipp drops the trailing slash.
            self.current_url = INFO_LOGIN_URL
            self.on_login_form = True
            self.fields = {
                "kennung": FakeElement(self, "kennung"),
                "passwort": FakeElement(self, "passwort"),
                "submitbutton": FakeElement(self, "submitbutton"),
            }
        else:
            self.current_url = url

    def execute_script(self, script, *args):
        if script == "return document.readyState":
            return "complete"
        if script == TURNSTILE_DONE_SCRIPT:
            return self.turnstile_passes
        raise AssertionError(f"unexpected script: {script[:40]}")

    def find_element(self, by, value):
        if self.on_login_form and value in self.fields:
            return self.fields[value]
        raise NoSuchElementException(f"{by}={value}")

    def add_cookie(self, cookie):
        assert self.current_url.startswith("https://www.kicktipp.de/"), \
            "cookies need a page on the cookie's domain"
        self.cookies[cookie["name"]] = cookie["value"]

    def delete_cookie(self, name):
        self.cookies.pop(name, None)

    def get_cookie(self, name):
        if name in self.cookies:
            return {"name": name, "value": self.cookies[name]}
        return None

    # Kicktipp behaviour
    def submit_login(self):
        ok = (self.turnstile_passes
              and self.fields["kennung"].value == self.email
              and self.fields["passwort"].value == self.password)
        self.on_login_form = False
        if ok:
            self.valid_cookies.add(self.issued_cookie)
            self.cookies["login"] = self.issued_cookie
            self.current_url = Config.BASE_URL
        else:
            self.current_url = INFO_LOGIN_URL


@pytest.fixture(autouse=True)
def config(monkeypatch):
    monkeypatch.setattr(Config, "NAME_OF_COMPETITION", COMPETITION)
    monkeypatch.setattr(Config, "EMAIL", None)
    monkeypatch.setattr(Config, "PASSWORD", None)
    monkeypatch.setattr(Config, "LOGIN_COOKIE", None)
    monkeypatch.setattr(Config, "SESSION_FILE", None)
    monkeypatch.setattr(Config, "TURNSTILE_TIMEOUT", 1)
    monkeypatch.setattr(Config, "LOGIN_REDIRECT_TIMEOUT", 1)
    # SeleniumUtils retries missing elements with real sleeps.
    monkeypatch.setattr(authentication.SeleniumUtils, "DEFAULT_RETRY_DELAY", 0)


def use_password(monkeypatch, email="bot@example.com", password="pa$$word"):
    monkeypatch.setattr(Config, "EMAIL", email)
    monkeypatch.setattr(Config, "PASSWORD", password)


@pytest.mark.parametrize("raw, expected", [
    ("abc123", "abc123"),
    ("  abc123\n", "abc123"),
    ("login=abc123", "abc123"),
    ("login=abc123; Path=/; Secure", "abc123"),
    ("abc==", "abc=="),
    ("", None),
    ("login=", None),
    (None, None),
])
def test_parse_login_cookie(raw, expected):
    assert parse_login_cookie(raw) == expected


def test_has_credentials(monkeypatch):
    assert not Config.has_credentials()
    assert not Config.validate_required_config()
    monkeypatch.setattr(Config, "EMAIL", "bot@example.com")
    assert not Config.has_credentials()
    monkeypatch.setattr(Config, "PASSWORD", "secret")
    assert Config.has_credentials()
    monkeypatch.setattr(Config, "EMAIL", None)
    monkeypatch.setattr(Config, "PASSWORD", None)
    monkeypatch.setattr(Config, "LOGIN_COOKIE", "abc")
    assert Config.validate_required_config()
    monkeypatch.setattr(Config, "NAME_OF_COMPETITION", None)
    assert not Config.validate_required_config()


def test_login_with_configured_cookie(monkeypatch):
    monkeypatch.setattr(Config, "LOGIN_COOKIE", "login=good")
    driver = FakeKicktipp(valid_cookies={"good"})

    Authenticator(driver).login()

    assert driver.cookies["login"] == "good"
    assert driver.current_url == TIPP_URL
    assert Config.LOGIN_URL not in driver.visited


def test_rejected_cookie_without_password_explains_what_to_do(monkeypatch):
    monkeypatch.setattr(Config, "LOGIN_COOKIE", "expired")
    driver = FakeKicktipp(valid_cookies={"good"})

    with pytest.raises(AuthenticationError, match="KICKTIPP_LOGIN_COOKIE"):
        Authenticator(driver).login()
    assert Config.LOGIN_URL not in driver.visited


def test_rejected_cookie_falls_back_to_form(monkeypatch):
    monkeypatch.setattr(Config, "LOGIN_COOKIE", "expired")
    use_password(monkeypatch)
    driver = FakeKicktipp(valid_cookies={"good"})

    Authenticator(driver).login()

    assert driver.cookies["login"] == "fresh-cookie"
    assert driver.visited[-1] == Config.LOGIN_URL


def test_form_login_with_dollar_in_password(monkeypatch):
    use_password(monkeypatch)
    driver = FakeKicktipp()

    Authenticator(driver).login()

    assert driver.current_url == Config.BASE_URL


def test_form_login_waits_for_turnstile(monkeypatch):
    use_password(monkeypatch)
    driver = FakeKicktipp(turnstile_passes=False)

    with pytest.raises(AuthenticationError, match="Turnstile check .* did not pass"):
        Authenticator(driver).login()
    # The form was never submitted without a token.
    assert driver.current_url == INFO_LOGIN_URL
    assert driver.on_login_form


def test_wrong_password_reports_login_page(monkeypatch):
    use_password(monkeypatch, password="wrong")
    driver = FakeKicktipp()

    with pytest.raises(AuthenticationError, match="still on .*/info/profil/login"):
        Authenticator(driver).login()


def test_session_file_is_written_and_reused(monkeypatch, tmp_path):
    session_file = tmp_path / "data" / "session.json"
    monkeypatch.setattr(Config, "SESSION_FILE", str(session_file))
    use_password(monkeypatch)

    first = FakeKicktipp()
    Authenticator(first).login()

    data = json.loads(session_file.read_text())
    assert data["login"] == "fresh-cookie"
    assert oct(session_file.stat().st_mode & 0o777) == "0o600"

    # Next run: the stored cookie works, no form login needed.
    second = FakeKicktipp(valid_cookies={"fresh-cookie"}, turnstile_passes=False)
    Authenticator(second).login()
    assert Config.LOGIN_URL not in second.visited


def test_stale_session_file_falls_back_to_configured_cookie(monkeypatch, tmp_path):
    session_file = tmp_path / "session.json"
    session_file.write_text(json.dumps({"login": "stale"}))
    monkeypatch.setattr(Config, "SESSION_FILE", str(session_file))
    monkeypatch.setattr(Config, "LOGIN_COOKIE", "good")
    driver = FakeKicktipp(valid_cookies={"good"})

    Authenticator(driver).login()

    assert driver.cookies["login"] == "good"
    assert json.loads(session_file.read_text())["login"] == "good"


def test_broken_session_file_is_ignored(monkeypatch, tmp_path):
    session_file = tmp_path / "session.json"
    session_file.write_text("{not json")
    assert SessionStore(str(session_file)).load() is None

    monkeypatch.setattr(Config, "SESSION_FILE", str(session_file))
    monkeypatch.setattr(Config, "LOGIN_COOKIE", "good")
    Authenticator(FakeKicktipp(valid_cookies={"good"})).login()
    assert json.loads(session_file.read_text())["login"] == "good"


def test_no_credentials(monkeypatch):
    with pytest.raises(AuthenticationError, match="KICKTIPP_LOGIN_COOKIE"):
        Authenticator(FakeKicktipp()).login()
