#!/usr/bin/env python3
"""Sort completed files in the XDG Downloads directory into type folders."""

from __future__ import annotations

import argparse
import os
import re
import signal
import time
from pathlib import Path


POLL_SECONDS = 3
_stop = False

GROUPS = {
    "Documents": {".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".epub", ".mobi", ".ppt", ".pptx", ".odp", ".xls", ".xlsx", ".ods", ".csv"},
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".svg", ".heic", ".avif", ".ico"},
    "Videos": {".mp4", ".mkv", ".mov", ".avi", ".webm", ".mpeg", ".mpg", ".m4v", ".wmv"},
    "Audio": {".mp3", ".wav", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".wma"},
    "Archives": {".zip", ".7z", ".rar", ".tar", ".gz", ".bz2", ".xz", ".zst", ".tgz", ".tbz2", ".txz"},
    "Installers": {".deb", ".rpm", ".appimage", ".msi", ".exe", ".pkg"},
    "Code": {".py", ".js", ".ts", ".jsx", ".tsx", ".c", ".h", ".cpp", ".rs", ".go", ".java", ".lua", ".sh", ".html", ".css", ".json", ".yaml", ".yml", ".toml", ".xml"},
}
PARTIAL_SUFFIXES = (".part", ".crdownload", ".download", ".filepart", ".tmp")


def downloads_directory() -> Path:
    """Use XDG_DOWNLOAD_DIR when available, otherwise ~/Downloads."""
    configured = os.environ.get("XDG_DOWNLOAD_DIR")
    if configured:
        return Path(configured).expanduser()
    user_dirs = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "user-dirs.dirs"
    try:
        for line in user_dirs.read_text(encoding="utf-8").splitlines():
            match = re.match(r'\s*XDG_DOWNLOAD_DIR="(.*)"\s*$', line)
            if match:
                value = match.group(1).replace("$HOME", str(Path.home()))
                return Path(value).expanduser()
    except OSError:
        pass
    return Path.home() / "Downloads"


def category(path: Path) -> str:
    suffix = path.suffix.lower()
    for name, extensions in GROUPS.items():
        if suffix in extensions:
            return name
    return "Other"


def unique_destination(directory: Path, name: str) -> Path:
    destination = directory / name
    if not destination.exists():
        return destination
    source = Path(name)
    index = 1
    while True:
        candidate = directory / f"{source.stem} ({index}){source.suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def organize_once(root: Path, observed: dict[Path, tuple[int, int]]) -> None:
    try:
        entries = list(root.iterdir())
    except OSError:
        return
    for path in entries:
        if path.name.startswith(".") or path.is_symlink() or path.is_dir() or path.name.lower().endswith(PARTIAL_SUFFIXES):
            observed.pop(path, None)
            continue
        try:
            info = path.stat()
        except OSError:
            continue
        current = (info.st_size, info.st_mtime_ns)
        if observed.get(path) != current:
            observed[path] = current
            continue
        target_dir = root / category(path)
        try:
            target_dir.mkdir(exist_ok=True)
            path.rename(unique_destination(target_dir, path.name))
        except OSError:
            continue
        observed.pop(path, None)


def stop(_signum: int, _frame: object) -> None:
    global _stop
    _stop = True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="scan once (files must be stable across two scans)")
    args = parser.parse_args()
    root = downloads_directory()
    if not root.is_dir():
        return 0
    if args.once:
        observed: dict[Path, tuple[int, int]] = {}
        organize_once(root, observed)
        time.sleep(POLL_SECONDS)
        organize_once(root, observed)
        return 0
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    observed: dict[Path, tuple[int, int]] = {}
    while not _stop:
        organize_once(root, observed)
        time.sleep(POLL_SECONDS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
