"""Read ONE key without waiting for Enter (Windows and Linux/macOS)."""
import os
import sys

from .config import DISABLE_QUICKEDIT

if os.name == "nt":
    import msvcrt

    os.system("")  # fallback: enables ANSI escape codes (\033[K) on Windows 10+

    def get_key():
        """Return one character, or None for keys we ignore (arrows, F1..F12)."""
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):          # special keys send 2 codes
            msvcrt.getwch()
            return None
        return ch

    def setup_terminal():
        """Enable ANSI codes explicitly and (optionally) switch QuickEdit off:
        with QuickEdit a mouse click in the console PAUSES every write to the
        screen, so all threads that call say() would freeze."""
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.windll.kernel32
            k32.GetStdHandle.restype = wintypes.HANDLE
            k32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            k32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]

            def get_mode(h):
                m = wintypes.DWORD()
                return m.value if k32.GetConsoleMode(h, ctypes.byref(m)) else None

            h_in, h_out = k32.GetStdHandle(-10), k32.GetStdHandle(-11)
            out_mode = get_mode(h_out)
            if out_mode is not None:
                k32.SetConsoleMode(h_out, out_mode | 0x0004)    # VIRTUAL_TERMINAL_PROCESSING
            in_mode = get_mode(h_in)
            if in_mode is not None and DISABLE_QUICKEDIT:
                k32.SetConsoleMode(h_in, (in_mode | 0x0080) & ~0x0040)  # EXTENDED_FLAGS, no QUICK_EDIT
            return (k32, h_in, in_mode)
        except Exception:                                       # noqa: BLE001
            return None

    def restore_terminal(old):
        if old is not None and old[2] is not None:
            try:
                old[0].SetConsoleMode(old[1], old[2])
            except Exception:                                   # noqa: BLE001
                pass
else:
    import codecs
    import select
    import termios
    import tty

    _decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def _ready(fd):
        return bool(select.select([fd], [], [], 0.05)[0])

    def _skip_escape_sequence(fd):
        """Swallow what follows ESC (arrow keys, F-keys) without ever blocking:
        a lone ESC key press must not freeze the keyboard loop."""
        if not _ready(fd):
            return                                  # lone ESC
        nxt = os.read(fd, 1)
        if nxt == b"[":                             # CSI: ESC [ ... final byte @..~
            while _ready(fd):
                c = os.read(fd, 1)
                if not c or 0x40 <= c[0] <= 0x7E:
                    break
        elif nxt == b"O" and _ready(fd):            # SS3 (F1-F4): one more byte
            os.read(fd, 1)

    def get_key():
        fd = sys.stdin.fileno()
        while True:
            b = os.read(fd, 1)
            if not b:                               # EOF -> behave like Ctrl+C
                return "\x03"
            if b == b"\x1b":
                _skip_escape_sequence(fd)
                return None
            ch = _decoder.decode(b)                 # UTF-8 may need several bytes
            if ch:
                return ch

    def setup_terminal():
        old = termios.tcgetattr(sys.stdin)
        tty.setcbreak(sys.stdin.fileno())           # keys arrive one by one, no echo
        return old

    def restore_terminal(old):
        if old is not None:
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old)
