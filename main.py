#!/usr/bin/env python3
"""24/7 job alert bot: hourly polling, 12-hour lookback, Telegram digest."""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timedelta, timezone

import config
import notifier
import sources
from store import Store


def _log(message: str) -> None:
    print(f"[{datetime.now(config.TIMEZONE).strftime('%H:%M:%S')}] {message}", flush=True)


def format_digest(jobs: list[dict], now: datetime) -> str:
    local = now.astimezone(config.TIMEZONE)
    header = (
        f"New jobs - last {config.LOOKBACK_HOURS}h\n"
        f"{local.strftime('%d %b %Y, %H:%M %Z')} | "
        f"fresher / 0-1 yr | Pune, Mumbai, Remote\n"
    )
    lines = [header, ""]
    current_source = None
    for job in jobs:
        if job["source"] != current_source:
            current_source = job["source"]
            lines.append(f"[{current_source}]")
        lines.append(f"- {job['title']} | {job['company']} | {job['location']} | {job['posted']}")
        lines.append(f"  {job['url']}")
    lines.append("")
    lines.append(f"{len(jobs)} new posting(s). Reply STOP to opt out.")
    return "\n".join(lines)


def run_once(dry_run: bool) -> None:
    now = datetime.now(timezone.utc)
    _log("Polling sources...")
    found = sources.collect(now)
    _log(f"Collected {len(found)} candidates before dedupe")

    store = Store(config.DB_PATH)
    try:
        fresh: list[dict] = []
        batch_keys: set[str] = set()
        for job in found:
            if job["key"] in batch_keys or store.is_seen(job["key"]):
                continue
            batch_keys.add(job["key"])
            fresh.append(job)
        fresh.sort(key=lambda job: job["posted_hours"])
        if not fresh:
            _log("No new jobs in this cycle")
            return
        digest = format_digest(fresh[:config.MAX_JOBS_PER_DIGEST], now)
        if dry_run:
            print("\n--- DRY RUN (nothing sent) ---\n" + digest + "\n---\n")
            return
        if notifier.send_telegram(digest):
            for job in fresh[:config.MAX_JOBS_PER_DIGEST]:
                store.mark(job["key"], job["source"])
            _log(f"Marked {min(len(fresh), config.MAX_JOBS_PER_DIGEST)} jobs as sent")
    finally:
        store.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="run one cycle and exit")
    parser.add_argument("--dry-run", action="store_true", help="print digest, do not send")
    args = parser.parse_args()

    if args.once:
        run_once(args.dry_run)
        return 0

    _log(
        f"Starting bot: every {config.POLL_INTERVAL_SECONDS}s, "
        f"{config.LOOKBACK_HOURS}h lookback, max {config.MAX_JOBS_PER_DIGEST} jobs/digest"
    )
    try:
        while True:
            try:
                run_once(args.dry_run)
            except Exception as exc:  # keep the 24/7 loop alive
                _log(f"Cycle failed: {exc}")
            time.sleep(config.POLL_INTERVAL_SECONDS)
    except KeyboardInterrupt:
        _log("Stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
