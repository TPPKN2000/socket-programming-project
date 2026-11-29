"""TCP acceptor: one thread accepts, one thread per connection receives.

Reference: Demo_CSocket_thread/Demo_Server.cpp (accept in a loop; every client
gets its OWN thread and the socket is handed to that thread) and
sample_code/03_server.py (accept_incoming_connections + handle_client).
Python version: the thread OWNS the socket and always closes it in `finally`
(the C++ demo `delete hConnected` for the same reason).
"""
import socket

from . import chat, filetransfer, netutil, protocol
from .config import FILE_STALL_TIMEOUT, HANDSHAKE_TIMEOUT, settings
from .state import state
from .threads import spawn
from .utils import clean


def start():
    """Bind + listen (raises OSError if the port is busy) and start accepting."""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    netutil.allow_quick_rebind(server)
    server.bind(("", settings.tcp_port))
    server.listen(10)
    spawn(_accept_loop, server, name="tcp-acceptor")
    return server


def _accept_loop(server):
    while not state.stop.is_set():
        try:
            sock, addr = server.accept()
        except OSError:
            break
        spawn(_handle_incoming, sock, addr, name=f"conn-{addr[0]}:{addr[1]}")


def _handle_incoming(sock, addr):
    """Read the first frame (HI|name|kind|) and hand over to the right receiver."""
    f = None
    try:
        try:
            sock.settimeout(HANDSHAKE_TIMEOUT)           # silent clients must not pile up
            f = sock.makefile("rb")
            if protocol.read_field(f) != "HI":
                raise ValueError("bad handshake")
            peer = clean(protocol.read_field(f))
            kind = protocol.read_field(f)
            if not peer or kind not in ("CHAT", "FILE"):
                raise ValueError("bad handshake")
        except (OSError, ValueError):
            return                                       # finally: closes the socket

        if kind == "CHAT":
            sock.settimeout(None)                        # chat may be idle for hours
            netutil.tune_chat_socket(sock)
            chat.serve_incoming(chat.Conn(sock, f, peer, initiator=peer))
        else:
            netutil.enable_keepalive(sock)
            sock.settimeout(FILE_STALL_TIMEOUT)          # sender stalls -> give up
            filetransfer.file_receiver(f, peer)
    finally:
        for closer in (getattr(f, "close", None), sock.close):
            try:
                if closer:
                    closer()
            except OSError:
                pass
