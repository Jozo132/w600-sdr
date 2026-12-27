#include "common.h"
// Fixed cadence snapshots. Average the first 32 complex samples of each
// triggered block. The acquisition aperture is shorter than the interval.
#define TICK R(0xe000e018)
#define PERIOD 4096u
static unsigned elapsed(unsigned start) {
  unsigned now = TICK;
  return start >= now ? start - now : start + 160000 - now;
}
static void emit(unsigned n, unsigned bytes) {
  while (bytes--) {
    send(n & 255);
    n >>= 8;
  }
}
static void stream(void) {
  if (R(0xe000e014) != 159999u) {
    text("ERR tick\n");
    return;
  }
  text("CLOCK 4096 256\n");
  delay(30000);
  CTRL = 0x01ffe000;
  delay(300);
  unsigned target = TICK;
  unsigned lease = 320, stop = 0, late = 0;
  unsigned crc = ~0u;
  for (unsigned j = 0;; j++) {
    unsigned dt;
    while ((dt = elapsed(target)) < PERIOD) {
    }
    CTRL = 0x11ffe000;
    target = target >= PERIOD ? target - PERIOD : target + 160000 - PERIOD;
    if (dt - PERIOD > late)
      late = dt - PERIOD > 65535 ? 65535 : dt - PERIOD;
    if (dt >= PERIOD * 2)
      target = TICK;
    if (j && !(j & 255)) {
      emit((j >> 8) - 1, 2);
      emit(late, 2);
      emit(~crc, 4);
      late = 0;
      crc = ~0u;
      if (stop || !--lease)
        break;
    }
    if (UART(28) & 0x3c0) {
      unsigned ch = UART(48) & 255;
      if (ch == '+')
        lease = 320;
      else if (ch == '!')
        stop = 1;
    }
    while (elapsed(target) < 2240) {
    }
    CTRL = 0x15ffe000;
    int a = 0, b = 0;
    for (unsigned k = 0; k < 32; k++) {
      unsigned w = R(0x4001c000u + k * 4);
      a += w & 1023;
      b += (w >> 10) & 1023;
    }
    int i = (a - 16384) >> 5, q = (16384 - b) >> 5;
    i = i > 127 ? 127 : i < -128 ? -128 : i;
    q = q > 127 ? 127 : q < -128 ? -128 : q;
    unsigned pair = (i & 255) | ((q & 255) << 8);
    emit(pair, 2);
    crc ^= pair;
    for (unsigned k = 0; k < 16; k++)
      crc = (crc >> 1) ^ ((0u - (crc & 1u)) & 0xedb88320u);
  }
  CTRL = 0x15ffe000;
  text("END\n");
}
__attribute__((section(".text.entry"))) void run(void) {
#ifdef __arm__
  __asm volatile("cpsid i");
#endif

  unsigned baud = 115200;

  text("NATIVE READY\n");
  unsigned idle = 0;

  char line[80];
  unsigned pos = 0;
  while (1) {
    if (++idle == 300000000)
      halt();
    if (!(UART(28) & 0x3c0))
      continue;
    idle = 0;
    char ch = UART(48) & 255;
    if (ch == '\r')
      continue;
    if (ch != '\n') {
      if (ch < 32 || ch > 126)
        pos = sizeof(line);
      else if (pos < sizeof(line))
        line[pos++] = ch;
      continue;
    }
    if (!pos)
      continue;
    if (pos >= sizeof(line)) {
      pos = 0;
      text("ERR line\n");
      continue;
    }
    line[pos] = 0;
    pos = 0;
    const char *s = line;
    if (eq(s, "STOP")) {
      text("STOPPED\n");
      delay(500000);
      halt();
    } else if (eq(s, "FAST")) {
      text("OK\n");
      delay(100000);
      UART(16) = 0x80001;
      baud = 1000000;
    } else if (eq(s, "API CLOCK")) {

      text("OK\n");
    } else if (prefix(s, "SYNC ")) {
      text(s);
      send('\n');
    } else if (eq(s, "CLOCK") && baud == 1000000)
      stream();
    else if (prefix(s, "FREQ ")) {
      s += 5;
      unsigned f = decimal(&s);
      text(!*s && f >= 2412 && f <= 2462 && tune(f) ? "OK\n" : "ERR freq\n");
    } else if (eq(s, "GAIN MANUAL 1") || eq(s, "GAIN MANUAL 0")) {
      text(rf(s[12] == '1' ? 0x166600 : 0x167e00) ? "OK\n" : "ERR gain\n");
    } else
      text("ERR command\n");
  }
}
