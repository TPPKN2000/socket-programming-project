"""Socket helpers that hide Windows / Linux / macOS differences.

Every function here is best-effort: if the OS does not support an option the
program keeps working (without that protection).
"""
import os
import socket
import struct
import sys

from .config import (KEEPALIVE_COUNT, KEEPALIVE_IDLE, KEEPALIVE_INTERVAL,
                     SEND_TIMEOUT)


def send_all(sock, data, on_progress=None):
    """Send ALL bytes: loop until everything has left.

    Same idea as the `while (sent < strlen(get))` loop in Socket_WebClient.cpp:
    send() may accept only part of the data, so call it again for the rest."""
    view = memoryview(data)
    sent = 0
    while sent < len(view):
        n = sock.send(view[sent:])
        if n == 0:
            raise ConnectionError("socket connection broken")
        sent += n
        if on_progress:
            on_progress(n)


def allow_quick_rebind(listener):
    """Let a restarted server re-use its port at once.

    Linux/macOS: SO_REUSEADDR only skips the TIME_WAIT delay.
    Windows: SO_REUSEADDR would let TWO programs listen on the same port, so
    we must NOT set it (Windows already allows quick rebinding)."""
    if os.name != "nt":
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)


def enable_keepalive(sock, idle=KEEPALIVE_IDLE, interval=KEEPALIVE_INTERVAL,
                     count=KEEPALIVE_COUNT):
    """Detect a peer that vanished silently (cable pulled, Wi-Fi lost, crash
    of the whole PC). Without it recv() would block forever."""
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if hasattr(socket, "SIO_KEEPALIVE_VALS"):             # Windows
            sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, idle * 1000, interval * 1000))
            return
        if hasattr(socket, "TCP_KEEPIDLE"):                   # Linux
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, idle)
        elif hasattr(socket, "TCP_KEEPALIVE"):                # macOS
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPALIVE, idle)
        if hasattr(socket, "TCP_KEEPINTVL"):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, interval)
        if hasattr(socket, "TCP_KEEPCNT"):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, count)
    except (OSError, ValueError, AttributeError):
        pass


def set_send_timeout(sock, seconds=SEND_TIMEOUT):
    """Limit ONLY send() (receive may wait forever for the next message).
    Windows wants milliseconds (DWORD), Linux/macOS want a struct timeval."""
    try:
        if os.name == "nt":
            val = struct.pack("I", int(seconds * 1000))
        else:
            val = struct.pack("ll", int(seconds), 0)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, val)
    except (OSError, ValueError, struct.error):
        pass


def tune_chat_socket(sock):
    """Settings for a CHAT connection (call after settimeout(None))."""
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # no 40 ms delay
    except OSError:
        pass
    enable_keepalive(sock)
    set_send_timeout(sock)


def local_ipv4_addresses():
    """Non-loopback IPv4 addresses of this PC (used for multi-adapter broadcast)."""
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:                                    # primary interface; UDP connect sends nothing
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


def interface_broadcasts():
    """Directed broadcast address of every IPv4 interface, e.g. 192.168.56.255
    (= address | ~netmask, computed from the interface's IP and netmask).

    Needed when 255.255.255.255 has no route (Linux with NO default gateway,
    e.g. a VMware host-only network: send() fails with 'Network is unreachable').
    Linux only (ioctl); returns [] on Windows/macOS."""
    if not sys.platform.startswith("linux"):
        return []
    try:
        import fcntl
    except ImportError:
        return []
    SIOCGIFADDR, SIOCGIFNETMASK = 0x8915, 0x891B
    found = set()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def query(request, ifname):
        req = struct.pack("256s", ifname.encode()[:15])
        res = fcntl.ioctl(s.fileno(), request, req)
        return struct.unpack("!I", res[20:24])[0]

    try:
        for _, ifname in socket.if_nameindex():
            if ifname == "lo":
                continue
            try:
                addr, mask = query(SIOCGIFADDR, ifname), query(SIOCGIFNETMASK, ifname)
            except OSError:                       # interface without an IPv4 address
                continue
            bcast = addr | (~mask & 0xFFFFFFFF)
            if addr and mask != 0xFFFFFFFF and bcast != addr:
                found.add(socket.inet_ntoa(struct.pack("!I", bcast)))
    except OSError:
        pass
    finally:
        s.close()
    return sorted(found)
