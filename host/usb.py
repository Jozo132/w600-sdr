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


def repl(port):
    port.dtr = False
    port.rts = False
    time.sleep(.15)
    port.dtr = True
    port.rts = True
    time.sleep(1.3)
    banner = port.read_all()
    if b'WinnerMicro module with W600' not in banner:
        raise RuntimeError('Expected the W600 MicroPython boot banner on the CH340')
    port.write(b'\r\x03\x03\r\x01')
    if not port.read_until(b'raw REPL; CTRL-B to exit', 1024).endswith(b'raw REPL; CTRL-B to exit') or not port.read_until(b'>', 16).endswith(b'>'):
        raise RuntimeError('Could not enter the W600 raw REPL')


def bootstrap(port):
    repl(port)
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
def receiver(web=False, clocked=False, rearm=False):
    if sum((web, clocked, rearm)) > 1:
        raise ValueError('Choose only one receiver profile')
    image, api = ('radio', 'ESP' if web else 'RAW')
    if clocked:
        image, api = 'clocked', 'CLOCK'
    if rearm:
        image, api = 'rearm', 'REARM'
    code = (ROOT / 'build' / (image + '.bin')).read_bytes()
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
        import base64
        upload(port, b"image=bytearray(ubinascii.a2b_base64(" + repr(base64.b64encode(code)).encode() +
               b"))\nprint(ubinascii.crc32(image))")
        result = port.read_until(b'\x04>', 512)
        if result.replace(b"\r",b"") != str(zlib.crc32(code)).encode() + b"\n\x04\x04>":
            raise RuntimeError(repr(result))
        upload(port, b'launch()')
        banner = port.read_until(b'NATIVE READY\n', 1024)
        if not banner.endswith(b'NATIVE READY\n'):
            raise RuntimeError(repr(banner))
        port.write(b'FAST\n')
        assert port.readline() == b'OK\n'
        time.sleep(.08)
        port.baudrate = 1000000
        port.write(f'API {api}\n'.encode())
        assert port.readline() == b'OK\n'
        try:
            yield port
        finally:
            port.write(b'STOP\n')
            if port.readline() != b'STOPPED\n':
                raise RuntimeError('No reset acknowledgement')
