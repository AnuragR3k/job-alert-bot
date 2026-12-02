"""Configuration for the job alert bot. All secrets come from the environment."""
from __future__ import annotations

import os
from zoneinfo import ZoneInfo

# Load .env for local runs; Docker injects the same values via env_file.
_ENV_PATH = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_ENV_PATH):
    with open(_ENV_PATH, encoding="utf-8") as _fh:
        for _line in _fh:
            _line = _line.strip()
            if not _line or _line.startswith("#") or "=" not in _line:
                continue
            _key, _value = _line.split("=", 1)
            os.environ.setdefault(
                _key.strip(), _value.strip().strip('"').strip("'")
            )


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

# LinkedIn cookie header, e.g. 'li_at=ABC...; JSESSIONID="..."'
LINKEDIN_COOKIE = os.getenv("LINKEDIN_COOKIE", "").strip()

TIMEZONE = ZoneInfo(os.getenv("TIMEZONE", "Asia/Kolkata"))
LOOKBACK_HOURS = _int("LOOKBACK_HOURS", 12)
POLL_INTERVAL_SECONDS = _int("POLL_INTERVAL_SECONDS", 3600)
MAX_JOBS_PER_DIGEST = _int("MAX_JOBS_PER_DIGEST", 20)
REQUEST_DELAY_SECONDS = _float("REQUEST_DELAY_SECONDS", 0.8)

USER_AGENT = os.getenv(
    "USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
)

DB_PATH = os.getenv("DB_PATH", "data/jobs.db")

# Search scope: both cities + remote.
KEYWORDS = [
    "fresher",
    "sde",
    "software engineer",
    "software developer",
    "intern",
    "security analyst",
    "soc analyst",
    "cybersecurity",
    "associate software engineer",
    "graduate engineer",
]
LOCATIONS = [
    "Pune, Maharashtra, India",
    "Mumbai, Maharashtra, India",
    "Remote",
]

DICE_QUERIES = [
    "fresher software engineer",
    "entry level software engineer",
    "sde",
    "software engineer intern",
    "security intern",
    "soc analyst intern",
    "graduate software engineer",
    "junior software engineer",
    "cybersecurity fresher",
]

# Additional public boards (no API keys required).
WWR_QUERIES = ["developer", "engineer", "security", "software"]
LEVER_COMPANIES = ["spotify", "dropbox", "reddit", "canonical"]
GREENHOUSE_COMPANIES = ["greenhouse", "stripe", "databricks", "cloudflare", "a16z"]
YC_URLS = ["https://www.ycombinator.com/jobs"]
WELLFOUND_URL = "https://wellfound.com/jobs"
WAS_URL = "https://www.workatastartup.com/jobs"
HN_HIRING_THREAD_ID = 50716606
HN_MAX_COMMENTS = 50
