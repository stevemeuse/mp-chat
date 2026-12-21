# MP Chat: User Guide

MP Chat is a client for the ON4KST amateur-radio chat. It shows chat rooms the way an
IRC client does: one tab per room, the newest message at the bottom, each station's
callsign in its own colour, and the stations in the room in a list beside the chat. You
can be in as many rooms as you like at once.

## Getting started

You need an ON4KST account. Registration is free at
[on4kst.com](http://www.on4kst.com/chat/start.php).

The first time it starts, MP Chat opens **Main ▸ Setup…**. Enter your callsign (the
ON4KST login) and your password, tick the rooms you want under **Rooms**, then press OK.
MP Chat logs in to each room, a second or two apart. After that it reopens the same
rooms every time it starts, and reconnects any room whose connection drops.

The password is kept in your desktop's keyring (GNOME Keyring, KWallet). With no keyring,
MP Chat asks for it once each time it starts and doesn't save it.

### Two callsigns at once

Run a second copy with its own settings by giving it a profile name:

    mp-chat --profile club

The profile keeps its own callsign, rooms, layout, window place and the rest, its own
room history, and its own log folder (`~/.local/share/mp-chat/logs-club` unless you pick
another in Setup), and the window title ends with **[club]** so you can tell the
windows apart. A new profile starts from the defaults, so Setup opens for its callsign.
Use the same `--profile` every time, for example in a copy of the desktop launcher.

## Joining a room

Each room you're in has its own tab. To join another room, do any of these:

- click **+ Join a room** at the right end of the tab bar,
- press **Ctrl+T**,
- choose **Room ▸ Join a room…**,
- double-click the empty part of the tab bar.

Each opens a list of the rooms. Pick one and it opens in a new tab and logs in. Rooms
you're already in are ticked and greyed out. When you're in no room at all, the window
shows a **Join a room…** button instead.

## The window

- **Tabs**: one per room. A quiet tab's name is dimmed; when new messages arrive in a
  room you're not looking at, its name turns cyan, or teal in the Light theme (hover
  over it for how many). A small yellow dot means one of them is for you. Drag tabs to
  reorder them; the order is kept. To leave a room, click the × on its tab, middle-click
  the tab, or press **Room ▸ Leave this room** (Ctrl+W).
- **The chat**: each line is `HH:MM <CALL> message`, with the time in UTC as the server
  stamped it. Hover over a callsign to see the station's name. Click a callsign to start
  a message to that station. Links open in your web browser.
- **Highlighted lines**: messages sent to you, or that you sent to one station, have a
  blue tint. Lines that mention your callsign, or one of your extra highlight words,
  have a yellow tint.
- **The station list**: callsign, locator and name. Stations shown in grey are away. Type in
  the **Filter** box to narrow the list by call, locator or name. Click a station to
  start a message to it. The list refreshes every minute.
- **The input line**: type and press Enter to send to the room.
- **The status bar**: what the front room's connection is doing, then LOG while the chat
  is being logged, the front room, and the connections: green **Connected** when every
  room is, yellow **Connected 2/3** when only some are, red **Offline** when none is.
  Hover over it to see each room.

### Earlier messages

The ON4KST server doesn't send any history when you join a room, so MP Chat keeps its own:
a short private history of each room, whether or not **Log the chat** is on. When a
room's tab opens, it starts with that room's messages from the last 12 hours (at most
200), drawn faded, then a divider line (`──── earlier messages, up to 1432Z ────`), then
the live chat. Earlier messages don't raise notifications or light up the tab.
Reconnecting doesn't replay them again. Turn this off in Setup (Chat tab).

### Sending

| Type | What happens |
|---|---|
| `text` | sent to the whole room |
| `/cq CALL text` | sent to one station; the room shows it as `(CALL) text` |
| other `/` commands | sent to the server as they are; any answer appears as grey lines |

Each tab has its own input line: what you type goes to that tab's room. In the input
line, **Up** and **Down** step back through what you've sent. **Tab**
completes a callsign from the station list (type `DL1` and press Tab).

To join or leave rooms, use the **Room** menu, not `/chat`.

## Menus

### Main

- **Setup…** (Ctrl+,): login, room, server, highlights, log and appearance.
- **Reconnect** (Ctrl+Shift+R): log in to every open room again.
- **Log the chat** (Ctrl+R): write every message to a log file, one file a day per room
  (UTC date), such as `2026-12-17 144-432 MHz.log`. The folder is set in Setup; by default
  it's `~/.local/share/mp-chat/logs`.
