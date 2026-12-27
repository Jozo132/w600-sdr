"""Measure DMA rearm cadence against the same acquisition's frozen I/Q."""
import struct
import sys
sys.path.insert(0, 'host')
from usb import receiver


def capture(port, mode):
    port.write(f'RUN {mode}\n'.encode())
    header = port.readline().split()
    assert len(header) == 6 and header[-1] == (b'15ffe000' if mode & 32 else b'11ffe000'), header
    ticks, bad, changed, read, written = map(int, header[:5])
    assert (bad, changed, read, written) == (0, 0, 8192, 32768 if mode & 16 else 8192)
    ring = struct.unpack('<512I', port.read(2048))
    frozen = struct.unpack('<1024I', port.read(4096))
    assert max(ring + frozen) < 1 << 20
    if mode & 32:
        print(mode, "HOLD returns frozen word zero")
        assert ring[-1] == frozen[0]
        return
    if mode & 4:
        assert set(ring) == {frozen[-1]}
        print(mode, "all ON holds final word")
        return
    period = 128 if mode & 1 else 64
    if mode & 16:
        # Mixed bursts have a fractional step. Check against the nearest
        # two ADC positions instead of assuming exact phase alignment.
        tail = ring[-(period//4-1):]
        hits = 0
        for i, sample in enumerate(tail):
            pos = 7 + (68*i)//3
            hits += sample in frozen[pos-1:pos+2]
    elif mode & 2:
        tail = ring[-(period-4):]
        hits = sum(v == frozen[7 + 30*(i//4) + 2*(i%4)] for i,v in enumerate(tail))
    else:
        tail = ring[-(period-2):]
        hits = sum(v == frozen[min(1023, 1 + 13*i)] for i,v in enumerate(tail))
    print(mode, ticks, 'ticks,', hits, '/', len(tail), 'aligned,',
          sum(a == b for a,b in zip(ring, ring[1:])), 'equal neighbors', flush=True)
    assert hits == len(tail), (mode, hits, len(tail))


with receiver(rearm=True) as port:
    port.write(b'RUN 34\n')
    extent = []
    for _ in range(5):
        ticks, last, changed = map(int, port.readline().split())
        print('freeze', ticks, 'ticks, last change', last, 'changed', changed)
        assert 0 < changed <= last + 1 <= 1024
        extent.append(last)
    assert all(x < y for x, y in zip(extent, extent[1:]))
    assert extent[0] < 32 and extent[-1] > 1000
    for m in (32, 33, 4, 0, 1, 2, 3, 16, 17, 8, 10, 11):
        capture(port, m)
