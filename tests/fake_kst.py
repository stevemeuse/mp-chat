"""A pretend ON4KST server on 127.0.0.1, speaking the telnet dialogue kst.py expects:
login, password, room menu, then chat lines, prompts and the /sh us list. Each connection
is its own session (MP Chat opens one per room)."""

from __future__ import annotations

from PyQt6.QtCore import QCoreApplication, QElapsedTimer, QObject
from PyQt6.QtNetwork import QHostAddress, QTcpServer, QTcpSocket

from chat.kst import ROOM_NAMES

ROOM_MENU = ["Chat room selection:"] + [f"{n} : {name}" for n, name in ROOM_NAMES.items()]


class Session(QObject):
    def __init__(self, server: FakeKst, conn: QTcpSocket):
        super().__init__(server)
        self.server = server
        self.conn = conn
        self.call = ""
        self.room = ""
        self.step = "login"
        self.buf = b""
        conn.readyRead.connect(self._read)
        self.say("This telnet access is reserved to HAM only", "Your IP address is 127.0.0.1", "Login:")

    def say(self, *lines: str) -> None:
        for line in lines:
            self.conn.write(line.encode("latin-1") + b"\r\n")
        self.conn.flush()

    def prompt(self) -> None:
        self.say(f"1234Z {self.call} {ROOM_NAMES.get(int(self.room or 0), 'x')} chat>")

    def _read(self) -> None:
        self.buf += bytes(self.conn.readAll())
        while b"\r\n" in self.buf:
            raw, self.buf = self.buf.split(b"\r\n", 1)
            self._line(raw.decode("latin-1"))

    def _line(self, line: str) -> None:
        self.server.received.append(line)
        if self.step == "login":
            self.call = line.upper()
            self.step = "password"
            self.say("Password:")
        elif self.step == "password":
            if line != self.server.password:
                self.say("Wrong password!")
                self.conn.disconnectFromHost()
                return
            self.step = "room"
            self.say(*ROOM_MENU)
            self.say("Your choice           :")
        elif self.step == "room":
            self.room = line
            self.server.rooms.append(line)
            self.step = "chat"
            self.say(f"Welcome to the {ROOM_NAMES.get(int(line), '?')} chat")
            self.prompt()
        elif line.lower().startswith("/sh us"):
            self.say(*self.server.users)
            self.prompt()
        elif line.lower().startswith("/cq "):
            _cmd, to, text = line.split(" ", 2)
            self.say(f"1235Z {self.call} Steve> ({to.upper()}) {text}")
        elif line.startswith("/"):
            self.say(f"Unknown command {line}")
            self.prompt()
        else:
            self.say(f"1235Z {self.call} Steve> {line}")


class FakeKst(QTcpServer):
    def __init__(self, password: str = "secret", users: list[str] | None = None):
        super().__init__()
        self.password = password
        self.users = users if users is not None else ["DL1ABC JO31AB Peter 2m 500W",
                                                      "(G4XYZ) IO91 John"]
        self.received: list[str] = []
        self.rooms: list[str] = []            # room numbers chosen, one per login
        self.sessions: list[Session] = []
        self.newConnection.connect(self._accept)
        self.listen(QHostAddress.SpecialAddress.LocalHost, 0)

    @property
    def port(self) -> int:
        return self.serverPort()

    @property
    def conn(self) -> QTcpSocket:
        """The latest connection."""
        return self.sessions[-1].conn

    @property
    def room(self) -> str:
        return self.rooms[-1] if self.rooms else ""

    def session(self, room: int) -> Session:
        return next(s for s in self.sessions if s.room == str(room))

    def say(self, *lines: str, room: int | None = None) -> None:
        """Send lines to one room's session, or to the latest one."""
        (self.session(room) if room is not None else self.sessions[-1]).say(*lines)

    def _accept(self) -> None:
        self.sessions.append(Session(self, self.nextPendingConnection()))


def wait_for(cond, ms: int = 3000) -> bool:
    """Run the event loop until cond() is true or ms pass."""
    t = QElapsedTimer()
    t.start()
    while not cond():
        if t.elapsed() > ms:
            return False
        QCoreApplication.processEvents()
    return True
