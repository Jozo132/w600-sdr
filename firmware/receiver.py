# W600 MicroPython receiver, loaded through UART0 into RAM at connection.
import gc
import sys
import time
import ubinascii
import uctypes as u


def regs(address, count):
    return u.struct(address, {'v': (u.ARRAY, count | u.UINT32)}, u.NATIVE).v


uart = regs(0x40010800, 13)
spi = regs(0x40011400, 4)
clk = regs(0x40000700, 5)
bbp = regs(0x40000b00, 3)
rx = regs(0x40000a1c, 1)
mac = regs(0x400014c8, 2)
adc = regs(0x4001c000, 1024)


def rf(word):
    spi[2] = (word << 10) & 0xffffffff
    spi[0] = 1
    for _ in range(100):
        if not spi[1] & 0x40000:
            return
    raise RuntimeError('RF timeout')


def tune(mhz):
    frac = ((mhz - 2400) * 262144 + 7) // 15
    bank = 0xa5f0 if mhz >= 2460 else 0xa200
    mac[1] = 0x190
    rf(0x20000 | (bank + (frac >> 16)))
    rf(0x40000 | (frac & 65535))
    mac[1] = 0x19c
    time.sleep_ms(5)


def initialize():
    if clk[4] != 0x20212 or not bbp[2] & 0x4000000 or mac[1]:
        raise RuntimeError('clock or radio busy')
    clk[2] = 0
    clk[1] |= 0x78
    mac[0] &= 0xfeffffff
    mac[1] = 0x190
    # W60x SDK 20 MHz receiver table, preserving board trim RF[13].
    for word in (0x605e8,0x82900,0xa8884,0xc7785,0xe030c,0x1027c0,
                 0x122003,0x14dc67,0x166600,0x18fdbc,0x1c7843,0x1e57d6,
                 0x20bfc8,0x220000,0x24fdb4,0x268db6,0x286c84,0x2affff,
                 0xc7784,0xc7785,0x102640,0x146967,0x102641,0x102740,
                 0x145327,0x102741,0x1027c1,0x10cdc0):
        rf(word)
    rx[0] &= 0xe7ffffff
    bbp[0] |= 0x400000
    tune(2437)


def launch():
    import machine
    gc.collect()
    global arena
    arena = bytearray(5120)
    base = (u.addressof(arena)+511) & ~511
    assert base+4608 <= u.addressof(arena)+len(arena)
    code = u.addressof(image)
    assert code % 4 == 0
    vtor = regs(0xe000ed08, 1)
    u.bytearray_at(base, 512)[:] = u.bytes_at(vtor[0], 512)
    regs(base, 128)[15] = code | 1
    initialize()
    vtor[0] = base
