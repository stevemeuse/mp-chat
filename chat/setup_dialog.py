"""Setup dialog: the ON4KST login, the rooms to be in, highlights and logging, and the look."""

from __future__ import annotations

from dataclasses import replace

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                             QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from . import DEFAULT_KST_HOST, DEFAULT_KST_PORT
from .chatlog import default_dir
from .colors import BACKGROUNDS
from .credentials import keyring_description
from .kst import ROOMS
from .settings import Settings
from .theme import THEMES


def form_layout(parent: QWidget) -> QFormLayout:
    """A form whose fields take the dialog's width on every platform. macOS's default
    keeps them at their minimum size, which cut the callsign box's hint short."""
    form = QFormLayout(parent)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return form


class SetupDialog(QDialog):
    def __init__(self, settings: Settings, password: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Setup")
        self._s = replace(settings)
        self._password0 = password

        # ---- connection tab
        conn = QGroupBox("Connect to ON4KST")
        self.call = QLineEdit(self._s.callsign)
        self.call.setPlaceholderText("your ON4KST login, e.g. N1JFU")
        self.password = QLineEdit(password)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        form = form_layout(conn)
        form.addRow("Callsign:", self.call)
        form.addRow("Password:", self.password)
        note = QLabel(keyring_description() + " No account yet? Register at "
                      '<a href="http://www.on4kst.com/chat/start.php">on4kst.com</a>.')
        note.setWordWrap(True)
        note.setOpenExternalLinks(True)
        form.addRow(note)

        rooms = QGroupBox("Rooms")
        self.rooms = QListWidget()
        self.rooms.setToolTip("Each room you tick opens in its own tab.")
        open_rooms = self._s.room_list()
        for n, name in ROOMS:
            it = QListWidgetItem(name)
            it.setData(Qt.ItemDataRole.UserRole, n)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if n in open_rooms else Qt.CheckState.Unchecked)
            self.rooms.addItem(it)
        QVBoxLayout(rooms).addWidget(self.rooms)

        server = QGroupBox("Server")
        self.host = QLineEdit(self._s.host)
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(self._s.port)
        sform = form_layout(server)
        sform.addRow("Host:", self.host)
        sform.addRow("Port:", self.port)
        sform.addRow(QLabel(f"Normally {DEFAULT_KST_HOST}, port {DEFAULT_KST_PORT}."))

        # ---- chat tab
        chat = QGroupBox("Highlights")
        self.words = QLineEdit(self._s.highlight_words)
        self.words.setPlaceholderText("e.g. FN42, 10 GHz")
        self.words.setToolTip("Lines with your callsign are always highlighted; these words too.")
        self.notify = QCheckBox("Desktop notification for messages to you or mentioning you")
        self.notify.setChecked(self._s.notify)
        self.joins = QCheckBox("Show logins and logouts")
        self.joins.setChecked(self._s.show_joins)
        self.replay = QCheckBox("Open each room with its recent messages (last 12 hours)")
        self.replay.setChecked(self._s.replay_history)
        self.replay.setToolTip("MP Chat keeps a short history of every room, whether or not the "
                               "log is on, and shows it faded when the room's tab opens.")
        cform = form_layout(chat)
        cform.addRow("Also highlight:", self.words)
        cform.addRow(self.notify)
        cform.addRow(self.joins)
        cform.addRow(self.replay)

        log = QGroupBox("Log")
        self.log_on = QCheckBox("Write the chat to a daily log file")
        self.log_on.setChecked(self._s.log_enabled)
        self.log_dir = QLineEdit(self._s.log_dir)
        self.log_dir.setPlaceholderText(str(default_dir()))
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.log_dir, 1)
        row.addWidget(browse)
        lform = form_layout(log)
        lform.addRow(self.log_on)
        lform.addRow("Folder:", row)

        # ---- appearance tab
        look = QGroupBox("Appearance")
        self.background = QComboBox()
        for key, label, _value in BACKGROUNDS:
            self.background.addItem(label.replace("&", ""), key)
        self.background.setCurrentIndex(max(self.background.findData(self._s.background), 0))
        self.background.setToolTip("The chat and user list. Callsign colours adjust to stay readable.")
        self.theme = QComboBox()
        for key, label in THEMES:
            self.theme.addItem(label.replace("&", ""), key)
        self.theme.setCurrentIndex(max(self.theme.findData(self._s.theme), 0))
        self.theme.setToolTip("Menus, dialogs and title bar. System follows the desktop's setting.")
        aform = form_layout(look)
        aform.addRow("Chat background:", self.background)
        aform.addRow("Theme:", self.theme)
        self.check_updates = QCheckBox("Check GitHub for a newer version once a day")
        self.check_updates.setChecked(self._s.check_updates)
        aform.addRow(self.check_updates)

        tabs = QTabWidget()
        tabs.addTab(self._page(conn, server), "Connection")
        tabs.addTab(self._page(rooms), "Rooms")
        tabs.addTab(self._page(chat, log), "Chat")
        tabs.addTab(self._page(look), "Appearance")

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(buttons)
        if not self._s.callsign:
            self.call.setFocus()

    @staticmethod
    def _page(*groups: QWidget) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        for g in groups:
            lay.addWidget(g)
        lay.addStretch(1)
        return w

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Folder for chat logs",
                                             self.log_dir.text() or str(default_dir()))
        if d:
            self.log_dir.setText(d)

    def result_settings(self) -> Settings:
        s = self._s
        s.callsign = self.call.text().strip().upper()
        # Rooms already open keep their tab order; newly ticked ones go after them.
        ticked = [int(self.rooms.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.rooms.count())
                  if self.rooms.item(i).checkState() == Qt.CheckState.Checked]
        s.set_room_list([n for n in self._s.room_list() if n in ticked] +
                        [n for n in ticked if n not in self._s.room_list()])
        s.host = self.host.text().strip() or DEFAULT_KST_HOST
        s.port = self.port.value()
        s.highlight_words = self.words.text().strip()
        s.notify = self.notify.isChecked()
        s.show_joins = self.joins.isChecked()
        s.replay_history = self.replay.isChecked()
        s.log_enabled = self.log_on.isChecked()
        s.log_dir = self.log_dir.text().strip()
        s.background = self.background.currentData()
        s.theme = self.theme.currentData()
        s.check_updates = self.check_updates.isChecked()
        return s

    def result_password(self) -> str:
        return self.password.text()

    def password_changed(self) -> bool:
        return self.password.text() != self._password0
