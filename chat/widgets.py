"""MP Chat's own widgets: the IRC-style chat view, the user list and the input line."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

from PyQt6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import (QColor, QDesktopServices, QFont, QFontDatabase, QFontMetrics, QKeyEvent,
                         QPainter, QPalette, QPen, QRawFont, QTextBlockFormat, QTextCharFormat,
                         QTextCursor, QTextLayout)
from PyQt6.QtWidgets import (QAbstractButton, QApplication, QHeaderView, QLabel, QLineEdit,
                             QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTextBrowser,
                             QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import colors
from .kst import ChatMessage, User
from .style import BG_COLOR, DIM_TEXT, TEXT_COLOR

MAX_LINES = 3000              # lines kept in the view; older ones scroll away (the log keeps all)
REPLAY_FADE = 0.45            # how far replayed history fades towards the background
_URL_RE = re.compile(r"(https?://[^\s<>\"]+|www\.[^\s<>\"]+)", re.IGNORECASE)


# ---- colour emoji ------------------------------------------------------------------------
# Names carry symbols such as ☕ (``&#9749;``). Left to its own fallback, Qt draws each one
# with the first font that has it, often a black-and-white one like DejaVu Sans. A family
# list can't fix that (the text font would still win, or digits would come from the emoji
# font), so the runs that are emoji get the colour emoji font of their own.

EMOJI_FONTS = ("Noto Color Emoji", "Apple Color Emoji", "Segoe UI Emoji", "Twemoji",
               "JoyPixels", "Emoji One")
_EMOJI_JOINERS = {0x200D, 0xFE0F, 0x20E3}        # zero-width joiner, emoji style, keycap


@cache
def emoji_family() -> str:
    """The first colour emoji font installed, or "" if there's none."""
    have = set(QFontDatabase.families())
    return next((f for f in EMOJI_FONTS if f in have), "")


@cache
def _emoji_font() -> QRawFont:
    return QRawFont.fromFont(QFont(emoji_family()))


def _is_emoji(ch: str) -> bool:
    cp = ord(ch)
    if cp < 0x2190 and cp not in (0x203C, 0x2049):    # letters, digits, punctuation: never
        return False
    return _emoji_font().supportsCharacter(cp)


def emoji_runs(text: str) -> list[tuple[str, bool]]:
    """``text`` cut into (piece, is_emoji) runs; one run if there's no emoji font."""
    if not emoji_family():
        return [(text, False)] if text else []
    runs: list[tuple[str, bool]] = []
    for ch in text:
        cp = ord(ch)
        # joiners, skin tones and tags stay with the emoji they follow
        glue = cp in _EMOJI_JOINERS or 0x1F3FB <= cp <= 0x1F3FF or 0xE0020 <= cp <= 0xE007F
        e = (glue and bool(runs) and runs[-1][1]) or (not glue and _is_emoji(ch))
        if runs and runs[-1][1] == e:
            runs[-1] = (runs[-1][0] + ch, e)
        else:
            runs.append((ch, e))
    return runs


def _utf16_len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2


def emoji_format(fmt: QTextCharFormat) -> QTextCharFormat:
    """``fmt`` with the colour emoji font."""
    f = QTextCharFormat(fmt)
    f.setFontFamilies([emoji_family()])
    return f


class EmojiDelegate(QStyledItemDelegate):
    """Draws a column's text with its emoji in colour; text without emoji as usual."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        runs = emoji_runs(text)
        if not any(e for _t, e in runs):
            super().paint(painter, option, index)
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        widget = opt.widget
        style = widget.style() if widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, widget)
        rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, widget)
        rect = rect.adjusted(2, 0, -2, 0)                  # the margin Qt leaves its own text
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        color = (opt.palette.color(QPalette.ColorRole.HighlightedText) if selected
                 else opt.palette.color(QPalette.ColorRole.Text))
        fg = index.data(Qt.ItemDataRole.ForegroundRole)
        if fg is not None and not selected:
            color = fg.color() if hasattr(fg, "color") else QColor(fg)
        layout = QTextLayout(text, opt.font)
        ranges, pos = [], 0
        for piece, e in runs:
            n = _utf16_len(piece)
            if e:
                r = QTextLayout.FormatRange()
                r.start, r.length = pos, n
                r.format = emoji_format(QTextCharFormat())
                ranges.append(r)
            pos += n
        layout.setFormats(ranges)
        layout.beginLayout()
        line = layout.createLine()
        line.setLineWidth(1e6)                             # one line; clipped, not wrapped
        layout.endLayout()
        painter.save()
        painter.setClipRect(rect)
        painter.setPen(color)
        y = rect.top() + (rect.height() - line.height()) / 2
        layout.draw(painter, QPointF(rect.left(), y))
        painter.restore()


@dataclass(frozen=True)
class Notice:
    """A line that isn't a chat message."""
    kind: str                 # "info" (server text) | "status" (ours) | "join" | "part" |
                              # "divider" (between replayed history and the live chat)
    time: str                 # "HHMM" UTC
    text: str
    call: str = ""            # for join / part
    detail: str = ""          # for join / part: name and locator


