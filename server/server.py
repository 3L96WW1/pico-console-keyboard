#!/usr/bin/env python3
"""Console keyboard bridge.

Serves a touch keyboard web page and forwards key presses to a Raspberry Pi
Pico (or any CircuitPython board) that is plugged into the target machine and
enumerates as a USB HID keyboard.

Layout on the host:

    /opt/console-kbd/server.py     this file
    /opt/console-kbd/index.html    the web page
    /etc/console-kbd/pass          HTTP basic-auth password (chmod 600)

Protocol spoken over the Pico's CDC data port, one command per line:

    T<text>        type text
    K<key>         press a named key (enter, esc, tab, up, f5, ...)
    C<mods>+<key>  press a key with modifiers (ctrl+alt+delete, ctrl+c, ...)
    H<hostname>    hostname shown on the Pico's OLED
    S<seconds>     seconds since local midnight, for the clock
    I<address>     client IP address shown on the OLED
"""

import base64
import datetime
import glob
import json
import os
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import serial

PORT = int(os.environ.get("CONSOLE_KB_PORT", "8090"))
DEVICE = os.environ.get("CONSOLE_KB_DEVICE", "")
BY_ID = os.environ.get("CONSOLE_KB_BY_ID", "/dev/serial/by-id/*-if02")
USER = os.environ.get("CONSOLE_KB_USER", "kbd")
PASS_FILE = os.environ.get("CONSOLE_KB_PASS_FILE", "/etc/console-kbd/pass")
INDEX = os.environ.get("CONSOLE_KB_INDEX", "/opt/console-kbd/index.html")

_lock = threading.Lock()
_ser = None
_announced = False
_last_ip = None


def find_device() -> str:
    """Resolve the Pico's data port; it may re-enumerate as a different tty."""
    if DEVICE:
        return DEVICE
    found = sorted(glob.glob(BY_ID))
    return found[0] if found else "/dev/ttyACM1"


def local_seconds() -> int:
    now = datetime.datetime.now()
    return now.hour * 3600 + now.minute * 60 + now.second


def get_ser():
    global _ser, _announced, _last_ip
    if _ser is None or not getattr(_ser, "is_open", False):
        _ser = serial.Serial(find_device(), 115200, timeout=0.2)
        time.sleep(0.1)
        _announced = False
        _last_ip = None
    if not _announced:
        try:
            _ser.write(("H" + socket.gethostname() + "\n").encode())
            _ser.write(("S%d\n" % local_seconds()).encode())
            _announced = True
        except Exception:
            pass
    return _ser


def write_line(line: str) -> None:
    global _ser
    with _lock:
        try:
            s = get_ser()
            s.write((line + "\n").encode("utf-8", "ignore"))
        except Exception:
            try:
                if _ser is not None:
                    _ser.close()
            except Exception:
                pass
            _ser = None
            raise


def note_ip(ip: str) -> None:
    global _last_ip
    if not ip:
        return
    _last_ip = ip
    try:
        write_line("I" + ip)
    except Exception:
        pass


def password() -> str:
    try:
        with open(PASS_FILE) as f:
            return f.read().strip()
    except OSError:
        return ""


def time_loop() -> None:
    """Keep the Pico's clock and hostname fresh (it has no RTC)."""
    while True:
        time.sleep(20)
        try:
            write_line("H" + socket.gethostname())
            write_line("S%d" % local_seconds())
        except Exception:
            pass


class Handler(BaseHTTPRequestHandler):
    server_version = "console-keyboard"

    def log_message(self, fmt, *args):
        pass

    def _auth_ok(self) -> bool:
        head = self.headers.get("Authorization", "")
        if not head.startswith("Basic "):
            return False
        try:
            raw = base64.b64decode(head[6:]).decode()
        except Exception:
            return False
        user, _, pwd = raw.partition(":")
        return user == USER and pwd == password()

    def _deny(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Console Keyboard"')
        self.end_headers()
        self.wfile.write(b"auth required")

    def do_GET(self):
        if not self._auth_ok():
            return self._deny()
        if self.path.split("?")[0] in ("/", "/index.html"):
            try:
                body = open(INDEX, "rb").read()
            except OSError:
                body = b"index.html missing"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if not self._auth_ok():
            return self._deny()
        if self.path.split("?")[0] != "/send":
            self.send_response(404)
            self.end_headers()
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            data = {}

        note_ip(self.client_address[0])

        kind = data.get("kind")
        try:
            if kind == "text":
                text = str(data.get("value", ""))
                for part in re.split(r"[\r\n]+", text):
                    if part:
                        write_line("T" + part)
            elif kind == "key":
                write_line("K" + str(data.get("value", "")).strip().lower())
            elif kind == "combo":
                mods = [str(m).strip().lower() for m in data.get("mods", []) if m]
                key = str(data.get("key", "")).strip().lower()
                if key:
                    write_line("C" + "+".join(mods + [key]))
        except Exception as exc:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(str(exc).encode())
            return

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')


def main():
    threading.Thread(target=time_loop, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    srv.daemon_threads = True
    print(f"console-keyboard listening on {PORT}, device {find_device()}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
