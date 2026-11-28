"""Configuration module for Kicktipp Bot."""

import os
from datetime import timedelta
from typing import Optional


class Config:
    """Configuration class containing all environment variables and constants."""

    # Base URLs
    BASE_URL = "https://www.kicktipp.de/"
    LOGIN_URL = "https://www.kicktipp.de/info/profil/login/"

    # Required environment variables
    EMAIL: Optional[str] = os.getenv("KICKTIPP_EMAIL")
    PASSWORD: Optional[str] = os.getenv("KICKTIPP_PASSWORD")
    NAME_OF_COMPETITION: Optional[str] = os.getenv(
        "KICKTIPP_NAME_OF_COMPETITION")

    # Login without the form: value of the "login" cookie from a browser
    # session. Kicktipp protects the login form with Cloudflare Turnstile,
    # which a headless browser usually cannot pass.
    LOGIN_COOKIE: Optional[str] = os.getenv("KICKTIPP_LOGIN_COOKIE")
    # Optional JSON file that keeps the latest login cookie between runs.
    SESSION_FILE: Optional[str] = os.getenv("KICKTIPP_SESSION_FILE")
    # Seconds to wait for the Turnstile check on the login form.
    TURNSTILE_TIMEOUT: int = int(os.getenv("KICKTIPP_TURNSTILE_TIMEOUT", "30"))
    # Seconds to wait for the redirect after submitting the login form.
    LOGIN_REDIRECT_TIMEOUT: int = int(
        os.getenv("KICKTIPP_LOGIN_REDIRECT_TIMEOUT", "15"))

    # Optional environment variables with defaults
    RUN_EVERY_X_MINUTES: Optional[int] = int(
        os.getenv("KICKTIPP_RUN_EVERY_X_MINUTES", "60"))
    OVERWRITE_TIPS: Optional[bool] = os.getenv("OVERWRITE_TIPS", "false").lower() == "true"

    # Chrome driver path
    CHROMEDRIVER_PATH: Optional[str] = os.getenv("CHROMEDRIVER_PATH")

    # Time configuration
    HOURS_UNTIL_GAME: Optional[int] = int(
        os.getenv("KICKTIPP_HOURS_UNTIL_GAME", "2"))
    TIME_UNTIL_GAME: timedelta = timedelta(hours=HOURS_UNTIL_GAME)

    # Notification URLs
    ZAPIER_URL: Optional[str] = os.getenv("ZAPIER_URL")
    NTFY_URL: Optional[str] = os.getenv("NTFY_URL")
    NTFY_USERNAME: Optional[str] = os.getenv("NTFY_USERNAME")
    NTFY_PASSWORD: Optional[str] = os.getenv("NTFY_PASSWORD")
    WEBHOOK_URL: Optional[str] = os.getenv("WEBHOOK_URL")
    GROUP_NOTIFICATIONS: bool = os.getenv("GROUP_NOTIFICATIONS", "false").lower() == "true"

    @classmethod
    def has_credentials(cls) -> bool:
        """Return True if a login cookie or email and password are set."""
        return bool(cls.LOGIN_COOKIE) or bool(cls.EMAIL and cls.PASSWORD)

    @classmethod
    def validate_required_config(cls) -> bool:
        """Validate that all required configuration is present."""
        return cls.NAME_OF_COMPETITION is not None and cls.has_credentials()

    @classmethod
    def get_tipp_url(cls) -> str:
        """Get the URL for the tipping page."""
        return f"https://www.kicktipp.de/{cls.NAME_OF_COMPETITION}/tippabgabe"
