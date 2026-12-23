#!/usr/bin/env python3
"""Wallpaper-synced theme switcher for Waybar, Quick Settings, Rofi, Kitty, Dunst, and Hyprland."""

from __future__ import annotations

import argparse
import colorsys
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

CONFIG_DIR = Path.home() / ".config" / "hypr"
STATE_FILE = CONFIG_DIR / "state" / "theme.json"
WALLPAPER_STATE = CONFIG_DIR / "state" / "current_wallpaper"
WAYBAR_COLORS = CONFIG_DIR / "waybar" / "colors.css"
ROFI_COLORS = CONFIG_DIR / "rofi" / "colors.rasi"
ROFI_THEME = CONFIG_DIR / "rofi" / "command-center.rasi"
KITTY_COLORS = CONFIG_DIR / "kitty" / "colors.conf"
LUA_COLORS = CONFIG_DIR / "lua" / "theme-colors.lua"
DUNST_CONF = CONFIG_DIR / "dunst" / "dunstrc"

PRESETS: dict[str, dict[str, str]] = {
    "minimal-dark": {
        "label": "Minimal Dark",
        "description": "Default charcoal ecosystem palette",
        "bg": "#0C0D10",
        "bg_alt": "#17191F",
        "surface": "#202126",
        "fg": "#D5D5D5",
        "fg_dim": "#888888",
        "accent": "#AAAAAA",
        "border": "#333333",
        "border_subtle": "#2A2B30",
        "urgent": "#BF616A",
        "ok": "#A3BE8C",
    },
    "tokyo-night": {
        "label": "Tokyo Night",
        "description": "Deep indigo with cool electric blue accents",
        "bg": "#1A1B26",
        "bg_alt": "#1F2335",
        "surface": "#292E42",
        "fg": "#C0CAF5",
        "fg_dim": "#7982A9",
        "accent": "#7AA2F7",
        "border": "#3B4261",
        "border_subtle": "#2A2F4A",
        "urgent": "#F7768E",
        "ok": "#9ECE6A",
    },
    "catppuccin-mocha": {
        "label": "Catppuccin Mocha",
        "description": "Warm dark base with soft lavender accents",
        "bg": "#11111B",
        "bg_alt": "#181825",
        "surface": "#24273A",
        "fg": "#CDD6F4",
        "fg_dim": "#9399B2",
        "accent": "#B4BEFE",
        "border": "#45475A",
        "border_subtle": "#313244",
        "urgent": "#F38BA8",
        "ok": "#A6E3A1",
    },
    "nord-slate": {
        "label": "Nord Slate",
        "description": "Arctic slate with frost blue highlights",
        "bg": "#1E222A",
        "bg_alt": "#242933",
        "surface": "#2E3440",
        "fg": "#E5E9F0",
        "fg_dim": "#8F9BB3",
        "accent": "#88C0D0",
        "border": "#434C5E",
        "border_subtle": "#353C4A",
        "urgent": "#BF616A",
        "ok": "#A3BE8C",
    },
    "gruvbox-dark": {
        "label": "Gruvbox Dark",
        "description": "Retro dark earth tones with amber accents",
        "bg": "#1D2021",
        "bg_alt": "#282828",
        "surface": "#32302F",
        "fg": "#EBDBB2",
        "fg_dim": "#A89984",
        "accent": "#D79921",
        "border": "#504945",
        "border_subtle": "#3C3836",
        "urgent": "#CC241D",
        "ok": "#98971A",
    },
    "emerald-obsidian": {
        "label": "Emerald Obsidian",
        "description": "Obsidian black with muted sage-emerald accents",
        "bg": "#0B0F0E",
        "bg_alt": "#121816",
        "surface": "#1B2421",
        "fg": "#D4E0DC",
        "fg_dim": "#7B8F88",
        "accent": "#74B89B",
        "border": "#2E3D37",
        "border_subtle": "#222E2A",
        "urgent": "#D06C75",
        "ok": "#87C7A3",
    },
}

