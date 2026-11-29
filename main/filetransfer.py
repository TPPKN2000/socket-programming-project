"""File transfer: one sender thread per transfer, one receiver per connection.

A file goes through its OWN TCP connection (HI|name|FILE| then FILE|... then
BYE|), so a long transfer never blocks chatting.

Reference: Thread/Demo/ParameterThread/Thread.cpp passes a `MyStruct` to the
thread as its parameter -> here a `FileJob` object is passed to the sender.
"""
import os
import shutil
import socket
from dataclasses import dataclass

from . import netutil, protocol
from .config import CHUNK, CONNECT_TIMEOUT, FILE_STALL_TIMEOUT, settings
from .console import say
from .threads import spawn
from .utils import fmt_size, safe_filename, unique_path


@dataclass
class FileJob:
    """Everything a sender thread needs (like MyStruct in Thread.cpp)."""
    peer: str
    ip: str
    port: int
    path: str


# --- sending ----------------------------------------------------------------
def start_send(job):
    """Start a sender thread (returns immediately)."""
    spawn(_send_worker, job, name=f"file-send-{job.peer}")


def _send_worker(job):
    fname = os.path.basename(job.path)
    try:
        size = os.path.getsize(job.path)
        s = socket.create_connection((job.ip, job.port), timeout=CONNECT_TIMEOUT)
    except OSError as e:
        say(f"[!] Cannot send {fname} to {job.peer}: {e}")
        return
    try:
        s.settimeout(FILE_STALL_TIMEOUT)                 # receiver stalls -> give up
        netutil.enable_keepalive(s)
        netutil.send_all(s, protocol.frame_hi(settings.name, "FILE"))
        netutil.send_all(s, protocol.frame_file_header(fname.replace("|", "_"), size))
        say(f"[*] Sending {fname} ({fmt_size(size)}) to {job.peer} ...")
        sent, last = 0, -1
        with open(job.path, "rb") as fh:
            while sent < size:                           # send EXACTLY <size> bytes
                chunk = fh.read(min(CHUNK, size - sent))
                if not chunk:
                    raise OSError("file became shorter while sending")
                netutil.send_all(s, chunk)
                sent += len(chunk)
                step = sent * 100 // size // 10 * 10
                if 0 < step < 100 and step > last:       # report every 10 %
                    last = step
                    say(f"[*] Sending {fname} ... {step}%")
        netutil.send_all(s, protocol.FRAME_BYE)
        say(f"[*] Sending {fname} ... 100%  Done.")
    except OSError as e:
        say(f"[!] Transfer of {fname} to {job.peer} failed: {e}")
    finally:
        try:
            s.close()
        except OSError:
            pass


# --- receiving --------------------------------------------------------------
def file_receiver(f, sender):
    """Receive loop of one FILE connection (runs in the connection's thread).
    The socket itself is closed by server._handle_incoming (finally)."""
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


def _receive_one(f, sender, fname, size):
    os.makedirs(settings.download_dir, exist_ok=True)
    free = shutil.disk_usage(settings.download_dir).free
    if size > free:
        raise OSError(f"not enough disk space for {fname} "
                      f"({fmt_size(size)} needed, {fmt_size(free)} free)")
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
