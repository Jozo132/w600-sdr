import sys
import time
import serial
sys.path.insert(0, 'host')
from usb import DEVICE, bootstrap, stage, receiver

with serial.Serial(DEVICE, 115200, timeout=3, exclusive=True) as port:
    bootstrap(port)
    try:
        stage(port, b'print(123)', 0)
    except RuntimeError as err:
        assert 'integrity' in str(err)
    else:
        raise AssertionError('Accepted bad CRC')
    port.write(b"_source=b'partial")
    port.flush()
time.sleep(.4)
with receiver() as port:
    port.write(b'INFO\n')
    assert port.readline() == b'W600SDR 6 burst 1024\n'
print('Rejected incorrect CRC and recovered after interrupted transfer')
