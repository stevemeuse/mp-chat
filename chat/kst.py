"""The ON4KST chat's telnet protocol: line parsing and the client connection.

ON4KST is a plain text service (www.on4kst.org port 23000). A session goes:

    This telnet access is reserved to HAM only
    Login:                    -> callsign
    Password:                 -> password
    ...room menu...
    Your choice           :   -> room number (ROOMS)
    1234Z N1JFU 144/432 MHz chat>        the prompt: the room is ready

after which chat lines arrive as ``HHMMZ CALL Name> text`` (time in UTC). Anything typed
is sent as a line: plain text goes to the room, ``/cq CALL text`` addresses one station
(the room shows it as ``(CALL) text``), and other ``/`` commands are answered with some
lines and, usually, a fresh prompt. ``/sh us`` lists the room's users, one per line:
``CALL LOCATOR name and comment``, with the call in brackets when the user is away.
Names and messages may hold HTML character codes (``&#9749;``, ``&amp;``), decoded here.

The parsing functions are pure, for tests; ``KstClient`` is the event-driven QTcpSocket
client the MP style asks for: one command in flight, a timeout per command, and a
reconnect timer. No widgets here.
"""

from __future__ import annotations

import html
import re
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtNetwork import QAbstractSocket, QTcpSocket

from . import DEFAULT_KST_HOST, DEFAULT_KST_PORT

# The rooms in the order of the server's menu: the number is what is sent at "Your choice".
ROOMS = [
    (1, "50/70 MHz"),
    (2, "144/432 MHz"),
    (3, "Microwave"),
    (4, "EME/JT65"),
    (5, "Low Band (160-80m)"),
    (6, "50 MHz IARU Region 3"),
    (7, "50 MHz IARU Region 2"),
    (8, "144/432 MHz IARU R 2"),
    (9, "144/432 MHz IARU R 3"),
    (10, "kHz (2000-630m)"),
    (11, "Warc (30,17,12m)"),
    (12, "28 MHz"),
    (13, "40 MHz"),
]
ROOM_NAMES = dict(ROOMS)

USERS_REFRESH_S = 60          # how often the user list is asked for; also keeps the link alive
COMMAND_TIMEOUT_S = 20        # a command whose prompt never comes is given up after this
RECONNECT_DELAYS_S = (5, 10, 30, 60, 120)   # back off, so a server outage isn't hammered
LOGIN_PROMPTS = ("Login:", "Password:", "Your choice")

_CHAT_RE = re.compile(r"^(\d{4})Z ([^\s>]+)(?: ([^>]*?))?\s*>(.*)$")
_PROMPT_RE = re.compile(r"^(\d{4})Z (\S+) ([^>]+?) chat>(.*)$")
_ADDRESSED_RE = re.compile(r"^\s*\(([^\s()]+)\)\s*(.*)$")
_CALL_RE = re.compile(r"^(?=.*\d)(?=.*[A-Z])[A-Z0-9/\-]{3,}$")
_TIME_RE = re.compile(r"^\d{4}Z$")
_LOCATOR_RE = re.compile(r"^[A-R]{2}\d{2}(?:[A-X]{2})?$", re.IGNORECASE)


# ---- parsed data -------------------------------------------------------------------

@dataclass(frozen=True)
class ChatMessage:
    time: str                 # "HHMM" UTC, as the server stamped it
    call: str                 # sender's callsign, upper case
    name: str                 # sender's name as the server shows it (may be "")
    text: str                 # the message, without any "(CALL)" address
    to: str = ""              # the addressed station for "(CALL) text" (/cq) messages

    def mentions(self, call: str) -> bool:
        """True when ``call`` appears as a word in the text (any case)."""
        return bool(call) and re.search(rf"(?<![A-Z0-9/]){re.escape(call)}(?![A-Z0-9/])",
                                        self.text, re.IGNORECASE) is not None


