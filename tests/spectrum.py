import sys
import zlib
import numpy as np
sys.path.insert(0, 'host')
from usb import receiver

with receiver() as port:
    for freq in (2432, 2437, 2442, 2447):
        port.write(('FREQ %d\n' % freq).encode())
        assert port.readline() == b'OK\n'
        peaks = []
        checksums = set()
        for _ in range(5):
            port.write(b'CAP16 1024 1\n')
            tag, count, crc, elapsed = port.readline().split()
            raw = port.read(2048)
            assert tag == b'DATA' and len(raw) == 2048 and zlib.crc32(raw) == int(crc, 16)
            checksums.add(crc)
            x = np.frombuffer(raw, 'i1').astype(float)
            z = x[::2] - 1j*x[1::2]
            power = abs(np.fft.fft((z-z.mean()) * np.hanning(1024)))**2
            peaks.append((power.argmax().item()+512)%1024-512)
        print(freq, len(checksums), 'unique windows, peak bins', peaks, flush=True)
