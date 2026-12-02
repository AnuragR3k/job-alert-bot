"""Telegram delivery. No third-party Telegram library needed."""
from __future__ import annotations

import time
from datetime import datetime

import requests

import config


def _log(message: str) -> None:
    print(f"[{datetime.now(config.TIMEZONE).strftime('%H:%M:%S')}] {message}", flush=True)


def _chunks(text: str, size: int = 3400) -> list[str]:
    lines, current = text.split("\n"), ""
    result: list[str] = []
    for line in lines:
        if len(current) + len(line) + 1 > size:
            if current:
                result.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        result.append(current)
    return result


def send_telegram(text: str) -> bool:
    token, chat_id = config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID
    if not token or not chat_id:
        _log("Telegram: TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set - nothing sent")
        return False

    endpoint = f"https://api.telegram.org/bot{token}/sendMessage"
    ok = True
    for part in _chunks(text):
        payload = {
            "chat_id": chat_id,
            "text": part,
            "disable_web_page_preview": True,
        }
        for attempt in range(3):
            try:
                response = requests.post(endpoint, json=payload, timeout=20)
                if response.status_code == 200:
                    break
                _log(f"Telegram HTTP {response.status_code}: {response.text[:160]}")
            except requests.RequestException as exc:
                _log(f"Telegram error (attempt {attempt + 1}): {exc}")
            time.sleep(2 ** attempt)
        else:
            ok = False
    if ok:
        _log("Telegram: digest delivered")
    return ok
