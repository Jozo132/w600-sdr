// Bench image. DMA0 reads the BBP head. DMA1 only writes the two factory
// receive states. Both commands terminate before the 16-bit count rollover.
// The lower 2 KiB of RAW is the destination ring, the upper half the pattern.
#include "common.h"
#define ON 0x11ffe000u
#define HOLD 0x15ffe000u
#define SYST R(0xe000e018)
static unsigned command(unsigned mode, unsigned i, unsigned period) {
  // Leave the last two beats frozen to identify exactly what DMA reads
  // while bit 26 is set, before a subsequent rearm hides that sample.
  if (mode & 32)
    return i % period >= period - 2 ? HOLD : ON;
  return (!(mode & 4) && !(i % period)) ? HOLD : ON;
}

static void partial(void) {
  CTRL = 0x01ffe000;
  delay(300);
  CTRL = ON;
  delay(300);
  CTRL = HOLD;
  for (unsigned j = 0; j < 1024; j++)
    RAW[j] = R(0x4001c000 + 4 * j);
  for (unsigned i = 0; i < 5; i++) {
    unsigned start = SYST;
    CTRL = ON;
    delay(i * 35);
    CTRL = HOLD;
    unsigned dt = (start + 160000 - SYST) % 160000;
    unsigned last = 0, changed = 0;
    for (unsigned j = 0; j < 1024; j++) {
      unsigned current = R(0x4001c000 + 4 * j);
      if (current != RAW[j]) {
        last = j;
        changed++;
      }
      RAW[j] = current;
    }
    number(dt, 10);
    send(' ');
    number(last, 10);
    send(' ');
    number(changed, 10);
    send(10);
  }
}
static void ring(unsigned mode) {
  if (mode == 34) {
    partial();
    return;
  }
  unsigned n = 512, period = (mode & 1) ? 128 : 64;
  unsigned burst = mode & 2 ? 128 : 0;
  bool mixed = mode & 16;
  unsigned writer_bytes = mixed ? 32768 : 8192;
  if (mode > 33 || (mixed && burst)) {
    text("ERR mode\n");
    return;
  }
  if ((DMA(36) | DMA(84)) & 1) {
    text("ERR busy\n");
    return;
  }
  volatile uint32_t *p = RAW;
  for (unsigned i = 0; i < n; i++) {
    p[i] = ~0u;
    p[i + n] = command(mode, i, period);
  }
  DMA(16) = 0x4001c000;
  DMA(20) = (uintptr_t)p;
  DMA(28) = (uintptr_t)p;
  DMA(32) = 2048u << 16;
  DMA(40) = 0;
  DMA(44) = (8192u << 8) | burst | 0x58;
  DMA(64) = (uintptr_t)&p[n];
  DMA(68) = 0x40000b08;
  DMA(72) = (uintptr_t)&p[n];
  DMA(80) = 4 * period;
  DMA(88) = 0;
  DMA(92) = (writer_bytes << 8) | (mixed ? 128 : burst) | 0x46;
  CTRL = 0x01ffe000;
  delay(300);
  CTRL = HOLD;
  CTRL = ON;
  unsigned worst = 0, bad = 0, rt = 0, wt = 0;
  unsigned loops = (mode & 8) ? 1024 : 1;
  for (unsigned i = 0; i < loops; i++) {
    unsigned start = SYST;
    DMA(36) = 1;
    DMA(84) = 1;
    unsigned left = 50000;
    while (((DMA(36) | DMA(84)) & 1) && --left) {
    }
    unsigned dt = (start + 160000 - SYST) % 160000;
    if (!left) {
      DMA(36) = 2;
      DMA(84) = 2;
      CTRL = HOLD;
      DMA(4) = 15;
      text("ERR timeout\n");
      return;
    }
    if (dt > worst)
      worst = dt;
    rt = DMA(48);
    wt = DMA(96);
    if (rt != 8192 || wt != writer_bytes)
      bad++;
    DMA(4) = 15;
  }
  unsigned v = CTRL;
  CTRL = HOLD;
  unsigned wrong = 0;
  for (unsigned i = 0; i < n; i++)
    if (p[i + n] != command(mode, i, period))
      wrong++;
  number(worst, 10);
  send(' ');
  number(bad, 10);
  send(' ');
  number(wrong, 10);
  send(' ');
  number(rt, 10);
  send(' ');
  number(wt, 10);
  send(' ');
  number(v, 16);
  send(10);
  // Only the last ring is retained. Return it before reusing the RAM.
  for (unsigned i = 0; i < 4 * n; i++)
    send(PAYLOAD[i]);
  for (unsigned i = 0; i < 1024; i++)
    p[i] = R(0x4001c000 + 4 * i);
  for (unsigned i = 0; i < 4096; i++)
    send(PAYLOAD[i]);
}
__attribute__((section(".text.entry"))) void run(void) {
#ifdef __arm__
  __asm volatile("cpsid i");
#endif

  unsigned baud = 115200;
  if (!tune(2437))
    halt();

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
    } else if (eq(s, "API REARM")) {

      text("OK\n");
    } else if (prefix(s, "SYNC ")) {
      text(s);
      send('\n');
    } else if (prefix(s, "RUN ") && baud == 1000000) {
      s += 4;
      ring(decimal(&s));
    } else
      text("ERR command\n");
  }
}
