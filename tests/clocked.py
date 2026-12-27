"""Check sequence, CRC, CPU deadlines, heartbeat and stop on real silicon."""
import struct
import sys
import time
import zlib
sys.path.insert(0, 'host')
from usb import receiver

with receiver(clocked=True) as port:
    for freq in (2437, 2442, 2432):
        port.write(f'FREQ {freq}\n'.encode())
        assert port.readline() == b'OK\n'
        port.write(b'CLOCK\n')
        assert port.readline() == b'CLOCK 4096 256\n'
        start = time.monotonic()
        latest = 0
        seen = set()
        for j in range(1100):
            prefix = port.read(4)
            if prefix == b'END\n':
                break
            raw = prefix + port.read(516)
            assert len(raw) == 520
            seq, late, crc = struct.unpack('<HHI', raw[-8:])
            assert seq == j and zlib.crc32(raw[:-8]) == crc
            assert late < 4096
            latest = max(latest, late)
            seen.add(crc)
            if j == 999:
                port.write(b'!')
            elif j < 999 and j%100 == 99:
                port.write(b'+')
        duration = time.monotonic() - start
        assert prefix == b'END\n' and j >= 1000 and len(seen) == j
        print(freq, j, 'packets', round(j*256/duration,1), 'pairs/s, worst lateness',
              latest, 'CPU ticks', flush=True)
