#!/usr/bin/env bash
# =====================================================
# Omarchy-Style Screenshot Utility for Hyprland
# Save directory: ~/Pictures/Screenshots
# Tools: grim, slurp, swappy, wl-copy, dunstify
# Optional: tesseract (OCR), hyprpicker (color picker; magick fallback)
# =====================================================

SAVE_DIR="${HOME}/Pictures/Screenshots"
mkdir -p "${SAVE_DIR}"

TIMESTAMP=$(date +"%Y-%m-%d_%H-%M-%S")
FILE_PATH="${SAVE_DIR}/screenshot_${TIMESTAMP}.png"

notify_success() {
    local mode="$1"
    dunstify -a "Screenshot" \
             -u low \
             -i "${FILE_PATH}" \
             "Screenshot Taken (${mode})" \
             "Saved to ${FILE_PATH}\nCopied to clipboard."
}

case "$1" in
    region)
        GEOM=$(slurp 2>/dev/null)
        if [ -n "${GEOM}" ]; then
            if ! command -v swappy >/dev/null 2>&1; then
                dunstify -a "Screenshot" -u normal "Screenshot Editor Missing" "Install swappy to annotate region screenshots."
                exit 1
            fi
            TMP_FILE=$(mktemp --suffix=.png)
            trap 'rm -f "${TMP_FILE}"' EXIT
            if grim -g "${GEOM}" "${TMP_FILE}" && swappy -f "${TMP_FILE}" -o "${FILE_PATH}"; then
                if [ -s "${FILE_PATH}" ]; then
                    wl-copy < "${FILE_PATH}"
                    notify_success "Region"
                fi
            fi
        fi
        ;;
    full)
        sleep 0.2
        grim "${FILE_PATH}"
        wl-copy < "${FILE_PATH}"
        notify_success "Fullscreen"
        ;;
    window)
        # Get active window geometry without requiring jq
        ACTIVE_BOX=$(hyprctl activewindow | awk '
            /at:/ { split($2, at, ","); x=at[1]; y=at[2] }
            /size:/ { split($2, sz, ","); w=sz[1]; h=sz[2] }
            END { if (w && h) printf "%s,%s %sx%s", x, y, w, h }
        ')
        if [ -n "${ACTIVE_BOX}" ]; then
            grim -g "${ACTIVE_BOX}" "${FILE_PATH}"
            wl-copy < "${FILE_PATH}"
            notify_success "Window"
        else
            dunstify -a "Screenshot" -u normal "Screenshot Failed" "No active window detected."
        fi
        ;;
    ocr)
        if ! command -v tesseract >/dev/null 2>&1; then
            dunstify -a "OCR" -u normal "OCR Tool Missing" "Install tesseract (and tesseract-data-eng) to extract text."
            exit 1
        fi
        GEOM=$(slurp 2>/dev/null)
        if [ -n "${GEOM}" ]; then
            TMP_FILE=$(mktemp --suffix=.png)
            trap 'rm -f "${TMP_FILE}"' EXIT
            if grim -g "${GEOM}" "${TMP_FILE}"; then
                TEXT=$(tesseract "${TMP_FILE}" stdout 2>/dev/null | sed -e 's/[[:space:]]*$//')
                if [ -n "${TEXT}" ]; then
                    printf '%s' "${TEXT}" | wl-copy
                    PREVIEW=$(printf '%s' "${TEXT}" | tr '\n' ' ' | cut -c1-120)
                    dunstify -a "OCR" -u low "Text Copied from Region" "${PREVIEW}"
                else
                    dunstify -a "OCR" -u low "No Text Detected" "Selected region did not contain readable text."
                fi
            fi
        fi
        ;;
    color)
        COLOR=""
        if command -v hyprpicker >/dev/null 2>&1; then
            COLOR=$(hyprpicker -a -f hex 2>/dev/null | tr -d '[:space:]')
        elif command -v magick >/dev/null 2>&1; then
            POINT=$(slurp -p 2>/dev/null)
            if [ -n "${POINT}" ]; then
                COLOR=$(grim -g "${POINT}" -t ppm - 2>/dev/null | magick - -format '%[hex:u.p{0,0}]' info: 2>/dev/null | tr -d '[:space:]')
                if [ -n "${COLOR}" ]; then
                    COLOR="#${COLOR:0:6}"
                    printf '%s' "${COLOR}" | wl-copy
                fi
            fi
        else
            dunstify -a "Color Picker" -u normal "Color Picker Missing" "Install hyprpicker or imagemagick to pick screen colors."
            exit 1
        fi
        if [ -n "${COLOR}" ]; then
            dunstify -a "Color Picker" -u low "Color Copied" "${COLOR} copied to clipboard."
        fi
        ;;
    menu|"")
        OPTIONS="󰒅  Region Selection\n󰹑  Fullscreen\n󰖲  Active Window\n󰕧  5s Delayed Fullscreen\n󰴑  Extract Text (OCR)\n󰈊  Pick Screen Color"
        CHOSEN=$(echo -e "${OPTIONS}" | rofi -dmenu -config "${HOME}/.config/hypr/rofi/config.rasi" -p "Capture")
        case "${CHOSEN}" in
            *"Region"*)
                "$0" region
                ;;
            *"Fullscreen"*)
                "$0" full
                ;;
            *"Active Window"*)
                "$0" window
                ;;
            *"5s Delayed"*)
                dunstify -a "Screenshot" -t 5000 "Capturing in 5 seconds..."
                sleep 5
                "$0" full
                ;;
            *"Extract Text"*|*"OCR"*)
                "$0" ocr
                ;;
            *"Pick Screen Color"*|*"Color"*)
                "$0" color
                ;;
        esac
        ;;
    *)
        echo "Usage: $0 {region|full|window|ocr|color|menu}"
        exit 1
        ;;
esac
