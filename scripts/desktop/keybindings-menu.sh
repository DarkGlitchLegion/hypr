#!/usr/bin/env bash
# =====================================================================
# Hyprland Keybindings Reference Window (Super + K)
# Dynamically powered by keybindings-data.py (hyprctl binds -j / Lua fallback)
# Pressing Enter on any item executes its corresponding command.
# =====================================================================

ROFI_THEME="${HOME}/.config/hypr/rofi/keybindings.rasi"
DATA_SCRIPT="${HOME}/.config/hypr/scripts/desktop/keybindings-data.py"

CHOSEN_INDEX=$(python3 "${DATA_SCRIPT}" --format rofi | rofi -dmenu -i -markup-rows -format i -config "${ROFI_THEME}" -p "󰌌  Keybindings")

if [ -z "${CHOSEN_INDEX}" ] || [[ ! "${CHOSEN_INDEX}" =~ ^[0-9]+$ ]]; then
    exit 0
fi

python3 "${DATA_SCRIPT}" --exec-index "${CHOSEN_INDEX}"
