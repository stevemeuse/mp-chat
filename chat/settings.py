"""Persistent settings (QSettings, in ~/.config/mp-chat/). The ON4KST password is not
here: it lives in the system keyring (credentials.py)."""

from __future__ import annotations

from dataclasses import dataclass

from . import DEFAULT_KST_HOST, DEFAULT_KST_PORT
from .kst import ROOM_NAMES
from .settings_base import SettingsBase


@dataclass
class Settings(SettingsBase):
    APP = "mp-chat"

    host: str = DEFAULT_KST_HOST         # ON4KST telnet server
    port: int = DEFAULT_KST_PORT
    callsign: str = ""                   # the ON4KST login, upper case
    rooms: str = "2"                     # open rooms, tab order: kst.ROOMS numbers, comma separated
                                         # (1 = 50/70 MHz, 2 = 144/432 MHz, ...); "" = none
    highlight_words: str = ""            # extra words to highlight besides your call, comma separated
    notify: bool = True                  # desktop notification for messages to you / mentioning you
    show_joins: bool = False             # show logins and logouts in the chat
    replay_history: bool = True          # open a room's tab with its recent messages (history.py)
    background: str = "theme"            # chat background: a colors.BACKGROUNDS key
    zoom: int = 0                        # chat font size steps from the desktop font (-5 .. 10)
    log_enabled: bool = False            # write the chat to a daily log file
    log_dir: str = ""                    # folder for the logs; "" = ~/.local/share/mp-chat/logs
    layout: str = "full"                 # window layout: "full" | "compact"
    always_on_top: bool = False
    theme: str = "system"                # menus, dialogs, title bar: "system" | "light" | "dark"
    check_updates: bool = True           # look for a newer release on GitHub once a day

    # --- session state
    current_room: int = 0                # the tab in front at the last exit (a kst.ROOMS number)
    window_geometry: str = ""            # base64 QMainWindow.saveGeometry()
    skipped_version: str = ""            # a release the user chose to skip ("" = none)
    last_update_check: int = 0           # when the last automatic update check ran (Unix time)
    splitter_state: str = ""             # base64 QSplitter.saveState(): chat / user list widths
    full_size: str = ""                  # "w,h" last size of the Full layout
    compact_size: str = ""               # "w,h" last size of the Compact layout

    @classmethod
    def load(cls):
        s = super().load()
        q = cls.qsettings()
        # The first build had one room, in "room": it becomes the only open room.
        if not q.contains("rooms") and q.contains("room"):
            try:
                s.rooms = str(int(q.value("room")))
            except (TypeError, ValueError):
                pass
            q.remove("room")
        return s

    def room_list(self) -> list[int]:
        """The open rooms in tab order: known room numbers only, each once."""
        out: list[int] = []
        for part in self.rooms.split(","):
            try:
                n = int(part)
            except ValueError:
                continue
            if n in ROOM_NAMES and n not in out:
                out.append(n)
        return out

    def set_room_list(self, rooms: list[int]) -> None:
        self.rooms = ",".join(str(n) for n in rooms)

    def describe(self) -> str:
        return f"{self.host}:{self.port}"

    def highlight_list(self) -> list[str]:
        return [w.strip() for w in self.highlight_words.split(",") if w.strip()]
