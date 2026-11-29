"""Constants and runtime settings (filled in by app.main from the command line)."""

# --- timing ---------------------------------------------------------------
BROADCAST_INTERVAL = 3      # seconds between presence messages
PEER_TIMEOUT = 10           # seconds without HELLO -> user is offline
CONNECT_TIMEOUT = 5         # seconds for TCP connect()
HANDSHAKE_TIMEOUT = 5       # seconds to receive the first "HI" frame
FILE_STALL_TIMEOUT = 30     # seconds without file data -> transfer failed

SEND_TIMEOUT = 10           # seconds a chat send() may block (peer frozen / not reading)
KEEPALIVE_IDLE = 30         # seconds of silence before TCP keep-alive probes start
KEEPALIVE_INTERVAL = 10     # seconds between probes
KEEPALIVE_COUNT = 3         # failed probes before the connection is declared dead
BCAST_REFRESH_CYCLES = 10   # re-detect local network interfaces every N broadcasts

# --- sizes ----------------------------------------------------------------
CHUNK = 64 * 1024           # file transfer block size
MAX_HEADER = 512            # max bytes of one header field
MAX_MSG = 1024 * 1024       # max bytes of one chat message
MAX_PEERS = 256             # max entries in the online list (anti flooding)
MAX_HISTORY = 1000          # max stored lines per chat history / unread list

# --- platform switches ------------------------------------------------------
DISABLE_QUICKEDIT = True    # Windows: clicking in the console would FREEZE all output

# --- defaults -------------------------------------------------------------
DEFAULT_UDP_PORT = 9999
DEFAULT_TCP_PORT = 5000
DEFAULT_BCAST = "255.255.255.255"
DEFAULT_DOWNLOADS = "downloads"


class Settings:
    """Values chosen at start-up (read-only afterwards)."""

    def __init__(self):
        self.name = ""
        self.tcp_port = DEFAULT_TCP_PORT
        self.udp_port = DEFAULT_UDP_PORT
        self.bcast = DEFAULT_BCAST
        self.download_dir = DEFAULT_DOWNLOADS


settings = Settings()
