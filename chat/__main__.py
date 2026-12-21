"""``python3 -m chat`` runs the GUI."""

import argparse

from . import __version__
from .settings_base import check_profile, set_profile


def port(text: str) -> int:
    n = int(text)
    if not 1 <= n <= 65535:
        raise ValueError(text)
    return n


ap = argparse.ArgumentParser(
    prog="mp-chat",
    description="An IRC-style client for the ON4KST amateur-radio chat. The login, room and "
                "server are set in Main > Setup.",
    epilog="See mp-chat(1) for more.")
ap.add_argument("--host", help="connect to the chat server HOST for this run (not saved)")
ap.add_argument("--port", type=port, metavar="PORT",
                help="connect to the chat server on PORT for this run (not saved)")
ap.add_argument("--log-protocol", metavar="FILE",
                help="append every line sent to and received from the server to FILE "
                     "(the password is masked), for reporting problems")
ap.add_argument("--profile", type=check_profile, metavar="NAME",
                help="use the settings of profile NAME, to run a second copy (another callsign)")
ap.add_argument("--version", action="version", version=f"mp-chat {__version__}")
opts, _qt_args = ap.parse_known_args()   # anything else (Qt's own -style, -platform ...) goes to Qt
set_profile(opts.profile)                # before anything loads the settings

from .app import main  # noqa: E402

raise SystemExit(main(host=opts.host, port=opts.port, protocol_log=opts.log_protocol))
