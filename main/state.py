"""Data shared by all threads.

ONE re-entrant lock (state.lock) protects every field below. Rule: never do
blocking I/O (connect/send/recv) or print to the screen while holding it:
copy what you need inside `with state.lock:` and act afterwards.
"""
import threading
from collections import defaultdict


class State:
    def __init__(self):
        self.lock = threading.RLock()
        self.stop = threading.Event()          # set on /quit: all threads exit

        self.peers = {}                        # name -> {ip, port, status, last_seen}
        self.chat_conns = {}                   # name -> chat.Conn
        self.unread = defaultdict(list)        # name -> [text, ...]
        self.history = defaultdict(list)       # name -> ["[name] text", ...]
        self.current_partner = None            # name or None
        self.my_status = "online"              # "online" | "away"
        self.last_list = []                    # names in the order of the last /list


state = State()
