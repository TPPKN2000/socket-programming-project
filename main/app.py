"""Program start-up: parse arguments, start the threads, run the keyboard loop."""
import argparse
import sys

from . import chat, commands, console, discovery, server, terminal
from .config import (DEFAULT_BCAST, DEFAULT_DOWNLOADS, DEFAULT_TCP_PORT,
                     DEFAULT_UDP_PORT, settings)
from .state import state
from .utils import clean


def parse_args():
    ap = argparse.ArgumentParser(prog="lanchat", description="LAN Chat & File Sharing")
    ap.add_argument("--name", required=True, help="your display name")
    ap.add_argument("--port", type=int, default=DEFAULT_TCP_PORT,
                    help="TCP port to listen on (different per instance on one PC)")
    ap.add_argument("--udp-port", type=int, default=DEFAULT_UDP_PORT,
                    help="UDP discovery port")
    ap.add_argument("--bcast", default=DEFAULT_BCAST,
                    help="broadcast address (127.255.255.255 when offline, or "
                         "e.g. 192.168.1.255 if 255.255.255.255 does not work)")
    ap.add_argument("--downloads", default=DEFAULT_DOWNLOADS,
                    help="folder for received files")
    return ap.parse_args()


def main():
    args = parse_args()
    name = clean(args.name).strip()
    if not name or "|" in name or len(name) > 32:
        sys.exit("Invalid --name (1-32 characters, no '|').")
    settings.name = name
    settings.tcp_port = args.port
    settings.udp_port = args.udp_port
    settings.bcast = args.bcast
    settings.download_dir = args.downloads

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    if not sys.stdin.isatty():
        sys.exit("lanchat needs an interactive terminal (stdin is not a TTY). "
                 "Run it in a terminal window, not through a pipe or an IDE 'Run' button.")

    try:
        tcp_server = server.start()                      # TCP acceptor thread
    except OSError as e:
        sys.exit(f"Cannot listen on TCP port {settings.tcp_port}: {e} (try --port)")
    print(f"[*] Listening on TCP port {settings.tcp_port}")
    print(f"[*] Broadcasting presence on UDP port {settings.udp_port} (to {settings.bcast})")
    print("[*] Type /help for commands.")

    try:
        discovery.start()                                # UDP broadcaster + listener
    except OSError as e:
        sys.exit(f"Cannot use UDP port {settings.udp_port}: {e}")

    old_tty = terminal.setup_terminal()
    console.show_prompt()
    try:
        console.input_loop(commands.handle_input)        # main thread: keyboard
    except KeyboardInterrupt:
        pass
    finally:
        terminal.restore_terminal(old_tty)
        state.stop.set()
        chat.close_all()
        try:
            tcp_server.close()
        except OSError:
            pass
        print("\n[*] Bye!")
