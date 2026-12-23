#!/usr/bin/env bash
# =====================================================
# Floating Terminal Keybindings Cheatsheet Window
# Dynamically powered by keybindings-data.py (hyprctl binds -j / Lua fallback)
# =====================================================

KITTY_CONF="${HOME}/.config/hypr/kitty/kitty.conf"
DATA_SCRIPT="${HOME}/.config/hypr/scripts/desktop/keybindings-data.py"

if [ "$1" = "--inside" ]; then
    python3 "${DATA_SCRIPT}" --format text | less -R -P " Keybindings Cheatsheet (Press q to exit) "
else
    kitty --class "hypr-keybindings" \
          --title "Keybindings Cheatsheet" \
          --config "${KITTY_CONF}" \
          -e "$0" --inside
fi
