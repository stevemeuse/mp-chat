`sh_us_real.txt` is a trimmed `/sh us` reply captured from the live server (50 MHz IARU
Region 2 room, 2026-12-17), between two room prompts.

`sh_us.txt` is reconstructed from the format QLog parses; it covers cases the capture
doesn't (a portable call, a header and a total line).

`chat_real.txt` is room messages captured live the same day: other stations' messages,
addressed `(CALL) text` messages (seen by the whole room), names with spaces and band
lists, accented text, and the echo of our own message (`1636Z N1JFU Steve> test`).
Later the same day: two `(N1JFU)` replies to us, a name with an HTML character code and a
space (`JayK&#10016; IMO`), and our own messages echoed with the server's backtick in
place of each apostrophe (`I'm` comes back as ``I`m``).

Still to capture: a `/cq` sent by us, and one addressed to us.