DEFAULT_STATE: dict[str, Any] = {
    "mode": "preset",
    "preset": "minimal-dark",
    "auto_sync": False,
    "palette": {k: v for k, v in PRESETS["minimal-dark"].items() if k not in ("label", "description")},
    "source_wallpaper": "",
}


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    cleaned = color.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex color: {color}")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(round(c)))) for c in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def _hsl_to_hex(h: float, s: float, l: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return _rgb_to_hex((r * 255, g * 255, b * 255))


def _hex_rgba(color: str, alpha: float) -> str:
    r, g, b = _hex_to_rgb(color)
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def _hypr_rgba(color: str, alpha_hex: str = "ff") -> str:
    return f"rgba({color.strip().lstrip('#').lower()}{alpha_hex})"


def _atomic_write(path: Path, content: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def load_state(path: Path = STATE_FILE) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return dict(DEFAULT_STATE)
        palette = data.get("palette")
        base_palette = dict(DEFAULT_STATE["palette"])
        if isinstance(palette, dict):
            for key in base_palette:
                value = palette.get(key)
                if isinstance(value, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
                    base_palette[key] = value.upper()
        preset = str(data.get("preset", "minimal-dark"))
        if preset not in PRESETS:
            preset = "minimal-dark"
        mode = str(data.get("mode", "preset"))
        if mode not in ("preset", "wallpaper"):
            mode = "preset"
        return {
            "mode": mode,
            "preset": preset,
            "auto_sync": bool(data.get("auto_sync", False)),
            "palette": base_palette,
            "source_wallpaper": str(data.get("source_wallpaper", "")),
        }
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_STATE)


def save_state(state: dict[str, Any], path: Path = STATE_FILE) -> None:
    _atomic_write(path, json.dumps(state, indent=2) + "\n")


def _current_wallpaper_path() -> Path | None:
    try:
        raw = WALLPAPER_STATE.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_file() else None


def build_palette_from_colors(hex_colors: list[str]) -> dict[str, str]:
    """Derive a balanced, readable dark-mode palette from sampled image hex colors."""
    candidates: list[tuple[float, float, float, float]] = []
    for raw in hex_colors:
        try:
            r, g, b = _hex_to_rgb(raw)
        except ValueError:
            continue
        h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        # Prefer colorful mid-tone candidates for accent selection.
        score = s * (1.0 - abs(l - 0.52) * 1.4)
        candidates.append((score, h, s, l))

    if not candidates:
        return dict(DEFAULT_STATE["palette"])

    candidates.sort(key=lambda item: item[0], reverse=True)
    best_score, hue, sat, _light = candidates[0]

    # If the image is nearly monochrome, keep a clean charcoal palette.
    if best_score < 0.08 or sat < 0.12:
        return dict(DEFAULT_STATE["palette"])

    bg_sat = min(0.16, sat * 0.28)
    accent_sat = min(0.62, max(0.32, sat * 0.85))
    return {
        "bg": _hsl_to_hex(hue, bg_sat, 0.06),
        "bg_alt": _hsl_to_hex(hue, bg_sat * 1.1, 0.10),
        "surface": _hsl_to_hex(hue, bg_sat * 1.2, 0.145),
        "fg": _hsl_to_hex(hue, min(0.12, sat * 0.18), 0.86),
        "fg_dim": _hsl_to_hex(hue, min(0.14, sat * 0.20), 0.56),
        "accent": _hsl_to_hex(hue, accent_sat, 0.68),
        "border": _hsl_to_hex(hue, min(0.20, sat * 0.30), 0.24),
        "border_subtle": _hsl_to_hex(hue, min(0.18, sat * 0.25), 0.185),
        "urgent": "#BF616A",
        "ok": "#A3BE8C",
    }


def extract_palette_from_image(image_path: Path) -> dict[str, str]:
    """Extract dominant colors from a wallpaper using ImageMagick (magick/convert)."""
    magick = shutil.which("magick") or shutil.which("convert")
    if not magick or not image_path.is_file():
        return dict(DEFAULT_STATE["palette"])

    cmd = [magick, str(image_path), "-resize", "96x96^", "-colors", "10", "-unique-colors", "txt:-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8.0, check=False)
    except (OSError, subprocess.SubprocessError):
        return dict(DEFAULT_STATE["palette"])
    if proc.returncode != 0:
        return dict(DEFAULT_STATE["palette"])

    hex_colors = re.findall(r"#[0-9A-Fa-f]{6}", proc.stdout)
    return build_palette_from_colors(hex_colors)


def render_waybar_css(palette: dict[str, str]) -> str:
    return "\n".join([
        "/* Managed by scripts/wallpaper/theme-switcher.py — do not edit manually */",
        f"@define-color bg            {palette['bg']};",
        f"@define-color bg_alpha      {_hex_rgba(palette['bg'], 0.90)};",
        f"@define-color bg_popup      {_hex_rgba(palette['bg'], 0.96)};",
        f"@define-color bg_alt        {palette['bg_alt']};",
        f"@define-color surface       {palette['surface']};",
        f"@define-color fg            {palette['fg']};",
        f"@define-color fg_dim        {palette['fg_dim']};",
        f"@define-color accent        {palette['accent']};",
        f"@define-color border_col    {palette['border']};",
        f"@define-color border_subtle {palette['border_subtle']};",
        f"@define-color urgent        {palette['urgent']};",
        f"@define-color ok_col        {palette['ok']};",
        "",
    ])


def render_rofi_rasi(palette: dict[str, str]) -> str:
    return "\n".join([
        "/* Managed by scripts/wallpaper/theme-switcher.py — do not edit manually */",
        "* {",
        f"    bg:         {palette['bg']};",
        f"    bg-alt:     {palette['bg_alt']};",
        f"    surface:    {palette['surface']};",
        f"    fg:         {palette['fg']};",
        f"    fg-dim:     {palette['fg_dim']};",
        f"    accent:     {palette['accent']};",
        f"    border-col: {palette['border']};",
        "}",
        "",
    ])


def render_kitty_conf(palette: dict[str, str]) -> str:
    return "\n".join([
        "# Managed by scripts/wallpaper/theme-switcher.py — do not edit manually",
        f"background           {palette['bg']}",
        f"foreground           {palette['fg']}",
        f"cursor               {palette['accent']}",
        f"cursor_text_color    {palette['bg']}",
        f"selection_background {palette['border']}",
        f"selection_foreground {palette['fg']}",
        f"url_color            {palette['accent']}",
        f"color0               {palette['bg_alt']}",
        f"color8               {palette['border']}",
        f"color7               {palette['fg']}",
        "",
    ])


def render_lua_colors(palette: dict[str, str]) -> str:
    return "\n".join([
        "-- Managed by scripts/wallpaper/theme-switcher.py — do not edit manually",
        "return {",
        f'    active_border       = "{_hypr_rgba(palette["accent"], "ff")}",',
        f'    inactive_border     = "{_hypr_rgba(palette["border"], "aa")}",',
        f'    group_active        = "{_hypr_rgba(palette["border"], "ff")}",',
        f'    group_inactive      = "{_hypr_rgba(palette["bg_alt"], "ff")}",',
        f'    group_text          = "{_hypr_rgba(palette["fg"], "ff")}",',
        f'    group_text_inactive = "{_hypr_rgba(palette["accent"], "ff")}",',
        f'    shadow              = "{_hypr_rgba(palette["bg"], "cc")}",',
        "}",
        "",
    ])


def update_dunst_colors(palette: dict[str, str], path: Path = DUNST_CONF) -> None:
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    section = ""
    out_lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            out_lines.append(line)
            continue
        if section == "global":
            if re.match(r"^\s*frame_color\s*=", line):
                line = f'    frame_color = "{palette["border"]}"'
            elif re.match(r"^\s*highlight\s*=", line):
                line = f'    highlight = "{palette["accent"]}"'
        elif section == "urgency_low":
            if re.match(r"^\s*background\s*=", line):
                line = f'    background = "{palette["bg_alt"]}"'
            elif re.match(r"^\s*foreground\s*=", line):
                line = f'    foreground = "{palette["fg_dim"]}"'
            elif re.match(r"^\s*frame_color\s*=", line):
                line = f'    frame_color = "{palette["surface"]}"'
        elif section == "urgency_normal":
            if re.match(r"^\s*background\s*=", line):
                line = f'    background = "{palette["bg_alt"]}"'
            elif re.match(r"^\s*foreground\s*=", line):
                line = f'    foreground = "{palette["fg"]}"'
            elif re.match(r"^\s*frame_color\s*=", line):
                line = f'    frame_color = "{palette["border"]}"'
        elif section == "urgency_critical":
            if re.match(r"^\s*background\s*=", line):
                line = f'    background = "{palette["bg_alt"]}"'
            elif re.match(r"^\s*frame_color\s*=", line):
                line = f'    frame_color = "{palette["accent"]}"'
        out_lines.append(line)
    _atomic_write(path, "\n".join(out_lines) + "\n")


def apply_palette(palette: dict[str, str], reload_apps: bool = True) -> None:
    _atomic_write(WAYBAR_COLORS, render_waybar_css(palette))
    _atomic_write(ROFI_COLORS, render_rofi_rasi(palette))
    _atomic_write(KITTY_COLORS, render_kitty_conf(palette))
    _atomic_write(LUA_COLORS, render_lua_colors(palette))
    update_dunst_colors(palette)

    if not reload_apps:
        return

    if shutil.which("pkill"):
        subprocess.run(["pkill", "-SIGUSR2", "waybar"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        subprocess.run(["pkill", "-SIGUSR1", "kitty"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if shutil.which("dunstctl"):
        subprocess.run(["dunstctl", "reload"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if shutil.which("hyprctl"):
        subprocess.run(["hyprctl", "reload"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def notify(title: str, body: str, urgency: str = "low") -> None:
    if not shutil.which("dunstify"):
        return
    subprocess.run(
        ["dunstify", "-a", "Theme", "-u", urgency, title, body],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def open_menu() -> int:
    state = load_state()
    auto_lbl = "ON" if state["auto_sync"] else "OFF"
    active = state["mode"] if state["mode"] == "wallpaper" else state["preset"]

    rows = [
        f'<span color="#AAAAAA"><b>󰸉  Sync Theme from Current Wallpaper   </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Extract palette from active wallpaper</span>',
        f'<span color="#AAAAAA"><b>󰔎  Auto-Sync with Wallpaper: {auto_lbl:<3}       </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Re-theme automatically on wallpaper change</span>',
    ]
    for slug, info in PRESETS.items():
        marker = " (active)" if active == slug else ""
        rows.append(
            f'<span color="{info["accent"]}"><b>󰏘  {info["label"] + marker:<34}</b></span> '
            f'<span color="#333333">│</span> <span color="#D5D5D5">{info["description"]}</span>'
        )

    if not shutil.which("rofi"):
        print("rofi is required for --menu", file=sys.stderr)
        return 1
    proc = subprocess.run(
        ["rofi", "-dmenu", "-i", "-markup-rows", "-config", str(ROFI_THEME), "-p", "󰏘  Theme"],
        input="\n".join(rows),
        capture_output=True,
        text=True,
        check=False,
    )
    chosen = proc.stdout.strip()
    if not chosen:
        return 0
    if "Sync Theme from Current Wallpaper" in chosen:
        return main(["--sync-wallpaper", "--notify"])
    if "Auto-Sync with Wallpaper" in chosen:
        return main(["--toggle-auto", "--notify"])
    for slug, info in PRESETS.items():
        if info["label"] in chosen:
            return main(["--preset", slug, "--notify"])
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wallpaper-synced theme switcher")
    parser.add_argument("--status", action="store_true", help="Print active theme summary")
    parser.add_argument("--json", action="store_true", help="Print active theme state as JSON")
    parser.add_argument("--list", action="store_true", help="List available presets")
    parser.add_argument("--preset", choices=tuple(PRESETS.keys()), help="Apply a built-in dark preset")
    parser.add_argument("--sync-wallpaper", nargs="?", const="", help="Extract and apply theme from current or specified wallpaper")
    parser.add_argument("--on-wallpaper-change", help="Hook invoked by set-wallpaper.sh (runs only when auto-sync is enabled)")
    parser.add_argument("--auto", choices=("on", "off"), help="Enable or disable automatic wallpaper sync")
    parser.add_argument("--toggle-auto", action="store_true", help="Toggle automatic wallpaper sync")
    parser.add_argument("--apply", action="store_true", help="Re-apply saved theme")
    parser.add_argument("--no-reload", action="store_true", help="Write theme files without reloading running apps")
    parser.add_argument("--menu", action="store_true", help="Open Rofi theme selector")
    parser.add_argument("--notify", action="store_true", help="Send desktop notification")
    args = parser.parse_args(argv)

    if args.menu:
        return open_menu()

    if args.list:
        for slug, info in PRESETS.items():
            print(f"{slug:<18} {info['accent']}  {info['label']} — {info['description']}")
        return 0

    state = load_state()
    if args.json:
        print(json.dumps(state, indent=2))
        return 0

    if args.status and not any([
        args.preset,
        args.sync_wallpaper is not None,
        args.on_wallpaper_change,
        args.auto,
        args.toggle_auto,
        args.apply,
    ]):
        label = "wallpaper" if state["mode"] == "wallpaper" else state["preset"]
        print(f"Theme: {label} | accent: {state['palette']['accent']} | auto-sync: {'on' if state['auto_sync'] else 'off'}")
        return 0

    if args.on_wallpaper_change:
        if not state["auto_sync"]:
            return 0
        image = Path(args.on_wallpaper_change).expanduser()
        if not image.is_file():
            return 0
        palette = extract_palette_from_image(image)
        state["mode"] = "wallpaper"
        state["palette"] = palette
        state["source_wallpaper"] = str(image)
        save_state(state)
        apply_palette(palette, reload_apps=not args.no_reload)
        return 0

    changed = False
    if args.auto:
        state["auto_sync"] = args.auto == "on"
        changed = True
    elif args.toggle_auto:
        state["auto_sync"] = not state["auto_sync"]
        changed = True

    if args.preset:
        palette = {k: v for k, v in PRESETS[args.preset].items() if k not in ("label", "description")}
        state["mode"] = "preset"
        state["preset"] = args.preset
        state["palette"] = palette
        changed = True
        save_state(state)
        apply_palette(palette, reload_apps=not args.no_reload)
        msg = f"Applied preset: {PRESETS[args.preset]['label']}"
        print(msg)
        if args.notify:
            notify("Theme Updated", msg)
        return 0

    if args.sync_wallpaper is not None:
        image = Path(args.sync_wallpaper).expanduser() if args.sync_wallpaper else _current_wallpaper_path()
        if not image or not image.is_file():
            msg = "No active wallpaper found to extract colors from."
            print(msg, file=sys.stderr)
            if args.notify:
                notify("Theme Sync Failed", msg, urgency="normal")
            return 1
        palette = extract_palette_from_image(image)
        state["mode"] = "wallpaper"
        state["palette"] = palette
        state["source_wallpaper"] = str(image)
        save_state(state)
        apply_palette(palette, reload_apps=not args.no_reload)
        msg = f"Synced palette from {image.name} (accent {palette['accent']})"
        print(msg)
        if args.notify:
            notify("Theme Synced", msg)
        return 0

    if changed:
        save_state(state)
        if state["auto_sync"]:
            image = _current_wallpaper_path()
            if image:
                palette = extract_palette_from_image(image)
                state["mode"] = "wallpaper"
                state["palette"] = palette
                state["source_wallpaper"] = str(image)
                save_state(state)
                apply_palette(palette, reload_apps=not args.no_reload)
        msg = f"Auto-sync with wallpaper: {'enabled' if state['auto_sync'] else 'disabled'}"
        print(msg)
        if args.notify:
            notify("Theme Auto-Sync", msg)
        return 0

    if args.apply:
        apply_palette(state["palette"], reload_apps=not args.no_reload)
        print(f"Applied saved theme ({state['mode']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
