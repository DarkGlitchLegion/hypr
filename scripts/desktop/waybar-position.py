#!/usr/bin/env python3
"""Persist and apply Waybar edge position preferences."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


HOME = Path.home()
CONFIG_ROOT = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "hypr"
STATE_ROOT = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local" / "state")) / "hypr-rice"
CONFIG_FILE = CONFIG_ROOT / "waybar" / "config.jsonc"
STATE_FILE = STATE_ROOT / "waybar-position.json"
RESTART_SCRIPT = CONFIG_ROOT / "scripts" / "desktop" / "restart-waybar.sh"
POSITIONS = ("top", "right", "bottom", "left")
POSITION_RE = re.compile(r'^(\s*)"position"\s*:\s*"(?:top|bottom|left|right)"(\s*,?)\s*(//.*)?$', re.MULTILINE)


class PositionError(RuntimeError):
    pass


def atomic_write(path: Path, content: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def read_position() -> str:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "top"
    except (OSError, json.JSONDecodeError) as exc:
        raise PositionError(f"Could not read Waybar position: {exc}") from exc
    position = data.get("position") if isinstance(data, dict) else None
    return position if position in POSITIONS else "top"


def write_position(position: str) -> None:
    if position not in POSITIONS:
        raise PositionError("Waybar position must be top, bottom, left, or right.")
    atomic_write(STATE_FILE, (json.dumps({"position": position}, indent=2) + "\n").encode("utf-8"))


def replace_position(config_text: str, position: str) -> str:
    if position not in POSITIONS:
        raise PositionError("Waybar position must be top, bottom, left, or right.")
    match = POSITION_RE.search(config_text)
    if not match:
        raise PositionError("Waybar config has no valid position setting.")
    indent, comma, comment = match.groups()
    comment = f" {comment}" if comment else ""
    replacement = f'{indent}"position": "{position}"{comma}{comment}'
    return config_text[:match.start()] + replacement + config_text[match.end():]


def apply_layout_fields(config_text: str, position: str) -> str:
    is_side = position in ("left", "right")
    fields = {
        "height": "64" if is_side else "32",
        "margin-top": "8" if position in ("top", "left", "right") else "0",
        "margin-bottom": "8" if position == "bottom" else "0",
        "margin-left": "8" if position in ("left", "top", "bottom") else "0",
        "margin-right": "8" if position in ("right", "top", "bottom") else "0",
    }

    text = config_text
    for key, value in fields.items():
        pattern = re.compile(rf'^\s*"{re.escape(key)}"\s*:\s*[^,\n]+(,?)\s*(//.*)?$', re.MULTILINE)
        match = pattern.search(text)
        replacement_value = "0" if value == "0" and key.startswith("margin-") else value
        replacement = f'    "{key}": {replacement_value}'
        if match:
            comma = match.group(1) or ("," if key != "margin-right" else "")
            comment = f" {match.group(2)}" if match.group(2) else ""
            text = text[:match.start()] + replacement + comma + comment + text[match.end():]
        else:
            position_match = re.search(r'^\s*"position".*$', text, re.MULTILINE)
            if position_match:
                insertion = f'    "{key}": {replacement_value},\n'
                text = text[:position_match.end() + 1] + insertion + text[position_match.end() + 1:]

    width_pattern = re.compile(r'^\s*"width"\s*:\s*\d+(,?)\s*(//.*)?$', re.MULTILINE)
    width_match = width_pattern.search(text)
    if is_side:
        if width_match:
            text = text[:width_match.start()] + '    "width": 64,' + text[width_match.end():]
        else:
            position_match = re.search(r'^\s*"position".*$', text, re.MULTILINE)
            if position_match:
                text = text[:position_match.end() + 1] + '    "width": 64,\n' + text[position_match.end() + 1:]
    elif width_match:
        text = text[:width_match.start()] + text[width_match.end():]
    return text


def apply_position(position: str, *, restart: bool = True) -> str:
    if position not in POSITIONS:
        raise PositionError("Waybar position must be top, bottom, left, or right.")
    try:
        original = CONFIG_FILE.read_text(encoding="utf-8")
    except OSError as exc:
        raise PositionError(f"Could not read Waybar config: {exc}") from exc
    updated = replace_position(original, position)
    updated = apply_layout_fields(updated, position)
    if updated != original:
        atomic_write(CONFIG_FILE, updated.encode("utf-8"))
    write_position(position)

    if restart:
        if not RESTART_SCRIPT.is_file():
            raise PositionError("Waybar restart script is missing.")
        result = subprocess.run([str(RESTART_SCRIPT)], text=True, capture_output=True, check=False)
        if result.returncode:
            detail = result.stderr.strip() or result.stdout.strip() or "restart failed"
            raise PositionError(f"Waybar position was saved, but restart failed: {detail}")
    return position


def cycle_position() -> str:
    current = read_position()
    try:
        next_position = POSITIONS[(POSITIONS.index(current) + 1) % len(POSITIONS)]
    except ValueError:
        next_position = POSITIONS[0]
    return apply_position(next_position)


def menu() -> None:
    rofi_theme = CONFIG_ROOT / "rofi" / "power-profile.rasi"
    rofi = shutil.which("rofi")
    if rofi is None:
        raise PositionError("Rofi is not installed.")

    current = read_position()
    options = [
        f"Top — {'active' if current == 'top' else 'move to top'}",
        f"Bottom — {'active' if current == 'bottom' else 'move to bottom'}",
        f"Left — {'active' if current == 'left' else 'move to left'}",
        f"Right — {'active' if current == 'right' else 'move to right'}",
    ]
    process = subprocess.Popen(
        [rofi, "-dmenu", "-i", "-config", str(rofi_theme), "-p", "󰍺  Waybar Position"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    stdout, stderr = process.communicate("\n".join(options) + "\n", timeout=15)
    if process.returncode not in (0, 1) or not stdout.strip():
        return
    selected = stdout.strip().split(" — ", 1)[0].lower()
    if selected in POSITIONS:
        apply_position(selected)


def main(argv: list[str]) -> int:
    try:
        no_restart = "--no-restart" in argv
        argv = [arg for arg in argv if arg != "--no-restart"]
        if argv == ["--cycle"]:
            print(cycle_position())
        elif argv == ["--status"]:
            print(read_position())
        elif argv == ["--top"]:
            apply_position("top", restart=not no_restart)
        elif argv == ["--bottom"]:
            apply_position("bottom", restart=not no_restart)
        elif argv == ["--left"]:
            apply_position("left", restart=not no_restart)
        elif argv == ["--right"]:
            apply_position("right", restart=not no_restart)
        elif not argv:
            menu()
        else:
            raise PositionError("Usage: waybar-position.py [--top|--bottom|--left|--right|--status]")
    except PositionError as exc:
        print(f"Waybar position: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
