"""Job source connectors. Each returns a list of normalised job dictionaries."""
from __future__ import annotations

import html as html_lib
import re
import time
from datetime import datetime, timezone
from urllib.parse import quote_plus

import requests

import config
from filters import (
    is_fresher,
    is_remote_or_global,
    is_tech,
    is_wanted_location,
    parse_iso,
    relative_hours,
    within_lookback,
)


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(value or "")).strip()


def _log(message: str) -> None:
    print(f"[{datetime.now(config.TIMEZONE).strftime('%H:%M:%S')}] {message}", flush=True)


def _job(key: str, title: str, company: str, location: str, posted: str,
         posted_hours: float, url: str, source: str) -> dict:
    return {
        "key": key or url,
        "title": title,
        "company": company,
        "location": location,
        "posted": posted,
        "posted_hours": posted_hours,
        "url": url,
        "source": source,
    }


def fetch_linkedin(now: datetime) -> list[dict]:
    """LinkedIn guest job API, authenticated with the supplied cookie header."""
    jobs: list[dict] = []
    if not config.LINKEDIN_COOKIE:
        _log("LinkedIn: no cookie configured, skipping")
        return jobs

    session = requests.Session()
    session.headers.update({
        "User-Agent": config.USER_AGENT,
        "Accept": "text/html,application/xhtml+xml",
        "Cookie": config.LINKEDIN_COOKIE,
    })
    base = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
    rate_limited = False

    for location in config.LOCATIONS:
        if rate_limited:
            break
        for keyword in config.KEYWORDS:
            params = [
                ("keywords", keyword),
                ("location", location),
                ("f_TPR", "r86400"),
                ("f_E", "1"),
                ("f_E", "2"),
                ("start", "0"),
            ]
            try:
                response = session.get(base, params=params, timeout=20)
            except requests.RequestException as exc:
                _log(f"LinkedIn request failed ({keyword} / {location}): {exc}")
                continue
            if response.status_code == 429:
                _log("LinkedIn rate limited (429) - pausing LinkedIn for this cycle")
                rate_limited = True
                break
            if response.status_code != 200:
                _log(f"LinkedIn returned {response.status_code} for {keyword}")
                continue

            for chunk in response.text.split("<li>")[1:]:
                title = _clean((re.search(
                    r"base-search-card__title[^>]*>([\s\S]*?)</h3>", chunk
                ) or [None, ""])[1])
                company = _clean((re.search(
                    r"base-search-card__subtitle[\s\S]*?hidden-nested-link[^>]*>([\s\S]*?)</a>",
                    chunk,
                ) or [None, ""])[1])
                loc = _clean((re.search(
                    r"job-search-card__location[^>]*>([\s\S]*?)</span>", chunk
                ) or [None, ""])[1])
                time_match = re.search(
                    r"<time[^>]*datetime=\"([^\"]+)\"[^>]*>([\s\S]*?)</time>", chunk
                )
                posted_text = _clean(time_match.group(2)) if time_match else ""
                hours = relative_hours(posted_text)
                href = (re.search(
                    r"base-card__full-link[^>]*href=\"([^\"]+)\"", chunk
                ) or [None, ""])[1]
                if not title or not href:
                    continue
                if hours is None or hours > config.LOOKBACK_HOURS:
                    continue
                if not is_fresher(title) or not is_tech(title):
                    continue
                if not is_wanted_location(loc):
                    continue
                url = html_lib.unescape(href).split("?")[0]
                jobs.append(_job(
                    "li:" + url.rstrip("/").split("/")[-1], title, company, loc,
                    posted_text, hours, url, "LinkedIn",
                ))
            time.sleep(config.REQUEST_DELAY_SECONDS)
    _log(f"LinkedIn: {len(jobs)} candidate jobs")
    return jobs


