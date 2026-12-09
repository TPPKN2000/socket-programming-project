"""UDP: presence broadcast, listener, online list, timeouts, status.

Reference: Codes/udp_broadcast_demo.py (SO_REUSEADDR/SO_REUSEPORT before bind,
bind to "", ignore my own HELLO, decode with errors="replace").
"""
import socket
import time

from . import netutil, protocol
from .config import (BCAST_REFRESH_CYCLES, BROADCAST_INTERVAL, DEFAULT_BCAST,
                     MAX_PEERS, PEER_TIMEOUT, settings)
from .console import say
from .state import state
from .threads import spawn

_send_sock = None
_local_ips = []                 # cached by the broadcaster thread
_directed = []                  # e.g. ['192.168.56.255'] (Linux), same cache
_warned = False                 # "cannot broadcast" is shown once, not every 3 s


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
    """Bind the UDP port (raises OSError if impossible) and start 2 threads."""
    global _send_sock
    listener_sock = _make_socket(bind=True)              # fail fast, in the main thread
    _send_sock = _make_socket(bind=False)
    spawn(_listener, listener_sock, name="udp-listener")
    spawn(_broadcaster, name="udp-broadcaster")


# --- sending ----------------------------------------------------------------
def _send_from_interface(ip, msg):
    """Send from ONE local adapter (Windows sends 255.255.255.255 through the
    first adapter only, so PCs with VPN / VirtualBox / WSL adapters would not
    reach the real LAN)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.bind((ip, 0))
        s.sendto(msg, (settings.bcast, settings.udp_port))
    finally:
        s.close()


def send_presence():
    """Broadcast one HELLO now (also used right after /status)."""
    global _warned
    with state.lock:
        status = state.my_status
    msg = protocol.make_hello(settings.name, settings.tcp_port, status)

    sent, error = False, None
    if settings.bcast != DEFAULT_BCAST:                  # the user chose the address
        try:
            _send_sock.sendto(msg, (settings.bcast, settings.udp_port))
            sent = True
        except OSError as e:
            error = e
    else:
        if len(_local_ips) > 1:                          # several adapters (Windows quirk)
            for ip in list(_local_ips):
                try:
                    _send_from_interface(ip, msg)
                    sent = True
                except OSError as e:
                    error = e
        else:
            try:
                _send_sock.sendto(msg, (settings.bcast, settings.udp_port))
                sent = True
            except OSError as e:
                error = e
        # No route for 255.255.255.255 (VMware host-only, no gateway) or several
        # networks: also use each interface's own broadcast address.
        directed = list(_directed)
        if directed and (not sent or len(directed) > 1):
            for addr in directed:
                try:
                    _send_sock.sendto(msg, (addr, settings.udp_port))
                    sent = True
                except OSError as e:
                    error = e

    if sent:
        _warned = False
    elif not _warned:
        _warned = True
        say(f"[!] Cannot broadcast presence: {error}. Check the network, "
            f"or use --bcast <subnet broadcast address>.")


def _broadcaster():
    global _local_ips, _directed
    cycle = 0
    while not state.stop.is_set():
        if cycle % BCAST_REFRESH_CYCLES == 0:            # may be slow -> own thread
            _local_ips = netutil.local_ipv4_addresses()
            _directed = netutil.interface_broadcasts()
        cycle += 1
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
    if name.lower() == settings.name.lower():
        return                                           # my own broadcast

    with state.lock:
        old = state.peers.get(name)
        if old is None and len(state.peers) >= MAX_PEERS:
            return                                       # flooding protection
        state.peers[name] = {"ip": addr[0], "port": port, "status": status,
                             "last_seen": time.monotonic()}
    if old is None:
        say(f"[*] {name} is now online ({addr[0]}, {status})")
    elif old["status"] != status:
        say(f"[*] {name} is now {status}")


def _expire_peers():
    now = time.monotonic()
    gone = []
    with state.lock:
        for name, p in list(state.peers.items()):
            if now - p["last_seen"] > PEER_TIMEOUT:
                del state.peers[name]
                gone.append(name)
    for name in gone:
        say(f"[*] {name} went offline")


def _listener(s):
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
