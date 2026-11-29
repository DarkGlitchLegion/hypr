"""Fresh location lookup through the system GeoClue D-Bus service."""

import asyncio

from dbus_next import BusType
from dbus_next.aio import MessageBus
from dbus_next.constants import MessageType
from dbus_next.message import Message
from dbus_next import Variant


SERVICE = "org.freedesktop.GeoClue2"
MANAGER_PATH = "/org/freedesktop/GeoClue2/Manager"
MANAGER_IFACE = "org.freedesktop.GeoClue2.Manager"
CLIENT_IFACE = "org.freedesktop.GeoClue2.Client"
LOCATION_IFACE = "org.freedesktop.GeoClue2.Location"
PROPERTIES = "org.freedesktop.DBus.Properties"


class LocationError(RuntimeError):
    pass


async def _call(bus, path, interface, method, signature="", body=None):
    try:
        reply = await asyncio.wait_for(
            bus.call(Message(destination=SERVICE, path=path,
                             interface=interface, member=method,
                             signature=signature, body=body or [])),
            timeout=10)
    except asyncio.TimeoutError as exc:
        raise LocationError(f"GeoClue D-Bus {method} call timed out") from exc
    if reply.message_type == MessageType.ERROR:
        raise LocationError(reply.body[0] if reply.body else "GeoClue request failed")
    return reply.body


async def get_location(timeout=45):
    """Return a newly reported GeoClue fix; never fall back to a cached fix."""
    bus = None
    client_path = None
    try:
        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        client_path = (await _call(bus, MANAGER_PATH, MANAGER_IFACE,
                                   "CreateClient"))[0]
        await _call(bus, client_path, PROPERTIES, "Set", "ssv",
                    [CLIENT_IFACE, "DesktopId", Variant("s", "telegram-location.desktop")])
        await _call(bus, client_path, PROPERTIES, "Set", "ssv",
                    [CLIENT_IFACE, "RequestedAccuracyLevel", Variant("u", 8)])
        loop = asyncio.get_running_loop()
        fresh_fix = loop.create_future()

        def on_message(message):
            if (message.message_type == MessageType.SIGNAL
                    and message.path == client_path
                    and message.interface == CLIENT_IFACE
                    and message.member == "LocationUpdated"
                    and len(message.body) == 2 and not fresh_fix.done()):
                    fresh_fix.set_result(message.body[1])

        bus.add_message_handler(on_message)
        await _call(bus, client_path, CLIENT_IFACE, "Start")
        location_path = await asyncio.wait_for(fresh_fix, timeout=timeout)
        props = (await _call(bus, location_path, PROPERTIES, "GetAll", "s",
                             [LOCATION_IFACE]))[0]
        latitude = props["Latitude"].value
        longitude = props["Longitude"].value
        accuracy = props.get("Accuracy")
        accuracy = accuracy.value if accuracy else None
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise LocationError("GeoClue returned invalid coordinates")
        return latitude, longitude, accuracy
    except asyncio.TimeoutError as exc:
        raise LocationError("GeoClue did not produce a fresh location before timeout") from exc
    except LocationError:
        raise
    except (OSError, KeyError, IndexError, ValueError) as exc:
        raise LocationError(f"Location service unavailable: {exc}") from exc
    except Exception as exc:
        raise LocationError(f"Location service unavailable: {type(exc).__name__}") from exc
    finally:
        if client_path:
            try:
                await _call(bus, MANAGER_PATH, MANAGER_IFACE, "DeleteClient", "o", [client_path])
            except Exception:
                pass
        if bus:
            bus.disconnect()
