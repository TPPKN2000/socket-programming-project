"""TCP acceptor: one thread accepts, one thread per connection receives."""
import socket
import threading

from . import chat, filetransfer, protocol
from .config import HANDSHAKE_TIMEOUT, settings
from .state import state
from .utils import clean


def start():
    """Bind + listen (raises OSError if the port is busy) and start accepting."""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("", settings.tcp_port))
    server.listen(10)
    threading.Thread(target=_accept_loop, args=(server,), daemon=True).start()
    return server


def _accept_loop(server):
    while not state.stop.is_set():
        try:
            sock, addr = server.accept()
        except OSError:
            break
        threading.Thread(target=_handle_incoming, args=(sock, addr),
                         daemon=True).start()


def _handle_incoming(sock, addr):
    """Read the first frame (HI|name|kind|) and hand over to the right receiver."""
    try:
        sock.settimeout(HANDSHAKE_TIMEOUT)
        f = sock.makefile("rb")
        if protocol.read_field(f) != "HI":
            raise ValueError("bad handshake")
        peer = clean(protocol.read_field(f))
        kind = protocol.read_field(f)
        if not peer or kind not in ("CHAT", "FILE"):
            raise ValueError("bad handshake")
        sock.settimeout(None)
    except (OSError, ValueError):
        try:
            sock.close()
        except OSError:
            pass
        return

    if kind == "CHAT":
        chat.serve_incoming(chat.Conn(sock, f, peer, initiator=peer))
    else:
        filetransfer.file_receiver(sock, f, peer)
