#!/usr/bin/env python3
"""Persistent night-light (blue-light filter) controller for Hyprland."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

CONFIG_DIR = Path.home() / ".config" / "hypr"
STATE_FILE = CONFIG_DIR / "state" / "night-light.json"
RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir())) / "hypr-rice"
PID_FILE = RUNTIME_DIR / "night-light.pid"
ROFI_THEME = CONFIG_DIR / "rofi" / "command-center.rasi"

MIN_TEMP = 2500
MAX_TEMP = 6500
DEFAULT_TEMP = 4000
DEFAULT_STATE: dict[str, Any] = {
    "enabled": False,
    "temperature": DEFAULT_TEMP,
}


def clamp_temperature(value: int) -> int:
    return max(MIN_TEMP, min(MAX_TEMP, int(value)))


def detect_backend() -> str | None:
    if shutil.which("hyprsunset"):
        return "hyprsunset"
    if shutil.which("wlsunset"):
        return "wlsunset"
    return None


def load_state(path: Path = STATE_FILE) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return dict(DEFAULT_STATE)
        return {
            "enabled": bool(data.get("enabled", False)),
            "temperature": clamp_temperature(int(data.get("temperature", DEFAULT_TEMP))),
        }
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return dict(DEFAULT_STATE)


def save_state(state: dict[str, Any], path: Path = STATE_FILE) -> None:
    normalized = {
        "enabled": bool(state.get("enabled", False)),
        "temperature": clamp_temperature(int(state.get("temperature", DEFAULT_TEMP))),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".night-light-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(normalized, handle, indent=2)
            handle.write("\n")
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def notify(title: str, body: str, urgency: str = "low") -> None:
    if not shutil.which("dunstify"):
        return
    subprocess.run(
        ["dunstify", "-a", "Night Light", "-u", urgency, title, body],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def _stop_managed_process() -> None:
    if PID_FILE.is_file():
        try:
            pid = int(PID_FILE.read_text(encoding="utf-8").strip())
            os.kill(pid, signal.SIGTERM)
        except (OSError, ValueError):
            pass
        PID_FILE.unlink(missing_ok=True)
    for binary in ("hyprsunset", "wlsunset"):
        if shutil.which("pkill"):
            subprocess.run(
                ["pkill", "-x", binary],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )


def _build_command(backend: str, temperature: int) -> list[str]:
    temp = clamp_temperature(temperature)
    if backend == "hyprsunset":
        return ["hyprsunset", "-t", str(temp)]
    # wlsunset uses -t (low/night) and -T (high/day) where T must be strictly greater than t.
    high = max(temp + 1, MAX_TEMP)
    return ["wlsunset", "-t", str(temp), "-T", str(high)]


def apply_state(state: dict[str, Any], notify_user: bool = False) -> tuple[bool, str]:
    enabled = bool(state.get("enabled", False))
    temp = clamp_temperature(int(state.get("temperature", DEFAULT_TEMP)))
    backend = detect_backend()

    _stop_managed_process()

    if not enabled:
        msg = "Night Light disabled (daylight)."
        if notify_user:
            notify("Night Light Off", msg)
        return True, msg

    if backend is None:
        msg = "No night-light backend found. Install hyprsunset or wlsunset."
        if notify_user:
            notify("Night Light Unavailable", msg, urgency="normal")
        return False, msg

    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        _build_command(backend, temp),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    PID_FILE.write_text(f"{proc.pid}\n", encoding="utf-8")
    msg = f"Night Light active at {temp}K ({backend})."
    if notify_user:
        notify("Night Light On", msg)
    return True, msg


def get_status() -> dict[str, Any]:
    state = load_state()
    backend = detect_backend()
    return {
        "enabled": state["enabled"],
        "temperature": state["temperature"],
        "backend": backend or "",
        "available": backend is not None,
    }


def open_menu() -> int:
    state = load_state()
    current = f"{state['temperature']}K" if state["enabled"] else "Off"
    options = "\n".join([
        f'<span color="#AAAAAA"><b>󰌵  Toggle Night Light                  </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Currently: {current}</span>',
        '<span color="#AAAAAA"><b>󰖔  Warm Night (3500K)                  </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Strong blue-light reduction</span>',
        '<span color="#AAAAAA"><b>󰖔  Balanced Night (4000K)              </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Recommended evening warmth</span>',
        '<span color="#AAAAAA"><b>󰖔  Mild Warm (5000K)                   </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Subtle tint for late coding</span>',
        '<span color="#AAAAAA"><b>󰖙  Off / Daylight (6500K)              </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Disable color temperature filter</span>',
    ])
    if not shutil.which("rofi"):
        print("rofi is required for --menu", file=sys.stderr)
        return 1
    result = subprocess.run(
        ["rofi", "-dmenu", "-i", "-markup-rows", "-config", str(ROFI_THEME), "-p", "󰖔  Night Light"],
        input=options,
        capture_output=True,
        text=True,
        check=False,
    )
    chosen = result.stdout.strip()
    if not chosen:
        return 0
    if "Toggle Night Light" in chosen:
        return main(["--toggle", "--notify"])
    if "3500K" in chosen:
        return main(["--temp", "3500", "--on", "--notify"])
    if "4000K" in chosen:
        return main(["--temp", "4000", "--on", "--notify"])
    if "5000K" in chosen:
        return main(["--temp", "5000", "--on", "--notify"])
    if "6500K" in chosen or "Off / Daylight" in chosen:
        return main(["--off", "--notify"])
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Night Light controller for Hyprland")
    parser.add_argument("--status", action="store_true", help="Print status summary")
    parser.add_argument("--json", action="store_true", help="Print status as JSON")
    parser.add_argument("--on", action="store_true", help="Enable night light")
    parser.add_argument("--off", action="store_true", help="Disable night light")
    parser.add_argument("--toggle", action="store_true", help="Toggle night light")
    parser.add_argument("--temp", type=int, help=f"Set temperature ({MIN_TEMP}-{MAX_TEMP}K)")
    parser.add_argument("--apply", action="store_true", help="Apply saved state")
    parser.add_argument("--menu", action="store_true", help="Open Rofi preset menu")
    parser.add_argument("--notify", action="store_true", help="Send desktop notification")
    args = parser.parse_args(argv)

    if args.menu:
        return open_menu()

    if args.json:
        print(json.dumps(get_status()))
        return 0

    if args.status and not any([args.on, args.off, args.toggle, args.temp is not None, args.apply]):
        status = get_status()
        backend = status["backend"] or "none"
        state_lbl = f"on ({status['temperature']}K)" if status["enabled"] else "off"
        print(f"Night Light: {state_lbl} | backend: {backend}")
        return 0

    state = load_state()
    changed = False
    if args.temp is not None:
        state["temperature"] = clamp_temperature(args.temp)
        changed = True
    if args.on:
        state["enabled"] = True
        changed = True
    elif args.off:
        state["enabled"] = False
        changed = True
    elif args.toggle:
        state["enabled"] = not state["enabled"]
        changed = True

    if changed:
        save_state(state)

    if changed or args.apply:
        ok, msg = apply_state(state, notify_user=args.notify)
        if not ok:
            print(msg, file=sys.stderr)
            return 1
        print(msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
