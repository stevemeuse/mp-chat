"""One chat room in its own tab: its connection, chat pane, station list, input line and log.

The window owns the tabs and the settings they share (background, text size,
highlights, logins and logouts); each tab owns everything that belongs to its room.
"""

from __future__ import annotations

from PyQt6.QtCore import QByteArray, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from .chatlog import ChatLog
from .history import History, now_utc
from .kst import ROOM_NAMES, ChatMessage, KstClient, User, utc_hhmm
from .widgets import ChatView, InputLine, Notice, Replayed, UserList, zoomed_font


class RoomTab(QWidget):
    """A room. ``activity`` fires when something arrives (True when it is for you) so the
    window can mark the tab; ``for_me`` carries a message addressed to or mentioning you."""

    activity = pyqtSignal(bool)
    for_me = pyqtSignal(object)                  # ChatMessage
    status = pyqtSignal(str)                     # the connection's latest status text
    connected_changed = pyqtSignal(bool)
    login_failed = pyqtSignal(str)
    send_failed = pyqtSignal(str)
    log_error = pyqtSignal(str)

    def __init__(self, room: int, parent: QWidget | None = None):
        super().__init__(parent)
        self.room = room
        self.name = ROOM_NAMES.get(room, f"Room {room}")
        self.last_status = ""
        self.unread = 0
        self.unread_for_me = False
        self.log_enabled = False
        self.close_button: QWidget | None = None      # its × on the tab bar, set by the window
        self.log = ChatLog()
        self.log.room = self.name
        self.history = History(room)

        self.client = KstClient(self)
        self.view = ChatView()
        self.users = UserList()
        self.input = InputLine(self.users.calls)
        self.view.call_clicked.connect(self.input.address)
        self.users.call_clicked.connect(self.input.address)
        self.input.submitted.connect(self._send)

        left = QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.input)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(left)
        self.splitter.addWidget(self.users)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([720, 280])
        self.splitter.setChildrenCollapsible(False)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 4, 0, 0)
        outer.addWidget(self.splitter)

        c = self.client
        c.message.connect(self._on_message)
        c.info.connect(lambda t: self.view.add(Notice("info", utc_hhmm(), t)))
        c.users_changed.connect(self.users.set_users)
        c.joined.connect(lambda u: self._on_join_part("join", u))
        c.left.connect(lambda u: self._on_join_part("part", u))
        c.connected_changed.connect(self._on_connected_changed)
        c.status.connect(self._on_status)
        c.login_failed.connect(self.login_failed)

    # ---- shared settings, applied by the window ---------------------------------------

    def apply(self, *, call: str, words: list[str], show_joins: bool, bg: QColor, font: QFont,
              zoom: int, log_enabled: bool, log_dir: str, compact: bool) -> None:
        self.view.show_joins = show_joins
        self.view.my_call = call.upper()
        self.view.words = [w for w in words if w]
        self.set_zoom(font, zoom)                   # redraws once with the settings above
        self.set_background(bg)
        self.log_enabled = log_enabled
        self.log.folder = ChatLog(log_dir).folder
        self.users.setVisible(not compact)

    def set_zoom(self, font: QFont, zoom: int) -> None:
        """Bigger / Smaller text: the chat, the line you type in and the station list."""
        self.view.set_zoom(font, zoom)
        f = zoomed_font(font, zoom)
        self.input.setFont(f)
        self.users.set_text_font(f)

    def set_background(self, bg: QColor) -> None:
        self.view.set_background(bg)
        self.users.set_colors(bg, self.view.call_color)

    def set_splitter_state(self, state: str) -> None:
        if state:
            self.splitter.restoreState(QByteArray.fromBase64(state.encode("ascii")))

    def splitter_state(self) -> str:
        return bytes(self.splitter.saveState().toBase64()).decode("ascii")

    # ---- connection -----------------------------------------------------------------

    def connect_to(self, host: str, port: int, call: str, password: str) -> None:
        self.client.configure(host, port, call, password, self.room)
        self.client.start()

    def stop(self) -> None:
        self.client.stop()

    @property
    def ready(self) -> bool:
        return self.client.ready

    def _on_status(self, text: str) -> None:
        self.last_status = text
        self.status.emit(text)

    def _on_connected_changed(self, ok: bool) -> None:
        call = self.client.call
        text = f"Connected to the {self.name} room as {call}" if ok else "Disconnected"
        self.view.add(Notice("status", utc_hhmm(), text))
        if not ok:
            self.users.set_users([])
        self.connected_changed.emit(ok)

    # ---- traffic ----------------------------------------------------------------------

    def replay_history(self) -> int:
        """Put the room's recent history (faded) and a divider above the live chat; once,
        when the tab opens. Returns how many messages were replayed."""
        self.history.trim()
        items = self.history.recent()
        if not items:
            return 0
        for _t, m in items:
            self.view.add(Replayed(m))
        last, m = items[-1]
        day = "" if last.date() == now_utc().date() else f"{last:%d %b} "
        when = f"{day}{m.time}Z"                  # the server's stamp, as on the line above
        self.view.add(Notice("divider", "", f"earlier messages, up to {when}"))
        return len(items)

    def _on_message(self, m: ChatMessage) -> None:
        self.view.add(m)
        self.history.append(m)
        if self.log_enabled and not self.log.write_message(m):
            self.log_error.emit(self.log.error)
        mine = self.view.is_for_me(m)
        self.activity.emit(mine)
        if mine:
            self.for_me.emit(m)

    def _on_join_part(self, kind: str, u: User) -> None:
        detail = ", ".join(x for x in (u.name, u.locator) if x)
        self.view.add(Notice(kind, utc_hhmm(), "", u.call, detail))

    def _send(self, text: str) -> None:
        if text.lower().startswith("/chat"):
            self.send_failed.emit("Join and leave rooms with the Room menu")
            return
        if self.client.send(text):
            self.input.clear()
        else:
            self.send_failed.emit(f"Not connected to {self.name}: the message was not sent")
