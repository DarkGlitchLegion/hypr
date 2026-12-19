#!/usr/bin/env python3
"""Notify for earthquakes detected within Philippine geographic bounds."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

CHECK_INTERVAL = 60
STATE_FILE = Path.home() / ".cache" / "hypr-rice" / "philippines-earthquakes.json"
PH_MIN_LATITUDE = 4.0
PH_MAX_LATITUDE = 21.5
PH_MIN_LONGITUDE = 116.0
PH_MAX_LONGITUDE = 127.0
MIN_MAGNITUDE = 2.5


def read_environment_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("\"'")
    except OSError:
        pass
    return values


def credential_values() -> dict[str, str]:
    values = read_environment_file(Path.home() / ".config" / "hypr" / ".env")
    values.update(read_environment_file(Path.home() / ".config" / "telegram-location" / "credentials"))
    return values


def fetch_earthquakes() -> list[dict]:
    end = int(time.time() * 1000)
    start = end - (30 * 60 * 1000)
    params = urllib.parse.urlencode({
        "format": "geojson",
        "starttime": datetime.fromtimestamp(start / 1000, timezone.utc).isoformat(),
        "endtime": datetime.fromtimestamp(end / 1000, timezone.utc).isoformat(),
        "minlatitude": PH_MIN_LATITUDE,
        "maxlatitude": PH_MAX_LATITUDE,
        "minlongitude": PH_MIN_LONGITUDE,
        "maxlongitude": PH_MAX_LONGITUDE,
        "minmagnitude": MIN_MAGNITUDE,
        "orderby": "time",
    })
    request = urllib.request.Request(
        f"https://earthquake.usgs.gov/fdsnws/event/1/query?{params}",
        headers={"User-Agent": "HyprRice-Philippines-Earthquake-Notifier/1.0"},
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload.get("features", [])


def read_seen() -> set[str]:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return set(data.get("seen", []))
    except (OSError, json.JSONDecodeError, AttributeError):
        return set()


def write_seen(seen: set[str]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({"seen": sorted(seen)[-500:]}), encoding="utf-8")


def send_desktop(title: str, message: str, urgency: str) -> None:
    binary = shutil.which("dunstify")
    if not binary:
        return
    subprocess.run([
        binary,
        "--app-name=Earthquake Alert",
        "--urgency=" + urgency,
        "--icon=weather-severe-alert",
        "--replace=7301",
        title,
        message,
    ], capture_output=True, timeout=5)


def send_telegram(message: str) -> None:
    credentials = credential_values()
    token = credentials.get("BOT_TOKEN", "").strip()
    user_id = (
        credentials.get("AUTHORIZED_TELEGRAM_USER_ID")
        or credentials.get("USER_ID")
        or ""
    ).strip()
    if not token or not user_id:
        return

    payload = urllib.parse.urlencode({
        "chat_id": user_id,
        "text": "EARTHQUAKE ALERT (Philippines)\n" + message,
        "disable_web_page_preview": "true",
    }).encode("utf-8")
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            response.read()
    except Exception:
        pass


def format_event(feature: dict) -> tuple[str, str] | None:
    properties = feature.get("properties", {})
    geometry = feature.get("geometry", {})
    coordinates = geometry.get("coordinates", [])
    if len(coordinates) < 3:
        return None

    longitude, latitude, depth = float(coordinates[0]), float(coordinates[1]), float(coordinates[2])
    if not (PH_MIN_LATITUDE <= latitude <= PH_MAX_LATITUDE and
            PH_MIN_LONGITUDE <= longitude <= PH_MAX_LONGITUDE):
        return None

    magnitude = properties.get("mag")
    place = str(properties.get("place") or "Philippines")
    occurred = int(properties.get("time") or 0)
    if occurred:
        time_text = datetime.fromtimestamp(occurred / 1000, timezone.utc).astimezone().strftime("%b %d, %Y %I:%M %p")
    else:
        time_text = "Time unavailable"

    title = f"Earthquake M{float(magnitude):.1f} in the Philippines"
    message = (
        f"{place}\n"
        f"Magnitude: M{float(magnitude):.1f}\n"
        f"Depth: {depth:.1f} km\n"
        f"Detected: {time_text}"
    )
    return title, message


def check_once(first_run: bool = False) -> bool:
    try:
        features = fetch_earthquakes()
        seen = read_seen()
        new_ids: set[str] = set()
        notify_count = 0

        for feature in features:
            event_id = str(feature.get("id") or "")
            if not event_id:
                continue
            new_ids.add(event_id)
            if event_id in seen:
                continue

            formatted = format_event(feature)
            if formatted:
                title, message = formatted
                if not first_run:
                    magnitude = float(feature.get("properties", {}).get("mag") or 0)
                    urgency = "critical" if magnitude >= 6.0 else "normal"
                    send_desktop(title, message, urgency)
                    send_telegram(message)
                    notify_count += 1

        write_seen((seen | new_ids))
        return True
    except (OSError, ValueError, json.JSONDecodeError, urllib.error.URLError, TimeoutError):
        return False


def main() -> None:
    if "--once" in __import__("sys").argv:
        check_once(first_run=True)
        return

    first_run = not STATE_FILE.exists()
    check_once(first_run=first_run)
    while True:
        time.sleep(CHECK_INTERVAL)
        check_once(first_run=False)


if __name__ == "__main__":
    main()
