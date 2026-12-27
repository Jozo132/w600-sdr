"""Compile the same in-place codecs for the host and check independent vectors."""
import ctypes as c
from pathlib import Path
import subprocess
import tempfile

with tempfile.TemporaryDirectory() as tmp:
    so = Path(tmp)/'codec.so'
    subprocess.run(['cc','-shared','-fPIC','-O2','-x','c','-','-o',so],
        input=b"""
#include "firmware/radio.c"
unsigned encode(uint32_t *p, unsigned n, unsigned b, unsigned d) {
  return b<8 ? compact(p,b,d,(uint8_t*)p) : pack(p,n,b,(uint8_t*)p);
}
""",check=True)
    lib=c.CDLL(str(so))
    words=[(j*17)%1024 + 1024*((j*31)%1024) for j in range(1024)]
    for bits in (2,4,8,10):
        cases = [(1024,d) for d in (1,2,4,8,16)] if bits<8 else [
            (n,1) for n in (1,2,3,5,513,1023,1024)]
        for n,d in cases:
            raw=(c.c_uint32*1024)(*words)
            size=lib.encode(raw,n,bits,d)
            value=0
            limit=1<<(bits-1)
            for j in range(0,n,d):
                block=words[j:j+d]
                for k,v in enumerate((sum((x&1023)-512 for x in block),
                                      sum(512-(x>>10) for x in block))):
                    step={2:32,4:8,8:4,10:1}[bits]
                    y=max(-limit,min(limit-1,v//(d*step)))
                    value|=(y%(2*limit)) << ((2*(j//d)+k)*bits)
            assert size==(n//d*bits+3)//4
            assert bytes(raw)[:size]==value.to_bytes(size,'little')
print('24 native codec tests passed')
