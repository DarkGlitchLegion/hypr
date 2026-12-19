#!/usr/bin/env python3
"""Collect local battery telemetry and calculate historical summaries."""

from __future__ import annotations

import fcntl
import datetime as dt
import os
import signal
import sqlite3
import sys
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Any


HOME = Path.home()
POWER_SUPPLY_ROOT = Path("/sys/class/power_supply")
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local" / "state")) / "hypr-rice"
DATABASE = STATE_DIR / "battery-history.sqlite3"
RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir())) / "hypr-rice"
LOCK_FILE = RUNTIME_DIR / "battery-history.lock"
POLL_INTERVAL = 60
RETENTION_SECONDS = 365 * 24 * 60 * 60
MAX_SAMPLE_GAP = 180
LOW_BATTERY_PERCENT = 20.0
PERIOD_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
_stop = threading.Event()


def _read_number(directory: Path, field: str) -> float | None:
    try:
        value = float((directory / field).read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None
    return value if value >= 0 else None


def _energy_wh(directory: Path, charge_field: str) -> float | None:
    energy = _read_number(directory, "energy_now" if charge_field == "energy" else "energy_full")
    if energy is not None:
        return energy / 1_000_000
    charge = _read_number(directory, "charge_now" if charge_field == "energy" else "charge_full")
    voltage = _read_number(directory, "voltage_now")
    if charge is None or voltage is None:
        return None
    return charge * voltage / 1_000_000_000_000


def _power_w(directory: Path) -> float | None:
    power = _read_number(directory, "power_now")
    if power is not None:
        return power / 1_000_000
    current = _read_number(directory, "current_now")
    voltage = _read_number(directory, "voltage_now")
    if current is None or voltage is None:
        return None
    return current * voltage / 1_000_000_000_000


def read_batteries(root: Path = POWER_SUPPLY_ROOT) -> list[dict[str, Any]]:
    """Read available batteries, tolerating optional or unsupported sysfs fields."""
    try:
        directories = sorted(root.glob("BAT*"))
    except OSError:
        return []

    batteries: list[dict[str, Any]] = []
    for directory in directories:
        try:
            if not directory.is_dir():
                continue
            supply_type = (directory / "type").read_text(encoding="ascii").strip()
            if supply_type.lower() != "battery":
                continue
            status = (directory / "status").read_text(encoding="ascii").strip().title()
        except OSError:
            continue

        percent = _read_number(directory, "capacity")
        energy_wh = _energy_wh(directory, "energy")
        full_wh = _energy_wh(directory, "full")
        if percent is None and energy_wh is not None and full_wh and full_wh > 0:
            percent = energy_wh * 100 / full_wh
        if percent is None:
            continue
        batteries.append({
            "battery": directory.name,
            "percent": min(100.0, max(0.0, percent)),
            "status": status,
            "energy_wh": energy_wh,
            "full_wh": full_wh,
            "power_w": _power_w(directory),
        })
    return batteries


def _connect(database: Path) -> sqlite3.Connection:
    database.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    connection = sqlite3.connect(database, timeout=10)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS samples (
            timestamp INTEGER NOT NULL,
            battery TEXT NOT NULL,
            percent REAL NOT NULL,
            status TEXT NOT NULL,
            energy_wh REAL,
            full_wh REAL,
            power_w REAL,
            PRIMARY KEY (timestamp, battery)
        )"""
    )
    connection.execute("CREATE INDEX IF NOT EXISTS samples_timestamp ON samples(timestamp)")
    connection.commit()
    try:
        os.chmod(database, 0o600)
    except OSError:
        pass
    return connection


class BatteryHistory:
    def __init__(self, database: Path = DATABASE) -> None:
        self.database = database

    def record(self, batteries: list[dict[str, Any]], timestamp: int | None = None) -> None:
        timestamp = int(time.time()) if timestamp is None else int(timestamp)
        with closing(_connect(self.database)) as connection:
            connection.executemany(
                """INSERT OR REPLACE INTO samples
                   (timestamp, battery, percent, status, energy_wh, full_wh, power_w)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        timestamp,
                        battery["battery"],
                        float(battery["percent"]),
                        str(battery["status"]),
                        battery.get("energy_wh"),
                        battery.get("full_wh"),
                        battery.get("power_w"),
                    )
                    for battery in batteries
                ],
            )
            connection.commit()

    def prune(self, now: int | None = None) -> None:
        now = int(time.time()) if now is None else int(now)
        with closing(_connect(self.database)) as connection:
            connection.execute("DELETE FROM samples WHERE timestamp < ?", (now - RETENTION_SECONDS,))
            connection.commit()

    def samples(self, start: int, end: int | None = None) -> list[dict[str, Any]]:
        query = """SELECT timestamp, battery, percent, status, energy_wh, full_wh, power_w
                   FROM samples WHERE timestamp >= ?"""
        values: list[int] = [int(start)]
        if end is not None:
            query += " AND timestamp <= ?"
            values.append(int(end))
        query += " ORDER BY timestamp, battery"
        with closing(_connect(self.database)) as connection:
            rows = connection.execute(query, values).fetchall()
        return aggregate_samples(rows)


