# Telegram Whereami

On-demand location requests for this Hyprland rice. The listener accepts only
private messages sent by the configured numeric Telegram user ID. It does not
track location until `whereami` is requested. Bot credentials are held outside
the repository at `~/.config/telegram-location/credentials` (mode 600).

## Install

Run `scripts/telegram-location/install.sh`. It reuses `BOT_TOKEN` and `USER_ID`
from this rice's ignored `.env` when available, without printing them; otherwise
it prompts for credentials. The authorized account's numeric Telegram user ID
is required. Install GeoClue using `sudo pacman -S geoclue` if it is not already
installed.

GeoClue requires an application authorization entry. Create
`/etc/geoclue/conf.d/90-telegram-location.conf` with the current user's numeric
UID. Add the Wi-Fi URL as shown if your installed Arch GeoClue configuration
does not already point to BeaconDB:

```ini
[telegram-location]
allowed=true
system=false
users=1000

[wifi]
enable=true
url=https://api.beacondb.net/v1/geolocate
submit-data=false
```

GeoClue's Wi-Fi source submits nearby access point data to BeaconDB when a
location is requested. BeaconDB provides an Ichnaea-compatible Wi-Fi positioning
endpoint. GeoClue can also use supported modem GPS or NMEA sources. Public IP
positioning is generally city or region level and cannot provide exact laptop
location; Wi-Fi positioning accuracy depends on the provider's access-point
database and can range from tens of meters to much worse. GPS can be
substantially more accurate with a usable signal. GeoClue reports its actual
accuracy radius when available; this feature never invents an accuracy or
substitutes a cached fix. See the [Arch GeoClue configuration manual](https://man.archlinux.org/man/extra/geoclue/geoclue.5.en) and [BeaconDB's GeoClue instructions](https://beacondb.net/).

Enable the user service:

```sh
systemctl --user daemon-reload
systemctl --user enable --now telegram-location.service
systemctl --user status telegram-location.service
journalctl --user -u telegram-location.service -f
```

Commands in a private chat: `whereami`, `/whereami`, `/status`, `/help`.
Requests are rate-limited to one per 60 seconds by default. Override
`LOCATION_RATE_LIMIT` and `LOCATION_TIMEZONE` in the service unit if needed.

## Troubleshooting and removal

Check `systemctl --user status telegram-location`, then inspect the journal.
An authorization error usually means the GeoClue config entry is missing or
GeoClue needs restarting. A timeout means the service did not produce a fresh
fix; check the Wi-Fi backend URL, network access, and any GPS/NMEA provider.

To stop and disable: `systemctl --user disable --now telegram-location.service`.
To remove: stop it, delete the service file, remove
`~/.local/lib/telegram-location`, and remove
`~/.config/telegram-location` (which contains the bot token). Remove the
GeoClue authorization stanza if it is no longer needed.
