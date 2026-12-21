"""The chat log: one plain-text file a day per room, named by the UTC date.

    ~/.local/share/mp-chat/logs/2026-12-17 144-432 MHz.log   (logs-NAME/ under --profile NAME)
    1234Z <DL1ABC> QRV 144.300
    1235Z <N1JFU> (DL1ABC) ok, beaming EU

Each line is appended and the file closed again, so a crash loses nothing and other
programs can tail the file.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from PyQt6.QtCore import QStandardPaths

from .kst import ChatMessage
from .settings_base import profile_suffix


def default_dir() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return Path(base or Path.home() / ".local" / "share") / "mp-chat" / ("logs" + profile_suffix())


def room_slug(room: str) -> str:
    """A room name made safe for a file name ("144/432 MHz" -> "144-432 MHz")."""
    return re.sub(r"[^\w .,()-]+", "-", room).strip() or "chat"


def format_message(m: ChatMessage) -> str:
    to = f"({m.to}) " if m.to else ""
    return f"{m.time}Z <{m.call}> {to}{m.text}"


class ChatLog:
    def __init__(self, folder: str | Path = ""):
        self.folder = Path(folder) if folder else default_dir()
        self.room = "chat"
        self.error = ""                 # the last write error, for the status bar

    def path(self, when: datetime | None = None) -> Path:
        day = (when or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
        return self.folder / f"{day} {room_slug(self.room)}.log"

    def write_line(self, text: str, when: datetime | None = None) -> bool:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with self.path(when).open("a", encoding="utf-8") as f:
                f.write(text.rstrip("\n") + "\n")
            self.error = ""
            return True
        except OSError as e:
            self.error = f"Can't write the chat log: {e.strerror or e}"
            return False

    def write_message(self, m: ChatMessage, when: datetime | None = None) -> bool:
        return self.write_line(format_message(m), when)
