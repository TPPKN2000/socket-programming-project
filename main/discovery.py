"""UDP: presence broadcast, listener, online list, timeouts, status."""
import socket
import threading
import time

from . import protocol
from .config import BROADCAST_INTERVAL, PEER_TIMEOUT, settings
from .console import say
from .state import state

_send_sock = None


def _make_socket(bind):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # Several instances on ONE machine may share the UDP port (before bind!)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):                  # macOS / Linux
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except OSError:
            pass
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    if bind:
        s.bind(("", settings.udp_port))                  # "" = all interfaces
    return s


def start():
    """Create the sending socket and start the broadcaster + listener threads."""
    global _send_sock
    _send_sock = _make_socket(bind=False)
    threading.Thread(target=_listener, daemon=True).start()
    threading.Thread(target=_broadcaster, daemon=True).start()


# --- sending ----------------------------------------------------------------
def send_presence():
    """Broadcast one HELLO now (also used right after /status)."""
    with state.lock:
        status = state.my_status
    msg = protocol.make_hello(settings.name, settings.tcp_port, status)
    try:
        _send_sock.sendto(msg, (settings.bcast, settings.udp_port))
    except OSError:
        pass                                             # network down: retry later


def _broadcaster():
    while not state.stop.is_set():
        send_presence()
        state.stop.wait(BROADCAST_INTERVAL)


def set_status(status):
    with state.lock:
        state.my_status = status
    send_presence()                                      # tell everyone right away


# --- receiving --------------------------------------------------------------
def _handle_hello(data, addr):
    parsed = protocol.parse_hello(data)
    if parsed is None:
        return
    name, port, status = parsed
    if name == settings.name:
        return                                           # my own broadcast

    with state.lock:
        old = state.peers.get(name)
        state.peers[name] = {"ip": addr[0], "port": port, "status": status,
                             "last_seen": time.time()}
    if old is None:
        say(f"[*] {name} is now online ({addr[0]}, {status})")
    elif old["status"] != status:
        say(f"[*] {name} is now {status}")


def _expire_peers():
    now = time.time()
    gone = []
    with state.lock:
        for name, p in list(state.peers.items()):
            if now - p["last_seen"] > PEER_TIMEOUT:
                del state.peers[name]
                gone.append(name)
    for name in gone:
        say(f"[*] {name} went offline")


def _listener():
    s = _make_socket(bind=True)
    s.settimeout(1.0)                                    # wake up to expire peers
    while not state.stop.is_set():
        try:
            data, addr = s.recvfrom(1024)
            _handle_hello(data, addr)
        except socket.timeout:
            pass
        except ConnectionResetError:                     # Windows: ICMP unreachable
            pass
        except OSError:
            break
        _expire_peers()
    s.close()


# --- queries used by commands -----------------------------------------------
def sorted_peers():
    """[(name, info), ...] sorted by name (a copy, safe to use without lock)."""
    with state.lock:
        return sorted(((n, dict(p)) for n, p in state.peers.items()),
                      key=lambda kv: kv[0].lower())


def find_peer(arg):
    """Resolve a name or a /list number to (name, info), or (None, None)."""
    with state.lock:
        if arg.isdigit():
            idx = int(arg) - 1
            names = state.last_list or sorted(state.peers, key=str.lower)
            if 0 <= idx < len(names) and names[idx] in state.peers:
                return names[idx], dict(state.peers[names[idx]])
            return None, None
        for n, p in state.peers.items():
            if n.lower() == arg.lower():
                return n, dict(p)
    return None, None