def fetch_dice(now: datetime) -> list[dict]:
    """Dice embeds full job JSON in its Next.js page payload."""
    jobs: list[dict] = []
    for query in config.DICE_QUERIES:
        url = "https://www.dice.com/jobs?q=" + quote_plus(query) + "&sort=date"
        try:
            page = requests.get(url, headers={"User-Agent": config.USER_AGENT},
                                timeout=20).text
        except requests.RequestException as exc:
            _log(f"Dice request failed ({query}): {exc}")
            continue

        for chunk in page.split('\\"guid\\":\\"')[1:]:
            def field(name: str) -> str:
                match = re.search(r'\\"' + name + r'\\":\\"([^\\]*)\\"', chunk)
                return html_lib.unescape(match.group(1)) if match else ""

            def bool_field(name: str) -> bool:
                match = re.search(r'\\"' + name + r'\\":(true|false)', chunk)
                return bool(match and match.group(1) == "true")

            title = field("title")
            posted = field("postedDate")
            if not title or not posted:
                continue
            posted_dt = parse_iso(posted)
            if not within_lookback(posted_dt, config.LOOKBACK_HOURS, now):
                continue
            if not is_fresher(title):
                continue
            summary = field("summary")
            location = field("displayName") or "US"
            workplace = (re.search(r'\\"workplaceTypes\\":\[([^\]]*)\]', chunk) or [None, ""])[1]
            remote_flag = bool_field("isRemote") or "remote" in workplace.lower()
            if not (remote_flag or re.search(r"\bremote\b", title + " " + summary, re.I)):
                continue
            hours = (now - posted_dt).total_seconds() / 3600
            job_url = field("detailsPageUrl") or "https://www.dice.com/jobs?q=" + quote_plus(query)
            jobs.append(_job(
                "dice:" + (field("guid") or job_url), title, field("companyName"),
                location + (" (remote)" if remote_flag or not location else ""),
                f"{hours:.1f}h ago", hours, job_url, "Dice",
            ))
        time.sleep(config.REQUEST_DELAY_SECONDS)
    _log(f"Dice: {len(jobs)} candidate jobs")
    return jobs


