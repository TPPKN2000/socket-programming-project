"""LAN Chat & File Sharing: UDP discovery + TCP chat/file transfer (console).

Layers (a module only imports from the layers above it):

    config        constants + runtime settings
    utils         pure helpers (text cleaning, sizes, file names)
    netutil       socket helpers that hide Windows/Linux differences
    state         shared data + the lock that protects it
    terminal      read ONE key at a time (Windows / Linux / macOS)
    console       screen output (say) + keyboard loop with line redraw
    threads       spawn(): the ONE place that starts threads (guarded)
    protocol      wire formats: UDP HELLO, TCP framing, read helpers
    discovery     UDP broadcaster + listener (online list, timeouts)
    chat          TCP chat connections: Conn, receiver, send, leave
    filetransfer  file sender thread + file receiver
    server        TCP acceptor: reads the first frame, dispatches
    commands      /list /chat /send /leave /status /help /quit
    app           argument parsing, start threads, main loop
"""