def aggregate_samples(rows: list[tuple[Any, ...]]) -> list[dict[str, Any]]:
    grouped: dict[int, list[tuple[Any, ...]]] = {}
    for row in rows:
        grouped.setdefault(int(row[0]), []).append(row)

    output: list[dict[str, Any]] = []
    for timestamp, batteries in sorted(grouped.items()):
        full_values = [float(row[5]) for row in batteries if row[5] is not None and row[5] > 0]
        complete_full = len(full_values) == len(batteries)
        weights = full_values if complete_full else [1.0] * len(batteries)
        weight_total = sum(weights)
        percent = sum(float(row[2]) * weight for row, weight in zip(batteries, weights)) / weight_total
        energy_values = [row[4] for row in batteries]
        power_values = [row[6] for row in batteries]
        statuses = {str(row[3]).lower() for row in batteries}
        if "discharging" in statuses:
            status = "Discharging"
        elif "charging" in statuses:
            status = "Charging"
        elif statuses == {"full"}:
            status = "Full"
        else:
            status = str(batteries[0][3])
        output.append({
            "timestamp": timestamp,
            "percent": percent,
            "status": status,
            "energy_wh": sum(float(value) for value in energy_values)
            if all(value is not None for value in energy_values) else None,
            "full_wh": sum(full_values) if complete_full else None,
            "power_w": sum(float(value) for value in power_values)
            if all(value is not None for value in power_values) else None,
        })
    return output


def downsample(samples: list[dict[str, Any]], limit: int = 480) -> list[dict[str, Any]]:
    if limit < 2 or len(samples) <= limit:
        return samples
    last_index = len(samples) - 1
    indexes = {round(index * last_index / (limit - 1)) for index in range(limit)}
    return [samples[index] for index in sorted(indexes)]


def _low_battery_hours(samples: list[dict[str, Any]]) -> float:
    seconds = 0.0
    for previous, current in zip(samples, samples[1:]):
        elapsed = current["timestamp"] - previous["timestamp"]
        if elapsed <= 0 or elapsed > MAX_SAMPLE_GAP:
            continue
        before = previous["percent"]
        after = current["percent"]
        if before < LOW_BATTERY_PERCENT and after < LOW_BATTERY_PERCENT:
            seconds += elapsed
        elif before >= LOW_BATTERY_PERCENT > after and before != after:
            seconds += elapsed * (LOW_BATTERY_PERCENT - after) / (before - after)
        elif before < LOW_BATTERY_PERCENT <= after and before != after:
            seconds += elapsed * (LOW_BATTERY_PERCENT - before) / (after - before)
    return seconds / 3600


