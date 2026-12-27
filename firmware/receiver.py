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


def acquire():
    # Keep bit 29 clear. Enabling the other memory mapping stopped the
    # interpreter on this board. Read the frozen peripheral window directly.
    bbp[2] = 0x01ffe000
    time.sleep_ms(1)
    bbp[2] = 0x11ffe000
    time.sleep_ms(1)
    bbp[2] = 0x15ffe000


def send(data):
    # The console's text output would insert CR bytes into binary frames.
    for value in data:
        left = 1000
        while uart[7] & 63 >= 12:
            left -= 1
            if not left:
                raise RuntimeError('UART timeout')
        uart[8] = value


def pack(out, pos, count, bits):
    shift = 10 - bits
    mask = (1 << bits) - 1
    acc = held = 0
    for j in range(count):
        v = adc[j]
        i = (v & 1023) - 512
        q = 512 - ((v >> 10) & 1023)
        if q == 512:
            q = 511
        pair = ((i >> shift) & mask) | (((q >> shift) & mask) << bits)
        acc |= pair << held
        held += 2 * bits
        while held >= 8:
            out[pos] = acc & 255
            pos += 1
            acc >>= 8
            held -= 8
    if held:
        out[pos] = acc
        pos += 1
    return pos


def capture(buf, count, bits):
    gc.collect()
    before = time.ticks_us()
    acquire()
    elapsed = time.ticks_diff(time.ticks_us(), before)
    pos = pack(buf, 0, count, bits)
    payload = memoryview(buf)[:pos]
    crc = ubinascii.crc32(payload)
    send(('DATA %d %08x %d\n' % (count, crc, elapsed)).encode())
    send(payload)


def session():
    limit = 1024
    gain = 1
    gc.collect()
    buf = bytearray(limit * 5 // 2)
    saved = (clk[1], clk[2], mac[0], mac[1], rx[0], bbp[0], bbp[2], uart[4])
    try:
        initialize()
        send(b'W600 READY\n')
        time.sleep_ms(40)
        uart[4] = 0x80001
        while True:
            line = sys.stdin.readline().strip()
            if not line:
                continue
            if line == 'STOP':
                send(b'STOPPED\n')
                time.sleep_ms(20)
                return
            if len(line) > 79:
                send(b'ERR line\n')
                continue
            answer = 'OK'
            args = line.split()
            try:
                if line.startswith('SYNC '):
                    answer = line
                elif line == 'INFO':
                    answer = 'W600SDR 6 burst 1024'
                elif line == 'CAPS':
                    answer = 'CAPS W600 GAIN RXLIMITS TUNEEXT'
                elif line == 'VERSION?':
                    answer = 'VERSION {"profile":"w600","revision":"unknown"}'
                elif line == 'TRANSPORT?':
                    answer = 'TRANSPORT UART 1000000'
                elif line == 'RANGE?':
                    answer = 'RANGE 2412 2462 1'
                elif line == 'LIMITS?':
                    answer = 'LIMITS {"gain":[0,1,1],"bandwidth":null,"rates":[40000000],"bits":[8,10]}'
                elif line == 'GAIN?':
                    answer = 'GAIN MANUAL %d 0 1 1' % gain
                elif line in ('GAIN MANUAL 0','GAIN MANUAL 1'):
                    gain = int(line[-1])
                    rf(0x166600 if gain else 0x167e00)
                elif args[0] == 'FREQ' and len(args) == 2:
                    freq = int(args[1])
                    if 2412 <= freq <= 2462:
                        tune(freq)
                    else:
                        answer = 'ERR frequency'
                elif args[0] in ('CAP16', 'CAP20') and len(args) == 3:
                    count = int(args[1])
                    if not 1 <= count <= limit:
                        answer = 'ERR samples'
                    elif args[2] != '1':
                        answer = 'ERR rate'
                    else:
                        capture(buf, count, 8 if args[0] == 'CAP16' else 10)
                        continue
                elif line not in ('RELEASE','BANDWIDTH 0'):
                    answer = 'ERR command'
            except (ValueError, OverflowError):
                answer = 'ERR argument'
            send((answer+'\n').encode())
    finally:
        uart[4] = saved[7]
        bbp[2] = saved[6]
        bbp[0] = saved[5]
        rx[0] = saved[4]
        mac[1] = saved[3]
        mac[0] = saved[2]
        clk[2] = saved[1]
        clk[1] = saved[0]
