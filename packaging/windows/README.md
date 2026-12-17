# Windows build (trial)

MP Chat is a Linux app first (see `docs/MP-STYLE.md`). This folder bundles it for Windows
with PyInstaller, in CI only (the `windows` job in `.github/workflows/build.yml`): nothing
here is used by the Linux packages, and the app itself has no Windows-only code.

- `mp-chat.py`: the bundle's entry point (`python -m chat`).
- `make_ico.py`: renders `data/mp-chat.svg` to the `.exe` icon.

CI builds `mp-chat-<version>-windows.zip`, and a release attaches it: unzip it anywhere
and run `mp-chat.exe`. Settings go in the registry (`HKCU\Software\mp-chat`), logs and
history in `%LOCALAPPDATA%\mp-chat`, the password in the Windows Credential Manager.

Known gaps: no desktop notifications (they use D-Bus); the taskbar button still flashes.
