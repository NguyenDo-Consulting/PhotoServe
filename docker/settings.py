"""Settings changed from the dashboard, saved to DATA_DIR/settings.json.

Wake hours: one entry per day, Monday first. "start" and "end" are minutes after
midnight, so 360 -> 1320 is 6 AM to 10 PM. The picture only changes during these hours.
A day that isn't enabled is asleep all day.
"""
import json
import threading
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import config
import storage

SETTINGS_FILE = Path(config.DATA_DIR) / "settings.json"
DAY_MINUTES = 1440

_lock = threading.Lock()


def local_now() -> datetime:
    try:
        tz = ZoneInfo(config.TZ_NAME)
    except Exception:
        tz = None
    return datetime.now(tz)


def _defaults() -> dict:
    # 6 AM to 10 PM every day
    return {"wake": [{"enabled": True, "start": 360, "end": 1320} for _ in range(7)]}


def _validate(data) -> dict:
    """Returns a clean copy of the settings, or raises ValueError."""
    days = data.get("wake") if isinstance(data, dict) else None
    if not isinstance(days, list) or len(days) != 7:
        raise ValueError("wake must be a list of 7 days")
    clean = []
    for day in days:
        if not isinstance(day, dict):
            raise ValueError("each day must be an object")
        enabled, start, end = day.get("enabled"), day.get("start"), day.get("end")
        if type(enabled) is not bool or type(start) is not int or type(end) is not int:
            raise ValueError("each day needs enabled (true/false), start and end (whole minutes)")
        if not 0 <= start < end <= DAY_MINUTES:
            raise ValueError(f"start must be before end, both between 0 and {DAY_MINUTES}")
        clean.append({"enabled": enabled, "start": start, "end": end})
    return {"wake": clean}


def _load() -> dict:
    try:
        return _validate(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        print(f"[WARN] Could not read {SETTINGS_FILE}, using defaults: {e}")
    return _defaults()


_settings = _load()


def get() -> dict:
    with _lock:
        return _settings


def save(data) -> dict:
    """Validate, write to disk and apply. Raises ValueError or OSError."""
    global _settings
    clean = _validate(data)
    with _lock:
        storage.write_json(SETTINGS_FILE, clean)
        _settings = clean
    return clean


def sleeping_until(now: datetime | None = None) -> str | None:
    """When the frame next wakes, such as "6:00 AM" or "Mon 6:00 AM", or None when awake."""
    # tzinfo is dropped so this follows the wall clock across daylight saving changes.
    now = (now or local_now()).replace(tzinfo=None)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    minute = now.hour * 60 + now.minute
    days = get()["wake"]
    today = days[now.weekday()]
    if today["enabled"] and today["start"] <= minute < today["end"]:
        return None
    for ahead in range(8):  # Up to the same day next week
        date = midnight + timedelta(days=ahead)
        day = days[date.weekday()]
        wake = date + timedelta(minutes=day["start"])
        if day["enabled"] and wake > now:
            time = wake.strftime("%I:%M %p").lstrip("0")
            return time if wake - now < timedelta(days=1) else f"{wake:%a} {time}"
    return "a day is turned on in Settings"
