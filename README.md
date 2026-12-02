# Job Alert Bot

Hourly job discovery with a rolling **12-hour lookback**, focused on **fresher / 0–1 year** roles in **SDE, software, intern, and security**, in **Pune, Mumbai, and remote**. Sends one Telegram digest per run.

## Sources

| Source | How | Auth |
|---|---|---|
| LinkedIn | Guest job API (`f_TPR=r86400`, Entry level + Internship filters), then local 12h filter | Your cookie |
| Dice | Embedded job JSON in search HTML | None |
| RemoteOK | Public API | None |
| We Work Remotely | Search HTML listing cards | None |
| Working Nomads | Public API | None |
| Remotive | Public API | None |
| Lever | Public posting API for selected companies | None |
| Greenhouse | Public job board API for selected companies (incl. **a16z**) | None |
| Y Combinator | Jobs page with embedded job JSON | None |
| Wellfound | `__NEXT_DATA__` Apollo job cache | None |
| Work at a Startup | Inertia `data-page` JSON | None |
| HN "Who is hiring" | Public Firebase API for thread comments | None |

Lever/Greenhouse company slugs and the HN thread ID are configurable in `config.py`. Work at a Startup doesn't publish post times, so its jobs are deduplicated instead of time-filtered. Naukri, Internshala, Indeed and Talent.com were checked but don't expose reliable posting timestamps in their public HTML. **Himalayas is Cloudflare-blocked for non-browser clients** — it loads in a real browser but returns 403 to the backend, so it is not included.

Each job is deduplicated in SQLite (`data/jobs.db`), so you only get each posting once.

## Setup

### 1. Telegram (5 minutes)

1. Message `@BotFather` on Telegram, send `/newbot`, follow the prompts. Copy the **bot token**.
2. Message your new bot once (any text).
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser and copy the `"id"` inside `"chat"`. That is your **chat ID**.

### 2. LinkedIn cookie

1. Log into LinkedIn in Chrome.
2. Open DevTools (`F12`) → **Network** tab → reload the page.
3. Click any `linkedin.com` request → **Headers** → find `cookie` under Request Headers.
4. Copy the whole value. It should include `li_at=...` and usually `JSESSIONID="..."`.
5. Paste it as `LINKEDIN_COOKIE` in `.env`. Never commit `.env`.

The cookie expires periodically (typically weeks). When LinkedIn stops returning results, repeat step 2 and restart the container.

### 3. Configure and run

```bash
cp .env.example .env
# edit .env with your token, chat ID and cookie

docker compose up -d --build
docker compose logs -f          # watch it work
```

The container has `restart: unless-stopped`, so it comes back after a reboot. The SQLite database lives in `./data`, which is mounted into the container.

### Test without sending

```bash
python3 -m pip install -r requirements.txt
python3 main.py --once --dry-run
```

This prints the digest locally; it never calls Telegram and never marks jobs as sent.

## Configuration

All settings are environment variables in `.env`:

| Variable | Default | Meaning |
|---|---|---|
| `LOOKBACK_HOURS` | `12` | Only jobs posted within this window |
| `POLL_INTERVAL_SECONDS` | `3600` | Hourly checks |
| `MAX_JOBS_PER_DIGEST` | `20` | Cap per message |
| `REQUEST_DELAY_SECONDS` | `1.5` | Throttle between requests |
| `TIMEZONE` | `Asia/Kolkata` | Timestamp in the digest |
| `DB_PATH` | `data/jobs.db` | Dedupe database |

To change cities or keywords, edit `config.py` (`LOCATIONS`, `KEYWORDS`, `DICE_QUERIES`).

## Notes / limitations

- LinkedIn does not expose a 12-hour filter, so the bot fetches 24 hours and filters locally using the relative posting time. It also rate-limits under heavy use; the bot backs off and still delivers jobs from Dice and RemoteOK.
- The fresher/0–1 year filter is based on job titles (it rejects senior/lead/manager/`II`+ titles and 2+ year requirements). A few edge cases will slip through or be filtered out — that is expected.
- Do not put real secrets in `.env.example` or in chat. The bot never logs tokens or cookies.

## Running without Docker

```bash
python3 -m pip install -r requirements.txt
python3 main.py              # 24/7 loop
python3 main.py --once       # single cycle, e.g. from cron
```
