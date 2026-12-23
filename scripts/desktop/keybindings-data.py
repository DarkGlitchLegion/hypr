#!/usr/bin/env python3
"""Dynamic keybindings reader powered by hyprctl (with Lua fallback)."""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

CONFIG_DIR = Path.home() / ".config" / "hypr"
KEYBINDS_LUA = CONFIG_DIR / "lua" / "keybinds.lua"

# Hyprland modifier bitmask values
MOD_BITS: tuple[tuple[int, str], ...] = (
    (64, "Super"),
    (4, "Ctrl"),
    (8, "Alt"),
    (1, "Shift"),
)

KEY_LABELS: dict[str, str] = {
    "RETURN": "Return",
    "SPACE": "Space",
    "ESCAPE": "Escape",
    "TAB": "Tab",
    "left": "Left",
    "right": "Right",
    "up": "Up",
    "down": "Down",
    "semicolon": ";",
    "apostrophe": "'",
    "grave": "`",
    "mouse:272": "Left Mouse Drag",
    "mouse:273": "Right Mouse Drag",
    "mouse_down": "Scroll Down",
    "mouse_up": "Scroll Up",
    "Print": "Print",
    "XF86AudioRaiseVolume": "Volume Up",
    "XF86AudioLowerVolume": "Volume Down",
    "XF86AudioMute": "Volume Mute",
    "XF86AudioMicMute": "Mic Mute",
    "XF86AudioPlay": "Media Play/Pause",
    "XF86AudioPause": "Media Pause",
    "XF86AudioNext": "Media Next",
    "XF86AudioPrev": "Media Previous",
    "XF86AudioStop": "Media Stop",
    "XF86MonBrightnessUp": "Brightness Up",
    "XF86MonBrightnessDown": "Brightness Down",
}

CATEGORY_ORDER = (
    "Launcher",
    "Apps",
    "Window",
    "Workspace",
    "System",
    "Capture",
    "Clipboard",
    "Style",
    "Notif",
    "Media",
    "Hardware",
    "Help",
    "Other",
)


def _format_mods(modmask: int) -> list[str]:
    return [name for bit, name in MOD_BITS if modmask & bit]


def format_shortcut(modmask: int, key: str) -> str:
    parts = _format_mods(modmask)
    if key:
        parts.append(KEY_LABELS.get(key, key))
    return " + ".join(parts)