def _sessions(samples: list[dict[str, Any]]) -> dict[str, Any]:
    totals = {"Charging": [], "Discharging": []}
    active_status: str | None = None
    session_start: int | None = None
    previous: dict[str, Any] | None = None

    for sample in samples:
        status = sample["status"]
        timestamp = sample["timestamp"]
        continuous = (
            previous is not None
            and timestamp > previous["timestamp"]
            and timestamp - previous["timestamp"] <= MAX_SAMPLE_GAP
        )
        if not continuous or status != active_status:
            if active_status in totals and session_start is not None and previous is not None:
                duration = previous["timestamp"] - session_start
                if duration > 0:
                    totals[active_status].append(duration / 3600)
            active_status = status if status in totals else None
            session_start = timestamp if active_status else None
        previous = sample

    if active_status in totals and session_start is not None and previous is not None:
        duration = previous["timestamp"] - session_start
        if duration > 0:
            totals[active_status].append(duration / 3600)
    return {
        "charge_session_count": len(totals["Charging"]),
        "discharge_session_count": len(totals["Discharging"]),
        "average_charge_session_hours": _mean(totals["Charging"]),
        "average_discharge_session_hours": _mean(totals["Discharging"]),
    }


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _estimate_hours(samples: list[dict[str, Any]], status: str) -> tuple[float | None, str | None]:
    if not samples or samples[-1]["status"] != status:
        return None, None

    run = [samples[-1]]
    for sample in reversed(samples[:-1]):
        if sample["status"] != status:
            break
        if run[0]["timestamp"] - sample["timestamp"] > MAX_SAMPLE_GAP:
            break
        run.insert(0, sample)
    if len(run) < 3 or run[-1]["timestamp"] - run[0]["timestamp"] < 120:
        return None, None

    use_energy = all(sample["energy_wh"] is not None for sample in run)
    values = [sample["energy_wh"] if use_energy else sample["percent"] for sample in run]
    times = [sample["timestamp"] for sample in run]
    origin = times[0]
    x_values = [timestamp - origin for timestamp in times]
    x_mean = sum(x_values) / len(x_values)
    y_mean = sum(values) / len(values)
    denominator = sum((x - x_mean) ** 2 for x in x_values)
    if denominator <= 0:
        return None, None
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(x_values, values)) / denominator
    if status == "Discharging" and slope >= -0.0001:
        return None, None
    if status == "Charging" and slope <= 0.0001:
        return None, None

    current = run[-1]
    current_value = current["energy_wh"] if use_energy else current["percent"]
    target = current["full_wh"] if use_energy else 100.0
    if use_energy and (target is None or current_value is None):
        return None, None
    seconds = (target - current_value) / slope if status == "Charging" else current_value / -slope
    if seconds < 0 or seconds > 30 * 24 * 3600:
        return None, None
    return seconds / 3600, "Measured energy trend" if use_energy else "Estimated from charge percentage"


def summarize(samples: list[dict[str, Any]], recent: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    recent = samples if recent is None else recent
    last = samples[-1] if samples else None
    current = recent[-1] if recent else None
    empty_hours: float | None = None
    full_hours: float | None = None
    empty_basis: str | None = None
    full_basis: str | None = None
    if current and current["status"] == "Discharging":
        empty_hours, empty_basis = _estimate_hours(recent, "Discharging")
    elif current and current["status"] == "Charging":
        full_hours, full_basis = _estimate_hours(recent, "Charging")
    return {
        "sample_count": len(samples),
        "current_percent": last["percent"] if last else None,
        "current_status": current["status"] if current else last["status"] if last else None,
        "current_power_w": current["power_w"] if current else last["power_w"] if last else None,
        "low_battery_hours": _low_battery_hours(samples),
        "time_to_empty_hours": empty_hours,
        "time_to_empty_basis": empty_basis,
        "time_to_full_hours": full_hours,
        "time_to_full_basis": full_basis,
        **_sessions(samples),
    }


def period_start(period: str, now: int | None = None) -> int:
    if period not in PERIOD_DAYS:
        raise ValueError(f"Unknown period: {period}")
    now = int(time.time()) if now is None else int(now)
    return now - PERIOD_DAYS[period] * 24 * 60 * 60


def day_bounds(selected_day: dt.date) -> tuple[int, int]:
    """Return inclusive local-time Unix bounds for a calendar day."""
    start = dt.datetime.combine(selected_day, dt.time.min).timestamp()
    end = dt.datetime.combine(selected_day + dt.timedelta(days=1), dt.time.min).timestamp() - 1
    return int(start), int(end)


def run_collector() -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    with LOCK_FILE.open("a", encoding="utf-8") as lock_stream:
        try:
            fcntl.flock(lock_stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return

        history = BatteryHistory()

        def stop(*_args: object) -> None:
            _stop.set()

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        while not _stop.is_set():
            timestamp = int(time.time())
            history.record(read_batteries(), timestamp)
            history.prune(timestamp)
            _stop.wait(POLL_INTERVAL)


def main(argv: list[str]) -> int:
    if argv != ["--watch"]:
        print("Usage: battery_analytics.py --watch", file=sys.stderr)
        return 2
    try:
        run_collector()
    except (OSError, sqlite3.Error) as exc:
        print(f"Battery history collector failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))