@dataclass(frozen=True)
class Replayed:
    """A message from the room's history (history.py), drawn faded above the divider."""
    msg: ChatMessage


def fmt_time(hhmm: str) -> str:
    return f"{hhmm[:2]}:{hhmm[2:]}" if len(hhmm) == 4 else hhmm


def apply_colors(w: QWidget, bg: QColor) -> None:
    """Give a widget the chat background and its matching text colour."""
    pal = w.palette()
    fg = colors.text_color(bg)
    for role in (QPalette.ColorRole.Base, QPalette.ColorRole.Window):
        pal.setColor(role, bg)
    pal.setColor(QPalette.ColorRole.AlternateBase, colors.mix(bg, fg, 0.05))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText):
        pal.setColor(role, fg)
    w.setPalette(pal)
    w.setAutoFillBackground(True)


# ---- chat view ---------------------------------------------------------------------------

class ChatView(QTextBrowser):
    """Newest line at the bottom. It keeps the lines it shows, so a new background, font
    size or the joins toggle redraws everything in the new colours."""

    call_clicked = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setUndoRedoEnabled(False)
        self.anchorClicked.connect(self._on_anchor)
        self.document().setMaximumBlockCount(MAX_LINES)
        self.entries: deque[ChatMessage | Notice | Replayed] = deque(maxlen=MAX_LINES)
        self.my_call = ""
        self.words: list[str] = []          # extra highlight words
        self.show_joins = False
        self.bg = QColor(BG_COLOR)
        self._call_colors: dict[str, QColor] = {}
        # Follow the newest line while the view is scrolled to the bottom, through new
        # lines, redraws and resizes alike; scrolling up to read stops that.
        self._stick = True
        sb = self.verticalScrollBar()
        sb.valueChanged.connect(self._on_scrolled)
        sb.rangeChanged.connect(self._on_range)
        self.set_background(self.bg)

    # ---- settings --------------------------------------------------------------------

    def set_background(self, bg: QColor) -> None:
        self.bg = QColor(bg)
        self._call_colors.clear()
        self.fg = colors.text_color(bg)
        self.dim = colors.dim_color(bg)
        self.mention_bg = colors.mix(bg, colors.MENTION_TINT, colors.TINT_AMOUNT)
        self.private_bg = colors.mix(bg, colors.PRIVATE_TINT, colors.TINT_AMOUNT)
        apply_colors(self, bg)
        apply_colors(self.viewport(), bg)
        self.rerender()

    def set_highlights(self, my_call: str, words: list[str]) -> None:
        self.my_call = my_call.upper()
        self.words = [w for w in words if w]
        self.rerender()

    def set_show_joins(self, on: bool) -> None:
        self.show_joins = on
        self.rerender()

    def set_zoom(self, base: QFont, steps: int) -> None:
        f = zoomed_font(base, steps)
        self.setFont(f)
        self.document().setDefaultFont(f)
        self.rerender()

    def call_color(self, call: str) -> QColor:
        call = call.upper()
        c = self._call_colors.get(call)
        if c is None:
            c = (colors.readable(colors.OWN_CALL_COLOR, self.bg) if call == self.my_call
                 else colors.call_color(call, self.bg))
            self._call_colors[call] = c
        return c

    # ---- what a line is ---------------------------------------------------------------

    def is_private(self, m: ChatMessage) -> bool:
        """Addressed to us, or sent by us to one station."""
        return bool(self.my_call) and bool(m.to) and (m.to == self.my_call or m.call == self.my_call)

    def is_mention(self, m: ChatMessage) -> bool:
        if not self.my_call or m.call == self.my_call:
            return False
        if m.mentions(self.my_call):
            return True
        return any(re.search(rf"\b{re.escape(w)}\b", m.text, re.IGNORECASE) for w in self.words)

    def is_for_me(self, m: ChatMessage) -> bool:
        """Worth a notification: addressed to us or mentioning us, not sent by us."""
        return m.call != self.my_call and (m.to == self.my_call or self.is_mention(m))

    # ---- adding and drawing ---------------------------------------------------------

    def _on_scrolled(self, value: int) -> None:
        if not self._redrawing:
            self._stick = value >= self.verticalScrollBar().maximum() - 4

    def _on_range(self, _lo: int, hi: int) -> None:
        if self._stick:
            self.verticalScrollBar().setValue(hi)

    _redrawing = False

    def add(self, entry: ChatMessage | Notice | Replayed) -> None:
        self.entries.append(entry)
        if self._visible(entry):
            self._draw(entry)

    def rerender(self) -> None:
        self._redrawing = True
        try:
            self.document().clear()
            for e in self.entries:
                if self._visible(e):
                    self._draw(e)
        finally:
            self._redrawing = False
        if self._stick:
            self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())

    def clear_lines(self) -> None:
        self.entries.clear()
        self.document().clear()

    def _visible(self, e: ChatMessage | Notice | Replayed) -> bool:
        return not (isinstance(e, Notice) and e.kind in ("join", "part") and not self.show_joins)

    def _fmt(self, color: QColor, bold: bool = False, italic: bool = False,
             href: str = "", tip: str = "") -> QTextCharFormat:
        f = QTextCharFormat()
        f.setForeground(color)
        if bold:
            f.setFontWeight(QFont.Weight.Bold)
        f.setFontItalic(italic)
        if href:
            f.setAnchor(True)
            f.setAnchorHref(href)
        if tip:
            f.setToolTip(tip)
        return f

    def _draw(self, e: ChatMessage | Notice | Replayed) -> None:
        cur = QTextCursor(self.document())
        cur.movePosition(QTextCursor.MoveOperation.End)
        block = QTextBlockFormat()
        if isinstance(e, Notice) and e.kind == "divider":
            block.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            block.setTopMargin(4)
            block.setBottomMargin(4)
            self._new_block(cur, block)
            cur.insertText(f"──── {e.text} ────", self._fmt(self.dim, italic=True))
            return
        # wrapped lines start under the text, not under the time
        indent = QFontMetrics(self.document().defaultFont()).horizontalAdvance("00:00 ")
        block.setLeftMargin(indent)
        block.setTextIndent(-indent)
        faded = isinstance(e, Replayed)
        if faded:
            e = e.msg
        tint = None
        if isinstance(e, ChatMessage):
            if self.is_private(e):
                tint = self.private_bg
            elif self.is_mention(e):
                tint = self.mention_bg
        if tint is not None and faded:
            tint = colors.mix(tint, self.bg, REPLAY_FADE)
        if tint is not None:
            block.setBackground(tint)
        self._new_block(cur, block)
        line_bg = tint if tint is not None else self.bg

        # On a tinted line every colour is checked again against the tint; history is
        # then faded towards the background, so it reads as past at a glance.
        def ink(c: QColor) -> QColor:
            c = colors.readable(c, tint) if tint is not None else c
            return colors.mix(c, line_bg, REPLAY_FADE) if faded else c

        cur.insertText(fmt_time(e.time) + " ", self._fmt(ink(self.dim)))
        if isinstance(e, ChatMessage):
            self._draw_message(cur, e, ink)
        else:
            self._draw_notice(cur, e)

    def _new_block(self, cur: QTextCursor, block: QTextBlockFormat) -> None:
        if self.document().isEmpty():
            cur.setBlockFormat(block)
        else:
            cur.insertBlock(block)

    def _draw_message(self, cur: QTextCursor, m: ChatMessage, ink: Callable[[QColor], QColor]) -> None:
        dim, fg = ink(self.dim), ink(self.fg)
        cur.insertText("<", self._fmt(dim))
        cur.insertText(m.call, self._fmt(ink(self.call_color(m.call)), bold=True,
                                         href=f"call:{m.call}", tip=m.name or m.call))
        cur.insertText("> ", self._fmt(dim))
        if m.to:
            cur.insertText("→", self._fmt(dim))
            cur.insertText(m.to, self._fmt(ink(self.call_color(m.to)), bold=True, href=f"call:{m.to}"))
            cur.insertText(" ", self._fmt(fg))
        self._insert_linked(cur, m.text, self._fmt(fg))

    def _draw_notice(self, cur: QTextCursor, n: Notice) -> None:
        if n.kind in ("join", "part"):
            arrow = "→ " if n.kind == "join" else "← "
            cur.insertText(arrow, self._fmt(self.dim))
            cur.insertText(n.call, self._fmt(self.call_color(n.call), bold=True, href=f"call:{n.call}"))
            what = " logged in" if n.kind == "join" else " logged out"
            self._insert(cur, what + (f" ({n.detail})" if n.detail else ""),
                         self._fmt(self.dim, italic=True))
        else:
            self._insert(cur, "— " + n.text, self._fmt(self.dim, italic=n.kind == "status"))

    @staticmethod
    def _insert(cur: QTextCursor, text: str, fmt: QTextCharFormat) -> None:
        """``text`` in ``fmt``, its emoji in the colour emoji font."""
        for piece, e in emoji_runs(text):
            cur.insertText(piece, emoji_format(fmt) if e else fmt)

    def _insert_linked(self, cur: QTextCursor, text: str, fmt: QTextCharFormat) -> None:
        pos = 0
        for m in _URL_RE.finditer(text):
            self._insert(cur, text[pos:m.start()], fmt)
            url = m.group(0).rstrip(".,;:)")
            href = url if url.lower().startswith("http") else "http://" + url
            link = QTextCharFormat(fmt)
            link.setAnchor(True)
            link.setAnchorHref(href)
            link.setFontUnderline(True)
            cur.insertText(url, link)
            pos = m.start() + len(url)
        self._insert(cur, text[pos:], fmt)

    def _on_anchor(self, url: QUrl) -> None:
        s = url.toString()
        if s.startswith("call:"):
            self.call_clicked.emit(s[5:])
        else:
            QDesktopServices.openUrl(url)


