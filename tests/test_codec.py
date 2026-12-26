"""Exercise the actual firmware encoder on the host without accessing MMIO."""
import ctypes as c
import random
import subprocess
import zlib
from pathlib import Path

Path("build/codec.c").write_text("""
#include "../firmware/radio.c"
unsigned encode(uint32_t *p, unsigned n, unsigned bits, uint8_t *out) {
    return pack(p,n,bits,out);
}
unsigned crc(uint8_t *p, unsigned n){ return checksum(p,n); }
""")
subprocess.run(["cc", "-O2", "-fPIC", "-shared", "build/codec.c", "-o", "build/codec.so"], check=True)
lib = c.CDLL("build/codec.so")
lib.crc.restype = c.c_uint32
rng = random.Random(600)
for bits in (8,10):
    for n in (1,2,3,511,512,513,1024):
        raw = ([0, 1023, 0xfffff, 512+512*1024] + [rng.randrange(1<<20) for _ in range(n)])[:n]
        out = c.create_string_buffer(2561)
        size = lib.encode((c.c_uint32*n)(*raw),n,bits,out)
        packed = 0
        for j,word in enumerate(raw):
            values = ((word%1024)-512,min(511,512-word//1024))
            for k,val in enumerate(values):
                packed |= ((val // (1 << (10-bits))) % (1<<bits)) << ((2*j+k)*bits)
        assert size == (2*bits*n+7)//8
        assert out.raw[:size] == packed.to_bytes(size,"little")
        assert lib.crc(out,size) == zlib.crc32(out.raw[:size])
print("14 packing and CRC cases passed")
