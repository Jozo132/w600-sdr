"""Compare the actual MicroPython packing loop with an integer reference."""
import runpy
import sys
import zlib
from types import SimpleNamespace
from unittest.mock import patch

fake = SimpleNamespace(ARRAY=0, UINT32=0, NATIVE=0,
    struct=lambda addr, desc, mode: SimpleNamespace(v=[0]*desc['v'][1]))
with patch.dict(sys.modules, uctypes=fake, ubinascii=zlib):
    fw = runpy.run_path('firmware/receiver.py')

for bits in (8, 10):
    for count in (1, 2, 3, 5, 513, 1023, 1024):
        value = 0
        for j in range(count):
            i, q = (j*17)%1024, (j*31)%1024
            fw['adc'][j] = i + 1024*q
            for k, sample in enumerate((i-512, min(511, 512-q))):
                code = (sample // (2**(10-bits))) % (2**bits)
                value += code << ((2*j+k)*bits)
        size = (count*bits+3)//4
        buf = bytearray(size)
        assert fw['pack'](buf, 0, count, bits) == size
        assert buf == value.to_bytes(size, 'little')
print('14 packing checks passed')
