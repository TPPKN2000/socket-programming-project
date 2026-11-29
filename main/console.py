"""Screen output and keyboard loop.

The last line of the screen is always the input line ("> " + what the user has
typed so far). Everything printed by other threads goes ABOVE it:

    1. erase the input line      ("\\r" + "\\033[K")
    2. print the message + newline
    3. redraw "> " + typed text

`_screen_lock` guarantees that only one thread writes to the screen at a time.
"""
import sys
import threading

from .terminal import get_key

PROMPT = "> "
CLEAR_LINE = "\r\033[K"

_screen_lock = threading.Lock()
_buffer = ""                                 # text typed so far (under _screen_lock)


def say(line):
    """Print a line above the input line. Safe to call from any thread."""
    with _screen_lock:
        sys.stdout.write(CLEAR_LINE + line + "\n" + PROMPT + _buffer)
        sys.stdout.flush()


def show_prompt():
    with _screen_lock:
        sys.stdout.write(PROMPT + _buffer)
        sys.stdout.flush()


def input_loop(on_line):
    """Read keys until on_line(text) returns True (quit) or Ctrl+C."""
    global _buffer
    while True:
        ch = get_key()
        if ch is None:
            continue

        if ch in ("\r", "\n"):                               # Enter
            with _screen_lock:
                text, _buffer = _buffer, ""
                # commands stay visible ("> /list"); a chat message is
                # re-printed as "[me] text" by chat.send_text, so erase it.
                sys.stdout.write("\n" if text.startswith("/") else CLEAR_LINE)
                sys.stdout.write(PROMPT)
                sys.stdout.flush()
            try:
                if on_line(text):
                    return
            except Exception as e:                           # noqa: BLE001
                say(f"[!] Internal error while running the command: {e!r}")

        elif ch in ("\b", "\x7f"):                           # Backspace
            with _screen_lock:
                if _buffer:
                    _buffer = _buffer[:-1]
                    sys.stdout.write("\b \b")                # back, erase, back
                    sys.stdout.flush()

        elif ch == "\x03":                                   # Ctrl+C
            return

        elif ch.isprintable():                               # normal character
            with _screen_lock:
                _buffer += ch
                sys.stdout.write(ch)
                sys.stdout.flush()
