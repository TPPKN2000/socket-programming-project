"""Wire formats. Pure functions: no threads, no shared state.

UDP (one datagram, text):
    HELLO|<name>|<tcp_port>|<online|away>

TCP (byte stream, so every frame carries its own boundaries):
    HI|<name>|<CHAT|FILE>|                 first frame of every connection
    MSG|<length_in_bytes>|<utf-8 text>
    FILE|<filename>|<size_in_bytes>|<raw bytes>
    BYE|

Header fields end with '|'. After the header the receiver reads EXACTLY
<length> / <size> bytes (loops until all of them have arrived).
"""
from .config import MAX_HEADER
from .utils import clean

FRAME_BYE = b"BYE|"


# --- UDP ------------------------------------------------------------------
def make_hello(name, tcp_port, status):
    return f"HELLO|{name}|{tcp_port}|{status}".encode("utf-8")


def parse_hello(data):
    """Return (name, tcp_port, status) or None if the datagram is not valid."""
    parts = data.decode("utf-8", "replace").split("|")
    if len(parts) != 4 or parts[0] != "HELLO":
        return None
    name = clean(parts[1])
    try:
        port = int(parts[2])
    except ValueError:
        return None
    if not name or not (0 < port < 65536):
        return None
    status = parts[3] if parts[3] in ("online", "away") else "online"
    return name, port, status


# --- TCP: building frames ---------------------------------------------------
def frame_hi(name, kind):
    return f"HI|{name}|{kind}|".encode("utf-8")


def frame_msg(text):
    data = text.encode("utf-8")
    return b"MSG|%d|" % len(data) + data         # length counts BYTES, not chars


def frame_file_header(filename, size):
    return f"FILE|{filename}|{size}|".encode("utf-8")


# --- TCP: reading frames ----------------------------------------------------
def read_exact(f, n):
    """Read exactly n bytes from a buffered socket file, or raise."""
    data = f.read(n)
    if data is None or len(data) < n:
        raise ConnectionError("connection closed before all data arrived")
    return data


def read_field(f, allow_eof=False):
    """Read bytes up to the next '|' and return them as text.

    allow_eof: return None (instead of raising) when the peer closed the
    connection cleanly BEFORE the first byte of a new frame."""
    buf = bytearray()
    while True:
        c = f.read(1)
        if not c:
            if allow_eof and not buf:
                return None
            raise ConnectionError("connection closed")
        if c == b"|":
            return buf.decode("utf-8", "replace")
        buf += c
        if len(buf) > MAX_HEADER:
            raise ValueError("header field too long")