def fetch_remoteok(now: datetime) -> list[dict]:
    """RemoteOK's public API - everything here is remote."""
    jobs: list[dict] = []
    try:
        response = requests.get(
            "https://remoteok.com/api", headers={"User-Agent": config.USER_AGENT},
            timeout=20,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        _log(f"RemoteOK request failed: {exc}")
        return jobs

    for item in data:
        if not isinstance(item, dict) or not item.get("epoch"):
            continue
        posted_dt = datetime.fromtimestamp(item["epoch"], tz=timezone.utc)
        if not within_lookback(posted_dt, config.LOOKBACK_HOURS, now):
            continue
        title = _clean(item.get("position", ""))
        if not title or not is_fresher(title):
            continue
        blob = (title + " " + " ".join(item.get("tags") or [])).lower()
        if not re.search(
            r"software|engineer|developer|sde|intern|security|soc|cyber|analyst", blob
        ):
            continue
        hours = (now - posted_dt).total_seconds() / 3600
        url = item.get("url") or item.get("apply_url") or ""
        jobs.append(_job(
            "rok:" + str(item.get("id") or url), title,
            _clean(item.get("company", "")), "Remote",
            f"{hours:.1f}h ago", hours, url, "RemoteOK",
        ))
    _log(f"RemoteOK: {len(jobs)} candidate jobs")
    return jobs


def _wwr_hours(text: str) -> float | None:
    match = re.search(r"(\d+)\s*([dhm])\b", text or "", re.I)
    if not match:
        return None
    amount, unit = int(match.group(1)), match.group(2).lower()
    return amount * 24 if unit == "d" else amount if unit == "h" else amount / 60


def fetch_wwr(now: datetime) -> list[dict]:
    jobs: list[dict] = []
    for query in config.WWR_QUERIES:
        url = "https://weworkremotely.com/remote-jobs/search?term=" + quote_plus(query)
        try:
            page = requests.get(url, headers={"User-Agent": config.USER_AGENT},
                                timeout=20).text
        except requests.RequestException as exc:
            _log(f"WWR request failed ({query}): {exc}")
            continue
        for chunk in page.split('<li class=" new-listing-container')[1:]:
            title = _clean((re.search(
                r"new-listing__header__title__text\">([^<]+)<", chunk
            ) or [None, ""])[1])
            href = (re.search(
                r'class="listing-link--unlocked"[^>]*href="([^"]+)"', chunk
            ) or [None, ""])[1]
            company = _clean((re.search(
                r"new-listing__company-name\">([^<]+)<", chunk
            ) or [None, ""])[1])
            hours = _wwr_hours((re.search(
                r"new-listing__header__icons__date\">([^<]+)<", chunk
            ) or [None, ""])[1])
            if not title or not href or hours is None:
                continue
            if hours > config.LOOKBACK_HOURS:
                continue
            if not is_fresher(title) or not is_tech(title):
                continue
            url = "https://weworkremotely.com" + html_lib.unescape(href)
            key = "wwr:" + url.rstrip("/").split("/")[-1]
            jobs.append(_job(key, title, company, "Remote", f"{hours:.1f}h ago",
                             hours, url, "WWR"))
        time.sleep(config.REQUEST_DELAY_SECONDS)
    _log(f"WWR: {len(jobs)} candidate jobs")
    return jobs


def fetch_workingnomads(now: datetime) -> list[dict]:
    jobs: list[dict] = []
    try:
        response = requests.get(
            "https://www.workingnomads.com/api/exposed_jobs/",
            headers={"User-Agent": config.USER_AGENT}, timeout=20,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        _log(f"Working Nomads request failed: {exc}")
        return jobs
    for item in data if isinstance(data, list) else []:
        title = _clean(item.get("title", ""))
        location = _clean(item.get("location", ""))
        posted_dt = parse_iso(item.get("pub_date", ""))
        if not within_lookback(posted_dt, config.LOOKBACK_HOURS, now):
            continue
        if not is_fresher(title) or not is_tech(title):
            continue
        if not is_remote_or_global(location):
            continue
        hours = (now - posted_dt).total_seconds() / 3600
        url = item.get("url", "")
        jobs.append(_job("wn:" + str(item.get("url") or title), title,
                         _clean(item.get("company_name", "")), location or "Remote",
                         f"{hours:.1f}h ago", hours, url, "WorkingNomads"))
    _log(f"Working Nomads: {len(jobs)} candidate jobs")
    return jobs


def fetch_remotive(now: datetime) -> list[dict]:
    jobs: list[dict] = []
    try:
        response = requests.get(
            "https://remotive.com/api/remote-jobs",
            headers={"User-Agent": config.USER_AGENT}, timeout=20,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        _log(f"Remotive request failed: {exc}")
        return jobs
    for item in data.get("jobs", []):
        title = _clean(item.get("title", ""))
        posted_dt = parse_iso(item.get("publication_date", ""))
        if not within_lookback(posted_dt, config.LOOKBACK_HOURS, now):
            continue
        if not is_fresher(title) or not is_tech(title):
            continue
        hours = (now - posted_dt).total_seconds() / 3600
        url = item.get("url", "")
        jobs.append(_job("remotive:" + str(item.get("id") or url), title,
                         _clean(item.get("company_name", "")), "Remote",
                         f"{hours:.1f}h ago", hours, url, "Remotive"))
    _log(f"Remotive: {len(jobs)} candidate jobs")
    return jobs


def fetch_lever(now: datetime) -> list[dict]:
    jobs: list[dict] = []
    for company in config.LEVER_COMPANIES:
        try:
            response = requests.get(
                f"https://api.lever.co/v0/postings/{company}?mode=json",
                headers={"User-Agent": config.USER_AGENT}, timeout=20,
            )
            data = response.json()
        except (requests.RequestException, ValueError) as exc:
            _log(f"Lever request failed ({company}): {exc}")
            continue
        for item in data if isinstance(data, list) else []:
            title = _clean(item.get("text", ""))
            created = item.get("createdAt")
            if not title or not created:
                continue
            posted_dt = datetime.fromtimestamp(created / 1000, tz=timezone.utc)
            if not within_lookback(posted_dt, config.LOOKBACK_HOURS, now):
                continue
            if not is_fresher(title) or not is_tech(title):
                continue
            location = _clean((item.get("categories") or {}).get("location", ""))
            if not is_remote_or_global(location):
                continue
            hours = (now - posted_dt).total_seconds() / 3600
            url = item.get("hostedUrl", "")
            jobs.append(_job(f"lever:{company}:{item.get('id', url)}", title,
                             company, location or "Remote", f"{hours:.1f}h ago",
                             hours, url, "Lever"))
        time.sleep(config.REQUEST_DELAY_SECONDS)
    _log(f"Lever: {len(jobs)} candidate jobs")
    return jobs


def fetch_greenhouse(now: datetime) -> list[dict]:
    jobs: list[dict] = []
    for company in config.GREENHOUSE_COMPANIES:
        try:
            response = requests.get(
                f"https://boards-api.greenhouse.io/v1/boards/{company}/jobs",
                headers={"User-Agent": config.USER_AGENT}, timeout=20,
            )
            data = response.json()
        except (requests.RequestException, ValueError) as exc:
            _log(f"Greenhouse request failed ({company}): {exc}")
            continue
        for item in data.get("jobs", []):
            title = _clean(item.get("title", ""))
            posted_dt = parse_iso(item.get("updated_at", ""))
            if not within_lookback(posted_dt, config.LOOKBACK_HOURS, now):
                continue
            if not is_fresher(title) or not is_tech(title):
                continue
            location = _clean((item.get("location") or {}).get("name", ""))
            if not is_remote_or_global(location):
                continue
            hours = (now - posted_dt).total_seconds() / 3600
            url = item.get("absolute_url", "")
            jobs.append(_job(f"gh:{company}:{item.get('id', url)}", title,
                             company, location or "Remote", f"{hours:.1f}h ago",
                             hours, url, "Greenhouse"))
        time.sleep(config.REQUEST_DELAY_SECONDS)
    _log(f"Greenhouse: {len(jobs)} candidate jobs")
    return jobs


def _age_hours(text: str) -> float | None:
    match = re.search(r"(\d+)\s*(minute|hour|day|week|month|year)s?", text or "", re.I)
    if not match:
        return None
    amount, unit = int(match.group(1)), match.group(2).lower()
    return {
        "minute": amount / 60,
        "hour": float(amount),
        "day": amount * 24,
        "week": amount * 24 * 7,
        "month": amount * 24 * 30,
        "year": amount * 24 * 365,
    }[unit]


def fetch_yc(now: datetime) -> list[dict]:
    """Y Combinator's public jobs page embeds job JSON in escaped HTML."""
    jobs: list[dict] = []
    for url in config.YC_URLS:
        try:
            page = requests.get(
                url, headers={"User-Agent": config.USER_AGENT}, timeout=20
            ).text
        except requests.RequestException as exc:
            _log(f"YC request failed: {exc}")
            continue
        page = html_lib.unescape(page)
        for chunk in page.split('{"id":')[1:]:
            def field(name: str) -> str:
                match = re.search(r'"' + name + r'":(?:"([^"]*)"|([^,}]+))', chunk)
                if not match:
                    return ""
                return (match.group(1) or match.group(2) or "").strip()

            title = field("title")
            created = field("createdAt")
            hours = _age_hours(created)
            if not title or hours is None or hours > config.LOOKBACK_HOURS:
                continue
            if not is_fresher(title) or not is_tech(title):
                continue
            location = field("location")
            if not is_remote_or_global(location):
                continue
            experience = field("minExperience")
            years = re.search(r"(\d+)", experience)
            if years and int(years.group(1)) >= 2:
                continue
            path = field("url")
            url = "https://www.ycombinator.com" + path if path.startswith("/") else path
            jobs.append(_job(
                "yc:" + field("id"), title, field("companyName"),
                location or "Remote", created, hours, url, "YC",
            ))
        time.sleep(config.REQUEST_DELAY_SECONDS)
    _log(f"YC: {len(jobs)} candidate jobs")
    return jobs


def collect(now: datetime) -> list[dict]:
    collected: list[dict] = []
    for name, fn in (
        ("LinkedIn", fetch_linkedin),
        ("Dice", fetch_dice),
        ("RemoteOK", fetch_remoteok),
        ("WWR", fetch_wwr),
        ("WorkingNomads", fetch_workingnomads),
        ("Remotive", fetch_remotive),
        ("Lever", fetch_lever),
        ("Greenhouse", fetch_greenhouse),
        ("YC", fetch_yc),
    ):
        try:
            collected.extend(fn(now))
        except Exception as exc:  # one broken source must not stop the rest
            _log(f"{name} failed unexpectedly: {exc}")
    return collected
