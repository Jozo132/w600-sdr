"""Loopback transport for ESP Web SDR. Protocol replies come from the MCU."""
import mimetypes
import os
import re
import secrets
import signal
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import serial

ROOT = Path(__file__).resolve().parents[1]
WEB = Path(os.environ.get("ESP_WEB", ROOT / "build/esp-web-sdr"))
HOST = "127.0.0.1:8766"
DEVICE = "/dev/serial/by-id/usb-1a86_USB2.0-Serial-if00-port0"
LOCK = threading.Lock()


class Session:
    proc = port = key = None

    def close(self):
        if self.proc:
            if self.proc.poll() is None:
                self.proc.terminate()
            self.proc.wait(timeout=25)
            print(self.proc.stdout.read(), flush=True)
            self.proc = None
        if self.port:
            self.port.close()
        self.key = self.port = None

    def open(self):
        if self.proc and self.proc.poll() is None:
            raise RuntimeError("Receiver is busy")
        self.close()
        self.port = serial.Serial(DEVICE, 1000000, timeout=1,
                                  write_timeout=1, exclusive=True)
        try:
            time.sleep(1.3)
            self.proc = subprocess.Popen(
                ["node", "host/load.mjs", "web"], cwd=ROOT,
                stdout=subprocess.PIPE, text=True)
            for line in self.proc.stdout:
                if line.strip() == "READY":
                    self.port.reset_input_buffer()
                    self.key = secrets.token_hex(16)
                    threading.Thread(target=self.monitor, args=(self.proc,), daemon=True).start()
                    return self.key.encode()
            raise RuntimeError("W600 initialization failed")
        except Exception:
            self.close()
            raise

    def monitor(self, proc):
        proc.wait()
        with LOCK:
            if self.proc is proc:
                self.close()

    def command(self, data):
        data = data.strip()
        if not re.fullmatch(rb'[A-Z0-9 ?]+', data):
            raise ValueError("Invalid serial command")
        self.port.write(data+b'\n')
        line = self.port.read_until(b'\n', 512)
        if not line.endswith(b'\n'):
            raise RuntimeError("No complete reply")
        if line.startswith(b'DATA '):
            bits = {b'CAP16': 16, b'CAP20': 20}[data.split()[0]]
            n = int(line.split()[1])
            if not 0 < n <= 4096:
                raise ValueError("Invalid sample count")
            line += self.port.read((n*bits+7)//8)
        return line


session = Session()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, mime="application/octet-stream", status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != HOST:
            return self.send_error(403)
        name = self.path[1:] or "index.html"
        if name not in ("index.html", "radio.js", "app.js", "style.css", "fonts.css",
                        "espargos-logo.svg", "serial-transport.js", "favicon-32x32.png",
                        "favicon-16x16.png", "favicon-194x194.png"):
            return self.send_error(404)
        path = (ROOT / "host" if name == "serial-transport.js" else WEB) / name
        data = path.read_bytes()
        if name == "index.html":
            data = data.replace(b"Raw IQ Capture with Espressif's ESP32 Chips",
                b'W600 &middot; 4 separate 1024-sample bursts &middot; use FFT &le;1024')
            data = data.replace(b'<option>1024</option>',b'<option selected>1024</option>')
            data = data.replace(b'<option selected>2048</option>',b'').replace(b'<option>4096</option>',b'')
            data = data.replace(b'<button id="connect">Connect ESP-SDR',b'<button id="connect">Connect W600')
            data = data.replace(b'I/Q Streaming', b'I/Q bursts')
            data = data.replace(b'<body>', b"""<body><style>
                #openFlasher,#openOther,#openUSB,#firmwareWarning,#chipIdentity{display:none!important}
                </style>""")
        self.send(data, mimetypes.guess_type(name)[0])

    def do_POST(self):
        if self.headers.get("Host") != HOST or self.headers.get("Origin") != "http://"+HOST:
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= 80:
                return self.send_error(400)
            data = self.rfile.read(length)
            with LOCK:
                if self.path == "/open" and data == b"1":
                    reply = session.open()
                elif self.path == "/close" and not session.key:
                    reply = b""
                elif not session.key or self.headers.get("X-Session") != session.key:
                    return self.send(b"Session ended. Reconnect.", "text/plain", 409)
                elif self.path == "/command":
                    reply = session.command(data)
                elif self.path == "/close":
                    session.close()
                    reply = b""
                else:
                    return self.send_error(400)
            self.send(reply)
        except (ValueError, KeyError, RuntimeError, OSError, subprocess.SubprocessError) as err:
            self.send(str(err).encode(), "text/plain", 409)


if __name__ == "__main__":
    if not (WEB / "radio.js").is_file() or not (ROOT / "build/radio.bin").is_file():
        raise SystemExit("Run make web first")
    signal.signal(signal.SIGTERM, lambda *_: exit())
    try:
        ThreadingHTTPServer(("127.0.0.1", 8766), Handler).serve_forever()
    finally:
        with LOCK:
            session.close()
