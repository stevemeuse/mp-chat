#!/usr/bin/env python3
"""Make the README screenshots (images/) in the Dark theme, offscreen: nothing opens on
the desktop. The window logs in to the fake ON4KST server from the tests (on a free local
port), which then sends some demo chat, so the real server is never touched.

    python3 tools/screenshots.py [OUTDIR]       # default: images/  (also: make screenshots)
"""

import os
import sys
from datetime import datetime, timedelta, timezone
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="mp-shots-")   # not the real settings
os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(prefix="mp-shots-data-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication  # noqa: E402

from chat import app as app_mod  # noqa: E402
from chat import credentials  # noqa: E402
from chat.app import MainWindow  # noqa: E402
from chat.history import History  # noqa: E402
from chat.kst import ChatMessage  # noqa: E402
from chat.settings import Settings  # noqa: E402
from chat.theme import ThemeManager  # noqa: E402

credentials.keyring = None              # the demo password stays in memory

from tests.fake_kst import FakeKst, wait_for  # noqa: E402

USERS = ["DL1ABC     JO31AB Peter 2m 500W", "(G4XYZ)    IO91   John", "OK1XYZ     JN79fx Pavel",
         "N1JFU      FN42ka Steve", "PA3ZZZ     JO22   Rob 4x17el", "SM5AAA     JO89   Lars EME",
         "F6ZZZ      JN18   Jean", "I2XYZ      JN45   Marco", "SP9AAA     KO00   Adam",
         "OH2AAA     KP20   Timo", "W1ZZZ      FN42   Ann", "VE1AAA     FN74   Bob"]
CHAT = [
    "1402Z PA3ZZZ Rob> GE all, good Es opening to the south this morning",
    "1403Z OK1XYZ Pavel> (DL1ABC) pse sked 144.360 at 1415?",
    "1403Z DL1ABC Peter> (OK1XYZ) ok, 144.360 at 1415, I call first",
    "1405Z SM5AAA Lars> moon rise here 1630, QRV 144.110 JT65 tonight",
    "1406Z DL1ABC Peter> (N1JFU) hi Steve, try MS on 144.370? I'm beaming W",
    "1407Z N1JFU Steve> (DL1ABC) sure, 15 s periods, you first",
    "1408Z F6ZZZ Jean> any FN42 station hearing me? https://www.on4kst.com",
    "1409Z I2XYZ Marco> QRV 432.200 CW, beam N",
    "1410Z W1ZZZ Ann> N1JFU you're 559 here on 144.200",
    "1411Z SP9AAA Adam> tnx all, QRT for now 73",
]

EME_CHAT = [
    "1404Z SM5AAA Lars> QRV 144.110 JT65B, moon 22 deg here",
    "1406Z OH2AAA Timo> (N1JFU) Steve, sked 432.050 at 1700?",
]


def shoot(w: MainWindow, out: Path, name: str) -> None:
    for _ in range(20):
        QApplication.processEvents()
    w.grab().save(str(out / f"{name}.png"))
    print(f"wrote {out / name}.png")


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "images"
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    theme = ThemeManager(app)
    theme.set_mode("dark")
    server = FakeKst(users=USERS)
    app_mod.PASSWORDS.set_password(app_mod.KEYRING_SERVICE, "N1JFU", "secret")
    app_mod.STAGGER_MS = 100
    earlier = History(2)
    # display times before the demo's live chat (1402Z on); stored times are real, recent ones
    for minutes, hhmm, line in ((95, "1131", "OK1XYZ Pavel> GM, any skeds for this evening?"),
                                (80, "1146", "PA3ZZZ Rob> QRV from 1400Z, 144.300 beaming S"),
                                (70, "1156", "DL1ABC Peter> (N1JFU) 73 Steve, tnx for the QSO this morning")):
        call, rest = line.split(" ", 1)
        name, text = rest.split("> ", 1)
        t = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        to, text = (text[1:].split(") ", 1)) if text.startswith("(") else ("", text)
        earlier.append(ChatMessage(hhmm, call, name, text, to), t)
    s = Settings(callsign="N1JFU", host="127.0.0.1", port=server.port, rooms="2,4,3", current_room=2,
                 show_joins=True, replay_history=True)
    w = MainWindow(s, theme)
    w.resize(1000, 600)
    w.show()
    w.start()
    if not wait_for(lambda: all(t.ready and t.users.users for t in w.room_tabs()), 8000):
        print("the demo server didn't answer", file=sys.stderr)
        return 1
    server.say(*CHAT, room=2)
    server.say(*EME_CHAT, room=4)
    tab = w.current_tab()
    wait_for(lambda: tab.view.toPlainText().count("\n") >= len(CHAT), 3000)
    wait_for(lambda: w.tab_for(4).unread >= len(EME_CHAT), 3000)
    tab.input.setText("/cq W1ZZZ tnx Ann, 599 here")
    shoot(w, out, "full")
    w.set_layout("compact")
    w.resize(560, 360)
    shoot(w, out, "compact")
    w.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
