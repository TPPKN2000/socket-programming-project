# LAN Chat & File Sharing (Python, command-line)

Peer-to-peer chat for a local network. Every user runs the same program.
**UDP** is used for discovery/status, **TCP** for chat and file transfer.
Only the Python standard library is needed (Python 3.8+).

## Run

```bash
python -m lanchat --name Quan                       # TCP port 5000
python -m lanchat --name Minh --port 5001           # 2nd instance on the same PC
python -m lanchat --name Lan  --port 5002 --bcast 127.255.255.255   # no network (offline laptop)
```

| Option | Meaning | Default |
|---|---|---|
| `--name` | display name (required, no `\|`) | - |
| `--port` | TCP listening port (use a different one per instance on one PC) | 5000 |
| `--udp-port` | UDP discovery port | 9999 |
| `--bcast` | broadcast address. If peers do not see each other, try your subnet broadcast, e.g. `192.168.1.255` | 255.255.255.255 |
| `--downloads` | folder for received files | downloads |

Windows: allow Python through **Windows Defender Firewall** (private networks), otherwise UDP broadcasts and incoming TCP connections are blocked.

## Commands

| Command | Description |
|---|---|
| `/list` | online users: number, name, IP, status (+ unread count) |
| `/chat <name\|number>` | open a chat (TCP) or switch to an existing one; shows unread messages |
| `<any text>` | send to the current partner |
| `/send <file>` | send a file to the current partner (own thread, progress %) |
| `/leave` | close the current chat |
| `/status <online\|away>` | change status (sent by UDP immediately) |
| `/help`, `/quit` | help / exit |

## Project layout

Run from the folder that contains `lanchat/` (`python -m lanchat ...`).
A module only imports from the modules listed above it:

| Module | Responsibility |
|---|---|
| `config.py` | timeouts, sizes, default ports, `settings` (name, ports, bcast, downloads) |
| `utils.py` | pure helpers: `clean`, `fmt_size`, `safe_filename`, `unique_path` |
| `netutil.py` | socket helpers hiding Windows/Linux differences: `send_all`, keep-alive, send timeout, local IPs |
| `threads.py` | `spawn()`: the one place that starts (guarded, daemon) threads |
| `state.py` | shared data (peers, connections, unread, history, partner, status) + the one lock |
| `terminal.py` | read one key at a time (Windows `msvcrt` / Linux `termios`) |
| `console.py` | `say()` (print above the input line, redraw prompt) + keyboard loop |
| `protocol.py` | wire formats: UDP `HELLO`, TCP frames (`HI`/`MSG`/`FILE`/`BYE`), `read_field`, `read_exact` |
| `discovery.py` | UDP broadcaster + listener, online list, 10 s timeout, status |
| `chat.py` | `Conn`, chat receiver thread, `connect`, `send_text`, `leave` |
| `filetransfer.py` | file sender thread, file receiver (`.part` file, deleted on error) |
| `server.py` | TCP acceptor: reads `HI|name|kind|` and dispatches to chat / file receiver |
| `commands.py` | `/list /chat /send /leave /status /help /quit` |
| `diag.py` | network self-test (`python -m <pkg>.diag info / udp-send / udp-listen / tcp-connect / tcp-listen`) |
| `app.py` | argument parsing, start threads, main loop, clean shutdown |

## Architecture

| Thread | Waits for | Job |
|---|---|---|
| Main | keyboard | read keys, run commands, send messages |
| UDP broadcaster | timer (3 s) | send `HELLO` |
| UDP listener | UDP packets | update online list; drop users silent > 10 s |
| TCP acceptor | new connections | start a receiver thread per **connection** |
| TCP receiver (one per connection) | that socket | CHAT: show messages / FILE: save the file |
| File sender (one per transfer) | - | send a file without blocking the chat |

Shared data (online list, connections, unread, history, current partner, status) is protected by one `RLock` (`state_lock`); all screen output goes through `say()` which holds `screen_lock`.

Typing-while-receiving: the main thread reads one key at a time into `buffer`. `say()` erases the line (`\r\033[K`), prints the message, then redraws `> ` + `buffer`.

## Protocol

```
UDP   HELLO|<name>|<tcp_port>|<online|away>          every 3 s, port 9999

TCP   HI|<name>|<CHAT|FILE>|                         first frame of every connection
      MSG|<length_in_bytes>|<utf-8 text>
      FILE|<filename>|<size_in_bytes>|<raw bytes>
      BYE|
```

Framing: header fields end with `|`; the receiver then reads exactly `<length>` / `<size>` bytes, looping until all arrive. Chat and file use **separate TCP connections**, so a long transfer never delays chat.

## Error handling

- Peer closes/crashes: notice + back to the main prompt, unread kept.
- Connect to an offline user: error message, no crash.
- File not found: error. Transfer interrupted: error on both sides, the `.part` file is deleted.
- Unknown command: `Unknown command ... Type /help`.
- Filenames are sanitised (no path, no `|`), control characters in text are stripped.
- Simultaneous `/chat` by both users: the connection started by the alphabetically smaller name is kept on both sides.

## Test plan

1. **Milestone 1** - `sample_code/01_*`, `02_*`, `Codes/udp_broadcast_demo.py`.
2. **One PC, 3 instances** (3 terminals): `--name A --port 5001`, `--name B --port 5002`, `--name C --port 5003` (add `--bcast 127.255.255.255` if offline). `/list` shows the other two; close one and see "went offline" after ~10 s.
3. **Chat**: A `/chat B`, exchange messages; C writes to A -> A sees `New message from C (1 unread)`; A `/chat C` shows the unread text.
4. **Typing test**: type half a sentence while the other side sends - the typed text must stay on the last line.
5. **File**: `/send somefile.pdf` while chatting; check `downloads/` and compare checksums (`certutil -hashfile` on Windows, `sha256sum` on Linux).
6. **Errors**: kill a peer (Ctrl+C) during chat and during a transfer; `/chat` a user that just left; `/send missing.txt`.
7. **2 real computers** on the same Wi-Fi/LAN for the final demo.

## Wireshark (for the report)

- UDP: capture on the LAN adapter, filter `udp.port == 9999` -> `HELLO|...` packets to 255.255.255.255 every 3 s.
- TCP handshake: filter `tcp.port == 5000` (or the peer's port), run `/chat` -> SYN, SYN-ACK, ACK, then PSH packets with `HI|...` and `MSG|...`.
- Single PC: capture on the **loopback** adapter (Npcap Loopback Adapter on Windows).

## Windows <-> Linux notes

- Messages, file names and sizes use UTF-8 and decimal text, so both systems understand each other.
- File names are made valid for Windows (`a:b?.txt`, `CON.txt`, trailing dots ...) by the receiver.
- On Windows with VPN / VirtualBox / WSL adapters the broadcast is sent from every adapter; if peers still
  do not see each other use `--bcast 192.168.x.255` (your subnet).
- Allow Python in Windows Firewall for BOTH UDP 9999 and the TCP port; on Linux check `ufw status`.
- See `HUONG_DAN_CHINH_SUA.md` for a map "what to change where" and the list of handled failure cases.

## Known limitations

- A typed line longer than the terminal width wraps; redraw only cleans the last row.
- Only ASCII/Unicode printable keys, Backspace and Enter are supported while typing (no cursor movement/history).
