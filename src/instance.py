"""Single-instance control socket used on Linux.

The running app listens on a Unix socket. A second launch, or a desktop
keyboard shortcut running surmuy_ctl.py, sends it one command per connection.
This module only uses the standard library so that the shortcut client starts fast.
"""

import os
from pathlib import Path
import socket
import threading

COMMANDS = {
    "show": "Open the chat panel",
    "toggle": "Open or hide the chat panel",
    "region": "Drag a region and send it",
    "desktop": "Send the entire desktop",
    "repeat": "Capture and send the last region again",
    "voice": "Ask a spoken question about the screen (again: send now)",
    "quit": "Quit SurMuy",
    "ocr-watch": "OCR: select a box and watch it",
    "ocr-manual": "OCR: select a box, read only on request",
    "ocr-reread": "OCR: read the box now",
    "ocr-show": "OCR: flash the box outline",
    "ocr-stop": "OCR: stop watching",
}


class AlreadyRunning(Exception):
    pass


def socket_path():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime and Path(runtime).is_dir():
        return Path(runtime) / "surmuy.sock"
    folder = Path(f"/tmp/surmuy-{os.getuid()}")
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder / "surmuy.sock"


def send(command, timeout=2.0):
    """Send a command to the running app. Returns True if it accepted it."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(str(socket_path()))
            client.sendall(command.encode("utf-8") + b"\n")
            return client.recv(16).startswith(b"ok")
    except OSError:
        return False


class ControlServer:
    """Accept commands from other processes and pass each one to handler (on a worker thread)."""

    def __init__(self, handler):
        self.handler = handler
        self.path = socket_path()
        if self.path.exists():
            if send("ping"):
                raise AlreadyRunning()
            self.path.unlink()  # Left behind by a copy that did not exit cleanly.
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        previous = os.umask(0o177)
        try:
            self.server.bind(str(self.path))
        finally:
            os.umask(previous)
        self.server.listen(8)
        self.closed = False
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while not self.closed:
            try:
                connection, _ = self.server.accept()
            except OSError:
                return
            with connection:
                try:
                    connection.settimeout(2)
                    command = connection.recv(256).decode("utf-8", "replace").strip()
                    if command == "ping":
                        connection.sendall(b"ok\n")
                    elif command in COMMANDS:
                        self.handler(command)
                        connection.sendall(b"ok\n")
                    else:
                        connection.sendall(b"unknown\n")
                except OSError:
                    continue

    def close(self):
        self.closed = True
        try:
            self.server.close()
        finally:
            try:
                self.path.unlink()
            except OSError:
                pass
