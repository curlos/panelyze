"""
Only one Panelyze window at a time, like Photoshop: opening Panelyze again brings the open one to the front instead of starting a second copy. Two copies would save into the same folders and settings, load the AI models twice, and could both download or delete the GPU PyTorch.

The first one listens on a local port (only this computer can reach it); a second one finds it there, asks it to come to the front, and closes. From source, each repo folder (the main repo and every spec's worktree) has its own port, like its own output folder, so they still run side by side.
"""

import hashlib
import os
import socket
import sys
import threading

from panelyze.default_settings import DEV_OUTPUT_FOLDER

HELLO = b"panelyze: show yourself\n"
ANSWER = b"panelyze: here\n"
# Set by the window once it's there (GUI.bring_to_front); until then the window shows by itself anyway.
on_show = None
# The port this one holds, until its window closes (see "release").
server = None


def get_port(key=None):
    """
    The port for this Panelyze: the packaged app of this Windows or Mac user (each user has their own), or a repo folder run from source. In the range programs don't keep for themselves (49152 and up); a PC can still have some of it taken (Hyper-V, WSL), and then there's simply no check.
    """
    key = key or DEV_OUTPUT_FOLDER or os.path.expanduser("~")
    return 49152 + int(hashlib.sha1(key.encode()).hexdigest(), 16) % 16000


def claim(port=None):
    """
    True if this is the only Panelyze (it then answers the next ones), False if another one is open (it was asked to come to the front, so this one should close).
    """
    global server
    port = port or get_port()
    listener = socket.socket()
    if sys.platform == "win32":
        # Otherwise Windows can let a second program use the same port.
        listener.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_EXCLUSIVEADDRUSE,  # pyright: ignore[reportAttributeAccessIssue]
            1,
        )
    else:
        # On a Mac, the port can stay unusable for a minute after the last Panelyze closed; this still lets only one listen.
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind(("127.0.0.1", port))
        listener.listen()
    except OSError:
        listener.close()
        # Taken: by another Panelyze, or by some other program (then this one just opens, as before).
        return not is_panelyze_answering(port)
    server = listener
    # Answers at once, even while the window is still starting (the first start can take 15 s).
    threading.Thread(target=answer, args=(listener,), daemon=True).start()
    return True


def release():
    """
    Once the window has closed: Panelyze can be opened again, even while this one still finishes a job in the background.
    """
    global server
    if server:
        server.close()
        server = None


def is_panelyze_answering(port):
    """
    Asks the Panelyze on "port" to come to the front: True if it answered.
    """
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2) as other:
            if sys.platform == "win32":
                import ctypes

                # The window just clicked may come to the front; without this Windows can only flash the open one in the taskbar.
                ctypes.windll.user32.AllowSetForegroundWindow(-1)
            other.sendall(HELLO)
            return other.recv(len(ANSWER)) == ANSWER
    except OSError:
        return False


def answer(listener):
    """
    Answers each Panelyze opened after this one, and brings this window to the front.
    """
    while True:
        try:
            connection, _ = listener.accept()
        except OSError:
            return
        with connection:
            try:
                connection.settimeout(2)
                if connection.recv(len(HELLO)) != HELLO:
                    continue
                connection.sendall(ANSWER)
            except OSError:
                continue
        if on_show:
            try:
                on_show()
            except Exception:
                pass