@dataclass(frozen=True)
class User:
    call: str                 # upper case, without the away brackets
    locator: str = ""         # Maidenhead locator, "" when the user has none
    name: str = ""            # name and station comment, free text
    away: bool = False        # the server shows the call in brackets


def utc_hhmm() -> str:
    return datetime.now(timezone.utc).strftime("%H%M")


def parse_chat_line(line: str) -> ChatMessage | None:
    """A room message ``HHMMZ CALL Name> text``, or None for anything else."""
    m = _CHAT_RE.match(line)
    if not m:
        return None
    time, call = m.group(1), m.group(2).upper()
    name, text = html.unescape((m.group(3) or "").strip()), html.unescape(m.group(4))
    text = text[1:] if text.startswith(" ") else text
    to = ""
    a = _ADDRESSED_RE.match(text)
    if a and _CALL_RE.match(a.group(1).upper()):
        to, text = a.group(1).upper(), a.group(2)
    return ChatMessage(time, call, name, text.rstrip(), to)


def parse_prompt(line: str, call: str) -> str | None:
    """For the room prompt ``HHMMZ CALL Room chat>`` (``call`` is our own), whatever follows
    it on the same line ("" usually); None when the line isn't our prompt."""
    m = _PROMPT_RE.match(line)
    if not m or m.group(2).upper() != call.upper():
        return None
    return m.group(4).strip()


def parse_user_line(line: str) -> User | None:
    """One line of ``/sh us`` output, or None for headers and anything else."""
    parts = line.strip().split(None, 2)
    if not parts:
        return None
    raw = parts[0]
    away = raw.startswith("(") and raw.endswith(")")
    call = raw.strip("()").upper()
    if not _CALL_RE.match(call) or _TIME_RE.match(call):     # "1635Z": a prompt or chat line
        return None
    rest = parts[1:]
    locator = ""
    if rest and _LOCATOR_RE.match(rest[0]):
        locator = rest[0][:2].upper() + rest[0][2:4] + rest[0][4:].lower()
        rest = rest[1:]
    else:
        rest = [" ".join(rest)] if rest else []
    name = html.unescape(" ".join(rest).strip())       # names carry HTML codes: "Justin &#9749;"
    return User(call, locator, name, away)


def parse_user_list(lines: list[str]) -> list[User]:
    out: dict[str, User] = {}
    for line in lines:
        u = parse_user_line(line)
        if u:
            out[u.call] = u
    return list(out.values())


def decode(data: bytes) -> str:
    """The server mostly sends Latin-1; take UTF-8 where it is valid."""
    data = data.replace(b"\0", b"")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def encode(text: str) -> bytes:
    return text.encode("latin-1", errors="replace") + b"\r\n"


# ---- the connection ------------------------------------------------------------------

