"""Network self-test (no chat). Run it on BOTH machines to see what works.

    python -m <pkg>.diag info                       show interfaces, can ports be bound?
    python -m <pkg>.diag udp-listen [seconds]       machine B: print every UDP packet on 9999
    python -m <pkg>.diag udp-send                   machine A: broadcast DIAG packets 4 ways
    python -m <pkg>.diag tcp-listen [port]          machine B: wait for one TCP connection
    python -m <pkg>.diag tcp-connect <ip> [port]    machine A: connect to machine B

udp-listen shows WHICH of the 4 ways reaches the other machine; use the best
one as  --bcast <address>  when starting the chat program.
"""
import platform
import socket
import sys
import time

from . import netutil
from .config import DEFAULT_TCP_PORT, DEFAULT_UDP_PORT


def _directed():
    """Directed broadcasts; tolerate an outdated netutil.py instead of crashing."""
    fn = getattr(netutil, "interface_broadcasts", None)
    if fn is None:
        print("WARNING: netutil.py is an OLD version (no interface_broadcasts). "
              "Copy the newest netutil.py, discovery.py and app.py.")
        return []
    return fn()


def _udp(bind_to=None):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except OSError:
            pass
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    if bind_to is not None:
        s.bind(bind_to)
    return s


def info():
    print(f"OS      : {platform.platform()}")
    print(f"Python  : {sys.version.split()[0]}")
    print(f"Hostname: {socket.gethostname()}")
    print(f"Local IPv4 (non-loopback): {netutil.local_ipv4_addresses() or 'none found'}")
    print(f"Directed broadcasts (Linux only): {_directed() or '-'}")
    for label, make in (("UDP %d" % DEFAULT_UDP_PORT, lambda: _udp(("", DEFAULT_UDP_PORT))),
                        ("TCP %d" % DEFAULT_TCP_PORT, _tcp_listener)):
        try:
            make().close()
            print(f"Can bind {label}: yes")
        except OSError as e:
            print(f"Can bind {label}: NO ({e})")
    try:                                   # UDP connect sends nothing: just asks the routing table
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))
        print(f"Default route: yes (primary IP {s.getsockname()[0]})")
        s.close()
    except OSError as e:
        print(f"Default route: NO ({e})  -> 255.255.255.255 will not work on Linux; "
              f"the chat program falls back to the subnet broadcast")


def _tcp_listener(port=DEFAULT_TCP_PORT):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    netutil.allow_quick_rebind(s)
    s.bind(("", port))
    s.listen(1)
    return s


def udp_listen(seconds=20):
    s = _udp(("", DEFAULT_UDP_PORT))
    s.settimeout(1.0)
    print(f"Listening on UDP {DEFAULT_UDP_PORT} for {seconds}s ... (run udp-send on the other machine)")
    seen, end = {}, time.time() + seconds
    while time.time() < end:
        try:
            data, addr = s.recvfrom(1024)
        except socket.timeout:
            continue
        except OSError as e:
            print("recv error:", e)
            continue
        text = data.decode("utf-8", "replace")
        label = text.split("|")[1] if text.startswith("DIAG|") else text[:40]
        if (addr[0], label) not in seen:
            print(f"  RECEIVED from {addr[0]}: {label}")
        seen[(addr[0], label)] = True
    print(f"Done: {len(seen)} different packet(s) received." if seen
          else "Done: NOTHING received (firewall? wrong network? different subnet?)")


def udp_send():
    ips = netutil.local_ipv4_addresses()
    plan = [("limited 255.255.255.255 (OS picks the adapter)", None, "255.255.255.255")]
    plan += [(f"limited 255.255.255.255 via {ip}", ip, "255.255.255.255") for ip in ips]
    plan += [(f"directed {b}", None, b) for b in _directed()]
    for ip in ips:                          # guess a /24 (Windows has no easy netmask API)
        guess = ip.rsplit(".", 1)[0] + ".255"
        plan.append((f"guess /24 {guess} via {ip}", ip, guess))
    done = set()
    for label, src, dest in plan:
        if (src, dest) in done:
            continue
        done.add((src, dest))
        try:
            s = _udp((src, 0) if src else None)
            for _ in range(3):
                s.sendto(f"DIAG|{label}|".encode(), (dest, DEFAULT_UDP_PORT))
                time.sleep(0.2)
            s.close()
            print(f"  sent OK     : {label}")
        except OSError as e:
            print(f"  send FAILED : {label}  ({e})")
    print("Now look at the output of udp-listen on the other machine.")


def tcp_listen(port=DEFAULT_TCP_PORT):
    try:
        srv = _tcp_listener(port)
    except OSError as e:
        print(f"Cannot listen on TCP {port}: {e}")
        return
    srv.settimeout(40)
    print(f"Waiting 40s for one TCP connection on port {port} ... (run tcp-connect on the other machine)")
    try:
        c, addr = srv.accept()
    except socket.timeout:
        print("Nobody connected (firewall blocks the port? wrong IP?)")
        return
    c.settimeout(3)
    try:
        print(f"  connection from {addr[0]}:{addr[1]}, got {c.recv(100)!r}")
        c.sendall(b"pong")
    except OSError as e:
        print("  error:", e)
    c.close()


def tcp_connect(ip, port=DEFAULT_TCP_PORT):
    t0 = time.time()
    try:
        s = socket.create_connection((ip, port), timeout=5)
    except OSError as e:
        print(f"  connect to {ip}:{port} FAILED after {time.time() - t0:.1f}s: {e}")
        print("  refused = nobody listening; timed out = firewall drops it or wrong network")
        return
    s.sendall(b"ping")
    s.settimeout(3)
    try:
        print(f"  connected to {ip}:{port}, reply {s.recv(10)!r}")
    except OSError as e:
        print("  connected, but no reply:", e)
    s.close()


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else "info"
    if cmd == "info":
        info()
    elif cmd == "udp-listen":
        udp_listen(int(a[1]) if len(a) > 1 else 20)
    elif cmd == "udp-send":
        udp_send()
    elif cmd == "tcp-listen":
        tcp_listen(int(a[1]) if len(a) > 1 else DEFAULT_TCP_PORT)
    elif cmd == "tcp-connect" and len(a) > 1:
        tcp_connect(a[1], int(a[2]) if len(a) > 2 else DEFAULT_TCP_PORT)
    else:
        print(__doc__)


main()
