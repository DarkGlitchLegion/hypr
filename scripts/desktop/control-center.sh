#!/usr/bin/env bash
# =====================================================================
# Rice Control Center (Unified Desktop Super-Hub)
# Single keyboard-driven dashboard accessing all desktop subsystems
# Hotkey: Super + C / Super + Alt + Space
# Theme: ~/.config/hypr/rofi/command-center.rasi
# =====================================================================

ROFI_THEME="${HOME}/.config/hypr/rofi/command-center.rasi"
SCRIPTS="${HOME}/.config/hypr/scripts"
CORE_SCRIPTS="${SCRIPTS}/core"
DESKTOP_SCRIPTS="${SCRIPTS}/desktop"
HARDWARE_SCRIPTS="${SCRIPTS}/hardware"
SESSION_SCRIPTS="${SCRIPTS}/session"
CLIPBOARD_SCRIPTS="${SCRIPTS}/clipboard"
WALLPAPER_SCRIPTS="${SCRIPTS}/wallpaper"
KITTY_CONF="${HOME}/.config/hypr/kitty/kitty.conf"
LOCK_CONF="${HOME}/.config/hypr/hyprlock/hyprlock.conf"
LAUNCHER_CONF="${HOME}/.config/hypr/rofi/launcher.rasi"

notify() {
    dunstify -a "Control Center" -u low -i "preferences-system" "$1" "$2" 2>/dev/null || true
}

run_rice_terminal() {
    local arguments="$1"
    kitty --config "${KITTY_CONF}" -e bash -lc "\"${SCRIPTS}/rice\" ${arguments}; status=\$?; echo; printf 'Exit status: %s\\n' \"\$status\"; read -r -p 'Press Enter to close...'" &
}

# ---------------------------------------------------------------------
# Top-Level Hub
# ---------------------------------------------------------------------
show_main_hub() {
    cat << 'EOF'
<span color="#AAAAAA"><b>󰤨  [Category] Devices &amp; Connectivity    </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Wi-Fi, Bluetooth, audio, volume, microphone</span>
<span color="#AAAAAA"><b>󰍹  [Category] Display &amp; Appearance      </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Monitors, brightness, wallpaper, GTK theme</span>
<span color="#AAAAAA"><b>󰐥  [Category] Workspace &amp; Session       </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Workspaces, idle, notifications, lock, power</span>
<span color="#AAAAAA"><b>󰅇  [Category] Productivity &amp; Capture     </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Clipboard, screenshots, keyboard shortcuts</span>
<span color="#AAAAAA"><b>󰲋  [Category] Apps &amp; Work               </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Launchers, terminal, browser, development tools</span>
<span color="#AAAAAA"><b>󰒓  [Category] System &amp; Maintenance       </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Power profiles, storage, diagnostics, recovery</span>
EOF
}

# ---------------------------------------------------------------------
# Submenu: System & Performance
# ---------------------------------------------------------------------
show_system_menu() {
    cat << 'EOF'
<span color="#EBCB8B"><b>󰌍  [Back to Control Center]              </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Return to top-level menu</span>
<span color="#AAAAAA"><b>  Process Monitor (Btop)                </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Open transparent resource monitor</span>
<span color="#AAAAAA"><b>󰓅  Power Profiles &amp; Battery Center       </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Switch performance, balanced, power-saver</span>
<span color="#AAAAAA"><b>󰋊  Disk Usage &amp; Storage Overview         </b></span> <span color="#333333">│</span> <span color="#D5D5D5">View local filesystem storage in terminal</span>
<span color="#AAAAAA"><b>󰑓  Restart Bar                           </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Reload the selected status bar</span>
<span color="#AAAAAA"><b>󰑓  Reload Hyprland Desktop               </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Validate and reload; leave Waybar running</span>
<span color="#AAAAAA"><b>󰒓  Hyprland Config Directory             </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Open ~/.config/hypr in Kitty</span>
<span color="#AAAAAA"><b>󰒓  Rice Diagnostics                      </b></span> <span color="#333333">│</span> <span color="#D5D5D5">System health, modules, dependencies</span>
<span color="#AAAAAA"><b>󰗼  Configuration Snapshots               </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Create, compare, and safely restore backups</span>
<span color="#AAAAAA"><b>󰑓  Regression Tests                      </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Run repeatable unit tests</span>
<span color="#AAAAAA"><b>󰂚  Logs &amp; Activity                      </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Search, filter, export, or clear events</span>
<span color="#AAAAAA"><b>󰒓  Dependency Checker                    </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Show required and optional tools</span>
<span color="#AAAAAA"><b>󰑓  Validate Configuration                </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Check configuration syntax and references</span>
<span color="#AAAAAA"><b>󰑓  Safe Recovery &amp; Repair               </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Offer explicitly confirmed safe refreshes</span>
EOF
}