class KstClient(QObject):
    """One logged-in session in one room.

    Signals carry parsed data; the window decides what to show. ``line_io`` gives every
    line in ("<" received, ">" sent) for a protocol log, with the password masked."""

    message = pyqtSignal(object)               # ChatMessage
    info = pyqtSignal(str)                     # server text that isn't a chat message
    users_changed = pyqtSignal(list)           # [User], the whole list
    joined = pyqtSignal(object)                # User, seen on a refresh of the list
    left = pyqtSignal(object)                  # User
    connected_changed = pyqtSignal(bool)       # True once in the room
    status = pyqtSignal(str)                   # what the connection is doing, for the status bar
    login_failed = pyqtSignal(str)             # wrong call or password: no automatic retry
    line_io = pyqtSignal(str, str)

    # login states
    OFFLINE, CONNECTING, LOGIN, READY = range(4)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.host = DEFAULT_KST_HOST
        self.port = DEFAULT_KST_PORT
        self.call = ""
        self.password = ""
        self.room = 1
        self.state = self.OFFLINE
        self.users: dict[str, User] | None = None
        self._buf = ""
        self._queue: deque[tuple[str, str]] = deque()
        self._inflight: str | None = None     # "login" | "users": waiting for the prompt
        self._collected: list[str] = []
        self._wanted = False                  # should be connected (reconnect after a drop)
        self._last_login_line = ""            # shown if the login stalls
        self._attempt = 0

        self.sock = QTcpSocket(self)
        self.sock.connected.connect(self._on_connected)
        self.sock.readyRead.connect(self._on_ready_read)
        self.sock.disconnected.connect(self._on_disconnected)
        self.sock.errorOccurred.connect(self._on_error)

        self._retry = QTimer(self, singleShot=True)
        self._retry.timeout.connect(self._connect)
        self._timeout = QTimer(self, singleShot=True)
        self._timeout.timeout.connect(self._on_command_timeout)
        self._refresh = QTimer(self)
        self._refresh.timeout.connect(self.request_users)

    # ---- public --------------------------------------------------------------------

    def configure(self, host: str, port: int, call: str, password: str, room: int) -> None:
        self.host, self.port = host, port
        self.call, self.password, self.room = call.strip().upper(), password, room

    @property
    def ready(self) -> bool:
        return self.state == self.READY

    def start(self) -> None:
        """Connect (again), dropping any current session."""
        self._wanted = True
        self._attempt = 0
        self._drop()
        self._connect()

    def stop(self) -> None:
        self._wanted = False
        self._retry.stop()
        self._drop()
        self.status.emit("Disconnected")

    def send(self, text: str) -> bool:
        """Send what the user typed: a room message or a ``/`` command. False if offline."""
        text = text.strip()
        if not text or not self.ready:
            return False
        # Typed lines never wait for a prompt: not every command is known to send one,
        # and a missing prompt must not hold back the next message.
        self._command("send", text)
        return True

    def request_users(self) -> None:
        if self.ready and self._inflight != "users" and all(k != "users" for k, _ in self._queue):
            self._command("users", "/sh us")

    # ---- connection ------------------------------------------------------------------

    def _connect(self) -> None:
        if not self.call or not self.password:
            self.status.emit("No callsign or password: see Main > Setup")
            return
        self._set_state(self.CONNECTING)
        self.status.emit(f"Connecting to {self.host}:{self.port}…")
        self.sock.connectToHost(self.host, self.port)

    def _drop(self) -> None:
        was_ready = self.ready
        self._timeout.stop()
        self._refresh.stop()
        self._queue.clear()
        self._inflight = None
        self._collected = []
        self._buf = ""
        self.users = None
        self.state = self.OFFLINE
        if self.sock.state() != QAbstractSocket.SocketState.UnconnectedState:
            self.sock.blockSignals(True)
            self.sock.abort()
            self.sock.blockSignals(False)
        if was_ready:
            self.connected_changed.emit(False)

    def _schedule_retry(self) -> None:
        if not self._wanted:
            return
        delay = RECONNECT_DELAYS_S[min(self._attempt, len(RECONNECT_DELAYS_S) - 1)]
        self._attempt += 1
        self.status.emit(f"Reconnecting in {delay} s")
        self._retry.start(delay * 1000)

    def _set_state(self, state: int) -> None:
        was_ready = self.ready
        self.state = state
        if was_ready != self.ready:
            self.connected_changed.emit(self.ready)

    def _on_connected(self) -> None:
        self.state = self.LOGIN
        self._last_login_line = ""
        self.status.emit("Logging in…")
        self._timeout.start(COMMAND_TIMEOUT_S * 1000)     # the whole dialogue, up to the room menu

    def _on_disconnected(self) -> None:
        self._drop()
        self.status.emit("The server closed the connection")
        self._schedule_retry()

    def _on_error(self, _err) -> None:
        if self.sock.error() == QAbstractSocket.SocketError.RemoteHostClosedError:
            return                                   # disconnected() handles it
        text = self.sock.errorString()
        self._drop()
        self.status.emit(f"Connection failed: {text}")
        self._schedule_retry()

    # ---- sending ---------------------------------------------------------------------

    def _write(self, text: str, mask: bool = False) -> None:
        self.line_io.emit(">", "********" if mask else text)
        self.sock.write(encode(text))

    def _command(self, kind: str, text: str) -> None:
        self._queue.append((kind, text))
        self._next()

    def _next(self) -> None:
        # Only the user list waits for its prompt (its lines are collected until then).
        while self._queue and self._inflight is None:
            kind, text = self._queue.popleft()
            self._write(text)
            if kind == "users":
                self._inflight = kind
                self._collected = []
                self._timeout.start(COMMAND_TIMEOUT_S * 1000)

    def _on_command_timeout(self) -> None:
        if self.state == self.LOGIN and self._inflight != "login":
            last = self._last_login_line
            self._drop()
            self.status.emit("The login didn't finish" + (f": {last}" if last else ""))
            self._schedule_retry()
            return
        self._finish_command()

    def _finish_command(self) -> None:
        kind, lines = self._inflight, self._collected
        self._timeout.stop()
        self._inflight = None
        self._collected = []
        if kind == "login":
            self._attempt = 0
            self._set_state(self.READY)
            self.status.emit(f"In the {ROOM_NAMES.get(self.room, 'chat')} room")
            self._refresh.start(USERS_REFRESH_S * 1000)
            self.request_users()
        elif kind == "users":
            self._set_users(parse_user_list(lines))
        self._next()

    # ---- receiving -------------------------------------------------------------------

    def _on_ready_read(self) -> None:
        self.feed(decode(bytes(self.sock.readAll())))

    def feed(self, text: str) -> None:
        """Handle received text (public so tests can drive the parser directly)."""
        self._buf += text.replace("\r", "")
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            self._line(line.rstrip())
        # Prompts may arrive without a line end: act on them as soon as they're complete.
        rest = self._buf.strip()
        if rest and (self.state == self.LOGIN and rest.startswith(LOGIN_PROMPTS)
                     or self.call and parse_prompt(rest, self.call) is not None):
            self._buf = ""
            self._line(rest)

    def _line(self, line: str) -> None:
        if not line.strip():
            return
        self.line_io.emit("<", line)
        if self.state == self.LOGIN and self._inflight != "login":
            # The banner and the room menu: answered here, not shown (line_io has them).
            self._login_line(line)
            return
        tail = parse_prompt(line, self.call) if self.call else None
        if tail is not None:
            if self._inflight:
                self._finish_command()
            if tail:
                self._line(tail)
            return
        msg = parse_chat_line(line)
        if msg:
            self.message.emit(msg)
            return
        if self._inflight == "users":
            self._collected.append(line)
        elif self._inflight == "login":
            self._collected.append(line)
            self.info.emit(line)
        else:
            self.info.emit(line)

    def _login_line(self, line: str) -> None:
        """Answer the login dialogue; other lines before the room prompt are ignored."""
        s = line.strip()
        self._last_login_line = s
        if s.startswith("Login:"):
            self._write(self.call)
        elif s.startswith("Password:"):
            self._write(self.password, mask=True)
        elif s.startswith("Your choice"):
            self._inflight = "login"
            self._collected = []
            self._write(str(self.room))
            self._timeout.start(COMMAND_TIMEOUT_S * 1000)
        elif s.startswith("Unknown user") or s.startswith("Wrong password"):
            self._wanted = False
            self._drop()
            self.status.emit(s)
            self.login_failed.emit(s)

    def _set_users(self, users: list[User]) -> None:
        new = {u.call: u for u in users}
        old = self.users
        self.users = new
        if old is not None:
            for call in new.keys() - old.keys():
                self.joined.emit(new[call])
            for call in old.keys() - new.keys():
                self.left.emit(old[call])
        self.users_changed.emit(users)
