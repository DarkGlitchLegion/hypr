#!/usr/bin/env python3
"""Location-aware weather status provider for Waybar."""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

CACHE_DIR = Path.home() / ".cache" / "hypr-rice"
CACHE_FILE = CACHE_DIR / "weather.json"
LOCATION_FILE = CACHE_DIR / "weather-location.json"
WEATHER_TTL = 5 * 60
LOCATION_TTL = 30 * 60


def http_json(url: str, timeout: float = 8.0) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "HyprRice/Weather"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def current_location() -> dict:
    now = time.time()
    try:
        if LOCATION_FILE.exists():
            cached = json.loads(LOCATION_FILE.read_text(encoding="utf-8"))
            if now - float(cached.get("timestamp", 0)) < LOCATION_TTL:
                return cached
    except (OSError, json.JSONDecodeError, ValueError):
        pass

    location = http_json("https://ipapi.co/json/")
    latitude = float(location["latitude"])
    longitude = float(location["longitude"])
    city = str(location.get("city") or location.get("region") or "Current location")
    region = str(location.get("region") or "")
    country = str(location.get("country_name") or "")

    result = {
        "latitude": latitude,
        "longitude": longitude,
        "city": city,
        "region": region,
        "country": country,
        "timestamp": now,
    }
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    LOCATION_FILE.write_text(json.dumps(result), encoding="utf-8")
    return result


def weather_icon(code: int, is_day: bool) -> str:
    if code == 0:
        return "󰖙" if is_day else "󰖔"
    if code in (1, 2):
        return "󰖕" if is_day else "󰼱"
    if code == 3:
        return "󰖐"
    if code in (45, 48):
        return "󰖑"
    if code in (51, 53, 55, 56, 57):
        return "󰖗"
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        return "󰖖"
    if code in (71, 73, 75, 77, 85, 86):
        return "󰼶"
    if code in (95, 96, 99):
        return "󰙾"
    return "󰖐"


def condition_name(code: int) -> str:
    names = {
        0: "Clear sky", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast",
        45: "Fog", 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle",
        55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Heavy freezing drizzle",
        61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain",
        67: "Heavy freezing rain", 71: "Light snow", 73: "Snow",
        75: "Heavy snow", 77: "Snow grains", 80: "Light showers",
        81: "Showers", 82: "Heavy showers", 85: "Snow showers", 86: "Heavy snow showers",
        95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Severe thunderstorm",
    }
    return names.get(code, "Weather")


def read_cached() -> dict | None:
    try:
        cached = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        if time.time() - float(cached.get("timestamp", 0)) < WEATHER_TTL:
            return cached
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return None


def stale_cached() -> dict | None:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def fetch_weather(location: dict) -> dict:
    params = urllib.parse.urlencode({
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto",
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "forecast_days": 2,
    })
    forecast = http_json(f"https://api.open-meteo.com/v1/forecast?{params}")
    current = forecast["current"]
    daily = forecast["daily"]
    code = int(current["weather_code"])

    result = {
        "text": f'{weather_icon(code, bool(current["is_day"]))} {round(float(current["temperature_2m"]))}°C',
        "tooltip": (
            f'{location["city"]}'
            + (f', {location["region"]}' if location["region"] else '')
            + (f', {location["country"]}' if location["country"] else '')
            + f'\n{condition_name(code)}'
            + f'\nFeels like {round(float(current["apparent_temperature"]))}°C'
            + f'\nToday: {round(float(daily["temperature_2m_max"][0]))}° / {round(float(daily["temperature_2m_min"][0]))}°'
            + f'\nRain chance: {round(float(daily["precipitation_probability_max"][0]))}%'
            + f'\nHumidity: {round(float(current["relative_humidity_2m"]))}%'
            + f'\nWind: {round(float(current["wind_speed_10m"]))} km/h'
        ),
        "class": "weather",
        "alt": condition_name(code).lower().replace(" ", "-"),
        "timestamp": time.time(),
    }
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(result), encoding="utf-8")
    return result


def fallback_output() -> dict:
    cached = stale_cached()
    if cached:
        cached = dict(cached)
        cached["tooltip"] = cached.get("tooltip", "Weather unavailable") + "\nStatus: offline cache"
        return cached
    return {
        "text": "󰖐 --°C",
        "tooltip": "Weather unavailable",
        "class": "weather weather-offline",
        "alt": "weather-offline",
    }


def main() -> None:
    cached = read_cached()
    if cached:
        print(json.dumps(cached))
        return

    try:
        location = current_location()
        print(json.dumps(fetch_weather(location)))
    except Exception:
        print(json.dumps(fallback_output()))


if __name__ == "__main__":
    main()