# ---- user list ---------------------------------------------------------------------------

def zoomed_font(base: QFont, steps: int) -> QFont:
    """View ▸ Bigger / Smaller text: ``base`` 10 % bigger per step (smaller if negative)."""
    f = QFont(base)
    size = base.pointSizeF() if base.pointSizeF() > 0 else 10.0
    f.setPointSizeF(max(5.0, size * (1.1 ** steps)))
    return f


class UserList(QWidget):
    """The room's stations: call, locator, name. A filter box narrows it; clicking a call
    starts a message to that station."""

    call_clicked = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        self.count = QLabel("—")
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["Call", "Loc", "Name"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.tree.setAllColumnsShowFocus(True)
        hdr = self.tree.header()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setStretchLastSection(True)
        self._emoji = EmojiDelegate(self.tree)
        self.tree.setItemDelegateForColumn(2, self._emoji)
        self.tree.itemClicked.connect(lambda it, _c: self.call_clicked.emit(it.text(0)))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(self.filter)
        lay.addWidget(self.tree, 1)
        lay.addWidget(self.count)
        self.users: list[User] = []
        self._color: Callable[[str], QColor] = lambda _c: QColor(TEXT_COLOR)
        self.dim = QColor(DIM_TEXT)
        self.fg = QColor(TEXT_COLOR)

    def set_colors(self, bg: QColor, call_color: Callable[[str], QColor]) -> None:
        apply_colors(self.tree, bg)
        apply_colors(self.tree.viewport(), bg)
        self.dim = colors.dim_color(bg)
        self.fg = colors.text_color(bg)
        self._color = call_color
        self.set_users(self.users)

    def calls(self) -> list[str]:
        return [u.call for u in self.users]

    def set_text_font(self, font: QFont) -> None:
        """The zoomed font, for the filter box, the list and the count alike."""
        self.setFont(font)
        self.set_users(self.users)          # the bold calls carry their own font: redo them

    def set_users(self, users: list[User]) -> None:
        self.users = list(users)
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        for u in self.users:
            it = QTreeWidgetItem([u.call, u.locator, u.name])
            it.setForeground(0, self._color(u.call))
            f = QFont(self.tree.font())         # the item's own default ignores the zoom
            f.setBold(not u.away)
            it.setFont(0, f)
            it.setForeground(1, self.dim)
            it.setForeground(2, self.dim if u.away else self.fg)
            if u.away:
                it.setToolTip(0, f"{u.call} is away")
            self.tree.addTopLevelItem(it)
        self.tree.setSortingEnabled(True)
        self._apply_filter()

    def _apply_filter(self) -> None:
        f = self.filter.text().strip().upper()
        shown = 0
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            hide = bool(f) and not any(f in it.text(c).upper() for c in range(3))
            it.setHidden(hide)
            shown += not hide
        n = len(self.users)
        self.count.setText(f"{shown} of {n} stations" if f else f"{n} stations" if n else "—")


# ---- input line --------------------------------------------------------------------------

class InputLine(QLineEdit):
    """The line you type in. Up / Down walk back through what you sent; Tab completes a
    callsign from the user list."""

    submitted = pyqtSignal(str)
    HISTORY = 100

    def __init__(self, calls: Callable[[], list[str]], parent: QWidget | None = None):
        super().__init__(parent)
        self._calls = calls
        self.history: list[str] = []
        self._pos = 0
        self._draft = ""
        self.returnPressed.connect(self._submit)
        self.setPlaceholderText("Message the room · /cq CALL text to one station · Tab completes calls")

    def _submit(self) -> None:
        text = self.text().strip()
        if not text:
            return
        if not self.history or self.history[-1] != text:
            self.history.append(text)
            del self.history[:-self.HISTORY]
        self._pos = len(self.history)
        self.submitted.emit(text)

    def address(self, call: str) -> None:
        """Start (or retarget) a /cq message to ``call``, keeping any text already typed."""
        text = self.text()
        m = re.match(r"^/cq\s+\S+\s?(.*)$", text, re.IGNORECASE | re.DOTALL)
        body = m.group(1) if m else text
        self.setText(f"/cq {call} {body}")
        self.setFocus()
        self.end(False)

    def event(self, e: QEvent) -> bool:
        # Tab would move the focus; here it completes a callsign instead.
        if e.type() == QEvent.Type.KeyPress and isinstance(e, QKeyEvent) and e.key() == Qt.Key.Key_Tab:
            self.complete()
            return True
        return super().event(e)

    def complete(self) -> None:
        text, cur = self.text(), self.cursorPosition()
        start = cur
        while start > 0 and not text[start - 1].isspace():
            start -= 1
        word = text[start:cur].upper()
        if not word:
            return
        matches = sorted(c for c in self._calls() if c.startswith(word))
        if not matches:
            return
        common = matches[0]
        for c in matches[1:]:
            while not c.startswith(common):
                common = common[:-1]
        done = common + (" " if len(matches) == 1 else "")
        self.setText(text[:start] + done + text[cur:])
        self.setCursorPosition(start + len(done))

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if e.key() == Qt.Key.Key_Up and self.history:
            if self._pos == len(self.history):
                self._draft = self.text()
            self._pos = max(0, self._pos - 1)
            self.setText(self.history[self._pos])
        elif e.key() == Qt.Key.Key_Down and self._pos < len(self.history):
            self._pos += 1
            self.setText(self.history[self._pos] if self._pos < len(self.history) else self._draft)
        else:
            super().keyPressEvent(e)


# ---- tab close button -------------------------------------------------------------------

class TabCloseButton(QAbstractButton):
    """A thin × for a tab, in the tab bar's own text colour: faint at rest, full strength
    with a soft round backing under the mouse. Replaces the style's stock close icon."""

    SIZE = 16
    REST_ALPHA = 0.45                  # how much of the text colour the × has at rest

    def __init__(self, tooltip: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def sizeHint(self) -> QSize:
        return QSize(self.SIZE, self.SIZE)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fg = self.palette().color(QPalette.ColorRole.WindowText)
        hover = self.underMouse()
        if hover:
            back = QColor(fg)
            back.setAlphaF(0.35 if self.isDown() else 0.18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(back)
            p.drawEllipse(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))
        ink = QColor(fg)
        ink.setAlphaF(1.0 if hover else self.REST_ALPHA)
        pen = QPen(ink, 1.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        m = self.SIZE * 0.32
        r = QRectF(self.rect()).adjusted(m, m, -m, -m)
        p.drawLine(r.topLeft(), r.bottomRight())
        p.drawLine(r.topRight(), r.bottomLeft())
