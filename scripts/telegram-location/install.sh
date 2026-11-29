#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"
CONFIG_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}/telegram-location"
LIB_DIR="${HOME}/.local/lib/telegram-location"
SYSTEMD_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}/systemd/user"
ENV_FILE="${CONFIG_DIR}/credentials"

mkdir -p "${CONFIG_DIR}" "${LIB_DIR}" "${SYSTEMD_DIR}"
chmod 700 "${CONFIG_DIR}"

# Reuse existing rice credentials without printing or sourcing the .env file.
existing_token=""
existing_user=""
if [[ -f "${PROJECT_DIR}/.env" ]]; then
    while IFS='=' read -r key value; do
        value="${value%$'\r'}"
        case "${key}" in
            BOT_TOKEN) existing_token="${value}" ;;
            USER_ID) existing_user="${value}" ;;
        esac
    done < "${PROJECT_DIR}/.env"
fi

token="${BOT_TOKEN:-${existing_token}}"
user_id="${AUTHORIZED_TELEGRAM_USER_ID:-${existing_user}}"
if [[ -z "${token}" ]]; then
    read -r -s -p 'Telegram bot token: ' token
    printf '\n'
fi
if [[ -z "${user_id}" ]]; then
    read -r -p 'Authorized Telegram numeric user ID: ' user_id
fi
if [[ ! "${token}" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then
    printf 'Invalid bot token format.\n' >&2
    exit 1
fi
if [[ ! "${user_id}" =~ ^[0-9]+$ ]]; then
    printf 'Authorized user ID must be numeric.\n' >&2
    exit 1
fi
umask 077
printf 'BOT_TOKEN=%s\nAUTHORIZED_TELEGRAM_USER_ID=%s\n' "${token}" "${user_id}" > "${ENV_FILE}"
chmod 600 "${ENV_FILE}"
unset token existing_token

python3 -m venv "${LIB_DIR}/venv"
"${LIB_DIR}/venv/bin/pip" install --disable-pip-version-check -r "${SCRIPT_DIR}/requirements.txt"
python3 - "${SCRIPT_DIR}/telegram-location.service.in" "${SYSTEMD_DIR}/telegram-location.service" \
    "${PROJECT_DIR}" "${CONFIG_DIR}" "${LIB_DIR}" <<'PY'
from pathlib import Path
import sys

source, target, project, config, lib = sys.argv[1:]
text = Path(source).read_text()
for marker, value in (("@PROJECT_DIR@", project), ("@CONFIG_DIR@", config), ("@LIB_DIR@", lib)):
    text = text.replace(marker, value)
Path(target).write_text(text)
PY
chmod 644 "${SYSTEMD_DIR}/telegram-location.service"

printf '\nInstalled dependencies and credentials. Install GeoClue if needed:\n'
printf '  sudo pacman -S geoclue\n'
printf 'Then allow this application in /etc/geoclue/conf.d/90-telegram-location.conf:\n'
printf '[telegram-location]\nallowed=true\nsystem=false\nusers=%s\n\n' "$(id -u)"
printf 'After configuring GeoClue, start with:\n'
printf '  systemctl --user daemon-reload\n'
printf '  systemctl --user enable --now telegram-location.service\n'
printf '  journalctl --user -u telegram-location.service -f\n'
