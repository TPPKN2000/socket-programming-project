"""File transfer: one sender thread per transfer, one receiver per connection.

A file goes through its OWN TCP connection (HI|name|FILE| then FILE|... then
BYE|), so a long transfer never blocks chatting.
"""
import os
import socket
import threading

from . import protocol
from .config import CHUNK, CONNECT_TIMEOUT, FILE_STALL_TIMEOUT, settings
from .console import say
from .utils import fmt_size, safe_filename, unique_path


# --- sending ----------------------------------------------------------------
def start_send(peer, ip, port, path):
    """Start a sender thread (returns immediately)."""
    threading.Thread(target=_send_worker, args=(peer, ip, port, path),
                     daemon=True).start()


def _send_worker(peer, ip, port, path):
    fname = os.path.basename(path)
    try:
        size = os.path.getsize(path)
        s = socket.create_connection((ip, port), timeout=CONNECT_TIMEOUT)
    except OSError as e:
        say(f"[!] Cannot send {fname} to {peer}: {e}")
        return
    try:
        s.settimeout(FILE_STALL_TIMEOUT)
        s.sendall(protocol.frame_hi(settings.name, "FILE"))
        s.sendall(protocol.frame_file_header(fname.replace("|", "_"), size))
        say(f"[*] Sending {fname} ({fmt_size(size)}) to {peer} ...")
        sent, last = 0, -1
        with open(path, "rb") as fh:
            while True:
                chunk = fh.read(CHUNK)
                if not chunk:
                    break
                s.sendall(chunk)
                sent += len(chunk)
                step = sent * 100 // size // 10 * 10
                if 0 < step < 100 and step > last:       # report every 10 %
                    last = step
                    say(f"[*] Sending {fname} ... {step}%")
        s.sendall(protocol.FRAME_BYE)
        say(f"[*] Sending {fname} ... 100%  Done.")
    except OSError as e:
        say(f"[!] Transfer of {fname} to {peer} failed: {e}")
    finally:
        try:
            s.close()
        except OSError:
            pass


# --- receiving --------------------------------------------------------------
def file_receiver(sock, f, sender):
    """Receive loop of one FILE connection (runs in the connection's thread)."""
    try:
        while True:
            ftype = protocol.read_field(f, allow_eof=True)
            if ftype is None or ftype == "BYE":          # sender finished
                break
            if ftype != "FILE":
                raise ValueError(f"unknown frame {ftype!r}")
            fname = safe_filename(protocol.read_field(f))
            size = int(protocol.read_field(f))
            if size < 0:
                raise ValueError("bad size")
            _receive_one(f, sender, fname, size)
    except (OSError, ValueError) as e:
        say(f"[!] File transfer from {sender} failed: {e}")
    finally:
        try:
            f.close()
            sock.close()
        except OSError:
            pass


def _receive_one(f, sender, fname, size):
    os.makedirs(settings.download_dir, exist_ok=True)
    dest = unique_path(settings.download_dir, fname)
    part = dest + ".part"                                # renamed when complete
    say(f"[*] Receiving {fname} ({fmt_size(size)}) from {sender} ...")
    got, last = 0, -1
    try:
        with open(part, "wb") as out:
            while got < size:
                chunk = f.read(min(CHUNK, size - got))
                if not chunk:
                    raise ConnectionError("sender disconnected before the file was complete")
                out.write(chunk)
                got += len(chunk)
                step = got * 100 // size // 10 * 10
                if 0 < step < 100 and step > last:
                    last = step
                    say(f"[*] Receiving {fname} ... {step}%")
        os.replace(part, dest)
    except (OSError, ValueError):
        try:
            os.remove(part)                              # delete the partial file
        except OSError:
            pass
        raise
    say(f"[*] Received {fname} ... 100%  Done. Saved to {dest}")
