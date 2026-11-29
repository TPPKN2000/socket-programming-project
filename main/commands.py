"""Command-line commands: parsing + one function per command."""
import os

from . import chat, discovery, filetransfer
from .console import say
from .state import state

HELP = """\
Commands:
  /list                    show online users
  /chat <name|number>      open a chat with a user
  <any text>               send a message to the current partner
  /send <file>             send a file to the current partner
  /leave                   close the current chat
  /status <online|away>    change your status
  /help                    show this help
  /quit                    exit"""


def handle_input(line):
    """Run one line typed by the user. Returns True when the program must exit."""
    line = line.strip()
    if not line:
        return False
    if not line.startswith("/"):
        chat.send_text(line)                             # plain text = chat message
        return False

    cmd, _, arg = line[1:].partition(" ")
    cmd, arg = cmd.lower(), arg.strip()
    if cmd == "quit":
        return True
    handler = _COMMANDS.get(cmd)
    if handler is None:
        say(f"[!] Unknown command '/{cmd}'. Type /help.")
    else:
        handler(arg)
    return False


# --- individual commands ------------------------------------------------------
def cmd_list(_arg):
    items = discovery.sorted_peers()
    with state.lock:
        state.last_list = [n for n, _ in items]          # numbers used by /chat 1
        lines = []
        for i, (n, p) in enumerate(items, 1):
            extra = f"  [{len(state.unread[n])} unread]" if state.unread.get(n) else ""
            mark = "  <- chatting" if n == state.current_partner else ""
            lines.append(f"  {i}. {n:<10} ({p['ip']})  {p['status']}{extra}{mark}")
    if not lines:
        say("[*] Nobody else is online.")
    for ln in lines:
        say(ln)


def cmd_chat(arg):
    if not arg:
        say("[!] Usage: /chat <name|number>")
        return
    name, info = discovery.find_peer(arg)
    if name is None:
        say(f"[!] No online user '{arg}'. Use /list.")
        return

    with state.lock:
        existing = state.chat_conns.get(name)
        already = state.current_partner == name and existing is not None
    if already:                                          # say() only OUTSIDE the lock
        say(f"[*] You are already chatting with {name}.")
        return
    if existing is None:
        if chat.connect(name, info) is None:             # error already printed
            return
        head = f"[*] Connected to {name} ({info['ip']}:{info['port']})"
    else:
        head = f"[*] Switched to {name}"

    with state.lock:
        alive = name in state.chat_conns
        if alive:
            state.current_partner = name
            pending = state.unread.pop(name, [])
    if not alive:                                        # lost again while switching
        say(f"[!] Connection with {name} was closed.")
        return
    if pending:
        say(f"{head} - {len(pending)} unread:")
        for t in pending:
            say(f"[{name}] {t}")
    else:
        say(head)


def cmd_send(arg):
    path = os.path.expanduser(arg.strip().strip('"').strip("'"))
    if not path:
        say("[!] Usage: /send <file>")
        return
    with state.lock:
        partner = state.current_partner
        info = dict(state.peers[partner]) if partner in state.peers else None
    if partner is None:
        say("[!] No active chat. Use /chat <name|number> first.")
    elif not os.path.isfile(path):
        say(f"[!] File not found: {path}")
    elif info is None:
        say(f"[!] {partner} is offline - cannot send the file.")
    else:
        filetransfer.start_send(
            filetransfer.FileJob(partner, info["ip"], info["port"], path))


def cmd_leave(_arg):
    partner = chat.leave()
    say(f"[*] Left the chat with {partner}." if partner else "[*] No active chat.")


def cmd_status(arg):
    arg = arg.lower()
    if arg not in ("online", "away"):
        say("[!] Usage: /status <online|away>")
        return
    discovery.set_status(arg)
    say(f"[*] Your status is now {arg}.")


def cmd_help(_arg):
    for ln in HELP.splitlines():
        say(ln)


_COMMANDS = {
    "list": cmd_list,
    "chat": cmd_chat,
    "send": cmd_send,
    "leave": cmd_leave,
    "status": cmd_status,
    "help": cmd_help,
}
