from __future__ import annotations

import ast
import contextlib
import io
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
CATEGORIES = ("core", "desktop", "hardware", "session", "clipboard", "wallpaper")


def load_battery_analytics():
    script = SCRIPTS / "session" / "battery_analytics.py"
    spec = importlib.util.spec_from_file_location("battery_analytics", script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CategorizedScriptTests(unittest.TestCase):
    def test_every_script_is_in_a_category(self) -> None:
        root_scripts = [
            path for path in SCRIPTS.iterdir()
            if path.is_file() and path.suffix in (".py", ".sh")
        ]
        self.assertEqual(root_scripts, [], "Only the public rice CLI may remain as a top-level script")

    def test_category_directories_exist(self) -> None:
        for category in CATEGORIES:
            self.assertTrue((SCRIPTS / category).is_dir(), category)

    def test_shell_scripts_pass_bash_syntax_check(self) -> None:
        for path in SCRIPTS.rglob("*.sh"):
            with self.subTest(path=path.relative_to(ROOT)):
                result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_python_scripts_pass_ast_syntax_check(self) -> None:
        for path in SCRIPTS.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            with self.subTest(path=path.relative_to(ROOT)):
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_session_preset_workspace_template_launches_apps(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "session_presets",
            SCRIPTS / "session" / "session-presets.py",
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        dispatches: list[str] = []
        functions = {
            "canonical_workspace": lambda value: value if isinstance(value, int) else None,
            "hypr_dispatch": lambda expression: dispatches.append(expression),
            "DisplayError": RuntimeError,
        }
        module.display_function = functions.__getitem__

        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / "workspace app"
            executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            executable.chmod(0o755)
            launched = module.launch_applications([
                {"command": str(executable), "workspace": 3},
            ])

        self.assertEqual(launched, 1)
        self.assertEqual(dispatches, [f"exec [workspace 3 silent] {shlex.quote(str(executable))}"])

    def test_session_preset_summary_reports_application_count(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "session_presets_summary",
            SCRIPTS / "session" / "session-presets.py",
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        summary = module.preset_summary({
            "layout": [{"name": "DP-1", "disabled": False}],
            "workspaces": [{"monitor": "DP-1", "workspace": 2}],
            "applications": [{"command": "/usr/bin/firefox", "workspace": 2}],
            "dnd": False,
            "idle_inhibited": True,
        })
        self.assertIn("apps: 1", summary)

    def test_weather_status_replaces_old_cache_without_location(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "weather_status_cache",
            SCRIPTS / "desktop" / "weather-status.py",
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        with tempfile.TemporaryDirectory() as directory:
            module.CACHE_FILE = Path(directory) / "weather.json"
            module.CACHE_FILE.write_text(json.dumps({
                "text": "󰖙 28°C",
                "timestamp": module.time.time(),
            }))
            self.assertIsNone(module.read_cached())

    def test_weather_status_shows_current_location_beside_weather(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "weather_status",
            SCRIPTS / "desktop" / "weather-status.py",
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        forecast = {
            "current": {
                "temperature_2m": 28.4,
                "relative_humidity_2m": 72,
                "apparent_temperature": 30.1,
                "is_day": 1,
                "weather_code": 1,
                "wind_speed_10m": 12,
            },
            "daily": {
                "temperature_2m_max": [30],
                "temperature_2m_min": [24],
                "precipitation_probability_max": [20],
            },
        }
        location = {
            "latitude": 14.6,
            "longitude": 121,
            "city": "Manila",
            "region": "Metro Manila",
            "country": "Philippines",
        }

        with tempfile.TemporaryDirectory() as directory:
            module.CACHE_DIR = Path(directory)
            module.CACHE_FILE = module.CACHE_DIR / "weather.json"
            with mock.patch.object(module, "http_json", return_value=forecast):
                result = module.fetch_weather(location)

        self.assertIn("Manila", result["text"])
        self.assertIn("28°C", result["text"])
        self.assertIn("Metro Manila", result["tooltip"])

    def test_battery_sysfs_reader_handles_energy_and_charge_units(self) -> None:
        analytics = load_battery_analytics()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            batteries = {
                "BAT0": {
                    "type": "Battery", "capacity": "50", "status": "Discharging",
                    "energy_now": "30000000", "energy_full": "60000000", "power_now": "15000000",
                },
                "BAT1": {
                    "type": "Battery", "capacity": "75", "status": "Charging",
                    "charge_now": "5000000", "charge_full": "10000000", "voltage_now": "12000000",
                    "current_now": "1000000",
                },
                "AC": {"type": "Mains", "status": "Online"},
            }
            for name, fields in batteries.items():
                device = root / name
                device.mkdir()
                for field, value in fields.items():
                    (device / field).write_text(value, encoding="ascii")

            samples = analytics.read_batteries(root)

        self.assertEqual([sample["battery"] for sample in samples], ["BAT0", "BAT1"])
        self.assertEqual(samples[0]["energy_wh"], 30)
        self.assertEqual(samples[0]["full_wh"], 60)
        self.assertEqual(samples[0]["power_w"], 15)
        self.assertEqual(samples[1]["energy_wh"], 60)
        self.assertEqual(samples[1]["full_wh"], 120)
        self.assertEqual(samples[1]["power_w"], 12)

    def test_battery_history_aggregates_and_prunes_old_samples(self) -> None:
        analytics = load_battery_analytics()
        with tempfile.TemporaryDirectory() as directory:
            history = analytics.BatteryHistory(Path(directory) / "history.sqlite3")
            old_time = 1_000
            current_time = old_time + analytics.RETENTION_SECONDS + 1
            history.record([
                {"battery": "BAT0", "percent": 50, "status": "Discharging", "energy_wh": 25, "full_wh": 50, "power_w": 10},
                {"battery": "BAT1", "percent": 100, "status": "Full", "energy_wh": 20, "full_wh": 20, "power_w": 0},
            ], old_time)
            history.record([
                {"battery": "BAT0", "percent": 40, "status": "Discharging", "energy_wh": 20, "full_wh": 50, "power_w": 8},
                {"battery": "BAT1", "percent": 90, "status": "Discharging", "energy_wh": 18, "full_wh": 20, "power_w": 2},
            ], current_time)
            history.prune(current_time)
            samples = history.samples(0)

        self.assertEqual(len(samples), 1)
        self.assertEqual(samples[0]["timestamp"], current_time)
        self.assertAlmostEqual(samples[0]["percent"], (40 * 50 + 90 * 20) / 70)
        self.assertEqual(samples[0]["energy_wh"], 38)
        self.assertEqual(samples[0]["status"], "Discharging")

    def test_battery_analytics_calculates_low_time_sessions_and_empty_estimate(self) -> None:
        analytics = load_battery_analytics()
        samples = [
            {"timestamp": 1000, "percent": 19, "status": "Discharging", "energy_wh": 19, "full_wh": 50, "power_w": 60},
            {"timestamp": 1060, "percent": 18, "status": "Discharging", "energy_wh": 18, "full_wh": 50, "power_w": 60},
            {"timestamp": 1120, "percent": 17, "status": "Discharging", "energy_wh": 17, "full_wh": 50, "power_w": 60},
        ]

        summary = analytics.summarize(samples)

        self.assertAlmostEqual(summary["low_battery_hours"], 2 / 60)
        self.assertEqual(summary["discharge_session_count"], 1)
        self.assertAlmostEqual(summary["average_discharge_session_hours"], 120 / 3600)
        self.assertAlmostEqual(summary["time_to_empty_hours"], 17 / 60)
        self.assertEqual(summary["time_to_empty_basis"], "Measured energy trend")

    def test_battery_analytics_estimates_charge_time_and_ignores_long_gaps(self) -> None:
        analytics = load_battery_analytics()
        charging = [
            {"timestamp": 1000, "percent": 40, "status": "Charging", "energy_wh": 20, "full_wh": 50, "power_w": 30},
            {"timestamp": 1060, "percent": 41, "status": "Charging", "energy_wh": 21, "full_wh": 50, "power_w": 30},
            {"timestamp": 1120, "percent": 42, "status": "Charging", "energy_wh": 22, "full_wh": 50, "power_w": 30},
        ]
        charge_summary = analytics.summarize(charging)
        self.assertAlmostEqual(charge_summary["time_to_full_hours"], 28 / 60)
        self.assertEqual(charge_summary["time_to_full_basis"], "Measured energy trend")
        self.assertEqual(charge_summary["charge_session_count"], 1)

        separated = [
            charging[0],
            charging[1],
            {**charging[2], "timestamp": 5000},
        ]
        gap_summary = analytics.summarize(separated)
        self.assertIsNone(gap_summary["time_to_full_hours"])
        self.assertEqual(gap_summary["charge_session_count"], 1)

        interrupted = [
            charging[0],
            charging[1],
            {**charging[1], "timestamp": 1120, "status": "Full"},
            {**charging[2], "timestamp": 1180},
        ]
        interrupted_summary = analytics.summarize(interrupted)
        self.assertIsNone(interrupted_summary["time_to_full_hours"])

    def test_battery_summary_keeps_last_level_without_recent_samples(self) -> None:
        analytics = load_battery_analytics()
        old_sample = {
            "timestamp": 1000, "percent": 63, "status": "Discharging",
            "energy_wh": 31.5, "full_wh": 50, "power_w": 12,
        }
        summary = analytics.summarize([old_sample], [])
        self.assertEqual(summary["current_percent"], 63)
        self.assertEqual(summary["current_status"], "Discharging")
        self.assertIsNone(summary["time_to_empty_hours"])

    def test_battery_eta_labels_percentage_only_data_as_estimated(self) -> None:
        analytics = load_battery_analytics()
        samples = [
            {"timestamp": 1000, "percent": 40, "status": "Discharging", "energy_wh": None, "full_wh": None, "power_w": None},
            {"timestamp": 1060, "percent": 39, "status": "Discharging", "energy_wh": None, "full_wh": None, "power_w": None},
            {"timestamp": 1120, "percent": 38, "status": "Discharging", "energy_wh": None, "full_wh": None, "power_w": None},
        ]

        summary = analytics.summarize(samples)

        self.assertAlmostEqual(summary["time_to_empty_hours"], 38 / 60)
        self.assertEqual(summary["time_to_empty_basis"], "Estimated from charge percentage")

    def test_battery_period_and_calendar_day_helpers_validate_ranges_and_downsample(self) -> None:
        analytics = load_battery_analytics()
        self.assertEqual(analytics.period_start("day", now=100_000), 13_600)
        selected_day = analytics.dt.date(2024, 1, 2)
        start, end = analytics.day_bounds(selected_day)
        self.assertEqual(
            analytics.dt.datetime.fromtimestamp(start).date(),
            selected_day,
        )
        self.assertEqual(
            analytics.dt.datetime.fromtimestamp(end + 1).date(),
            selected_day + analytics.dt.timedelta(days=1),
        )
        with tempfile.TemporaryDirectory() as directory:
            history = analytics.BatteryHistory(Path(directory) / "history.sqlite3")
            for timestamp in (start - 1, start, end, end + 1):
                history.record([
                    {
                        "battery": "BAT0",
                        "percent": 50,
                        "status": "Discharging",
                        "energy_wh": 25,
                        "full_wh": 50,
                        "power_w": 10,
                    },
                ], timestamp)
            samples = history.samples(start, end)
        self.assertEqual([sample["timestamp"] for sample in samples], [start, end])
        with self.assertRaises(ValueError):
            analytics.period_start("decade", now=100_000)
        samples = [{"timestamp": index} for index in range(1000)]
        reduced = analytics.downsample(samples, 100)
        self.assertLessEqual(len(reduced), 100)
        self.assertEqual(reduced[0]["timestamp"], 0)
        self.assertEqual(reduced[-1]["timestamp"], 999)

    def test_philippines_earthquake_notifier_is_wired_into_autostart(self) -> None:
        autostart = (ROOT / "lua" / "autostart.lua").read_text(encoding="utf-8")
        notifier = SCRIPTS / "session" / "earthquake-notifier.py"
        launcher = SCRIPTS / "session" / "earthquake-notifier.sh"

        self.assertIn("earthquake-notifier.sh", autostart)
        self.assertTrue(notifier.is_file())
        self.assertTrue(launcher.is_file())

    def test_waybar_is_pinned_to_top_without_position_switching(self) -> None:
        waybar_config = json.loads((ROOT / "waybar" / "config.jsonc").read_text(encoding="utf-8"))
        keybinds = (ROOT / "lua" / "keybinds.lua").read_text(encoding="utf-8")
        power_menu = (SCRIPTS / "session" / "power-profile-menu.sh").read_text(encoding="utf-8")
        start_bar = (SCRIPTS / "desktop" / "start-bar.sh").read_text(encoding="utf-8")
        side_styles = (ROOT / "waybar" / "style.css").read_text(encoding="utf-8")

        self.assertEqual(waybar_config["position"], "top")
        self.assertNotIn("waybar-position", keybinds)
        self.assertNotIn("Waybar Position", power_menu)
        self.assertNotIn("waybar-position", start_bar)
        self.assertNotIn("position-left", side_styles)
        self.assertNotIn("position-right", side_styles)

    def test_battery_history_is_wired_into_desktop(self) -> None:
        autostart = (ROOT / "lua" / "autostart.lua").read_text(encoding="utf-8")
        keybinds = (ROOT / "lua" / "keybinds.lua").read_text(encoding="utf-8")
        power_menu = (SCRIPTS / "session" / "power-profile-menu.sh").read_text(encoding="utf-8")
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        desktop_packages = (ROOT / "packages" / "desktop.txt").read_text(encoding="utf-8")

        self.assertIn("battery_analytics.py --watch", autostart)
        self.assertIn('mainMod .. " + CTRL + B"', keybinds)
        self.assertIn("battery-history.py", keybinds)
        self.assertIn("Battery History &amp; Analytics", power_menu)
        self.assertIn('"Battery History"', power_menu)
        self.assertIn("pycairo>=", requirements)
        self.assertIn("python-cairo", desktop_packages)

    def test_keybinding_references_include_recent_active_bindings(self) -> None:
        keybinds = (ROOT / "lua" / "keybinds.lua").read_text(encoding="utf-8")
        interactive_script = (SCRIPTS / "desktop" / "keybindings-menu.sh").read_text(encoding="utf-8")
        cheatsheet_script = (SCRIPTS / "desktop" / "keybindings-window.sh").read_text(encoding="utf-8")
        self.assertIn("keybindings-data.py", interactive_script)
        self.assertIn("keybindings-data.py", cheatsheet_script)
        data_script = SCRIPTS / "desktop" / "keybindings-data.py"
        interactive = subprocess.run(
            ["python3", str(data_script), "--format", "rofi"],
            capture_output=True, text=True, check=True,
        ).stdout
        cheatsheet = subprocess.run(
            ["python3", str(data_script), "--format", "text"],
            capture_output=True, text=True, check=True,
        ).stdout
        for lua_key, visible_key in (
            ('mainMod .. " + CTRL + B"', "Super + Ctrl + B"),
            ('mainMod .. " + M"', "Super + M"),
            ('mainMod .. " + ALT + M"', "Super + Alt + M"),
            ('mainMod .. " + CTRL + SPACE"', "Super + Ctrl + Space"),
            ('mainMod .. " + S"', "Super + S"),
            ('mainMod .. " + ALT + R"', "Super + Alt + R"),
            ('mainMod .. " + SHIFT + O"', "Super + Shift + O"),
            ('mainMod .. " + SHIFT + P"', "Super + Shift + P"),
            ('mainMod .. " + ALT + N"', "Super + Alt + N"),
            ('mainMod .. " + ALT + T"', "Super + Alt + T"),
        ):
            with self.subTest(key=visible_key):
                self.assertIn(lua_key, keybinds)
                self.assertIn(visible_key, interactive)
                self.assertIn(visible_key, cheatsheet)

    def test_office_thumbnail_renderer_is_configured(self) -> None:
        renderer = SCRIPTS / "desktop" / "office-thumbnailer.sh"
        plugin = Path.home() / ".local" / "share" / "thumbnailers" / "libreoffice.thumbnailer"
        self.assertTrue(renderer.is_file())
        self.assertIn("soffice", renderer.read_text(encoding="utf-8"))
        self.assertIn("pdftoppm", renderer.read_text(encoding="utf-8"))
        self.assertTrue(plugin.is_file())
        self.assertIn("spreadsheetml.sheet", plugin.read_text(encoding="utf-8"))

    def test_categorized_paths_used_by_active_keybindings_exist(self) -> None:
        keybinds = (ROOT / "lua" / "keybinds.lua").read_text(encoding="utf-8")
        expected = (
            "/hardware/display-manager.py",
            "/hardware/wifi-menu.sh",
            "/hardware/bluetooth-menu.sh",
            "/session/power-menu.sh",
            "/desktop/restart-bar.sh",
            "/hardware/audio-menu.sh",
            "/session/notification-toggle.sh",
            "/session/notification-history.sh",
            "/desktop/keybindings-menu.sh",
            "/desktop/keybindings-window.sh",
            "/wallpaper/wallpaper-selector.sh",
            "/clipboard/clipboard-menu.sh",
            "/clipboard/clipboard-clear.sh",
            "/session/screenshot.sh",
            "/hardware/volume.sh",
            "/hardware/brightness.sh",
        )
        for suffix in expected:
            with self.subTest(suffix=suffix):
                self.assertIn(suffix, keybinds)
                self.assertTrue((SCRIPTS / suffix.lstrip("/")).exists(), suffix)

    def test_wifi_menu_selects_adapter_and_binds_connection_commands(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            nmcli_log = root / "nmcli.log"
            nmcli = fake_bin / "nmcli"
            nmcli.write_text(
                """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$NMCLI_LOG"
case "$*" in
    "-t -f DEVICE,TYPE device status")
        printf 'wlo1:wifi\\nwlp3s0f3u2:wifi\\np2p-dev-wlo1:wifi-p2p\\n'
        ;;
    "-g GENERAL.STATE device show wlo1") printf '30 (disconnected)\\n' ;;
    "-g GENERAL.PRODUCT device show wlo1") printf 'PCIe adapter\\n' ;;
    "-g GENERAL.STATE device show wlp3s0f3u2") printf '100 (connected)\\n' ;;
    "-g GENERAL.PRODUCT device show wlp3s0f3u2") printf 'USB adapter\\n' ;;
    "-t -f NAME,TYPE connection show") printf 'Home:802-11-wireless\\n' ;;
esac
""",
                encoding="utf-8",
            )
            rofi = fake_bin / "rofi"
            rofi.write_text("#!/usr/bin/env bash\nprintf '%s' \"$ROFI_OUTPUT\"\n", encoding="utf-8")
            for name in ("dunstify", "pkill"):
                executable = fake_bin / name
                executable.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            for executable in fake_bin.iterdir():
                executable.chmod(0o755)

            environment = os.environ.copy()
            environment.update({
                "PATH": f"{fake_bin}:{environment['PATH']}",
                "HOME": str(root / "home"),
                "XDG_STATE_HOME": str(root / "state"),
                "NMCLI_LOG": str(nmcli_log),
                "ROFI_OUTPUT": "󰤨  PCIe / built-in Wi-Fi  [wlo1] — PCIe adapter (30 disconnected)",
            })
            script = r"""
set -e
source "$WIFI_MENU"
select_wifi_device
[[ "$WIFI_DEVICE" == "wlo1" ]]
connect_saved "Home"
connect_open "OpenNet"
ROFI_OUTPUT="test-pass"
connect_secured_prompt "SecureNet"
ROFI_OUTPUT="󰤨  USB Wi-Fi  [wlp3s0f3u2] — USB adapter (100 connected)"
select_wifi_device
[[ "$WIFI_DEVICE" == "wlp3s0f3u2" ]]
"""
            environment["WIFI_MENU"] = str(SCRIPTS / "hardware" / "wifi-menu.sh")
            result = subprocess.run(
                ["bash", "-c", script],
                env=environment,
                capture_output=True,
                text=True,
                timeout=10,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (root / "state" / "hypr-rice" / "wifi-device").read_text(encoding="utf-8"),
                "wlp3s0f3u2\n",
            )
            commands = nmcli_log.read_text(encoding="utf-8")
            self.assertIn("connection modify id Home connection.interface-name wlo1", commands)
            self.assertIn("connection up id Home ifname wlo1", commands)
            self.assertIn("device wifi connect OpenNet ifname wlo1", commands)
            self.assertIn(
                "device wifi connect SecureNet password test-pass ifname wlo1",
                commands,
            )

    def test_waybar_is_the_default_autostart(self) -> None:
        autostart = (ROOT / "lua" / "autostart.lua").read_text(encoding="utf-8")
        start_bar = (SCRIPTS / "desktop" / "start-bar.sh").read_text(encoding="utf-8")
        launcher = (SCRIPTS / "desktop" / "launcher.sh").read_text(encoding="utf-8")
        self.assertIn("/desktop/start-bar.sh", autostart)
        self.assertNotIn("waybar -c ", autostart)
        self.assertIn("waybar/config.jsonc", start_bar)
        self.assertIn("printf 'waybar\\n'", start_bar)
        self.assertIn('exec rofi -show drun', launcher)

    def test_waybar_quick_controls_and_keybindings_use_native_routes(self) -> None:
        quick_settings = (SCRIPTS / "desktop" / "quick-settings.py").read_text(encoding="utf-8")
        control_center = (SCRIPTS / "desktop" / "control-center.sh").read_text(encoding="utf-8")
        keybinds = (ROOT / "lua" / "keybinds.lua").read_text(encoding="utf-8")
        hyprland = (ROOT / "hyprland.lua").read_text(encoding="utf-8")

        self.assertIn("GtkLayerShell", quick_settings)
        self.assertIn("hardware\" / \"wifi-menu.sh", quick_settings)
        self.assertIn("hardware\" / \"bluetooth-menu.sh", quick_settings)
        self.assertIn("hardware\" / \"audio-menu.sh", quick_settings)
        self.assertIn("rofi", control_center)
        self.assertIn('hl.bind(mainMod .. " + W"', keybinds)
        self.assertIn('hl.bind(mainMod .. " + Q"', keybinds)
        self.assertIn('hl.dsp.window.close()', keybinds)
        self.assertIn('hl.bind(mainMod .. " + C"', keybinds)
        self.assertIn('controlCenter = configDir .. "/scripts/desktop/control-center.sh"', hyprland)

    def test_control_center_hub_is_category_first(self) -> None:
        environment = os.environ.copy()
        environment["CONTROL_CENTER"] = str(SCRIPTS / "desktop" / "control-center.sh")
        result = subprocess.run(
            ["bash", "-c", 'source "$CONTROL_CENTER"; show_main_hub'],
            env=environment,
            capture_output=True,
            text=True,
            check=True,
        )
        rows = result.stdout.splitlines()
        self.assertEqual(len(rows), 6)
        self.assertTrue(all("[Category]" in row for row in rows))
        self.assertNotIn("Quick Actions", result.stdout)
        self.assertIn("Apps &amp; Work", result.stdout)
        self.assertIn("Workspace &amp; Session", result.stdout)

    def test_control_center_settings_have_one_canonical_menu(self) -> None:
        environment = os.environ.copy()
        environment["CONTROL_CENTER"] = str(SCRIPTS / "desktop" / "control-center.sh")
        menus = "show_hardware_menu; show_display_menu; show_session_menu; show_capture_menu; show_dev_menu; show_system_menu"
        result = subprocess.run(
            ["bash", "-c", f'source "$CONTROL_CENTER"; {menus}'],
            env=environment,
            capture_output=True,
            text=True,
            check=True,
        )
        for label in (
            "Power Profiles &amp; Battery Center",
            "Session &amp; Workspace Presets",
            "Toggle Do Not Disturb",
            "Notification History",
            "Configuration Snapshots",
            "Wallpaper Selector",
        ):
            with self.subTest(label=label):
                self.assertEqual(result.stdout.count(label), 1)

    def test_control_center_categories_route_to_their_submenus(self) -> None:
        environment = os.environ.copy()
        environment["CONTROL_CENTER"] = str(SCRIPTS / "desktop" / "control-center.sh")
        script = r'''
source "$CONTROL_CENTER"
run_menu() { printf '%s\n' "$1"; }
while IFS= read -r row; do handle_action "$row"; done < <(show_main_hub)
'''
        result = subprocess.run(
            ["bash", "-c", script],
            env=environment,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(
            result.stdout.splitlines(),
            ["hardware", "display", "session", "capture", "dev", "system"],
        )

    def test_bar_launcher_defaults_to_waybar(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            output_file = root / "invocation.txt"
            for name in ("waybar",):
                executable = fake_bin / name
                executable.write_text(
                    "#!/bin/sh\nprintf '%s\\n' \"$*\" > \"$BAR_TEST_OUTPUT\"\n",
                    encoding="utf-8",
                )
                executable.chmod(0o755)
            pgrep = fake_bin / "pgrep"
            pgrep.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            pgrep.chmod(0o755)
            state_root = root / "state"
            config_root = root / "config"
            environment = os.environ.copy()
            environment.update({
                "PATH": f"{fake_bin}:{environment['PATH']}",
                "HOME": str(root / "home"),
                "XDG_CONFIG_HOME": str(config_root),
                "XDG_STATE_HOME": str(state_root),
                "BAR_TEST_OUTPUT": str(output_file),
            })
            launcher = SCRIPTS / "desktop" / "start-bar.sh"

            result = subprocess.run([str(launcher)], env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("waybar/config.jsonc", output_file.read_text(encoding="utf-8"))
            self.assertEqual((state_root / "hypr-rice" / "bar-mode").read_text(encoding="utf-8"), "waybar\n")

    def test_application_launcher_uses_rofi_after_waybar_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            output_file = root / "invocation.txt"
            for name in ("rofi",):
                executable = fake_bin / name
                executable.write_text(
                    "#!/bin/sh\nprintf '%s\\n' \"$*\" > \"$LAUNCHER_TEST_OUTPUT\"\n",
                    encoding="utf-8",
                )
                executable.chmod(0o755)
            config_root = root / "config"
            state_root = root / "state"
            mode_file = state_root / "hypr-rice" / "bar-mode"
            mode_file.parent.mkdir(parents=True)
            mode_file.write_text("waybar\n", encoding="utf-8")
            environment = os.environ.copy()
            environment.update({
                "PATH": f"{fake_bin}:{environment['PATH']}",
                "HOME": str(root / "home"),
                "XDG_CONFIG_HOME": str(config_root),
                "XDG_STATE_HOME": str(state_root),
                "LAUNCHER_TEST_OUTPUT": str(output_file),
            })
            script = SCRIPTS / "desktop" / "launcher.sh"
            result = subprocess.run([str(script)], env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("-show drun", output_file.read_text(encoding="utf-8"))

    def test_bar_restart_routes_only_to_waybar(self) -> None:
        restart = (SCRIPTS / "desktop" / "restart-bar.sh").read_text(encoding="utf-8")
        restart_waybar = (SCRIPTS / "desktop" / "restart-waybar.sh").read_text(encoding="utf-8")
        rollback = (SCRIPTS / "desktop" / "rollback-to-waybar.sh").read_text(encoding="utf-8")
        self.assertIn("restart-waybar.sh", restart)
        self.assertIn('waybar/config.jsonc', restart_waybar)

    def test_quick_settings_status_is_valid_json(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "desktop" / "quick-settings-status.py")],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        import json
        data = json.loads(result.stdout)
        self.assertIn("text", data)
        self.assertIn("tooltip", data)
        self.assertIn("class", data)
        self.assertIn("notifications", data)
        self.assertGreaterEqual(data["notifications"], 0)
        self.assertIn("battery", data)
        self.assertIn("available", data["battery"])
        if data["battery"]["available"]:
            self.assertIn("status", data["battery"])
            self.assertTrue(
                data["battery"]["percentage"] is None
                or isinstance(data["battery"]["percentage"], int)
            )

    def test_quick_settings_status_shows_wifi_and_ethernet(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fake_bin = Path(directory) / "bin"
            fake_bin.mkdir()
            nmcli = fake_bin / "nmcli"
            nmcli.write_text(
                """#!/usr/bin/env bash
case "$*" in
    "radio wifi") printf 'enabled\\n' ;;
    "-t -f ACTIVE,SIGNAL dev wifi") printf 'yes:82\\n' ;;
    "-t -f DEVICE,TYPE,STATE dev status")
        printf 'wlo1:wifi:connected\\nenp3s0f4u2:ethernet:connected (externally)\\n'
        ;;
    "-g GENERAL.CONNECTION device show enp3s0f4u2")
        printf 'Home Ethernet\\n'
        ;;
esac
""",
                encoding="utf-8",
            )
            nmcli.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}:{environment['PATH']}"
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / "desktop" / "quick-settings-status.py")],
                capture_output=True,
                text=True,
                timeout=10,
                env=environment,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertIn("󰤨", data["text"])
        self.assertIn("󰈀", data["text"])
        self.assertIn("Ethernet: Connected · Home Ethernet (enp3s0f4u2)", data["tooltip"])

    def test_idle_manager_status_and_validation(self) -> None:
        script = SCRIPTS / "session" / "idle-manager.py"
        status = subprocess.run(
            [sys.executable, str(script), "--status"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(status.returncode, 0, status.stderr)
        validation = subprocess.run(
            [sys.executable, str(script), "--validate"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(validation.returncode, 0, validation.stderr)

    def test_idle_manager_snapshot_loader_works_without_repository_python_path(self) -> None:
        script = SCRIPTS / "session" / "idle-manager.py"
        spec = importlib.util.spec_from_file_location("idle_manager_test", script)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        idle_manager = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(idle_manager)

        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "idle-settings.json"
            settings.write_text("{}", encoding="utf-8")
            snapshot = mock.Mock()
            loader = mock.Mock()
            loader.exec_module.side_effect = lambda module: setattr(
                module, "snapshot_before_config_change", snapshot
            )
            module_spec = mock.Mock(loader=loader)
            with (
                mock.patch.object(idle_manager, "SETTINGS_FILE", settings),
                mock.patch.object(idle_manager.importlib.util, "spec_from_file_location", return_value=module_spec) as load,
            ):
                idle_manager.snapshot_before_change()

            load.assert_called_once_with("rice_idle_maintenance", SCRIPTS / "core" / "rice_maintenance.py")
            snapshot.assert_called_once_with("idle-settings", settings)

    def test_moved_scripts_have_no_old_sibling_paths(self) -> None:
        stale = (
            "${HOME}/.config/hypr/scripts/audio-manager.py",
            "${HOME}/.config/hypr/scripts/rice_maintenance.py",
            "${HOME}/.config/hypr/scripts/idle-manager.py",
            "${HOME}/.config/hypr/scripts/clipboard-menu.sh",
            "${HOME}/.config/hypr/scripts/clipboard-daemon.sh",
            "${HOME}/.config/hypr/scripts/bluetooth-agent.py",
            "${HOME}/.config/hypr/scripts/set-wallpaper.sh",
            "${HOME}/.config/hypr/scripts/restore-wallpaper.sh",
        )
        for path in SCRIPTS.rglob("*"):
            if not path.is_file() or path.suffix not in (".py", ".sh"):
                continue
            if "tests" in path.parts:
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for old in stale:
                with self.subTest(path=path.relative_to(ROOT), old=old):
                    self.assertNotIn(old, content)

    def test_bluetooth_agent_requires_interactive_approval(self) -> None:
        source = (SCRIPTS / "hardware" / "bluetooth-agent.py").read_text(encoding="utf-8")
        self.assertNotIn('return "0000"', source)
        self.assertNotIn("return dbus.UInt32(0)", source)
        self.assertNotIn("Auto-confirmed pairing", source)
        self.assertIn("ask_user(", source)
        self.assertIn("PairableTimeout\", dbus.UInt32(PAIRABLE_TIMEOUT_SECONDS)", source)
        self.assertIn('manager.RequestDefaultAgent(AGENT_PATH)', source)

    def test_bluetooth_approval_uses_the_rice_theme_and_rejects_cancel(self) -> None:
        script = SCRIPTS / "hardware" / "bluetooth-agent.py"
        spec = importlib.util.spec_from_file_location("bluetooth_agent_test", script)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        agent = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(agent)

        with (
            mock.patch.object(agent, "log"),
            mock.patch.object(agent, "notify"),
            mock.patch.object(
                agent.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, stdout="Approve\n", stderr=""),
            ) as run,
        ):
            self.assertTrue(agent.ask_user("Pairing request", "Phone <request>"))

        args, kwargs = run.call_args
        self.assertEqual(args[0][args[0].index("-config") + 1], str(ROOT / "rofi" / "bluetooth-approval.rasi"))
        self.assertEqual(args[0][args[0].index("-mesg") + 1], "Pairing request\nPhone ‹request›")
        self.assertNotIn("<b>", script.read_text(encoding="utf-8"))
        self.assertEqual(kwargs["input"], "Approve\nReject")

        with (
            mock.patch.object(agent, "log"),
            mock.patch.object(agent, "notify"),
            mock.patch.object(
                agent.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 1, stdout="", stderr=""),
            ),
        ):
            self.assertFalse(agent.ask_user("Pairing request", "Phone"))



if __name__ == "__main__":
    unittest.main()
