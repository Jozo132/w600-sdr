"""Measure relative ADC levels with alternating manual gain codes."""
import sys
import zlib
import numpy as np
sys.path.insert(0, 'host')
from usb import receiver

levels = [[], []]
with receiver() as port:
    for gain in [1, 0] * 6:
        port.write(('GAIN MANUAL %d\n' % gain).encode())
        assert port.readline() == b'OK\n'
        port.write(b'CAP16 1024 1\n')
        tag, count, crc, elapsed = port.readline().split()
        raw = port.read(2048)
        assert tag == b'DATA' and len(raw) == 2048 and zlib.crc32(raw) == int(crc, 16)
        x = np.frombuffer(raw, 'i1').reshape(-1, 2).astype(float)
        levels[gain].append(np.sqrt(x.var(axis=0).sum()))
for gain, samples in enumerate(levels):
    print(gain, 'median RMS', round(float(np.median(samples)), 2), np.round(samples, 2))
