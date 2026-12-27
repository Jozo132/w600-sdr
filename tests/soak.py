import sys
import time
import zlib
sys.path.insert(0, 'host')
from usb import receiver

with receiver(True) as port:
    start = time.monotonic()
    for bits in [16, 20] * 20:
        port.write(('CAP%d 4096 1\n' % bits).encode())
        tag, count, crc, elapsed = port.readline().split()
        assert tag == b'DATA' and count == b'4096'
        size = 512 * bits
        raw = port.read(size)
        assert len(raw) == size and zlib.crc32(raw) == int(crc, 16)
    print('40 frames passed in %.2f seconds' % (time.monotonic() - start))
