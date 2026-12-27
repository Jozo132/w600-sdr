"""One CH340 handle from raw REPL through ESP-SDR command mode."""
from contextlib import contextmanager
from pathlib import Path
import time
import serial
import zlib

ROOT = Path(__file__).resolve().parents[1]
DEVICE = '/dev/serial/by-id/usb-1a86_USB2.0-Serial-if00-port0'


def upload(port, script):
    # This MicroPython predates raw-paste flow control. Pace the REPL.
    for i in range(0, len(script), 100):
        port.write(script[i:i+100])
        time.sleep(.015)
    port.write(b'\x04')
    if port.read(2) != b'OK':
        raise RuntimeError('MicroPython upload failed')


def bootstrap(port):
    time.sleep(1.3)
    banner = port.read_all()
    if b'WinnerMicro module with W600' not in banner:
        raise RuntimeError('Expected the W600 MicroPython boot banner on the CH340')
    port.write(b'\r\x03\x03\r\x01')
    if not port.read_until(b'raw REPL; CTRL-B to exit', 1024).endswith(b'raw REPL; CTRL-B to exit') or not port.read_until(b'>', 16).endswith(b'>'):
        raise RuntimeError('Could not enter the W600 raw REPL')
    source = (ROOT / 'firmware/receiver.py').read_bytes()
    source = b'\n'.join(line.replace(b'    ', b' ') for line in source.splitlines()
                        if line.strip() and not line.lstrip().startswith(b'#'))
    stage(port, source, zlib.crc32(source))
    upload(port, b'import gc\ngc.collect()\nexec(_source.decode())')
    result = port.read_until(b'\x04>', 2048)
    if result != b'\x04\x04>':
        raise RuntimeError(repr(result))


def stage(port, source, expected):
    upload(port, b'import ubinascii\n_source=' + repr(source).encode('ascii') +
           b'\nprint(len(_source), ubinascii.crc32(_source))')
    result = port.read_until(b'\x04>', 512)
    if result.replace(b'\r', b'') != ('%d %d\n' % (len(source), expected)).encode() + b'\x04\x04>':
        raise RuntimeError('Receiver integrity check failed ' + repr(result[:180]))


@contextmanager
def receiver(web=False):
    with serial.Serial(DEVICE, 115200, timeout=3, write_timeout=1, exclusive=True) as port:
        for attempt in range(2):
            try:
                bootstrap(port)
                break
            except RuntimeError:
                if attempt:
                    raise
                port.close()
                time.sleep(.4)
                port.open()
        upload(port, b'session()')
        if (ready := port.readline()) != b'W600 READY\n':
            raise RuntimeError('W600 did not enter receiver mode '+repr(ready+port.read_until(b'\x04>',512)))
        port.baudrate = 1000000
        time.sleep(.08)
        try:
            port.write(b'SYNC usb\n')
            if port.readline() != b'SYNC usb\n':
                raise RuntimeError('UART synchronization failed')
            yield BrowserPort(port) if web else port
        finally:
            port.write(b'STOP\n')
            if not port.read_until(b'STOPPED\n', 12000).endswith(b'STOPPED\n'):
                raise RuntimeError('Receiver did not acknowledge stop. Reset the W600.')
            port.baudrate = 115200
            if not port.read_until(b'\x04>', 512).endswith(b'\x04\x04>'):
                raise RuntimeError('Receiver did not return to MicroPython')
            port.write(b'\x02')


class BrowserPort:
    """Adapt separate MCU frames to the web client's minimum capture size."""
    def __init__(self, port):
        self.port = port
        self.pending = b''

    def write(self, data):
        args = data.split()
        if args[0] not in (b'CAP16', b'CAP20') or len(args) != 3 or args[2] != b'1':
            self.port.write(data)
            self.pending = self.port.readline()
            if self.pending == b'W600SDR 6 burst 1024\n':
                self.pending = b'ESP32SDR 6 burst 4096\n'
            elif self.pending.startswith(b'CAPS '):
                self.pending = self.pending.rstrip()+b' SEGMENTS1024\n'
            return
        count = int(args[1])
        if not 1 <= count <= 4096:
            self.pending = b'ERR samples\n'
            return
        chunks = []
        elapsed = 0
        for offset in range(0, count, 1024):
            n = min(1024, count-offset)
            size = (n*int(args[0][3:])+7)//8
            for _ in range(3):
                self.port.write(b'%s %d 1\n' % (args[0], n))
                tag, length, crc, us = self.port.readline().split()
                if tag != b'DATA' or int(length) != n:
                    raise RuntimeError('Invalid window header')
                raw = self.port.read(size)
                if len(raw) != size or zlib.crc32(raw) != int(crc, 16):
                    raise RuntimeError('Invalid window payload')
                elapsed += int(us)
                if raw not in chunks and (n < 128 or len(set(raw)) > 8):
                    chunks.append(raw)
                    break
            else:
                raise RuntimeError('Repeated or invalid window')
        raw = b''.join(chunks)
        self.pending = b'DATA %d %08x %d\n' % (count, zlib.crc32(raw), elapsed) + raw

    def readline(self):
        return self.read(self.pending.index(b'\n')+1)

    def read(self, size):
        data, self.pending = self.pending[:size], self.pending[size:]
        return data