def describe_binding(dispatcher: str, arg: str, mouse: bool = False) -> tuple[str, str, str]:
    """Return (category, description, exec_command) for a Hyprland bind."""
    disp = dispatcher.strip().lower()
    raw_arg = arg.strip()

    if disp == "exec" or disp == "exec_cmd":
        cmd = raw_arg
        lower = cmd.lower()
        # Launcher & apps
        if "launcher.sh" in lower:
            return "Launcher", "Application Launcher (Rofi)", cmd
        if "control-center.sh" in lower:
            return "Launcher", "Control Center (Desktop Super-Hub)", cmd
        if "display-manager.py" in lower:
            return "Style", "Display Manager", cmd
        if "wifi-menu.sh" in lower:
            return "Apps", "Wi-Fi Network Manager (Rofi)", cmd
        if "bluetooth-menu.sh" in lower:
            return "Apps", "Bluetooth Manager (Rofi)", cmd
        if "audio-menu.sh" in lower:
            return "System", "PipeWire Audio Switcher (Rofi)", cmd
        if "battery-history.py" in lower:
            return "System", "Battery History & Analytics", cmd
        if "power-menu.sh" in lower:
            return "System", "System / Power Menu", cmd
        if "hyprlock" in lower:
            return "System", "Lock Screen (Hyprlock)", cmd
        if "restart-bar.sh" in lower:
            return "System", "Restart Waybar & Reload Desktop", cmd
        if "night-light.py" in lower:
            return "Style", "Toggle Night Light (Blue-Light Filter)", cmd
        if "theme-switcher.py" in lower:
            return "Style", "Theme Switcher (Wallpaper Sync)", cmd
        if "wallpaper-selector.sh" in lower:
            return "Style", "Wallpaper Selector (Thumbnail Grid)", cmd
        if "notification-toggle.sh" in lower:
            return "Notif", "Toggle Do Not Disturb (DND)", cmd
        if "notification-history.sh" in lower:
            return "Notif", "Open Notification History Menu", cmd
        if "dunstctl history-pop" in lower:
            return "Notif", "Pop Last Notification from History", cmd
        if "dunstctl close-all" in lower:
            return "Notif", "Dismiss All Active Notifications", cmd
        if "keybindings-menu.sh" in lower:
            return "Help", "Interactive Keybindings Menu (Rofi)", cmd
        if "keybindings-window.sh" in lower:
            return "Help", "Terminal Keybindings Cheatsheet", cmd
        if "clipboard-menu.sh" in lower:
            return "Clipboard", "Clipboard History Manager", cmd
        if "clipboard-clear.sh" in lower:
            return "Clipboard", "Wipe All Clipboard History", cmd
        if "screen-record.sh" in lower:
            return "Capture", "Screen Recording (Toggle / Menu)", cmd
        if "screenshot.sh region" in lower:
            return "Capture", "Region Screenshot (Grim + Slurp)", cmd
        if "screenshot.sh full" in lower:
            return "Capture", "Fullscreen Screenshot", cmd
        if "screenshot.sh ocr" in lower:
            return "Capture", "Extract Text from Region (OCR)", cmd
        if "screenshot.sh color" in lower:
            return "Capture", "Pick Screen Color (Hex to Clipboard)", cmd
        if "screenshot.sh menu" in lower:
            return "Capture", "Screenshot & Capture Options Menu", cmd
        if "volume.sh up 5" in lower:
            return "Hardware", "Volume Up (+5%)", cmd
        if "volume.sh up 1" in lower:
            return "Hardware", "Fine Volume Up (+1%)", cmd
        if "volume.sh down 5" in lower:
            return "Hardware", "Volume Down (-5%)", cmd
        if "volume.sh down 1" in lower:
            return "Hardware", "Fine Volume Down (-1%)", cmd
        if "volume.sh mute" in lower:
            return "Hardware", "Toggle Audio Mute", cmd
        if "volume.sh mic" in lower:
            return "Hardware", "Toggle Microphone Mute", cmd
        if "brightness.sh up 5" in lower:
            return "Hardware", "Brightness Up (+5%)", cmd
        if "brightness.sh up 1" in lower:
            return "Hardware", "Fine Brightness Up (+1%)", cmd
        if "brightness.sh down 5" in lower:
            return "Hardware", "Brightness Down (-5%)", cmd
        if "brightness.sh down 1" in lower:
            return "Hardware", "Fine Brightness Down (-1%)", cmd
        if "brightness.sh max" in lower:
            return "Hardware", "Maximum Brightness (100%)", cmd
        if "brightness.sh min" in lower:
            return "Hardware", "Minimum Brightness (5%)", cmd
        if "media-status.py --action play-pause" in lower:
            return "Media", "Play / Pause Media", cmd
        if "media-status.py --action next" in lower:
            return "Media", "Next Media Track", cmd
        if "media-status.py --action previous" in lower:
            return "Media", "Previous Media Track", cmd
        if "media-status.py --action stop" in lower:
            return "Media", "Stop Media Playback", cmd
        if "genie-minimize" in lower:
            return "Window", "Minimize Focused Window (Genie)", cmd
        if "genie-restore" in lower:
            return "Window", "Restore Last Minimized Window (Genie)", cmd
        if "togglespecialworkspace scratchpad" in lower:
            return "Workspace", "Toggle Scratchpad Workspace", cmd
        if "movetoworkspace special:scratchpad" in lower:
            return "Workspace", "Move Window to Scratchpad", cmd
        if "togglegroup" in lower:
            return "Window", "Toggle Window Grouping (Tabs)", cmd
        if "moveoutofgroup" in lower:
            return "Window", "Remove Window from Group", cmd
        if "changegroupactive" in lower:
            return "Window", "Cycle Windows in Active Group", cmd
        if "cmatrix.sh" in lower:
            return "Apps", "Matrix Screensaver (CMatrix)", cmd
        if " -e btop" in lower:
            return "Apps", "Process Monitor (Btop)", cmd
        if " -e fastfetch" in lower:
            return "Apps", "System Information (Fastfetch)", cmd
        if "firefox" in lower:
            return "Apps", "Web Browser (Firefox)", cmd
        if "thunar" in lower:
            return "Apps", "File Manager (Thunar)", cmd
        if "code ||" in lower or cmd == "code":
            return "Apps", "Text Editor (Code / Nano)", cmd
        if "kitty" in lower:
            return "Apps", "Open Terminal (Kitty)", cmd
        return "Other", cmd, cmd

    if disp in ("killactive", "closewindow"):
        return "Window", "Close Focused Window", f"hyprctl dispatch {disp}"
    if disp == "togglefloating":
        return "Window", "Toggle Floating / Tiling Window", "hyprctl dispatch togglefloating"
    if disp == "fullscreen":
        if raw_arg == "1":
            return "Window", "Toggle Maximize / Full Width", "hyprctl dispatch fullscreen 1"
        return "Window", "Toggle Fullscreen", "hyprctl dispatch fullscreen 0"
    if disp == "pseudo":
        return "Window", "Toggle Pseudo Tiling", "hyprctl dispatch pseudo"
    if disp in ("togglesplit", "layoutmsg"):
        return "Window", "Toggle Split Direction (Dwindle)", "hyprctl dispatch layoutmsg togglesplit"
    if disp == "movefocus":
        return "Window", f"Focus Window ({raw_arg})", f"hyprctl dispatch movefocus {raw_arg}"
    if disp == "movewindow":
        if mouse:
            return "Window", "Drag / Move Focused Window", ""
        return "Window", f"Move / Swap Window ({raw_arg})", f"hyprctl dispatch movewindow {raw_arg}"
    if disp == "resizewindow":
        return "Window", "Resize Focused Window (Mouse)", ""
    if disp == "resizeactive":
        label = "Shrink Focused Window" if "-" in raw_arg else "Enlarge Focused Window"
        return "Window", f"{label} ({raw_arg})", f"hyprctl dispatch resizeactive {raw_arg}"
    if disp == "workspace":
        if raw_arg == "e+1":
            return "Workspace", "Next Workspace", "hyprctl dispatch workspace e+1"
        if raw_arg == "e-1":
            return "Workspace", "Previous Workspace", "hyprctl dispatch workspace e-1"
        if raw_arg == "previous":
            return "Workspace", "Former / Recent Workspace", "hyprctl dispatch workspace previous"
        return "Workspace", f"Jump to Workspace {raw_arg}", f"hyprctl dispatch workspace {raw_arg}"
    if disp == "movetoworkspace":
        return "Workspace", f"Move Window to Workspace {raw_arg}", f"hyprctl dispatch movetoworkspace {raw_arg}"
    if disp == "movetoworkspacesilent":
        return "Workspace", f"Move Window Silently to Workspace {raw_arg}", f"hyprctl dispatch movetoworkspacesilent {raw_arg}"
    if disp == "togglespecialworkspace":
        return "Workspace", f"Toggle Special Workspace ({raw_arg or 'default'})", f"hyprctl dispatch togglespecialworkspace {raw_arg}".strip()

    desc = f"{dispatcher} {raw_arg}".strip()
    return "Other", desc, f"hyprctl dispatch {desc}" if not mouse else ""


