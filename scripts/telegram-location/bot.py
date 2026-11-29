#!/usr/bin/env python3
"""Telegram long-polling listener for explicit, authorized location requests."""

import asyncio
import logging
import os
import re
import signal
import socket
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import aiohttp

from location import LocationError, get_location

API = "https://api.telegram.org/bot{}/{}"
RATE_LIMIT_SECONDS = max(0, int(os.getenv("LOCATION_RATE_LIMIT", "60")))
TIMEZONE = os.getenv("LOCATION_TIMEZONE", "Asia/Manila")
LOG = logging.getLogger("telegram-location")


def command_of(text, bot_username):
    text = (text or "").strip()
    if text.lower() in {"whereami", "/whereami"}:
        return "whereami"
    match = re.fullmatch(r"/(whereami|status|help)(?:@([A-Za-z0-9_]+))?(?:\s+.*)?", text, re.I)
    if not match:
        return None
    addressed = match.group(2)
    if addressed and addressed.lower() != bot_username.lower():
        return None
    return match.group(1).lower()


async def telegram(session, token, method, payload=None):
    async with session.post(API.format(token, method), json=payload or {}, timeout=35) as response:
        data = await response.json(content_type=None)
        if not response.ok or not data.get("ok"):
            detail = str(data.get("description", "request rejected"))[:180]
            raise RuntimeError(f"Telegram API {method} returned HTTP {response.status}: {detail}")
        return data["result"]


async def send(session, token, chat_id, text):
    await telegram(session, token, "sendMessage", {"chat_id": chat_id, "text": text,
                                                      "disable_web_page_preview": True})


def format_location(latitude, longitude, accuracy):
    try:
        now = datetime.now(ZoneInfo(TIMEZONE))
        updated = now.strftime("%Y-%m-%d %I:%M %p") + f" ({TIMEZONE})"
    except (ZoneInfoNotFoundError, ValueError):
        updated = datetime.now().astimezone().strftime("%Y-%m-%d %I:%M %p %Z")
    device = socket.gethostname()
    accuracy_text = f"±{accuracy:.0f} meters" if isinstance(accuracy, (int, float)) and accuracy > 0 else "Unknown"
    return ("📍 Laptop Location\n\n"
            f"Device: {device}\n"
            "Location: Current detected location\n"
            f"Latitude: {latitude:.6f}\nLongitude: {longitude:.6f}\n"
            f"Accuracy: {accuracy_text}\nUpdated: {updated}\n\n"
            "Google Maps:\n"
            f"https://www.google.com/maps?q={latitude:.6f},{longitude:.6f}")


async def main():
    token = os.environ.get("BOT_TOKEN", "").strip()
    user_id = os.environ.get("AUTHORIZED_TELEGRAM_USER_ID", "").strip()
    if not token or not user_id.isdecimal():
        raise SystemExit("Set BOT_TOKEN and AUTHORIZED_TELEGRAM_USER_ID in the credentials file.")
    authorized_id = int(user_id)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    last_request = 0.0
    location_task = None
    offset = None
    connector = aiohttp.TCPConnector(limit=4)
    async with aiohttp.ClientSession(connector=connector) as session:
        try:
            me = await telegram(session, token, "getMe")
            username = me.get("username", "")
            LOG.info("Listener connected; authorized account restriction is active")
            while not stop.is_set():
                try:
                    updates = await telegram(session, token, "getUpdates", {
                        "offset": offset, "timeout": 25,
                        "allowed_updates": ["message"]})
                    for update in updates:
                        offset = update["update_id"] + 1
                        msg = update.get("message", {})
                        sender = msg.get("from", {})
                        chat = msg.get("chat", {})
                        command = command_of(msg.get("text", ""), username)
                        if not command:
                            continue
                        # Never allow groups, channels, or forwarded sender identities.
                        if chat.get("type") != "private" or sender.get("id") != authorized_id:
                            LOG.warning("Ignored unauthorized command")
                            continue
                        if command == "help":
                            await send(session, token, chat["id"],
                                       "Commands: whereami, /whereami, /status, /help")
                        elif command == "status":
                            await send(session, token, chat["id"],
                                       "Telegram location listener is running. Location is checked only on request.")
                        elif command == "whereami":
                            if location_task and not location_task.done():
                                await send(session, token, chat["id"], "A fresh location lookup is already in progress.")
                                continue
                            now = loop.time()
                            if now - last_request < RATE_LIMIT_SECONDS:
                                await send(session, token, chat["id"],
                                           f"Please wait {max(1, int(RATE_LIMIT_SECONDS - (now - last_request)))} seconds before requesting again.")
                                continue
                            last_request = now
                            location_task = asyncio.create_task(
                                answer_location(session, token, chat["id"]))
                except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError, ValueError) as exc:
                    LOG.warning("Telegram connection interrupted (%s); retrying", exc)
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=5)
                    except asyncio.TimeoutError:
                        pass
        finally:
            if location_task and not location_task.done():
                location_task.cancel()
                await asyncio.gather(location_task, return_exceptions=True)
            LOG.info("Listener stopped")


async def answer_location(session, token, chat_id):
    try:
        latitude, longitude, accuracy = await get_location()
        await send(session, token, chat_id, format_location(latitude, longitude, accuracy))
    except LocationError as exc:
        LOG.warning("Location lookup failed: %s", exc)
        await send(session, token, chat_id, f"Could not determine a fresh location: {exc}")
    except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError):
        LOG.warning("Could not send the location response")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
