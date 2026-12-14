#!/usr/bin/env bash
set -euo pipefail

STATE_ROOT="${XDG_STATE_HOME:-$HOME/.local/state}/hypr-rice"
MODE_FILE="${STATE_ROOT}/bar-mode"
CONFIG_ROOT="${XDG_CONFIG_HOME:-$HOME/.config}/hypr"

if ! command -v waybar >/dev/null 2>&1; then
    printf 'Waybar is selected but waybar is not installed.\n' >&2
    exit 127
fi

mkdir -p "${STATE_ROOT}"
temporary_mode="$(mktemp "${STATE_ROOT}/.bar-mode.XXXXXX")"
printf 'waybar\n' > "${temporary_mode}"
mv -f -- "${temporary_mode}" "${MODE_FILE}"

if pgrep -u "${UID}" -x waybar >/dev/null 2>&1; then
    exit 0
fi

position_file="${STATE_ROOT}/waybar-position.json"
if [[ -r "${position_file}" ]]; then
    position="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("position","top"))' "${position_file}" 2>/dev/null || printf 'top')"
    python3 "${CONFIG_ROOT}/scripts/desktop/waybar-position.py" "--${position}" --no-restart 2>/dev/null || true
fi

exec waybar -c "${CONFIG_ROOT}/waybar/config.jsonc" -s "${CONFIG_ROOT}/waybar/style.css"
