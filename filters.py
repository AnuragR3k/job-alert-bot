"""Filters: keep only fresher / 0-1 year roles and convert posting times."""
from __future__ import annotations

import re
from datetime import datetime, timezone

SENIOR = re.compile(
    r"\b(senior|sr\.?|lead|principal|staff|manager|director|architect|head|"
    r"chief|vp|avp|expert|consultant|fellow)\b",
    re.I,
)
MID_LEVEL = re.compile(r"\b(ii|iii|iv|v)\b|\bl[3-9]\b|level\s+[3-9]\b|\d\+\s*years", re.I)
JUNIOR = re.compile(
    r"\b(fresher|entry.level|associate|junior|jr\.?|intern|trainee|graduate|"
    r"apprentice|engineer\s+i\b|l1\b|lv\.?\s*1\b|sde|software engineer|"
    r"software developer|full.?stack|back.?end|front.?end|security analyst|"
    r"soc analyst|cyber|analyst|devops|data engineer|ai engineer)\b",
    re.I,
)
YEAR_RANGE = re.compile(
    r"(\d{1,2})\s*(?:\+|-\s*\d{1,2})?\s*(?:years?|yrs?)\b", re.I
)
RELATIVE = re.compile(r"(\d+)\s*(minute|hour|day|week|month)s?\s*ago", re.I)


def is_fresher(title: str) -> bool:
    """Approximate the 0-1 year / fresher cut using the job title."""
    t = (title or "").strip()
    if not t:
        return False
    if SENIOR.search(t) or MID_LEVEL.search(t):
        return False
    for match in YEAR_RANGE.finditer(t):
        if int(match.group(1)) >= 2:
            return False
    return bool(JUNIOR.search(t))


def relative_hours(text: str) -> float | None:
    """Turn LinkedIn's '5 hours ago' / '1 day ago' into approximate hours."""
    match = RELATIVE.search(text or "")
    if not match:
        return None
    amount, unit = int(match.group(1)), match.group(2).lower()
    if unit.startswith("minute"):
        return amount / 60
    if unit.startswith("hour"):
        return float(amount)
    if unit.startswith("day"):
        return amount * 24
    if unit.startswith("week"):
        return amount * 24 * 7
    return amount * 24 * 30


TECH = re.compile(
    r"software|sde|developer|engineer|programmer|security|soc|cyber|analyst|"
    r"data|devops|cloud|\bai\b|\bml\b|full.?stack|back.?end|front.?end|"
    r"test|qa|system|network|it\b|technolog|golang|java|python|rust|dotnet|web",
    re.I,
)
NON_TECH = re.compile(
    r"marketing|sales|human resources|\bhr\b|fashion|creative|photograph|"
    r"videograph|business development|content|copywriter|\bseo\b|social media|"
    r"legal|finance|account|hospitality|barista|fitness|telecaller|customer|"
    r"mechanical|civil|electrical|chemical|pharma|clinical|jewellery|operations",
    re.I,
)
WANTED_LOCATIONS = re.compile(
    r"pune|pimpri|mumbai|navi mumbai|kalyan|dombivli|thane|remote|work from home|anywhere",
    re.I,
)


def is_tech(title: str) -> bool:
    t = title or ""
    if NON_TECH.search(t):
        return False
    if re.search(r"\bintern\b", t, re.I) and not TECH.search(t):
        return False
    return bool(TECH.search(t))


def is_wanted_location(location: str) -> bool:
    """Strict city filter for LinkedIn: Pune / Mumbai / remote only."""
    return bool(WANTED_LOCATIONS.search(location or ""))


def is_remote_or_global(location: str) -> bool:
    """Looser filter for remote-first boards."""
    return bool(
        re.search(
            r"pune|pimpri|mumbai|remote|worldwide|anywhere|global|india",
            location or "",
            re.I,
        )
    )


def parse_iso(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat((value or "").replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (ValueError, TypeError):
        return None


def within_lookback(dt: datetime | None, hours: int, now: datetime | None = None) -> bool:
    if dt is None:
        return False
    now = now or datetime.now(timezone.utc)
    age = (now - dt).total_seconds() / 3600
    return 0 <= age <= hours
