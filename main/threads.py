"""One place that starts every thread of the program.

Same pattern as `Thread(target=handle_client, args=(client,)).start()` in
sample_code/03_server.py, with two additions:
  * daemon=True   -> threads never keep the program alive after /quit
  * a last-resort try/except so a bug in ONE thread is shown on screen instead
    of the thread dying silently (or its traceback breaking the input line).
"""
import threading

from .console import say


def spawn(target, *args, name=None):
    thread_name = name or getattr(target, "__name__", "thread")

    def runner():
        try:
            target(*args)
        except Exception as e:                      # noqa: BLE001 (on purpose)
            say(f"[!] Internal error in thread '{thread_name}': {e!r}")

    t = threading.Thread(target=runner, name=thread_name, daemon=True)
    t.start()
    return t
