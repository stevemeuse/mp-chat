MP-Chat

This project is to build a modern chat interface for the ON4KST chat system

- should use the mp-commond framework and styles
- ON4KST can be found at http://www.on4kst.com/chat/start.php
- Another software project that has implemented this is at https://github.com/foldynl/QLog (look for chat capability)
-- I want a different interface, so don't copy any visual style from this project, but use it to learn how to access the chat system
- The interface should resemble an IRC style chat, newest messages on the bottom. 
- Each user should be assigned a different color that is visible against whatever background the user selects. 
- My primary goal is to implement the chat function, but none of the other functions like spotting or other functions.

# MP Chat

IRC-style client for the ON4KST chat. Part of the MP series: **follow `docs/MP-STYLE.md`**
for look, menus, shortcuts, settings, tests, packaging and release. This file only adds
what is specific to this repo.

## Commands

- Run from source: `./mp-chat` or `make run` (`--host H --port P` for this run only;
  `--log-protocol FILE` to capture the raw session)
- Tests: `make test` (offscreen; `tests/fake_kst.py` is a local fake server)
- Packages: `make deb`, `make rpm` (output in `dist/`). Windows zip and Apple Silicon
  `.dmg`: CI only (PyInstaller, `packaging/bundle/`, unsigned trials). A release needs
  Linux and Windows; the `.dmg` is optional, attached only if both Mac jobs pass (GitHub's
  Apple Silicon runners are sometimes all busy, and an unclaimed job is cancelled)
- README images: `make screenshots` (`tools/screenshots.py`, against the fake server)

## Layout

- `kst.py`: the protocol. Pure parsers (`parse_chat_line`, `parse_prompt`,
  `parse_user_line`) and `KstClient` (QTcpSocket, login dialogue, `/sh us` every 60 s,
  logins and logouts found by comparing user lists, reconnect back-off). Only `/sh us`
  waits for the prompt; typed lines never do, so a command without a prompt can't stall
  the queue.
- `colors.py`: background presets and per-callsign colours (hash to a hue, lightness
  pushed until WCAG contrast ≥ 4.8 on the background).
- `widgets.py`: `ChatView` (QTextBrowser; keeps its entries so it can redraw on a new
  background, font size or joins toggle; colours re-checked against tinted lines),
  `UserList`, `InputLine`
- `room.py`: `RoomTab`, one per open room: its own `KstClient`, `ChatView`, `UserList`,
  `InputLine` and `ChatLog`. The window pushes the shared settings in with `apply()`.
- `app.py`: MainWindow (a QTabWidget of RoomTabs; Room menu joins / leaves; unread
  counts on tabs; logins staggered by `STAGGER_MS`; one refused login stops every room),
  menus, `main()`; `setup_dialog.py`; `settings.py` (`rooms` = open rooms in tab order;
  the first build's single `room` setting is migrated in `load()`)
- `history.py`: private per-room history (`history/room-N.jsonl`, JSON lines, full UTC
  time and name), always written, trimmed to a day; replayed faded (`widgets.Replayed`)
  above a "divider" Notice when a tab opens, never on reconnect. Separate from the
  user's log on purpose. Tests turn replay off in `window()` so history can't leak
  between tests.
- `chatlog.py`: daily log per room; `notify.py`: freedesktop notifications over D-Bus
- Passwords: `app.PASSWORDS = Credentials("mp-chat")` (vendored `credentials.py`), entry
  `mp-chat/on4kst` per callsign

## Specific to this app

- `theme.py`, `style.py`, `settings_base.py`, `helpmenu.py`, `credentials.py`, `ruff.toml`,
  `docs/MP-STYLE.md` and `tests/test_vendored.py` are vendored from `../mp-common`:
  never edit them here. Change mp-common, then `make sync-common`.
- Named "MP Chat" (`mp-chat`, package `chat`), an agreed exception to the two-noun rule.
- The chat background is the user's choice (`colors.BACKGROUNDS`), an agreed exception
  to "the canvas is always dark". The default, Follow theme, is MP dark (`BG_COLOR`) with
  a dark theme and MP light (`colors.MP_LIGHT` = `TEXT_COLOR`, with `BG_COLOR` text: MP
  dark inside out) with a light theme. Chosen by the user on 2026-12-18 after scoring
  backgrounds against 448 live callsigns.
- No `setApplicationDisplayName` (unlike MP-STYLE's start-up): Qt appends the display name
  to every window title that doesn't end with it, so "MP Chat — room" came out "MP Chat —
  room — MP Chat" on X11 and Windows. `app.set_identity()` sets the other names.
- Timestamps are HH:MM UTC as the server stamped them; local notices use the UTC clock.
- Tests set `credentials.keyring = None` (in `tests/__init__.py`) so they never touch the
  real keyring, and set XDG_DATA_HOME so logs don't land in the real folder.
- Multi-room tabs were added after the first build, at the user's request; there's no cap
  on how many rooms.
- App-specific keys: Ctrl+L clear, Ctrl+U refresh users, Ctrl+J logins/logouts,
  Ctrl+W leave room, Ctrl+PgUp/PgDown previous/next room; Ctrl+1…9 pick a tab.

## Known gaps

- Confirmed from a live capture (2026-12-17): the login dialogue, the room menu numbers,
  the room prompt, the `/sh us` format (`tests/data/sh_us_real.txt`), HTML character codes
  in names, one callsign logged in to several rooms at once, and the echo of your own
  room message as an ordinary `HHMMZ CALL Name> text` line.
- Also confirmed live: other stations' messages and `(CALL)` addressed messages, which
  the whole room sees, including replies to us (`tests/data/chat_real.txt`). The server
  turns every `'` we send into `` ` ``, and MP Chat shows what the server sent.
- Not yet seen live: a `/cq` we send and one addressed to us, and any login/logout
  notices from the server.