# ---------------------------------------------------------------------
# Submenu: Hardware & Connectivity
# ---------------------------------------------------------------------
show_hardware_menu() {
    cat << 'EOF'
<span color="#EBCB8B"><b>󰌍  [Back to Control Center]              </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Return to top-level menu</span>
<span color="#AAAAAA"><b>󰤨  Wi-Fi Network Manager                 </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Scan, connect, and disconnect networks</span>
<span color="#AAAAAA"><b>󰂯  Bluetooth Device Manager              </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Pair and manage Bluetooth connections</span>
<span color="#AAAAAA"><b>󰕾  PipeWire Audio Control Center         </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Outputs, volume, microphones, HDMI auto-switch</span>
<span color="#AAAAAA"><b>󰝟  Toggle Audio Mute                     </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Mute or unmute default output sink</span>
<span color="#AAAAAA"><b>󰍭  Toggle Microphone Mute                </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Mute or unmute default microphone</span>
<span color="#AAAAAA"><b>󰒓  Advanced Mixer (Pavucontrol)          </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Open full GTK audio control panel</span>
EOF
}

# ---------------------------------------------------------------------
# Submenu: Display & Personalization
# ---------------------------------------------------------------------
show_display_menu() {
    cat << 'EOF'
<span color="#EBCB8B"><b>󰌍  [Back to Control Center]              </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Return to top-level menu</span>
<span color="#AAAAAA"><b>󰍹  Display Manager                       </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Manage layouts, resolution, scale, and orientation</span>
<span color="#AAAAAA"><b>󰖔  Night Light / Blue-Light Filter       </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Warm color temperature presets and toggle</span>
<span color="#AAAAAA"><b>󰏘  Theme Switcher (Wallpaper Sync)       </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Switch presets or sync colors from wallpaper</span>
<span color="#AAAAAA"><b>󰸉  Wallpaper Selector                    </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Browse and switch desktop wallpapers</span>
<span color="#AAAAAA"><b>󰔎  Synchronize GTK Dark Theme            </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Re-apply Adwaita-dark and icon tokens</span>
<span color="#AAAAAA"><b>󰃠  Set Brightness to 100% (Maximum)      </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Maximize panel backlight</span>
<span color="#AAAAAA"><b>󰃟  Set Brightness to 50%  (Balanced)     </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Set backlight to 50%</span>
<span color="#AAAAAA"><b>󰃞  Set Brightness to 10%  (Minimum)      </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Minimize backlight for dark environments</span>
EOF
}

# ---------------------------------------------------------------------
# Submenu: Developer & Workstation Tools
# ---------------------------------------------------------------------
show_dev_menu() {
    cat << 'EOF'
<span color="#EBCB8B"><b>󰌍  [Back to Control Center]              </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Return to top-level menu</span>
<span color="#AAAAAA"><b>󰄲  Application Launcher                  </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Search and launch installed applications</span>
<span color="#AAAAAA"><b>󰞷  Open Terminal (Kitty)                 </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Spawn primary GPU-accelerated terminal</span>
<span color="#AAAAAA"><b>󰨞  Visual Studio Code                    </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Launch code editor</span>
<span color="#AAAAAA"><b>󰊢  Git TUI (Lazygit)                     </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Launch Lazygit in floating terminal</span>
<span color="#AAAAAA"><b>󰉋  File Manager (Thunar)                 </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Browse filesystem and project trees</span>
<span color="#AAAAAA"><b>󱤤  Matrix Screensaver (CMatrix)          </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Transparent terminal digital rain</span>
<span color="#AAAAAA"><b>󰈹  Web Browser (Firefox)                 </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Launch native Wayland browser</span>
<span color="#AAAAAA"><b>󰒃  Security Tools Directory              </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Browse ~/tools in Thunar</span>
EOF
}

