import sys
import time
import zlib
sys.path.insert(0,'host')
from usb import receiver

with receiver() as p:
    for b in (2,4):
        for d in (1,2,4,8,16):
            start = time.monotonic()
            seen = set()
            p.write(f'BURST {b} {d} 32\n'.encode())
            for j in range(32):
                tag,seq,n,crc = p.readline().split()
                assert tag==b'IQ' and int(seq)==j and int(n)==256*b//d
                data = p.read(int(n))
                assert len(data)==int(n) and zlib.crc32(data)==int(crc,16)
                seen.add(crc)
            print(b,d,len(seen),round(32/(time.monotonic()-start),1),'frames/s',flush=True)
            assert len(seen)==32
