#!/usr/bin/env python3
"""MPRIS media status helper and controller for Waybar and Quick Settings."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from typing import Any

SIGNAL_NUMBER = 9
MAX_TEXT_LENGTH = 36
FORMAT_SEP = "\x1f"
FORMAT_STRING = FORMAT_SEP.join([
    "{{status}}",
    "{{playerName}}",
    "{{title}}",
    "{{artist}}",
    "{{album}}",
])


def _run_cmd(command: list[str], timeout: float = 2.0) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(command, 1, "", str(exc))


def _truncate(text: str, limit: int = MAX_TEXT_LENGTH) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def parse_metadata_line(raw: str) -> dict[str, Any]:
    """Parse playerctl metadata output into structured media state."""
    if not raw or not raw.strip():
        return {
            "available": True,
            "active": False,
            "status": "Stopped",
            "player": "",
            "title": "",
            "artist": "",
            "album": "",
        }
    parts = raw.strip().split(FORMAT_SEP)
    while len(parts) < 5:
        parts.append("")
    status, player, title, artist, album = (part.strip() for part in parts[:5])
    if status not in ("Playing", "Paused"):
        return {
            "available": True,
            "active": False,
            "status": status or "Stopped",
            "player": player,
            "title": "",
            "artist": "",
            "album": "",
        }
    return {
        "available": True,
        "active": True,
        "status": status,
        "player": player,
        "title": title or "Unknown track",
        "artist": artist,
        "album": album,
    }


def get_media_state() -> dict[str, Any]:
    """Query the currently active MPRIS player via playerctl."""
    if not shutil.which("playerctl"):
        return {
            "available": False,
            "active": False,
            "status": "Unavailable",
            "player": "",
            "title": "",
            "artist": "",
            "album": "",
        }
    result = _run_cmd(["playerctl", "metadata", "--format", FORMAT_STRING])
    if result.returncode != 0 or not result.stdout.strip():
        return {
            "available": True,
            "active": False,
            "status": "Stopped",
            "player": "",
            "title": "",
            "artist": "",
            "album": "",
        }
    return parse_metadata_line(result.stdout)


def format_waybar(state: dict[str, Any]) -> dict[str, str]:
    """Format media state as Waybar custom-module JSON."""
    if not state.get("active"):
        return {"text": "", "tooltip": "", "class": "hidden", "alt": "stopped"}

    status = state.get("status", "Stopped")
    is_playing = status == "Playing"
    icon = "󰎆" if is_playing else "󰏤"
    title = state.get("title") or "Unknown track"
    artist = state.get("artist") or ""
    player = state.get("player") or ""
    album = state.get("album") or ""

    label = f"{artist} — {title}" if artist else title
    text = f"{icon}  {_truncate(label)}"

    tooltip_lines = [f"{status}{' · ' + player.capitalize() if player else ''}"]
    tooltip_lines.append(title)
    if artist:
        tooltip_lines.append(f"Artist: {artist}")
    if album:
        tooltip_lines.append(f"Album: {album}")
    tooltip_lines.append("Click: Play/Pause · Right: Next · Scroll: Skip")

    return {
        "text": text,
        "tooltip": "\n".join(tooltip_lines),
        "class": "playing" if is_playing else "paused",
        "alt": status.lower(),
    }


def refresh_waybar() -> None:
    subprocess.run(
        ["pkill", f"-RTMIN+{SIGNAL_NUMBER}", "waybar"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def perform_action(action: str) -> int:
    """Control playback and trigger an immediate Waybar refresh."""
    allowed = {"play-pause", "play", "pause", "next", "previous", "stop"}
    if action not in allowed:
        print(f"Unsupported action: {action}", file=sys.stderr)
        return 2
    if not shutil.which("playerctl"):
        subprocess.run(
            ["dunstify", "-a", "Media", "-u", "normal", "playerctl Missing", "Install playerctl to enable media controls."],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return 1
    result = _run_cmd(["playerctl", action], timeout=3.0)
    refresh_waybar()
    return result.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MPRIS media status helper")
    parser.add_argument("--json", action="store_true", help="Output structured state JSON")
    parser.add_argument("--action", choices=("play-pause", "play", "pause", "next", "previous", "stop"), help="Control active player")
    args = parser.parse_args(argv)

    if args.action:
        return perform_action(args.action)

    state = get_media_state()
    if args.json:
        print(json.dumps(state))
    else:
        print(json.dumps(format_waybar(state)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
