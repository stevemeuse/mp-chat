Name:           mp-chat
Version:        0.0.10
Release:        1%{?dist}
Summary:        IRC-style client for the ON4KST amateur-radio chat
License:        GPL-3.0-or-later
URL:            https://github.com/stevemeuse/mp-chat
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch
Packager:       Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com>

BuildRequires:  make
BuildRequires:  python3
Requires:       python3
%if 0%{?suse_version}
Requires:       python3-PyQt6
%else
Requires:       python3-pyqt6
%endif
Recommends:     python3-keyring

%description
MP Chat logs in to the ON4KST chat (VHF, UHF, microwave, EME, low band and
more) and shows a room the way an IRC client does: newest messages at the
bottom, each station in its own colour, and the room's stations in a list
beside the chat. Messages to you and lines mentioning your callsign are
highlighted, with an optional desktop notification, and the chat can be
written to a daily log file. An ON4KST account is needed.

%prep
%autosetup

%build
# Nothing to build: pure Python.

%install
make install DESTDIR=%{buildroot} PREFIX=%{_prefix} PYTHON=%{__python3}
%if %{defined py_byte_compile}
%py_byte_compile %{__python3} %{buildroot}%{_datadir}/%{name}
%endif

%files
%license LICENSE
%doc README.md
%{_bindir}/%{name}
%{_datadir}/%{name}/
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
%{_datadir}/metainfo/%{name}.metainfo.xml
%{_mandir}/man1/%{name}.1*

%changelog
* Sun Dec 20 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.10-1
- Symbols in station names and chat messages, such as ☕, are now drawn with your colour emoji font instead of a black-and-white one

* Sun Dec 20 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.9-1
- New --profile NAME option: runs a second copy with its own settings (another callsign; it also keeps its own room history and log folder). The window title ends with [NAME]; see the user guide.

* Sun Dec 20 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.8-1
- Bigger text and Smaller text (View menu, Ctrl+= / Ctrl+-) now also resize the line you type in and the station list, not just the chat.

* Sun Dec 20 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.7-1
- Update check: once a day MP Chat asks GitHub for a newer release and offers to download it (Help > Check for updates…; turn it off in Setup).
- Dark title bar stays dark when Always on top is turned on or off (Linux, X11).

* Fri Dec 18 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.6-1
- Windows and macOS: fixed a crash that could happen when the theme changed or a window closed.

* Fri Dec 18 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.5-1
- macOS: a trial build for Apple Silicon Macs, mp-chat-0.0.5-macos-arm64.dmg. It isn't signed by Apple, so the first start needs System Settings > Privacy & Security > Open Anyway (see the README).
- Setup: on macOS the fields now use the dialog's full width.

* Fri Dec 18 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.4-1
- The window title no longer repeats the app name (it read MP Chat — room — MP Chat).
- New chat background, MP light. Follow theme, now the default for new installs, switches between MP dark and MP light with the theme (View > Background).
- Tabs with new messages show a stronger cyan (teal in the Light theme).

* Thu Dec 17 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.3-1
- Windows: the zip now works. The 0.0.2 zip was missing MP Chat itself and Qt, so it couldn't start.

* Thu Dec 17 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.2-1
- Windows: a trial build, mp-chat-0.0.2-windows.zip on the release page. Unzip it and run mp-chat.exe. Desktop notifications don't work on Windows yet.
- The keyring helper now comes from the shared MP code; saved passwords keep working.

* Thu Dec 17 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.1-1
- First release: an IRC-style client for the ON4KST amateur-radio chat, newest messages at the bottom.
- Be in any number of rooms at once, one tab per room: Room > Join a room (Ctrl+T), or + Join a room beside the tabs. A tab with new messages turns a muted cyan, with a dot when one is for you.
- Each callsign has its own colour, kept readable on every chat background (View > Background).
- Station list with call, locator and name, and a filter. Click a callsign to start a /cq message; Tab completes callsigns.
- Messages to you and lines mentioning your callsign are highlighted, with an optional desktop notification.
- Each room's tab opens with its messages from the last 12 hours, faded above a divider (the server sends no history).
- Optional daily log of each room (Main > Log the chat, Ctrl+R). The password is kept in the system keyring.
