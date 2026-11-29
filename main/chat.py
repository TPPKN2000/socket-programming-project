"""TCP chat connections.

One CHAT connection per peer. Each connection has its own receiver thread
(`chat_receiver`) which shows incoming messages. Sending happens in the main
thread (`send_text`).
"""
import socket
import threading

from . import netutil, protocol
from .config import CONNECT_TIMEOUT, MAX_HISTORY, MAX_MSG, settings
from .console import say
from .state import state
from .threads import spawn
from .utils import clean


class Conn:
    """A TCP chat connection to one peer."""

    def __init__(self, sock, rfile, peer, initiator):
        self.sock = sock
        self.rfile = rfile                  # buffered reader on the socket
        self.peer = peer                    # name of the other side
        self.initiator = initiator          # name of the side that connect()ed
        self._send_lock = threading.Lock()

    def send(self, data):
        with self._send_lock:
            netutil.send_all(self.sock, data)       # loop until every byte is sent

    def close(self):
        for fn in (lambda: self.sock.shutdown(socket.SHUT_RDWR),
                   self.rfile.close, self.sock.close):
            try:
                fn()
            except OSError:
                pass


def _remember(lines, item):
    """Append to a history/unread list but never let it grow without limit."""
    lines.append(item)
    if len(lines) > MAX_HISTORY:
        del lines[0]


# --- registering connections --------------------------------------------------
def register(conn):
    """Store a new chat connection and return the one that is kept.

    If we already have a connection with this peer (both users typed /chat at
    the same moment) keep the one initiated by the alphabetically smaller
    name, so BOTH sides keep the same connection."""
    with state.lock:
        old = state.chat_conns.get(conn.peer)
        if old is not None and old.initiator.lower() != conn.initiator.lower():
            if old.initiator.lower() < conn.initiator.lower():
                keep, drop = old, conn
            else:
                keep, drop = conn, old
        elif old is not None:
            keep, drop = conn, old                       # reconnect by same side
        else:
            keep, drop = conn, None
        state.chat_conns[conn.peer] = keep
    if drop is not None:
        drop.close()                                     # its receiver exits silently
    return keep


def serve_incoming(conn):
    """Called by server.py for a CHAT connection we accepted."""
    if register(conn) is conn:
        chat_receiver(conn)


def connect(name, info):
    """Open a CHAT connection to a peer. Returns the Conn kept, or None."""
    try:
        s = socket.create_connection((info["ip"], info["port"]), timeout=CONNECT_TIMEOUT)
        netutil.send_all(s, protocol.frame_hi(settings.name, "CHAT"))
        s.settimeout(None)                               # chat may be idle for hours
        netutil.tune_chat_socket(s)
    except OSError as e:
        say(f"[!] Cannot connect to {name} ({info['ip']}:{info['port']}): {e}. "
            f"The user may be offline, or a firewall blocks TCP port {info['port']}.")
        return None
    conn = Conn(s, s.makefile("rb"), name, initiator=settings.name)
    kept = register(conn)
    if kept is conn:
        spawn(chat_receiver, conn, name=f"chat-recv-{name}")
    return kept


# --- receiving ----------------------------------------------------------------
def _deliver(peer, text):
    text = clean(text)
    with state.lock:
        _remember(state.history[peer], f"[{peer}] {text}")
        is_current = (state.current_partner == peer)
        if not is_current:
            _remember(state.unread[peer], text)
            n = len(state.unread[peer])
    if is_current:
        say(f"[{peer}] {text}")
    else:
        say(f"[*] New message from {peer} ({n} unread)")


def chat_receiver(conn):
    """Receive loop of one CHAT connection (runs in its own thread)."""
    reason = "lost"
    try:
        while True:
            ftype = protocol.read_field(conn.rfile)
            if ftype == "MSG":
                n = int(protocol.read_field(conn.rfile))
                if n < 0 or n > MAX_MSG:
                    raise ValueError("bad length")
                text = protocol.read_exact(conn.rfile, n).decode("utf-8", "replace")
                _deliver(conn.peer, text)
            elif ftype == "BYE":
                reason = "left"
                break
            else:
                raise ValueError(f"unknown frame {ftype!r}")
    except OSError:                                      # includes ConnectionError
        reason = "lost"
    except ValueError:
        reason = "protocol error"

    with state.lock:
        owner = state.chat_conns.get(conn.peer) is conn
        if owner:
            del state.chat_conns[conn.peer]
            if state.current_partner == conn.peer:
                state.current_partner = None
    conn.close()
    if owner and not state.stop.is_set():                # silent if WE closed it
        if reason == "left":
            say(f"[*] {conn.peer} closed the chat.")
        else:
            say(f"[!] Connection with {conn.peer} {reason}. Back to the main prompt.")


# --- sending / leaving ------------------------------------------------------------
def send_text(text):
    with state.lock:
        partner = state.current_partner
        conn = state.chat_conns.get(partner) if partner else None
    if partner is None:
        say("[!] No active chat. Use /chat <name|number> first (or /help).")
        return
    if conn is None:
        say(f"[!] Not connected to {partner}. Use /chat again.")
        return
    if len(text.encode("utf-8")) > MAX_MSG:
        say("[!] Message too long.")
        return
    try:
        conn.send(protocol.frame_msg(text))
    except OSError as e:
        say(f"[!] Could not send to {partner}: {e}")
        conn.close()                                     # receiver thread cleans up
        return
    with state.lock:
        _remember(state.history[partner], f"[{settings.name}] {text}")
    say(f"[{settings.name}] {clean(text)}")


def leave():
    """Close the current chat. Returns the partner's name or None."""
    with state.lock:
        partner = state.current_partner
        conn = state.chat_conns.pop(partner, None) if partner else None
        state.current_partner = None
    if conn is not None:
        try:
            conn.send(protocol.FRAME_BYE)
        except OSError:
            pass
        conn.close()
    return partner


def close_all():
    """Say BYE to everybody (used on /quit)."""
    with state.lock:
        conns = list(state.chat_conns.values())
        state.chat_conns.clear()
    for c in conns:
        try:
            c.send(protocol.FRAME_BYE)
        except OSError:
            pass
        c.close()
