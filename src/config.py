from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urldefrag

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    adoption_url: str
    max_age_months: int
    check_interval_minutes: int
    state_file: Path
    browser_profile_dir: Path
    browser_executable: str | None
    browser_headless: bool
    profile_delay_seconds: float
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    email_from: str
    email_to: str
    log_level: str

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv(PROJECT_ROOT / ".env")
        state_value = os.getenv("STATE_FILE", "data/seen_cats.json")
        state_file = Path(state_value)
        if not state_file.is_absolute():
            state_file = PROJECT_ROOT / state_file
        profile_value = os.getenv("BROWSER_PROFILE_DIR", "data/browser-profile-v2")
        profile_dir = Path(profile_value)
        if not profile_dir.is_absolute():
            profile_dir = PROJECT_ROOT / profile_dir

        browser = os.getenv("BROWSER_EXECUTABLE") or None
        default_chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        if browser is None and default_chrome.exists():
            browser = str(default_chrome)

        adoption_url, _ = urldefrag(
            os.getenv("ADOPTION_URL", "https://spcaroussillon.com/en/adopt/").strip()
        )
        return cls(
            adoption_url=adoption_url.rstrip("/") + "/",
            max_age_months=int(os.getenv("MAX_AGE_MONTHS", "4")),
            check_interval_minutes=int(os.getenv("CHECK_INTERVAL_MINUTES", "10")),
            state_file=state_file,
            browser_profile_dir=profile_dir,
            browser_executable=browser,
            browser_headless=env_bool("BROWSER_HEADLESS", False),
            profile_delay_seconds=float(os.getenv("PROFILE_DELAY_SECONDS", "2")),
            smtp_host=os.getenv("SMTP_HOST", ""),
            smtp_port=int(os.getenv("SMTP_PORT", "587")),
            smtp_username=os.getenv("SMTP_USERNAME", ""),
            smtp_password=os.getenv("SMTP_PASSWORD", ""),
            email_from=os.getenv("EMAIL_FROM", ""),
            email_to=os.getenv("EMAIL_TO", ""),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        )
