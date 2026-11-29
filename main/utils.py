"""Small pure helpers (no sockets, no shared state)."""
import os


def clean(text):
    """Remove control characters (e.g. ANSI escapes sent by a malicious peer)."""
    return "".join(c for c in text if c.isprintable())


def fmt_size(n):
    """1288914 -> '1.2 MB'."""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL",
                 *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
MAX_NAME_BYTES = 200


def safe_filename(name):
    """Keep only a plain file name that is valid on BOTH Windows and Linux:
    no folders, no '|', no <>:"?*, no reserved names (CON, NUL, COM1 ...),
    no trailing dot/space, not too long."""
    name = os.path.basename(name.replace("\\", "/"))
    name = "".join("_" if (c in '<>:"|?*' or not c.isprintable()) else c for c in name)
    name = name.strip(" .")
    stem, ext = os.path.splitext(name)
    if stem.upper() in _WIN_RESERVED:
        name = "_" + name
        stem, ext = os.path.splitext(name)
    while len((stem + ext).encode("utf-8")) > MAX_NAME_BYTES and stem:
        stem = stem[:-1]
    return (stem + ext) or "file"


def unique_path(folder, fname):
    """folder/fname, or folder/fname (1) ... if it already exists."""
    path = os.path.join(folder, fname)
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(path):
        path = f"{base} ({i}){ext}"
        i += 1
    return path
