"""A short private history per room, so a room's tab can open with its recent messages.

The ON4KST server sends no history on login, so MP Chat keeps its own: every message is
appended, as one JSON object a line, to

    ~/.local/share/mp-chat/history/room-2.jsonl     (history-NAME/ under --profile NAME)

whether or not the chat log (chatlog.py) is on. That log is the user's archive; this
file is only for replay, trimmed to the last KEEP_HOURS and KEEP_LINES. Unlike the log it
keeps the full UTC time and the station's name, so replayed lines look like live ones.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PyQt6.QtCore import QStandardPaths

from .kst import ChatMessage
from .settings_base import profile_suffix

REPLAY_HOURS = 12           # older messages aren't replayed: a VHF chat goes stale fast
REPLAY_LINES = 200          # at most this many replayed into a new tab
KEEP_HOURS = 24             # the file keeps a little more than is replayed
KEEP_LINES = 1000
TRIM_EVERY = 500            # appends between trims, so the file never grows far past KEEP_LINES


def default_dir() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return Path(base or Path.home() / ".local" / "share") / "mp-chat" / ("history" + profile_suffix())


def _record(when: datetime, m: ChatMessage) -> str:
    return json.dumps({"t": when.isoformat(timespec="seconds"), "time": m.time, "call": m.call,
                       "name": m.name, "text": m.text, "to": m.to}, ensure_ascii=False) + "\n"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class History:
    def __init__(self, room: int, folder: str | Path | None = None):
        self.room = room
        self.folder = Path(folder) if folder else default_dir()
        self._appends = 0

    @property
    def path(self) -> Path:
        return self.folder / f"room-{self.room}.jsonl"

    def append(self, m: ChatMessage, when: datetime | None = None) -> None:
        when = when or now_utc()
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(_record(when, m))
        except OSError:
            return                       # history is a convenience: never get in the chat's way
        self._appends += 1
        if self._appends >= TRIM_EVERY:
            self._appends = 0
            self.trim(when)

    def _read(self) -> list[tuple[datetime, ChatMessage]]:
        out = []
        try:
            with self.path.open(encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                        t = datetime.fromisoformat(r["t"])
                        m = ChatMessage(str(r["time"]), str(r["call"]), str(r.get("name", "")),
                                        str(r["text"]), str(r.get("to", "")))
                    except (ValueError, KeyError, TypeError):
                        continue         # a damaged line (say, from a crash mid-write) is skipped
                    out.append((t, m))
        except OSError:
            pass
        return out

    def recent(self, now: datetime | None = None, hours: float = REPLAY_HOURS,
               lines: int = REPLAY_LINES) -> list[tuple[datetime, ChatMessage]]:
        """The messages to replay: from the last ``hours``, at most the last ``lines``."""
        since = (now or now_utc()) - timedelta(hours=hours)
        return [(t, m) for t, m in self._read() if t >= since][-lines:]

    def trim(self, now: datetime | None = None) -> None:
        """Keep only the last KEEP_HOURS and KEEP_LINES; rewritten atomically."""
        keep = self.recent(now, KEEP_HOURS, KEEP_LINES)
        tmp = self.path.with_suffix(".tmp")
        try:
            with tmp.open("w", encoding="utf-8") as f:
                for t, m in keep:
                    f.write(_record(t, m))
            os.replace(tmp, self.path)
        except OSError:
            pass
