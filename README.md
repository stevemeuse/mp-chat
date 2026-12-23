# MP Chat

An IRC-style client for the [ON4KST](http://www.on4kst.com/chat/start.php) amateur-radio
chat: one tab per room, as many rooms as you like, the newest messages at the bottom,
each station's callsign in its own colour, and the room's stations in a list beside the chat.

*Part of the MP series: [MP Rotor Control](https://github.com/stevemeuse/mp-rotor-control),
[MP Power Meter](https://github.com/stevemeuse/mp-power-meter),
[MP Rig Display](https://github.com/stevemeuse/mp-rig-display).*

![Full layout](images/full.png)

![Compact layout](images/compact.png)

## Features

- Be in any number of ON4KST rooms at once, each in its own tab (50/70 MHz, 144/432 MHz,
  Microwave, EME, Low Band, kHz, Warc, 28 and 40 MHz, and the IARU Region 2 and 3 rooms).
  A tab with new messages turns cyan (teal in Light), with a small dot when one is for
  you. Each room reconnects by itself.
- Each callsign has its own colour, the same every session. The colours are adjusted to
  stay readable on whichever chat background you pick: MP dark or MP light (following
  the theme by default), black, Solarized dark, paper or white.
- The station list shows call, locator and name, with a filter box. Click a call, in the
  list or in the chat, to start a `/cq` message to that station.
- Messages to you, or that you sent to one station, are tinted blue. Lines that mention
  your callsign or your own highlight words are tinted yellow. Either can raise a
  desktop notification when the window isn't active.
- Logins and logouts can be shown in the chat (off by default).
- Each room's tab opens with its messages from the last 12 hours, faded above a
  divider. The ON4KST server sends no history, so MP Chat keeps a short one of its own.
- A daily log file per room.
- Input history (Up / Down) and Tab completion of callsigns.
- Your password is kept in the system keyring.

## Install

Packages for Debian / Ubuntu / Mint / Raspberry Pi OS (`.deb`) and Fedora (`.rpm`) are on the
[Releases](https://github.com/stevemeuse/mp-chat/releases) page:

    sudo apt install ./mp-chat_*_all.deb
    sudo dnf install ./mp-chat-*.noarch.rpm

**Windows (trial):** the same page has `mp-chat-<version>-windows.zip` once the
Windows build has passed. Unzip it anywhere and run `mp-chat.exe`. It isn't signed, so at the
SmartScreen warning choose *More info*, then *Run anyway*. Desktop notifications don't
work on Windows yet; the taskbar button still flashes.

**macOS, Apple Silicon (trial):** the same page has `mp-chat-<version>-macos-arm64.dmg`
once the Mac build has passed, for M-series Macs (not Intel). MP Chat isn't signed or
notarized by Apple, so macOS blocks the first start, and since macOS 15 Control-click ▸
Open no longer gets past that:

1. Open the `.dmg` and drag **MP Chat** into **Applications**.
2. Open MP Chat. macOS says it couldn't verify the app is free of malware: click
   **Done** (not *Move to Trash*).
3. Open **System Settings ▸ Privacy & Security**, scroll down to **Security**, and click
   **Open Anyway** beside the line about MP Chat. The button is only there for about an
   hour after the blocked start; if it's missing, try opening MP Chat again first.
4. Confirm with your password or Touch ID, then click **Open**.

After that it opens normally, until the next version: each update needs steps 2–4 again.
The password is kept in the macOS Keychain. Desktop notifications don't work on macOS
yet, and macOS may move About, Quit and Setup into the *MP Chat* app menu.

### From source

    sudo apt install python3-pyqt6 python3-keyring      # Fedora: python3-pyqt6 python3-keyring
    git clone https://github.com/stevemeuse/mp-chat
    cd mp-chat && ./mp-chat

You need an ON4KST account (free, at [on4kst.com](http://www.on4kst.com/chat/start.php)).
The first start opens Setup for the callsign, password and room.

## Using it

The user guide (Help ▸ User guide, F1, or [docs/USER_GUIDE.md](docs/USER_GUIDE.md)) covers
every menu. Keys:

| Key | Action |
|---|---|
| Ctrl+, | Setup |
| Ctrl+Shift+R | Reconnect |
| Ctrl+R | Log the chat on / off |
| Ctrl+L | Clear the chat pane |
| Ctrl+U | Refresh the station list |
| Ctrl+T | Join a room (or click **+ Join a room** beside the tabs) |
| Ctrl+W | Leave the room in front |
| Ctrl+PgDown / Ctrl+PgUp | Next / previous room |
| Ctrl+1 … Ctrl+9 | Room tab 1 … 9 |
| Ctrl+J | Show logins and logouts |
| Ctrl+Shift+1 / 2 | Full / Compact layout |
| Ctrl+= / Ctrl+- / Ctrl+0 | Bigger / smaller / normal text |
| Up / Down | Step through what you've sent |
| Tab | Complete a callsign |
| F1 | User guide |
| Ctrl+Q | Quit |

Command line: `--host H` and `--port P` use another server for this run only;
`--log-protocol FILE` writes every line sent and received to FILE (password masked) for
reporting problems; `--profile NAME` runs a second copy with its own settings, room
history and log folder (another callsign).

## The ON4KST protocol

ON4KST is a telnet service at `www.on4kst.org:23000`. After `Login:` / `Password:` and the
room number at `Your choice :`, the room's prompt (`HHMMZ CALL Room chat>`) shows the login
worked. Each room is its own telnet login, so MP Chat opens one connection per tab (a
second or two apart). Messages arrive as `HHMMZ CALL Name> text`, and `(CALL)` at the start of the text
marks a message addressed to CALL. `/sh us` lists the stations, which MP Chat asks for every
minute; comparing one list with the last gives the logins and logouts. The login dialogue
was learned from [QLog](https://github.com/foldynl/QLog)'s KST chat client.

## Building

    make install DESTDIR=/tmp/stage PREFIX=/usr    # the recipe both packages use
    make deb                                       # dist/mp-chat_X.Y.Z_all.deb
    make rpm                                       # dist/mp-chat-X.Y.Z-1.noarch.rpm

## Test

    make test         # offscreen; a fake ON4KST server on 127.0.0.1, never the real one
    make lint         # ruff
    make screenshots  # images/, against the fake server

## To do

- Check a `/cq` sent by us, and one addressed to us, against a live capture (login, station
  list and room messages are already checked).

## Problems

Please report them on [GitHub issues](https://github.com/stevemeuse/mp-chat/issues). A
`--log-protocol` file helps.

## License

GNU GPL v3 or later; see [LICENSE](LICENSE).