# ---------------------------------------------------------------------
# Submenu: Productivity & Capture
# ---------------------------------------------------------------------
show_capture_menu() {
    cat << 'EOF'
<span color="#EBCB8B"><b>󰌍  [Back to Control Center]              </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Return to top-level menu</span>
<span color="#AAAAAA"><b>󰅇  Clipboard History Manager             </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Browse and copy past clipboard entries</span>
<span color="#AAAAAA"><b>󰅇  Wipe Clipboard History                </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Clear all stored clipboard records</span>
<span color="#AAAAAA"><b>󰹑  Region Screenshot                     </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Interactive area selection (grim/slurp)</span>
<span color="#AAAAAA"><b>󰹑  Fullscreen Screenshot                 </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Capture entire active display</span>
<span color="#AAAAAA"><b>󰹑  Screenshot Menu                       </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Open full capture options menu</span>
<span color="#AAAAAA"><b>󰴑  Extract Text from Region (OCR)        </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Copy text from selected screen area</span>
<span color="#AAAAAA"><b>󰈊  Pick Screen Color                     </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Copy hex color under cursor to clipboard</span>
<span color="#AAAAAA"><b>󰑊  Screen Recording                      </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Record region or fullscreen video</span>
<span color="#AAAAAA"><b>󰌌  Keybindings Reference (Rofi)          </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Searchable modal shortcut reference</span>
<span color="#AAAAAA"><b>󰌌  Keybindings Cheatsheet (Window)       </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Floating terminal cheatsheet</span>
EOF
}

# ---------------------------------------------------------------------
# Submenu: Session & Power
# ---------------------------------------------------------------------
show_session_menu() {
    cat << 'EOF'
<span color="#EBCB8B"><b>󰌍  [Back to Control Center]              </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Return to top-level menu</span>
<span color="#AAAAAA"><b>󰐥  Session &amp; Workspace Presets           </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Save or restore displays, workspaces, apps, DND, and idle settings</span>
<span color="#AAAAAA"><b>󰃠  Screen Timeout / Idle Management      </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Timeout profiles, actions, and temporary keep-awake</span>
<span color="#AAAAAA"><b>󰂚  Toggle Do Not Disturb                 </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Pause or unpause desktop notifications</span>
<span color="#AAAAAA"><b>󰍡  Notification History                  </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Browse past notifications</span>
<span color="#AAAAAA"><b>󰌾  Lock Screen                           </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Lock screen immediately (Hyprlock)</span>
<span color="#AAAAAA"><b>󰤄  Suspend System (Sleep)                </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Suspend to RAM</span>
<span color="#AAAAAA"><b>󰍃  Log Out                               </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Exit Hyprland graphical session</span>
<span color="#AAAAAA"><b>󰜉  Reboot System                         </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Restart the computer</span>
<span color="#BF616A"><b>󰐥  Shutdown System                       </b></span> <span color="#333333">│</span> <span color="#D5D5D5">Power off the computer</span>
EOF
}

