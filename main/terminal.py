"""Read ONE key without waiting for Enter (Windows and Linux/macOS)."""
import os
import sys

if os.name == "nt":
    import msvcrt

    os.system("")  # enable ANSI escape codes (\033[K) in the Windows console

    def get_key():
        """Return one character, or None for keys we ignore (arrows, F1..F12)."""
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):          # special keys send 2 codes
            msvcrt.getwch()
            return None
        return ch

    def setup_terminal():
        return None

    def restore_terminal(_):
        pass
else:
    import termios
    import tty

    def get_key():
        ch = sys.stdin.read(1)
        if ch == "":                        # EOF -> behave like Ctrl+C
            return "\x03"
        if ch == "\x1b":                    # arrow keys: ESC [ A -> ignore
            sys.stdin.read(2)
            return None
        return ch

    def setup_terminal():
        old = termios.tcgetattr(sys.stdin)
        tty.setcbreak(sys.stdin.fileno())   # keys arrive one by one, no echo
        return old

    def restore_terminal(old):
        if old is not None:
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old)