def _collapse_workspace_entries(entries: list[dict[str, str]]) -> list[dict[str, str]]:
    """Group numbered workspace 1..10 bindings into compact summary rows."""
    result: list[dict[str, str]] = []
    seen_groups: set[str] = set()
    ws_pattern = re.compile(r"^(.*)\b([0-9])$")

    for entry in entries:
        desc = entry["description"]
        match = ws_pattern.match(entry["shortcut"])
        if entry["category"] == "Workspace" and match and ".." not in entry["shortcut"]:
            prefix = match.group(1).strip()
            if desc.startswith("Jump to Workspace "):
                key = f"jump:{prefix}"
                if key not in seen_groups:
                    seen_groups.add(key)
                    result.append({
                        "category": "Workspace",
                        "shortcut": f"{prefix} 1..9, 0",
                        "description": "Jump to Workspace 1–10 (0 = 10)",
                        "command": "",
                    })
                continue
            if desc.startswith("Move Window Silently to Workspace "):
                key = f"silent:{prefix}"
                if key not in seen_groups:
                    seen_groups.add(key)
                    result.append({
                        "category": "Workspace",
                        "shortcut": f"{prefix} 1..9, 0",
                        "description": "Move Window to Workspace Silently",
                        "command": "",
                    })
                continue
            if desc.startswith("Move Window to Workspace "):
                key = f"move:{prefix}"
                if key not in seen_groups:
                    seen_groups.add(key)
                    result.append({
                        "category": "Workspace",
                        "shortcut": f"{prefix} 1..9, 0",
                        "description": "Move Window to Workspace & Follow",
                        "command": "",
                    })
                continue
        result.append(entry)
    return result