# ---------------------------------------------------------------------
# Action Dispatcher
# ---------------------------------------------------------------------
handle_action() {
    local item="$1"

    case "${item}" in
        *"[Category] System"*)
            run_menu "system"
            ;;
        *"[Category] Devices"*)
            run_menu "hardware"
            ;;
        *"[Category] Display"*)
            run_menu "display"
            ;;
        *"[Category] Apps"*)
            run_menu "dev"
            ;;
        *"[Category] Productivity"*)
            run_menu "capture"
            ;;
        *"[Category] Workspace"*)
            run_menu "session"
            ;;
        *"[Back to Control Center]"*)
            run_menu "main"
            ;;
        *"Application Launcher"*)
            rofi -show drun -config "${LAUNCHER_CONF}" &
            ;;
        *"Terminal (Kitty)"*)
            kitty --config "${KITTY_CONF}" &
            ;;
        *"Display Manager"*)
            "${HARDWARE_SCRIPTS}/display-manager.py" &
            ;;
        *"Night Light"*)
            "${HARDWARE_SCRIPTS}/night-light.py" --menu &
            ;;
        *"Theme Switcher"*)
            "${WALLPAPER_SCRIPTS}/theme-switcher.py" --menu &
            ;;
        *"Screen Timeout / Idle Management"*)
            "${SESSION_SCRIPTS}/idle-manager.py" --menu &
            ;;
        *"Rice Diagnostics"*|*"Rice Health &amp; Diagnostics"*)
            "${SCRIPTS}/rice" doctor --ui &
            ;;
        *"Configuration Snapshots"*)
            "${SCRIPTS}/rice" snapshot ui &
            ;;
        *"Regression Tests"*)
            run_rice_terminal "test"
            ;;
        *"Logs &amp; Activity"*|*"Logs & Activity"*)
            "${SCRIPTS}/rice" logs --ui &
            ;;
        *"Dependency Checker"*)
            run_rice_terminal "dependencies --full"
            ;;
        *"Validate Configuration"*)
            run_rice_terminal "validate"
            ;;
        *"Safe Recovery &amp; Repair"*|*"Safe Recovery & Repair"*)
            run_rice_terminal "doctor --fix"
            ;;
        *"Session Presets"*|*"Session &amp; Workspace Presets"*|*"Session & Workspace Presets"*)
            "${SESSION_SCRIPTS}/session-presets.py" &
            ;;
        *"File Manager"*)
            thunar &
            ;;
        *"Web Browser"*)
            firefox &
            ;;
        *"Wi-Fi Network Manager"*)
            "${HARDWARE_SCRIPTS}/wifi-menu.sh" &
            ;;
        *"Bluetooth Device Manager"*)
            "${HARDWARE_SCRIPTS}/bluetooth-menu.sh" &
            ;;
        *"PipeWire Audio Control Center"*)
            "${HARDWARE_SCRIPTS}/audio-menu.sh" &
            ;;
        *"Power Profiles"*)
            "${SESSION_SCRIPTS}/power-profile-menu.sh" &
            ;;
        *"Process Monitor"*)
            kitty --class btop --title btop --config "${KITTY_CONF}" -e btop &
            ;;
        *"Disk Usage"*)
            kitty --config "${KITTY_CONF}" -e sh -c "df -hT --exclude-type=tmpfs --exclude-type=devtmpfs; echo ''; read -p 'Press Enter to close...' -r" &
            ;;
        *"Wallpaper Selector"*)
            "${WALLPAPER_SCRIPTS}/wallpaper-selector.sh" &
            ;;
        *"Synchronize GTK Dark Theme"*)
            "${DESKTOP_SCRIPTS}/apply-gtk-theme.sh" &
            notify "GTK Theme Synced" "Applied Adwaita-dark theme configuration."
            ;;
        *"Set Brightness to 100%"*)
            brightnessctl set 100% >/dev/null 2>&1
            notify "Brightness" "Backlight set to 100%"
            ;;
        *"Set Brightness to 50%"*)
            brightnessctl set 50% >/dev/null 2>&1
            notify "Brightness" "Backlight set to 50%"
            ;;
        *"Set Brightness to 10%"*)
            brightnessctl set 10% >/dev/null 2>&1
            notify "Brightness" "Backlight set to 10%"
            ;;
        *"Visual Studio Code"*)
            code &
            ;;
        *"Git TUI (Lazygit)"*)
            kitty --config "${KITTY_CONF}" -e lazygit &
            ;;
        *"Matrix Screensaver"*)
            "${DESKTOP_SCRIPTS}/cmatrix.sh" &
            ;;
        *"Security Tools Directory"*)
            if [ -d "${HOME}/tools" ]; then
                thunar "${HOME}/tools" &
            else
                thunar "${HOME}" &
            fi
            ;;
        *"Clipboard History Manager"*)
            "${CLIPBOARD_SCRIPTS}/clipboard-menu.sh" &
            ;;
        *"Wipe Clipboard History"*)
            "${CLIPBOARD_SCRIPTS}/clipboard-clear.sh" &
            ;;
        *"Region Screenshot"*)
            "${SESSION_SCRIPTS}/screenshot.sh" region &
            ;;
        *"Fullscreen Screenshot"*)
            "${SESSION_SCRIPTS}/screenshot.sh" full &
            ;;
        *"Screenshot Menu"*)
            "${SESSION_SCRIPTS}/screenshot.sh" menu &
            ;;
        *"Extract Text from Region"*)
            "${SESSION_SCRIPTS}/screenshot.sh" ocr &
            ;;
        *"Pick Screen Color"*)
            "${SESSION_SCRIPTS}/screenshot.sh" color &
            ;;
        *"Screen Recording"*)
            "${SESSION_SCRIPTS}/screen-record.sh" menu &
            ;;
        *"Keybindings Reference (Rofi)"*|*"Keybindings Reference"*)
            "${DESKTOP_SCRIPTS}/keybindings-menu.sh" &
            ;;
        *"Keybindings Cheatsheet"*)
            "${DESKTOP_SCRIPTS}/keybindings-window.sh" &
            ;;
        *"Toggle Do Not Disturb"*)
            "${SESSION_SCRIPTS}/notification-toggle.sh" &
            ;;
        *"Notification History"*)
            "${SESSION_SCRIPTS}/notification-history.sh" &
            ;;
        *"Toggle Audio Mute"*)
            "${HARDWARE_SCRIPTS}/volume.sh" mute &
            ;;
        *"Toggle Microphone Mute"*)
            "${HARDWARE_SCRIPTS}/volume.sh" mic &
            ;;
        *"Advanced Mixer"*)
            pavucontrol &
            ;;
        *"Restart Bar"*)
            "${DESKTOP_SCRIPTS}/restart-waybar.sh" &
            ;;
        *"Reload Hyprland Desktop"*)
            run_rice_terminal "reload"
            ;;
        *"Hyprland Config Directory"*)
            kitty --config "${KITTY_CONF}" -e sh -c "cd ${HOME}/.config/hypr && ls -la && exec bash" &
            ;;
        *"Lock Screen"*)
            hyprlock -c "${LOCK_CONF}" &
            ;;
        *"Suspend System"*)
            systemctl suspend &
            ;;
        *"Log Out"*)
            hyprctl dispatch exit || loginctl terminate-session "${XDG_SESSION_ID}"
            ;;
        *"Reboot System"*)
            systemctl reboot &
            ;;
        *"Shutdown System"*)
            systemctl poweroff &
            ;;
        "")
            exit 0
            ;;
    esac
}

run_menu() {
    local target="${1:-main}"
    local prompt="󰘳  Control Center"
    local generator

    case "${target}" in
        system)
            prompt="󰒓  System & Maintenance"
            generator="show_system_menu"
            ;;
        hardware)
            prompt="󰤨  Devices & Connectivity"
            generator="show_hardware_menu"
            ;;
        display)
            prompt="󰍹  Display & Appearance"
            generator="show_display_menu"
            ;;
        dev)
            prompt="󰲋  Apps & Work"
            generator="show_dev_menu"
            ;;
        capture)
            prompt="󰅇  Productivity & Capture"
            generator="show_capture_menu"
            ;;
        session)
            prompt="󰐥  Workspace & Session"
            generator="show_session_menu"
            ;;
        *)
            prompt="󰘳  Control Center"
            generator="show_main_hub"
            ;;
    esac

    local chosen
    chosen=$("${generator}" | rofi -dmenu -i -markup-rows -config "${ROFI_THEME}" -p "${prompt}")

    if [ -n "${chosen}" ]; then
        handle_action "${chosen}"
    fi
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    run_menu "$1"
fi
