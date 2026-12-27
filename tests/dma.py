"""One fixed transient WLAN divisor per experiment, with APB restored before TX."""
import sys
import zlib
import numpy as np
sys.path.insert(0,'host')
from usb import receiver

for d in map(int,sys.argv[1:] or [1,2,4,7]):
    for mode in ('STOP','LIVE'):
        with receiver() as p:
            p.write(f'DMA {d} {mode}\n'.encode())
            head = p.readline()
            assert head.startswith(b'DMA '), head
            data = p.read(2560)
            assert len(data)==2560 and zlib.crc32(data)==int(head.split()[2],16)
            bits = np.unpackbits(np.frombuffer(data,'u1'),bitorder='little')
            x = bits.reshape(-1,10) @ (1<<np.arange(10))
            x[x>=512] -= 1024
            z = x[::2]-1j*x[1::2]
            y = abs(np.fft.fft((z-z.mean())*np.hanning(1024)))
            print(d,mode,len(set(z)),(y.argmax()+512)%1024-512,flush=True)