- **Open the log folder**: shows the log folder in your file manager.
- **Clear the chat** (Ctrl+L): empties the front room's chat pane (the log is kept).
- **Quit** (Ctrl+Q).

### Room

- **Join a room…** (Ctrl+T): the list of rooms, to join one in a new tab.

Below it, the ON4KST rooms, ticked for the ones you're in. Tick a room to join it in a
new tab; untick it to leave. The rooms are:
50/70 MHz, 144/432 MHz, Microwave, EME/JT65, Low Band (160-80m), 50 MHz IARU Region 3, 50 MHz IARU Region 2, 144/432 MHz IARU R 2, 144/432 MHz IARU R 3, kHz (2000-630m), Warc (30,17,12m), 28 MHz, 40 MHz.

- **Leave this room** (Ctrl+W): leaves the room in front and closes its tab.
- **Next room** (Ctrl+PgDown) and **Previous room** (Ctrl+PgUp) step through the tabs;
  **Ctrl+1** to **Ctrl+9** go straight to tab 1 to 9.
- **Refresh the user list** (Ctrl+U): asks for the front room's station list now,
  instead of waiting for the next refresh.

### View

- **Full** (Ctrl+Shift+1): chat, station list and input line.
- **Compact** (Ctrl+Shift+2): the tabs, chat and input line, without the station
  list, for a corner of the screen. Each layout remembers its own window size.
- **Show logins and logouts** (Ctrl+J): shows a line when a station joins or leaves the
  room. MP Chat notices them when the station list refreshes, so they can be up to a
  minute late. They are off by default because busy rooms have a lot of them.
- **Background**: the chat's background. Follow theme (the default: MP dark with the
  Dark theme, MP light with the Light theme), MP dark, MP light, Black, Solarized dark,
  Paper and White. Callsign colours are adjusted for each background so they stay
  readable.
- **Bigger text** (Ctrl+=), **Smaller text** (Ctrl+-), **Normal text size** (Ctrl+0):
  the chat, the line you type in and the station list, in every room.
- **Always on top**: keeps the window above the others.
- **Theme**: System, Light or Dark for the menus, dialogs and title bar.

### Help

- **User guide** (F1): this guide.
- **ON4KST chat (web)**: the ON4KST website, for your account and the web chat.
- **Check for updates…**: asks GitHub for a newer MP Chat now (see Updates).
- **About MP Chat**.

Right-click the chat for Copy, Select all, Leave the room, the layouts, Always on top and
Setup. Right-click a tab to leave its room or join another.

## Setup

- **Connection**: callsign and password. Under **Server**, the host and port are
  normally `www.on4kst.org` and `23000`.
- **Rooms**: tick the rooms to be in; each opens in its own tab.
- **Chat**: **Also highlight** takes extra words to highlight, separated by commas
  (your locator, a band). **Desktop notification** pops up a notice for a message to you
  or mentioning you while MP Chat isn't the active window. **Show logins and logouts**
  is the same as the View menu item. **Open each room with its recent messages**
  replays the last 12 hours when a tab opens (see Earlier messages). **Log** turns logging on and picks its folder.
- **Appearance**: chat background and theme.
- **Appearance** also has **Check GitHub for a newer version once a day** (see Updates).

## Updates

Once a day, a few seconds after it starts, MP Chat asks GitHub whether there's a
newer release. If there is, a window shows what's new, with three buttons:

- **Download** opens the right file in your web browser: the `.deb` or `.rpm` if you
  installed a package, the Windows zip, or the Mac `.dmg`. Install it as you did the first
  time; MP Chat installs nothing itself. Run from the source tree, it opens the
  release page instead.
- **Skip this version**: no more reminders until the next release.
- **Later**: ask again tomorrow.

**Help ▸ Check for updates…** asks straight away, and also says when you're up to date or
GitHub couldn't be reached. To stop the daily check, clear **Check GitHub for a newer
version once a day** in Setup. Nothing about you or your station is sent: only a request
for the latest release.

## Problems

- **"Wrong password!" or "Unknown user"**: MP Chat stops trying in every room, so a bad
  password doesn't keep hitting the server. Fix it in Setup and press OK.
- **To report a problem**, run MP Chat from a terminal with
  `mp-chat --log-protocol ~/kst.log`. It writes every line sent and received to that
  file, marked with the room number (with the password masked). Attach the file to the report.
