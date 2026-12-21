"""MP Chat main window: one tab per chat room, the menus, and main()."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import TextIO

from PyQt6.QtCore import QByteArray, QEvent, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import (QAction, QActionGroup, QColor, QDesktopServices, QIcon, QKeySequence,
                         QPainter, QPalette, QPixmap)
from PyQt6.QtWidgets import (QApplication, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu,
                             QMessageBox, QPushButton, QStackedWidget, QTabBar, QTabWidget,
                             QToolButton, QVBoxLayout, QWidget)

from . import __author__, __url__, __version__, colors, credentials
from .credentials import Credentials
from .chatlog import ChatLog
from .helpmenu import show_about, show_user_guide
from .kst import ROOM_NAMES, ROOMS, ChatMessage
from .notify import notify
from .room import RoomTab
from .settings import Settings
from .settings_base import with_profile
from .setup_dialog import SetupDialog
from .style import BAD_COLOR, BG_COLOR, DIM_TEXT, GOOD_COLOR, REFLECTED_COLOR, WARN_COLOR
from .theme import THEMES, ThemeManager
from .updates import Updates
from .widgets import TabCloseButton

APP_NAME = "MP Chat"
ROOT = Path(__file__).resolve().parent.parent
KEYRING_SERVICE = "on4kst"              # keyring entry "mp-chat/on4kst", one per callsign
PASSWORDS = Credentials("mp-chat")
KST_WEB = "http://www.on4kst.com/chat/start.php"
OK_COLOR = GOOD_COLOR.name()
ERR_COLOR = BAD_COLOR.name()
PART_COLOR = WARN_COLOR.name()          # connection label when only some rooms are connected
FOR_ME_COLOR = WARN_COLOR               # tab dot: a message to you or mentioning you
ACTIVITY_COLOR = REFLECTED_COLOR        # tab name: new messages (the palette's "second reading")
ACTIVITY_MUTE = 0.15                    # how far that colour is muted towards the tab bar
ACTIVITY_CONTRAST = 6.0                 # at least this against the tab bar (a deeper teal on light)
QUIET_TAB_DIM = 0.45                    # how far a quiet tab's name fades towards the background

LAYOUTS = [("full", "&Full", "Ctrl+Shift+1"), ("compact", "&Compact", "Ctrl+Shift+2")]
DEFAULT_SIZES = {"full": QSize(1000, 640), "compact": QSize(560, 360)}
ZOOM_RANGE = (-5, 10)
STAGGER_MS = 1500           # between logins when several rooms connect at once, to be gentle on the server


def dot_icon(color: QColor, size: int = 10) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, theme: ThemeManager | None = None,
                 protocol_log: TextIO | None = None):
        super().__init__()
        self.settings = settings
        self.theme = theme
        self.updates = Updates(self, lambda: self.settings, APP_NAME, __version__, __url__)
        self.protocol_log = protocol_log
        self.conn_override: tuple | None = None      # (saved, this run) when --host/--port given
        self._layout: str | None = None
        self._password = ""
        self._login_box_open = False

        self._build_ui()
        self._build_menus()
        self._apply_settings()
        for n in settings.room_list():
            self.join_room(n, connect=False, focus=False)
        self._select_room(settings.current_room)
        if theme is not None:
            theme.changed.connect(lambda _dark: (self._apply_background(), self._refresh_tab_labels()))

    # ---- building --------------------------------------------------------------------

    def _build_ui(self) -> None:
        self.tabs = QTabWidget()
        # Keep one Python wrapper for the tab bar Qt made: buttons parented to a temporary
        # wrapper lose their Python half (and their paintEvent) when it is collected.
        self.tab_bar = self.tabs.tabBar()
        # Our own quiet × (widgets.TabCloseButton) instead of the style's stock icon.
        self.tabs.setTabsClosable(False)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tab_bar.installEventFilter(self)          # middle-click leaves a room
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.tab_bar.tabMoved.connect(lambda *_a: self._save_rooms())
        self.tabs.tabBarDoubleClicked.connect(lambda i: i < 0 and self.show_join_menu())
        self.tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tab_bar.customContextMenuRequested.connect(self._tab_menu)

        # The ways to join a room: the + at the end of the tab bar, Ctrl+T, the Room menu,
        # and (with no room open) a button in the middle of the window.
        self.join_button = QToolButton()
        self.join_button.setText("+ Join a room")
        self.join_button.setToolTip("Join another chat room in a new tab (Ctrl+T)")
        self.join_button.setAutoRaise(True)
        self.join_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        f = self.join_button.font()
        f.setBold(True)
        self.join_button.setFont(f)
        self.join_button.clicked.connect(lambda: self.show_join_menu(self.join_button))
        self.tabs.setCornerWidget(self.join_button, Qt.Corner.TopRightCorner)

        self.empty = QWidget()
        hint = QLabel("You're not in any chat room.")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_button = QPushButton("Join a room…")
        self.empty_button.clicked.connect(lambda: self.show_join_menu(self.empty_button))
        el = QVBoxLayout(self.empty)
        el.addStretch(1)
        el.addWidget(hint)
        el.addWidget(self.empty_button, 0, Qt.AlignmentFlag.AlignHCenter)
        el.addStretch(1)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.tabs)

        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(6, 4, 6, 4)
        outer.addWidget(self.stack)
        self.setCentralWidget(central)

        sb = self.statusBar()
        sb.setStyleSheet(f"QStatusBar {{ background: {BG_COLOR.name()}; color: {DIM_TEXT.name()}; }}"
                         " QStatusBar::item { border: none; }")
        self.msg_label = QLabel()
        self.msg_label.setStyleSheet(f"color: {DIM_TEXT.name()};")
        sb.addWidget(self.msg_label, 1)
        self.log_label = QLabel()
        self.room_label = QLabel()
        self.conn_label = QLabel()
        for lab in (self.log_label, self.room_label, self.conn_label):
            lab.setStyleSheet(f"color: {DIM_TEXT.name()}; padding: 0 6px;")
            sb.addPermanentWidget(lab)

    def _build_menus(self) -> None:
        mb = self.menuBar()
        m = mb.addMenu("&Main")
        a = m.addAction("&Setup…", self.open_setup)
        a.setShortcut(QKeySequence("Ctrl+,"))
        a = m.addAction("&Reconnect", self.reconnect)
        a.setShortcut(QKeySequence("Ctrl+Shift+R"))
        m.addSeparator()
        self.act_log = QAction("&Log the chat", self, checkable=True)
        self.act_log.setShortcut(QKeySequence("Ctrl+R"))
        self.act_log.toggled.connect(self.set_logging)
        m.addAction(self.act_log)
        m.addAction("Open the log &folder", self.open_log_folder)
        a = m.addAction("&Clear the chat", self.clear_chat)
        a.setShortcut(QKeySequence("Ctrl+L"))
        m.addSeparator()
        a = m.addAction("&Quit", self.close)
        a.setShortcut(QKeySequence.StandardKey.Quit)

        r = mb.addMenu("&Room")
        a = r.addAction("&Join a room…", self.show_join_menu)
        a.setShortcut(QKeySequence("Ctrl+T"))
        r.addSeparator()
        self.room_actions: dict[int, QAction] = {}
        for n, name in ROOMS:
            a = QAction(name, self, checkable=True)
            a.toggled.connect(lambda on, k=n: self.join_room(k) if on else self.leave_room(k))
            r.addAction(a)
            self.room_actions[n] = a
        r.addSeparator()
        a = r.addAction("L&eave this room", self.leave_current)
        a.setShortcut(QKeySequence("Ctrl+W"))
        a = r.addAction("&Next room", lambda: self._step_tab(1))
        a.setShortcut(QKeySequence("Ctrl+PgDown"))
        a = r.addAction("&Previous room", lambda: self._step_tab(-1))
        a.setShortcut(QKeySequence("Ctrl+PgUp"))
        a = r.addAction("Refresh the &user list", self.refresh_users)
        a.setShortcut(QKeySequence("Ctrl+U"))
        # Ctrl+1…9 bring tab 1…9 to the front (the style guide's "main views" keys).
        for i in range(1, 10):
            a = QAction(self)
            a.setShortcut(QKeySequence(f"Ctrl+{i}"))
            a.triggered.connect(lambda _=False, k=i - 1: self.tabs.setCurrentIndex(k))
            self.addAction(a)

        w = mb.addMenu("&View")
        lg = QActionGroup(self)
        self.layout_actions: dict[str, QAction] = {}
        for key, label, sc in LAYOUTS:
            a = QAction(label, self, checkable=True)
            a.setShortcut(QKeySequence(sc))
            a.triggered.connect(lambda _=False, k=key: self.set_layout(k))
            lg.addAction(a)
            w.addAction(a)
            self.layout_actions[key] = a
        w.addSeparator()
        self.act_joins = QAction("Show logins and logouts", self, checkable=True)
        self.act_joins.setShortcut(QKeySequence("Ctrl+J"))
        self.act_joins.toggled.connect(self.set_show_joins)
        w.addAction(self.act_joins)
        b = w.addMenu("&Background")
        bg = QActionGroup(self)
        self.bg_actions: dict[str, QAction] = {}
        for key, label, _value in colors.BACKGROUNDS:
            a = QAction(label, self, checkable=True)
            a.triggered.connect(lambda _=False, k=key: self.set_background(k))
            bg.addAction(a)
            b.addAction(a)
            self.bg_actions[key] = a
        a = w.addAction("&Bigger text", lambda: self.zoom(1))
        a.setShortcuts([QKeySequence("Ctrl+="), QKeySequence("Ctrl++")])
        a = w.addAction("&Smaller text", lambda: self.zoom(-1))
        a.setShortcut(QKeySequence("Ctrl+-"))
        a = w.addAction("&Normal text size", lambda: self.zoom(0, reset=True))
        a.setShortcut(QKeySequence("Ctrl+0"))
        w.addSeparator()
        self.act_top = QAction("Always on &top", self, checkable=True)
        self.act_top.toggled.connect(self.set_on_top)
        w.addAction(self.act_top)
        w.addSeparator()
        t = w.addMenu("T&heme")
        tg = QActionGroup(self)
        self.theme_actions: dict[str, QAction] = {}
        for key, label in THEMES:
            a = QAction(label, self, checkable=True)
            a.triggered.connect(lambda _=False, k=key: self.set_theme(k))
            tg.addAction(a)
            t.addAction(a)
            self.theme_actions[key] = a

        h = mb.addMenu("&Help")
        a = h.addAction("&User guide", self.show_help)
        a.setShortcut(QKeySequence.StandardKey.HelpContents)
        h.addAction("ON4KST chat (&web)", lambda: QDesktopServices.openUrl(QUrl(KST_WEB)))
        h.addSeparator()
        h.addAction("Check for &updates…", self.updates.check_now)
        h.addAction(f"&About {APP_NAME}", self.about)

    def _context_menu(self, tab: RoomTab, pos) -> None:
        m = QMenu(self)
        a = m.addAction("&Copy", tab.view.copy)
        a.setEnabled(tab.view.textCursor().hasSelection())
        m.addAction("Select &all", tab.view.selectAll)
        m.addSeparator()
        m.addAction(f"L&eave {tab.name}", lambda: self.leave_room(tab.room))
        m.addSeparator()
        for key, _label, _sc in LAYOUTS:
            m.addAction(self.layout_actions[key])
        m.addAction(self.act_top)
        m.addSeparator()
        m.addAction("&Setup…", self.open_setup)
        m.exec(tab.view.mapToGlobal(pos))

    def join_menu(self) -> QMenu:
        """The rooms not yet open, to join one; open ones are listed greyed and ticked."""
        m = QMenu(self)
        open_rooms = {t.room for t in self.room_tabs()}
        for n, name in ROOMS:
            a = m.addAction(name, lambda k=n: self.join_room(k))
            if n in open_rooms:
                a.setCheckable(True)
                a.setChecked(True)
                a.setEnabled(False)
        return m

    def show_join_menu(self, under: QWidget | None = None) -> None:
        """Pop up the join menu below ``under``, or below the + button (Ctrl+T)."""
        if under is None:
            under = self.join_button if self.stack.currentWidget() is self.tabs else self.empty_button
        m = self.join_menu()
        m.exec(under.mapToGlobal(under.rect().bottomLeft()))

    def _tab_menu(self, pos) -> None:
        i = self.tab_bar.tabAt(pos)
        if i < 0:
            return
        tab = self.tabs.widget(i)
        m = QMenu(self)
        m.addAction(f"L&eave {tab.name}", lambda: self.leave_room(tab.room))
        m.addSeparator()
        join = self.join_menu()
        join.setTitle("&Join a room")
        m.addMenu(join)
        m.exec(self.tab_bar.mapToGlobal(pos))

    # ---- settings ---------------------------------------------------------------------

    def _apply_settings(self) -> None:
        s = self.settings
        for a in (self.act_top, self.act_joins, self.act_log):
            a.blockSignals(True)
        self.act_top.setChecked(s.always_on_top)
        self.act_joins.setChecked(s.show_joins)
        self.act_log.setChecked(s.log_enabled)
        for a in (self.act_top, self.act_joins, self.act_log):
            a.blockSignals(False)
        if s.background in self.bg_actions:
            self.bg_actions[s.background].setChecked(True)
        if s.theme in self.theme_actions:
            self.theme_actions[s.theme].setChecked(True)
        self.set_layout(s.layout)
        for tab in self.room_tabs():
            self._apply_to(tab)
        self._update_log_label()
        self._update_title()

    def _apply_to(self, tab: RoomTab) -> None:
        s = self.settings
        tab.apply(call=s.callsign, words=s.highlight_list(), show_joins=s.show_joins,
                  bg=self._background(), font=QApplication.font(), zoom=s.zoom,
                  log_enabled=s.log_enabled, log_dir=s.log_dir, compact=self._layout == "compact")

    def _background(self) -> QColor:
        base = QApplication.palette().color(QPalette.ColorRole.Base)
        return colors.background_color(self.settings.background, base)

    def _apply_background(self) -> None:
        bg = self._background()
        for tab in self.room_tabs():
            tab.set_background(bg)

    # ---- rooms -------------------------------------------------------------------------

    def room_tabs(self) -> list[RoomTab]:
        return [self.tabs.widget(i) for i in range(self.tabs.count())]

    def tab_for(self, room: int) -> RoomTab | None:
        return next((t for t in self.room_tabs() if t.room == room), None)

    def current_tab(self) -> RoomTab | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, RoomTab) else None

    def join_room(self, room: int, connect: bool = True, focus: bool = True) -> RoomTab | None:
        """Open a tab for ``room`` (or bring its tab forward) and log in to it."""
        if room not in ROOM_NAMES:
            return None
        tab = self.tab_for(room)
        if tab is None:
            tab = RoomTab(room)
            self._apply_to(tab)
            tab.set_splitter_state(self.settings.splitter_state)
            tab.splitter.splitterMoved.connect(lambda *_a, t=tab: self._sync_splitters(t))
            tab.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            tab.view.customContextMenuRequested.connect(lambda pos, t=tab: self._context_menu(t, pos))
            tab.activity.connect(lambda mine, t=tab: self._on_activity(t, mine))
            tab.for_me.connect(lambda m, t=tab: self._on_for_me(t, m))
            tab.status.connect(lambda text, t=tab: self._on_tab_status(t, text))
            tab.connected_changed.connect(lambda _ok: self._update_conn_label())
            tab.login_failed.connect(self._on_login_failed)
            tab.send_failed.connect(lambda text: self.message(text, error=True))
            tab.log_error.connect(lambda text: self.message(text, error=True))
            if self.protocol_log is not None:
                tab.client.line_io.connect(lambda d, line, r=room: self._log_protocol(r, d, line))
            i = self.tabs.addTab(tab, tab.name)
            close = TabCloseButton(f"Leave {tab.name} (Ctrl+W)", self.tab_bar)
            tab.close_button = close
            close.clicked.connect(lambda _=False, t=tab: self.leave_room(t.room))
            self.tab_bar.setTabButton(i, QTabBar.ButtonPosition.RightSide, close)
            self._update_tab_label(tab)
            if self.settings.replay_history:
                tab.replay_history()
            self.stack.setCurrentWidget(self.tabs)
            self._sync_room_actions()
            self._save_rooms()
            if connect:
                self._connect_tab(tab)
        if focus:
            self.tabs.setCurrentWidget(tab)
            tab.input.setFocus()
        self._update_conn_label()
        return tab

    def leave_room(self, room: int) -> None:
        tab = self.tab_for(room)
        if tab is None:
            return
        tab.stop()
        self.tabs.removeTab(self.tabs.indexOf(tab))
        tab.deleteLater()
        if not self.tabs.count():
            self.stack.setCurrentWidget(self.empty)
        self._sync_room_actions()
        self._save_rooms()
        self._update_conn_label()
        self._update_title()

    def leave_current(self) -> None:
        tab = self.current_tab()
        if tab is not None:
            self.leave_room(tab.room)

    def _select_room(self, room: int) -> None:
        tab = self.tab_for(room)
        if tab is not None:
            self.tabs.setCurrentWidget(tab)

    def _step_tab(self, step: int) -> None:
        n = self.tabs.count()
        if n:
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + step) % n)

    def _sync_room_actions(self) -> None:
        open_rooms = {t.room for t in self.room_tabs()}
        for n, a in self.room_actions.items():
            a.blockSignals(True)
            a.setChecked(n in open_rooms)
            a.blockSignals(False)

    def _save_rooms(self) -> None:
        self.settings.set_room_list([t.room for t in self.room_tabs()])

    def _sync_splitters(self, source: RoomTab) -> None:
        """Every tab keeps the same chat / station list split."""
        state = source.splitter_state()
        self.settings.splitter_state = state
        for tab in self.room_tabs():
            if tab is not source:
                tab.set_splitter_state(state)

    def _on_tab_changed(self, _i: int) -> None:
        tab = self.current_tab()
        if tab is not None:
            tab.unread, tab.unread_for_me = 0, False
            self.message(tab.last_status)
            tab.input.setFocus()
        self._refresh_tab_labels()
        self._update_title()

    def _on_activity(self, tab: RoomTab, mine: bool) -> None:
        if tab is self.current_tab():
            return
        tab.unread += 1
        tab.unread_for_me = tab.unread_for_me or mine
        self._update_tab_label(tab)

    def _tab_colors(self) -> tuple[QColor, QColor, QColor]:
        """(quiet, current, activity) text colours for tabs, from the tab bar's palette, so
        they follow the theme: a quiet tab is dimmed towards the background, the tab in
        front has the normal text colour, and a tab with new messages a lightly muted cyan, kept
        readable (it turns a deeper teal on a light tab bar)."""
        pal = self.tab_bar.palette()
        fg = pal.color(QPalette.ColorRole.WindowText)
        bg = pal.color(QPalette.ColorRole.Window)
        activity = colors.readable(colors.mix(ACTIVITY_COLOR, bg, ACTIVITY_MUTE), bg, ACTIVITY_CONTRAST)
        return colors.mix(fg, bg, QUIET_TAB_DIM), fg, activity

    def _update_tab_label(self, tab: RoomTab) -> None:
        """The tab in front has a normal name, a tab with new messages a muted cyan one,
        a quiet tab a dimmed one. A tab holding a message for you also gets a small
        yellow dot."""
        i = self.tabs.indexOf(tab)
        if i < 0:
            return
        quiet, normal, activity = self._tab_colors()
        current = tab is self.current_tab()
        bar = self.tab_bar
        bar.setTabTextColor(i, normal if current else activity if tab.unread else quiet)
        self.tabs.setTabIcon(i, dot_icon(FOR_ME_COLOR) if tab.unread_for_me and not current else QIcon())
        if tab.unread and not current:
            many = "s" if tab.unread != 1 else ""
            tip = f"{tab.unread} new message{many}" + (", one for you" if tab.unread_for_me else "")
        else:
            tip = ""
        self.tabs.setTabToolTip(i, tip)

    def _refresh_tab_labels(self) -> None:
        for tab in self.room_tabs():
            self._update_tab_label(tab)

    def eventFilter(self, obj, ev) -> bool:
        if (obj is self.tab_bar and ev.type() == QEvent.Type.MouseButtonRelease
                and ev.button() == Qt.MouseButton.MiddleButton):
            i = self.tab_bar.tabAt(ev.position().toPoint())
            if i >= 0:
                self.leave_room(self.tabs.widget(i).room)
                return True
        return super().eventFilter(obj, ev)

    def _update_title(self) -> None:
        tab = self.current_tab()
        self.setWindowTitle(with_profile(f"{APP_NAME} — {tab.name}" if tab else APP_NAME))
        self.room_label.setText(tab.name if tab else "")

    # ---- layouts -----------------------------------------------------------------------

    def set_layout(self, key: str) -> None:
        """Full: chat and station list. Compact: the chat and the input line only, for a
        corner of the screen."""
        if key not in DEFAULT_SIZES:
            key = "full"
        if self._layout is not None and self._layout != key:
            self._remember_size(self._layout)
        changed = self._layout is not None and self._layout != key
        self._layout = self.settings.layout = key
        self.layout_actions[key].setChecked(True)
        for tab in self.room_tabs():
            tab.users.setVisible(key == "full")
        if changed:
            self.resize(self._saved_size(key))

    def _saved_size(self, key: str) -> QSize:
        raw = self.settings.full_size if key == "full" else self.settings.compact_size
        try:
            w, h = (int(v) for v in raw.split(","))
            return QSize(w, h)
        except ValueError:
            return DEFAULT_SIZES[key]

    def _remember_size(self, key: str) -> None:
        size = self.normalGeometry().size() if self.isMaximized() else self.size()
        text = f"{size.width()},{size.height()}"
        if key == "full":
            self.settings.full_size = text
        else:
            self.settings.compact_size = text

    def restore_session(self) -> None:
        s = self.settings
        if s.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(s.window_geometry.encode("ascii")))
        else:
            self.resize(self._saved_size(self._layout or "full"))

    # ---- connection --------------------------------------------------------------------

    def stored_password(self) -> str:
        return PASSWORDS.get_password(KEYRING_SERVICE, self.settings.callsign) or ""

    def start(self) -> None:
        """Log in to every open room; without a login, ask for one (after the window is shown)."""
        self._update_conn_label()
        if not self.settings.callsign:
            self.message("Set your ON4KST callsign and password in Main > Setup")
            QTimer.singleShot(0, self.open_setup)
            return
        if not self.tabs.count():
            self.message("Join a room from the Room menu")
            return
        self.reconnect()

    def _ensure_password(self) -> bool:
        if not self._password:
            self._password = self.stored_password() or self._ask_password()
        if not self._password:
            self.message("No password: see Main > Setup", error=True)
        return bool(self._password)

    def _ask_password(self) -> str:
        pw, ok = QInputDialog.getText(self, "ON4KST password",
                                      f"Password for {self.settings.callsign}:",
                                      QLineEdit.EchoMode.Password)
        if ok and pw:
            PASSWORDS.set_password(KEYRING_SERVICE, self.settings.callsign, pw)
            return pw
        return ""

    def _connect_tab(self, tab: RoomTab, delay_ms: int = 0) -> None:
        if not self.settings.callsign:
            self.message("Set your ON4KST callsign in Main > Setup", error=True)
            return
        if not self._ensure_password():
            return
        s, pw = self.settings, self._password

        def go() -> None:
            if self.tabs.indexOf(tab) >= 0:           # still open
                tab.connect_to(s.host, s.port, s.callsign, pw)

        if delay_ms:
            QTimer.singleShot(delay_ms, go)
        else:
            go()

    def reconnect(self) -> None:
        """Log in to every open room again, the one in front first, then the others in turn."""
        if not self.settings.callsign or not self._ensure_password():
            return
        current = self.current_tab()
        order = ([current] if current else []) + [t for t in self.room_tabs() if t is not current]
        for i, tab in enumerate(order):
            tab.stop()
            self._connect_tab(tab, i * STAGGER_MS)

    def refresh_users(self) -> None:
        tab = self.current_tab()
        if tab is not None:
            tab.client.request_users()

    def _update_conn_label(self) -> None:
        tabs = self.room_tabs()
        up = [t for t in tabs if t.ready]
        if tabs and len(up) == len(tabs):
            text, color = "Connected", OK_COLOR
        elif up:
            text, color = f"Connected {len(up)}/{len(tabs)}", PART_COLOR
        else:
            text, color = "Offline", ERR_COLOR
        self.conn_label.setText(text)
        self.conn_label.setStyleSheet(f"color: {color}; padding: 0 6px;")
        lines = [f"ON4KST at {self.settings.describe()} as {self.settings.callsign or '(no callsign)'}"]
        lines += [f"{t.name}: {'connected' if t.ready else t.last_status or 'offline'}" for t in tabs]
        if self.conn_override:
            saved = self.conn_override[0]
            lines.append(f"For this run only (Setup has {saved[0]}:{saved[1]})")
        self.conn_label.setToolTip("\n".join(lines))

    def _on_tab_status(self, tab: RoomTab, text: str) -> None:
        if tab is self.current_tab():
            self.message(text)
        self._update_conn_label()

    def _on_login_failed(self, why: str) -> None:
        """A refused login means the password is wrong for every room: stop them all and
        ask once."""
        PASSWORDS.forget_session(KEYRING_SERVICE, self.settings.callsign)
        self._password = ""
        for tab in self.room_tabs():
            tab.stop()
        self._update_conn_label()
        if self._login_box_open:
            return
        self._login_box_open = True
        try:
            box = QMessageBox(QMessageBox.Icon.Warning, "Login refused",
                              f"ON4KST refused the login for {self.settings.callsign}:\n{why}",
                              QMessageBox.StandardButton.Cancel, self)
            setup = box.addButton("Setup…", QMessageBox.ButtonRole.AcceptRole)
            box.exec()
            if box.clickedButton() is setup:
                self.open_setup()
        finally:
            self._login_box_open = False

    def _log_protocol(self, room: int, direction: str, line: str) -> None:
        stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
        try:
            self.protocol_log.write(f"{stamp} [{room}] {direction} {line}\n")
            self.protocol_log.flush()
        except (OSError, ValueError):
            pass

    # ---- traffic ----------------------------------------------------------------------

    def _on_for_me(self, tab: RoomTab, m: ChatMessage) -> None:
        if self.isActiveWindow() and tab is self.current_tab():
            return
        QApplication.alert(self)
        if self.settings.notify and not self.isActiveWindow():
            what = "to you" if m.to == self.settings.callsign else "mentioned you"
            notify(f"{m.call} {what} in {tab.name}", m.text)

    # ---- actions -------------------------------------------------------------------------

    def message(self, text: str, error: bool = False, timeout: float = 0) -> None:
        self.msg_label.setText(text)
        self.msg_label.setStyleSheet(f"color: {ERR_COLOR if error else DIM_TEXT.name()};")
        if timeout:
            QTimer.singleShot(int(timeout * 1000),
                              lambda: self.msg_label.text() == text and self.msg_label.setText(""))

    def open_setup(self) -> None:
        dlg = SetupDialog(self.settings, self._password or self.stored_password(), self)
        if not dlg.exec():
            return
        old = self.settings
        new = dlg.result_settings()
        login_changed = (new.callsign, new.host, new.port) != (old.callsign, old.host, old.port)
        if dlg.password_changed() or (new.callsign != old.callsign and dlg.result_password()):
            if not PASSWORDS.set_password(KEYRING_SERVICE, new.callsign, dlg.result_password()):
                self.message(credentials.keyring_description())
            login_changed = True
        if login_changed:
            self._password = dlg.result_password()
        wanted = new.room_list()
        self.settings = new
        if self.theme is not None:
            self.theme.set_mode(new.theme)
        self._apply_settings()
        for tab in self.room_tabs():
            if tab.room not in wanted:
                self.leave_room(tab.room)
        for n in wanted:
            if self.tab_for(n) is None:
                self.join_room(n, connect=False, focus=False)
        self._save_rooms()
        self.settings.save()
        if login_changed:
            self.reconnect()
        else:
            for i, tab in enumerate(t for t in self.room_tabs() if not t.ready):
                self._connect_tab(tab, i * STAGGER_MS)

    def clear_chat(self) -> None:
        tab = self.current_tab()
        if tab is not None:
            tab.view.clear_lines()

    def set_logging(self, on: bool) -> None:
        self.settings.log_enabled = on
        self.settings.save()
        for tab in self.room_tabs():
            tab.log_enabled = on
        self._update_log_label()
        if on:
            self.message(f"Logging to {self._log_folder()}", timeout=6)

    def _log_folder(self) -> Path:
        return ChatLog(self.settings.log_dir).folder

    def _update_log_label(self) -> None:
        self.log_label.setText("LOG" if self.settings.log_enabled else "")
        self.log_label.setToolTip(str(self._log_folder()))

    def open_log_folder(self) -> None:
        folder = self._log_folder()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.message(f"Can't create {folder}: {e.strerror}", error=True)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def set_show_joins(self, on: bool) -> None:
        self.settings.show_joins = on
        for tab in self.room_tabs():
            tab.view.set_show_joins(on)

    def set_background(self, key: str) -> None:
        self.settings.background = key
        self._apply_background()

    def zoom(self, steps: int, reset: bool = False) -> None:
        z = 0 if reset else self.settings.zoom + steps
        self.settings.zoom = max(ZOOM_RANGE[0], min(ZOOM_RANGE[1], z))
        for tab in self.room_tabs():
            tab.set_zoom(QApplication.font(), self.settings.zoom)

    def set_on_top(self, on: bool) -> None:
        self.settings.always_on_top = on
        geo = self.geometry()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
        self.setGeometry(geo)
        self.show()

    def set_theme(self, key: str) -> None:
        self.settings.theme = key
        if self.theme is not None:
            self.theme.set_mode(key)
        self._apply_background()

    def show_help(self) -> None:
        show_user_guide(self, ROOT / "docs" / "USER_GUIDE.md", f"{APP_NAME} — User Guide")

    def about(self) -> None:
        show_about(self, APP_NAME, __version__,
                   "An IRC-style client for the ON4KST amateur-radio chat.",
                   __author__, __url__,
                   credits=['Chat service: <a href="http://www.on4kst.com/">ON4KST</a>, by Alain ON4KST.'])

    def closeEvent(self, e) -> None:
        self._remember_size(self._layout or "full")
        s = self.settings
        s.window_geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        tab = self.current_tab()
        if tab is not None:
            s.splitter_state = tab.splitter_state()
            s.current_room = tab.room
        self._save_rooms()
        if self.conn_override:                 # --host / --port were for this run only
            s.host, s.port = self.conn_override[0]
        s.save()
        for t in self.room_tabs():
            t.stop()
        super().closeEvent(e)


def set_identity(app: QApplication) -> None:
    """Names for QSettings, the desktop file and the window icon. No display name: Qt
    adds it to the end of every window title that doesn't already end with it, which
    turned "MP Chat — 144/432 MHz" into "MP Chat — 144/432 MHz — MP Chat"."""
    app.setOrganizationName("mp-chat")
    app.setApplicationName("mp-chat")
    app.setDesktopFileName("mp-chat")


def main(host: str | None = None, port: int | None = None, protocol_log: str | None = None) -> int:
    """host / port (from --host / --port) override the saved server for this run only;
    protocol_log is a file to append every line sent and received to."""
    app = QApplication(sys.argv)
    set_identity(app)
    icon = QIcon.fromTheme("mp-chat")
    if icon.isNull():                    # running from the source tree, not installed
        icon = QIcon(str(ROOT / "data" / "mp-chat.svg"))
    app.setWindowIcon(icon)
    settings = Settings.load()
    saved = (settings.host, settings.port)
    if host:
        settings.host = host
    if port:
        settings.port = port
    theme = ThemeManager(app)
    theme.set_mode(settings.theme)
    plog = open(protocol_log, "a", encoding="utf-8") if protocol_log else None   # noqa: SIM115
    w = MainWindow(settings, theme, plog)
    if (settings.host, settings.port) != saved:
        w.conn_override = (saved, (settings.host, settings.port))
    w.restore_session()
    if settings.always_on_top:
        w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    w.show()
    w.start()
    w.updates.start()
    return app.exec()
