#!/usr/bin/env bash
# =====================================================================
# Screen Recorder for Hyprland
# Save directory: ~/Videos/Recordings
# Backends: gpu-screen-recorder (preferred) or wf-recorder
# Waybar signal: RTMIN+10
# =====================================================================

SAVE_DIR="${HOME}/Videos/Recordings"
RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp}/hypr-rice"
PID_FILE="${RUNTIME_DIR}/screen-record.pid"
OUT_FILE="${RUNTIME_DIR}/screen-record.file"
START_FILE="${RUNTIME_DIR}/screen-record.start"
MODE_FILE="${RUNTIME_DIR}/screen-record.mode"
ROFI_CONF="${HOME}/.config/hypr/rofi/config.rasi"

mkdir -p "${RUNTIME_DIR}"

refresh_waybar() {
    pkill -RTMIN+10 waybar >/dev/null 2>&1 || true
}

notify() {
    local urgency="$1"
    local title="$2"
    local body="$3"
    dunstify -a "Screen Record" -u "${urgency}" "${title}" "${body}" 2>/dev/null || true
}

detect_backend() {
    if command -v gpu-screen-recorder >/dev/null 2>&1; then
        echo "gpu-screen-recorder"
    elif command -v wf-recorder >/dev/null 2>&1; then
        echo "wf-recorder"
    else
        echo ""
    fi
}

is_recording() {
    if [ -f "${PID_FILE}" ]; then
        local pid
        pid=$(cat "${PID_FILE}" 2>/dev/null)
        if [ -n "${pid}" ] && kill -0 "${pid}" 2>/dev/null; then
            return 0
        fi
        rm -f "${PID_FILE}" "${OUT_FILE}" "${START_FILE}" "${MODE_FILE}"
    fi
    return 1
}

stop_recording() {
    if ! is_recording; then
        notify "low" "Screen Record" "No active recording."
        refresh_waybar
        return 0
    fi
    local pid file
    pid=$(cat "${PID_FILE}")
    file=$(cat "${OUT_FILE}" 2>/dev/null)
    # SIGINT lets wf-recorder / gpu-screen-recorder finalize the MP4 container cleanly.
    kill -INT "${pid}" 2>/dev/null || true
    for _ in $(seq 1 25); do
        if ! kill -0 "${pid}" 2>/dev/null; then
            break
        fi
        sleep 0.2
    done
    if kill -0 "${pid}" 2>/dev/null; then
        kill -TERM "${pid}" 2>/dev/null || true
    fi
    rm -f "${PID_FILE}" "${OUT_FILE}" "${START_FILE}" "${MODE_FILE}"
    refresh_waybar
    if [ -n "${file}" ] && [ -f "${file}" ]; then
        printf '%s' "${file}" | wl-copy 2>/dev/null || true
        notify "low" "Recording Saved" "Saved to ${file}\nPath copied to clipboard."
    else
        notify "normal" "Recording Stopped" "Recording ended."
    fi
}

start_recording() {
    local mode="$1"
    local with_audio="$2"
    if is_recording; then
        stop_recording
        return 0
    fi

    local backend
    backend=$(detect_backend)
    if [ -z "${backend}" ]; then
        notify "normal" "Recorder Missing" "Install wf-recorder or gpu-screen-recorder to record the screen."
        exit 1
    fi

    mkdir -p "${SAVE_DIR}"

    local timestamp file geom audio_arg
    timestamp=$(date +"%Y-%m-%d_%H-%M-%S")
    file="${SAVE_DIR}/recording_${timestamp}.mp4"
    geom=""

    if [ "${mode}" = "region" ]; then
        geom=$(slurp 2>/dev/null)
        [ -z "${geom}" ] && exit 0
    fi

    if [ "${backend}" = "wf-recorder" ]; then
        local args=(-f "${file}")
        [ -n "${geom}" ] && args+=(-g "${geom}")
        [ "${with_audio}" = "true" ] && args+=(--audio)
        wf-recorder "${args[@]}" >/dev/null 2>&1 &
    else
        local args=(-f 60 -o "${file}")
        if [ "${mode}" = "region" ]; then
            args=(-w region -region "${geom}" -f 60 -o "${file}")
        else
            args=(-w screen -f 60 -o "${file}")
        fi
        if [ "${with_audio}" = "true" ]; then
            audio_arg="default_output"
            args+=(-a "${audio_arg}")
        fi
        gpu-screen-recorder "${args[@]}" >/dev/null 2>&1 &
    fi

    local pid=$!
    echo "${pid}" > "${PID_FILE}"
    echo "${file}" > "${OUT_FILE}"
    date +%s > "${START_FILE}"
    echo "${mode}" > "${MODE_FILE}"
    refresh_waybar
    notify "low" "Recording Started" "Mode: ${mode}$([ "${with_audio}" = "true" ] && echo " + audio")\nPress Super + Alt + R or click Waybar indicator to stop."
}

print_status() {
    if is_recording; then
        local start now elapsed mins secs mode
        start=$(cat "${START_FILE}" 2>/dev/null || date +%s)
        now=$(date +%s)
        elapsed=$(( now - start ))
        [ "${elapsed}" -lt 0 ] && elapsed=0
        mins=$(( elapsed / 60 ))
        secs=$(( elapsed % 60 ))
        mode=$(cat "${MODE_FILE}" 2>/dev/null || echo "screen")
        printf '{"text":"󰑊 %02d:%02d","tooltip":"Recording (%s) — click to stop","class":"recording","alt":"recording"}\n' "${mins}" "${secs}" "${mode}"
    else
        printf '{"text":"","tooltip":"","class":"hidden","alt":"idle"}\n'
    fi
}

show_menu() {
    if is_recording; then
        OPTIONS="󰓛  Stop Active Recording"
    else
        OPTIONS="󰑊  Record Region\n󰑊  Record Region + Audio\n󰕧  Record Fullscreen\n󰕧  Record Fullscreen + Audio"
    fi
    local chosen
    chosen=$(echo -e "${OPTIONS}" | rofi -dmenu -config "${ROFI_CONF}" -p "󰑊  Record")
    case "${chosen}" in
        *"Stop"*)
            stop_recording
            ;;
        *"Region + Audio"*)
            start_recording "region" "true"
            ;;
        *"Record Region"*)
            start_recording "region" "false"
            ;;
        *"Fullscreen + Audio"*)
            start_recording "full" "true"
            ;;
        *"Record Fullscreen"*)
            start_recording "full" "false"
            ;;
    esac
}

case "${1:-menu}" in
    region)
        start_recording "region" "false"
        ;;
    region-audio)
        start_recording "region" "true"
        ;;
    full)
        start_recording "full" "false"
        ;;
    full-audio)
        start_recording "full" "true"
        ;;
    stop)
        stop_recording
        ;;
    toggle)
        if is_recording; then
            stop_recording
        else
            show_menu
        fi
        ;;
    status)
        print_status
        ;;
    menu)
        show_menu
        ;;
    *)
        echo "Usage: $0 {region|region-audio|full|full-audio|stop|toggle|status|menu}"
        exit 1
        ;;
esac
