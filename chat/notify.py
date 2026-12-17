"""Desktop notifications, through the freedesktop Notifications service on D-Bus (GNOME,
KDE, Cinnamon, XFCE all provide it). Without it, notifying does nothing: the window's
taskbar entry is still flagged by QApplication.alert()."""

from __future__ import annotations

from PyQt6.QtCore import QMetaType, QVariant

try:
    from PyQt6.QtDBus import QDBusArgument, QDBusConnection, QDBusInterface
except ImportError:                       # QtDBus is optional in some builds
    QDBusArgument = QDBusConnection = QDBusInterface = None

APP_ICON = "mp-chat"
EXPIRE_MS = 8000


def notify(summary: str, body: str) -> bool:
    if QDBusConnection is None:
        return False
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return False
    iface = QDBusInterface("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                           "org.freedesktop.Notifications", bus)
    if not iface.isValid():
        return False
    # Typed arguments: an empty Python list would go out as av, the service wants as.
    actions = QDBusArgument([], QMetaType.Type.QStringList.value)
    reply = iface.call("Notify", "MP Chat", _uint(0), APP_ICON, summary, body, actions, {}, EXPIRE_MS)
    return not reply.errorName()


def _uint(n: int) -> QVariant:
    """D-Bus wants replaces_id as uint32; PyQt sends a Python int as int32 otherwise."""
    v = QVariant(n)
    v.convert(QMetaType(QMetaType.Type.UInt.value))
    return v
