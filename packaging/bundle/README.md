# Windows and macOS builds (trial)

MP Chat is a Linux app first (see `docs/MP-STYLE.md`). This folder bundles it with
PyInstaller for Windows and for Apple Silicon Macs, in CI only (the `windows` and `macos`
jobs in `.github/workflows/build.yml`): nothing here is used by the Linux packages, and the
app itself has no Windows- or macOS-only code.

- `mp-chat.py`: the bundles' entry point (`python -m chat`).
- `make_icon.py`: renders `data/mp-chat.svg` to the `.exe` icon (`.ico`) or the `.app`
  icon (a `.png` that PyInstaller turns into `.icns`).

A release attaches both, beside the `.deb` and `.rpm`:

- `mp-chat-<version>-windows.zip`: unzip it anywhere and run `mp-chat.exe`. Settings go in
  the registry (`HKCU\Software\mp-chat`), logs and history in `%LOCALAPPDATA%\mp-chat`,
  the password in the Windows Credential Manager.
- `mp-chat-<version>-macos-arm64.dmg`: `MP Chat.app`, ad-hoc signed (Apple Silicon won't
  run code with no signature) but not signed with a Developer ID or notarized, so
  Gatekeeper blocks the first start (see README). Settings go in
  `~/Library/Preferences/com.mp-chat.mp-chat.plist`, logs and history in
  `~/Library/Application Support/mp-chat`, the password in the Keychain.

Known gaps on both: no desktop notifications (they use D-Bus). On macOS, Qt moves menu
items it recognises (About, Quit, and likely Setup as the app's settings) into the
*MP Chat* app menu, so they may not be where the user guide says.
