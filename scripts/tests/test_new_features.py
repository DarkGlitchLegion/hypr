from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


media_module = _load("media_status", SCRIPTS / "hardware" / "media-status.py")
night_light_module = _load("night_light", SCRIPTS / "hardware" / "night-light.py")
keybinds_module = _load("keybindings_data", SCRIPTS / "desktop" / "keybindings-data.py")
theme_module = _load("theme_switcher", SCRIPTS / "wallpaper" / "theme-switcher.py")


class MediaStatusTests(unittest.TestCase):
    def test_parse_playing_metadata(self) -> None:
        raw = "\x1f".join(["Playing", "spotify", "Midnight City", "M83", "Hurry Up"])
        state = media_module.parse_metadata_line(raw)
        self.assertTrue(state["active"])
        self.assertEqual(state["status"], "Playing")
        self.assertEqual(state["title"], "Midnight City")
        self.assertEqual(state["artist"], "M83")

    def test_format_waybar_hidden_when_stopped(self) -> None:
        out = media_module.format_waybar({"active": False, "status": "Stopped"})
        self.assertEqual(out["text"], "")
        self.assertEqual(out["class"], "hidden")

    def test_format_waybar_playing_includes_track(self) -> None:
        out = media_module.format_waybar({
            "active": True,
            "status": "Playing",
            "player": "mpv",
            "title": "Demo Track",
            "artist": "Artist",
            "album": "Album",
        })
        self.assertEqual(out["class"], "playing")
        self.assertIn("Artist — Demo Track", out["text"])


class NightLightTests(unittest.TestCase):
    def test_temperature_clamping(self) -> None:
        self.assertEqual(night_light_module.clamp_temperature(1000), night_light_module.MIN_TEMP)
        self.assertEqual(night_light_module.clamp_temperature(9000), night_light_module.MAX_TEMP)
        self.assertEqual(night_light_module.clamp_temperature(4200), 4200)

    def test_state_persistence_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "night-light.json"
            night_light_module.save_state({"enabled": True, "temperature": 3500}, path=state_path)
            loaded = night_light_module.load_state(path=state_path)
            self.assertEqual(loaded, {"enabled": True, "temperature": 3500})

    def test_wlsunset_command_high_exceeds_low(self) -> None:
        cmd = night_light_module._build_command("wlsunset", 6500)
        low = int(cmd[cmd.index("-t") + 1])
        high = int(cmd[cmd.index("-T") + 1])
        self.assertGreater(high, low)


class KeybindingsDataTests(unittest.TestCase):
    def test_format_shortcut_modifiers(self) -> None:
        self.assertEqual(keybinds_module.format_shortcut(64 | 1, "RETURN"), "Super + Shift + Return")
        self.assertEqual(keybinds_module.format_shortcut(0, "XF86AudioPlay"), "Media Play/Pause")

    def test_describe_new_bindings(self) -> None:
        cat, desc, _ = keybinds_module.describe_binding("exec", "hyprctl dispatch togglespecialworkspace scratchpad")
        self.assertEqual(cat, "Workspace")
        self.assertIn("Scratchpad", desc)

        cat, desc, _ = keybinds_module.describe_binding("exec", "/x/scripts/hardware/media-status.py --action next")
        self.assertEqual(cat, "Media")
        self.assertIn("Next", desc)

    def test_lua_fallback_parses_active_keybinds(self) -> None:
        entries = keybinds_module.load_from_lua(ROOT / "lua" / "keybinds.lua")
        self.assertGreater(len(entries), 30)
        shortcuts = {item["shortcut"] for item in entries}
        self.assertIn("Super + S", shortcuts)
        self.assertIn("Super + Alt + R", shortcuts)
        self.assertIn("Super + Shift + O", shortcuts)
        self.assertIn("Super + Shift + P", shortcuts)
        self.assertIn("Media Play/Pause", shortcuts)


class ThemeSwitcherTests(unittest.TestCase):
    def test_build_palette_from_saturated_color(self) -> None:
        palette = theme_module.build_palette_from_colors(["#101010", "#3B82F6", "#FFFFFF"])
        self.assertRegex(palette["bg"], r"^#[0-9A-F]{6}$")
        self.assertRegex(palette["accent"], r"^#[0-9A-F]{6}$")
        self.assertNotEqual(palette["accent"], theme_module.PRESETS["minimal-dark"]["accent"])

    def test_build_palette_from_monochrome_falls_back(self) -> None:
        palette = theme_module.build_palette_from_colors(["#000000", "#555555", "#CCCCCC"])
        self.assertEqual(palette["accent"], theme_module.PRESETS["minimal-dark"]["accent"])

    def test_renderers_produce_valid_tokens(self) -> None:
        palette = theme_module.DEFAULT_STATE["palette"]
        self.assertIn("@define-color bg", theme_module.render_waybar_css(palette))
        self.assertIn("bg:", theme_module.render_rofi_rasi(palette))
        self.assertIn("background", theme_module.render_kitty_conf(palette))
        self.assertIn("active_border", theme_module.render_lua_colors(palette))

    def test_update_dunst_colors_updates_sections_safely(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            dunstrc = Path(directory) / "dunstrc"
            dunstrc.write_text(
                '[global]\n    frame_color = "#333333"\n    highlight = "#AAAAAA"\n'
                '[urgency_low]\n    background = "#17191F"\n    foreground = "#888888"\n    frame_color = "#202126"\n'
                '[urgency_normal]\n    background = "#17191F"\n    foreground = "#D5D5D5"\n    frame_color = "#333333"\n'
                '[urgency_critical]\n    background = "#17191F"\n    frame_color = "#AAAAAA"\n',
                encoding="utf-8",
            )
            tokyo = {k: v for k, v in theme_module.PRESETS["tokyo-night"].items() if k not in ("label", "description")}
            theme_module.update_dunst_colors(tokyo, path=dunstrc)
            updated = dunstrc.read_text(encoding="utf-8")
            self.assertIn(tokyo["accent"], updated)
            self.assertIn(tokyo["bg_alt"], updated)

    def test_extract_palette_from_existing_wallpaper(self) -> None:
        sample = ROOT / "wallpapers" / "spiderman.png"
        if not sample.is_file():
            self.skipTest("Sample wallpaper missing")
        palette = theme_module.extract_palette_from_image(sample)
        self.assertRegex(palette["bg"], r"^#[0-9A-F]{6}$")
        self.assertRegex(palette["accent"], r"^#[0-9A-F]{6}$")


if __name__ == "__main__":
    unittest.main()