def load_from_hyprctl() -> list[dict[str, str]]:
    if not shutil.which("hyprctl"):
        return []
    try:
        proc = subprocess.run(
            ["hyprctl", "binds", "-j"],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    try:
        binds = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    if not isinstance(binds, list):
        return []

    # Hyprland's native Lua engine reports opaque dispatcher handles like
    # "HL.Dispatcher(exec_cmd)" with numeric registry IDs in hyprctl binds -j.
    # Fall back to static Lua parsing so descriptions and commands stay readable.
    if any(
        isinstance(bind, dict) and str(bind.get("dispatcher") or "").startswith("HL.Dispatcher(")
        for bind in binds
    ):
        return []

    entries: list[dict[str, str]] = []
    for bind in binds:
        if not isinstance(bind, dict):
            continue
        modmask = int(bind.get("modmask") or 0)
        key = str(bind.get("key") or "")
        dispatcher = str(bind.get("dispatcher") or "")
        arg = str(bind.get("arg") or "")
        mouse = bool(bind.get("mouse", False))
        desc_override = str(bind.get("description") or "").strip()
        shortcut = format_shortcut(modmask, key)
        category, description, command = describe_binding(dispatcher, arg, mouse=mouse)
        if desc_override:
            description = desc_override
        entries.append({
            "category": category,
            "shortcut": shortcut,
            "description": description,
            "command": command,
        })
    return _collapse_workspace_entries(entries)


def _mod_str_to_mask(raw: str) -> int:
    mask = 0
    for token in raw.upper().split("+"):
        token = token.strip()
        if token in ("SUPER", "MAINMOD"):
            mask |= 64
        elif token == "CTRL":
            mask |= 4
        elif token == "ALT":
            mask |= 8
        elif token == "SHIFT":
            mask |= 1
    return mask


def _resolve_lua_expr(expr: str) -> str:
    """Resolve simple Lua string concatenations used in keybinds.lua."""
    home = str(Path.home())
    config = str(CONFIG_DIR)
    scripts = str(CONFIG_DIR / "scripts")
    replacements = {
        "mainMod": "SUPER",
        "scripts": scripts,
        "terminal": f"kitty --config {config}/kitty/kitty.conf",
        "fileManager": "thunar",
        "controlCenter": f"{scripts}/desktop/control-center.sh",
        "lockscreen": f"hyprlock -c {config}/hyprlock/hyprlock.conf",
        "genie_bin": f"{home}/.local/bin",
        "Desktop.home": home,
        "Desktop.config": config,
        "Desktop.scripts": scripts,
    }
    parts = [part.strip() for part in expr.split("..")]
    resolved: list[str] = []
    for part in parts:
        if (part.startswith('"') and part.endswith('"')) or (part.startswith("'") and part.endswith("'")):
            resolved.append(part[1:-1])
        elif part in replacements:
            resolved.append(replacements[part])
        else:
            resolved.append(part)
    return "".join(resolved)


def load_from_lua(path: Path = KEYBINDS_LUA) -> list[dict[str, str]]:
    """Static fallback parser for lua/keybinds.lua when hyprctl is unavailable."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []

    entries: list[dict[str, str]] = []
    bind_re = re.compile(r'hl\.bind\(([^,]+),\s*(hl\.dsp\.[a-zA-Z0-9_.]+\((.*?)\))\s*(?:,\s*\{([^}]*)\})?\)')
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("hl.bind("):
            continue
        match = bind_re.search(stripped)
        if not match:
            continue
        combo_raw, dsp_call, dsp_args, opts = match.groups()
        combo = _resolve_lua_expr(combo_raw)
        tokens = [t.strip() for t in combo.split("+")]
        key = tokens[-1] if tokens else ""
        # Skip raw loop variable binds (e.g. "mainMod + key"); grouped rows are added below.
        if key == "key":
            continue
        modmask = _mod_str_to_mask(" + ".join(tokens[:-1]))
        mouse = bool(opts and "mouse = true" in opts)

        if dsp_call.startswith("hl.dsp.exec_cmd("):
            dispatcher = "exec"
            arg = _resolve_lua_expr(dsp_args)
        elif dsp_call.startswith("hl.dsp.window.close"):
            dispatcher, arg = "killactive", ""
        elif dsp_call.startswith("hl.dsp.window.float"):
            dispatcher, arg = "togglefloating", ""
        elif dsp_call.startswith("hl.dsp.window.fullscreen"):
            dispatcher, arg = "fullscreen", dsp_args.strip()
        elif dsp_call.startswith("hl.dsp.window.pseudo"):
            dispatcher, arg = "pseudo", ""
        elif dsp_call.startswith("hl.dsp.layout("):
            dispatcher, arg = "layoutmsg", dsp_args.strip().strip("\"'")
        elif dsp_call.startswith("hl.dsp.focus("):
            dir_m = re.search(r'direction\s*=\s*"([^"]+)"', dsp_args)
            ws_m = re.search(r'workspace\s*=\s*(?:"([^"]+)"|([0-9]+))', dsp_args)
            if dir_m:
                dispatcher, arg = "movefocus", dir_m.group(1)
            elif ws_m:
                dispatcher, arg = "workspace", ws_m.group(1) or ws_m.group(2)
            else:
                dispatcher, arg = "focus", dsp_args
        elif dsp_call.startswith("hl.dsp.window.move("):
            dir_m = re.search(r'direction\s*=\s*"([^"]+)"', dsp_args)
            if dir_m:
                dispatcher, arg = "movewindow", dir_m.group(1)
            else:
                dispatcher, arg = "movetoworkspace", dsp_args
        elif dsp_call.startswith("hl.dsp.window.resize("):
            x_m = re.search(r"x\s*=\s*(-?\d+)", dsp_args)
            y_m = re.search(r"y\s*=\s*(-?\d+)", dsp_args)
            if x_m and y_m:
                dispatcher, arg = "resizeactive", f"{x_m.group(1)} {y_m.group(1)}"
            else:
                dispatcher, arg = "resizewindow", ""
        elif dsp_call.startswith("hl.dsp.window.drag"):
            dispatcher, arg = "movewindow", ""
            mouse = True
        else:
            dispatcher, arg = dsp_call, dsp_args

        shortcut = format_shortcut(modmask, key)
        category, description, command = describe_binding(dispatcher, arg, mouse=mouse)
        entries.append({
            "category": category,
            "shortcut": shortcut,
            "description": description,
            "command": command,
        })

    # Always include grouped workspace summary if the Lua loop is present.
    if "for i = 1, 10 do" in text:
        entries.extend([
            {"category": "Workspace", "shortcut": "Super + 1..9, 0", "description": "Jump to Workspace 1–10 (0 = 10)", "command": ""},
            {"category": "Workspace", "shortcut": "Super + Shift + 1..9, 0", "description": "Move Window to Workspace & Follow", "command": ""},
            {"category": "Workspace", "shortcut": "Super + Shift + Alt + 1..9, 0", "description": "Move Window to Workspace Silently", "command": ""},
        ])
    return _collapse_workspace_entries(entries)


def get_keybindings() -> tuple[str, list[dict[str, str]]]:
    entries = load_from_hyprctl()
    source = "hyprctl"
    if not entries:
        entries = load_from_lua()
        source = "lua"

    cat_rank = {cat: idx for idx, cat in enumerate(CATEGORY_ORDER)}
    entries.sort(key=lambda item: (cat_rank.get(item["category"], 99), item["shortcut"]))
    return source, entries


def format_rofi(entries: list[dict[str, str]]) -> str:
    lines: list[str] = []
    for entry in entries:
        cat = html.escape(f"[{entry['category']:<9}]")
        key = html.escape(f"{entry['shortcut']:<29}")
        desc = html.escape(entry["description"])
        lines.append(
            f'<span color="#888888">{cat}</span>  '
            f'<span weight="bold" color="#AAAAAA">{key}</span> '
            f'<span color="#333333">│</span>  '
            f'<span color="#D5D5D5">{desc}</span>'
        )
    return "\n".join(lines)


def format_text(entries: list[dict[str, str]], source: str) -> str:
    grouped: dict[str, list[dict[str, str]]] = {}
    for entry in entries:
        grouped.setdefault(entry["category"], []).append(entry)

    lines = [
        " ─────────────────────────────────────────────────────────────────────────────",
        f"  ARCH HYPRLAND RICE — KEYBOARD SHORTCUTS  (source: {source})",
        " ─────────────────────────────────────────────────────────────────────────────",
        "",
    ]
    for category in CATEGORY_ORDER:
        items = grouped.get(category)
        if not items:
            continue
        lines.append(f"  [ {category.upper()} ]")
        for item in items:
            lines.append(f"    {item['shortcut']:<31} {item['description']}")
        lines.append("")
    lines.extend([
        " ─────────────────────────────────────────────────────────────────────────────",
        "  Press 'q' or 'Ctrl+C' to close this window.",
        " ─────────────────────────────────────────────────────────────────────────────",
    ])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dynamic Hyprland keybindings source")
    parser.add_argument("--format", choices=("rofi", "text", "json"), default="json")
    parser.add_argument("--exec-index", type=int, help="Execute command for the given 0-based entry index")
    args = parser.parse_args(argv)

    source, entries = get_keybindings()
    if args.exec_index is not None:
        if 0 <= args.exec_index < len(entries):
            cmd = entries[args.exec_index].get("command", "")
            if cmd:
                subprocess.Popen(
                    ["bash", "-lc", cmd],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
        return 0

    if args.format == "rofi":
        print(format_rofi(entries))
    elif args.format == "text":
        print(format_text(entries, source))
    else:
        print(json.dumps({"source": source, "bindings": entries}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
