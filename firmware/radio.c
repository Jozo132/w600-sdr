// W600-PICO, SRAM only. The loader configures the radio before entry.
#include <stdbool.h>
#include <stdint.h>
#define R(a) (*(volatile uint32_t *)(a))
#define UART(off) R(0x40010800u + (off))
#define DMA(off) R(0x40000400u + (off))
#define CTRL R(0x40000b08)
#define RF_MODE R(0x400014cc)
#define RAW ((volatile uint32_t *)0x20040000)
#define PAYLOAD ((uint8_t *)0x20041000)

static void delay(unsigned n) {
  while (n--)
    __asm volatile("nop");
}
static void halt(void) {
  #ifdef __arm__
  __asm volatile("bkpt 0");
#endif
  for (;;) {
  }
}
static void send(unsigned c) {
  unsigned left = 100000;
  while ((UART(28) & 63) >= 12)
    if (!--left)
      halt();
  UART(32) = c;
}
static void text(const char *s) {
  while (*s)
    send(*s++);
}
static void number(unsigned v, unsigned radix) {
  char b[10];
  unsigned n = 0;
  do {
    b[n++] = "0123456789abcdef"[v % radix];
    v /= radix;
  } while (v);
  while (n)
    send(b[--n]);
}
static bool eq(const char *s, const char *t) {
  while (*s && *s == *t) {
    s++;
    t++;
  }
  return *s == *t;
}
static bool prefix(const char *s, const char *t) {
  while (*t)
    if (*s++ != *t++)
      return false;
  return true;
}
static unsigned decimal(const char **s) {
  unsigned x = 0;
  if (**s < '0' || **s > '9')
    return UINT32_MAX;
  while (**s >= '0' && **s <= '9') {
    if (x > 100000)
      return UINT32_MAX;
    x = x * 10 + *(*s)++ - '0';
  }
  return x;
}
static bool rf(unsigned word) {
  R(0x40011408) = word << 10;
  R(0x40011400) = 1;
  unsigned left = 50000;
  while (R(0x40011404) & 0x40000)
    if (!--left)
      return false;
  return true;
}
static bool tune(unsigned mhz) {
  // The SDK channel table crosses a synthesizer bank at 2460 MHz.
  unsigned frac = ((mhz - 2400) * 262144u + 7) / 15;
  unsigned hi = (frac >> 16) + (mhz >= 2460 ? 0xa5f0 : 0xa200);
  RF_MODE = 0x190;
  bool ok = rf(0x20000 | hi) && rf(0x40000 | (frac & 65535));
  RF_MODE = 0x19c;
  delay(80000);
  return ok;
}
static bool acquire(unsigned div) {
  CTRL = 0x21ffe000;
  delay(300 * div);
  CTRL = 0x31ffe000;
  delay(2400 * div);
  CTRL = 0x35ffe000;
  DMA(16) = 0x4001c000;
  DMA(20) = (uintptr_t)RAW;
  DMA(40) = 0;
  DMA(44) = 0x1000ca;
  DMA(36) = 1;
  unsigned left = 200000;
  while (DMA(36) & 1)
    if (!--left) {
      DMA(36) = 2;
      return false;
    }
  DMA(4) = 3;
  return true;
}

static uint32_t checksum(const uint8_t *p, unsigned n) {
  uint32_t v = ~0u;
  while (n--) {
    v ^= *p++;
    for (unsigned j = 0; j < 8; j++)
      v = (v >> 1) ^ ((0u - (v & 1u)) & 0xedb88320u);
  }
  return ~v;
}
// Pack offset-binary ADC codes as signed I,-Q. Saturate negated -512.
static unsigned pack(volatile const uint32_t *src, unsigned n, unsigned bits,
                     uint8_t *out) {
  unsigned acc = 0, held = 0, k = 0, mask = (1u << bits) - 1;
  for (unsigned j = 0; j < n; j++) {
    uint32_t raw = src[j];
    int i = (int)(raw & 1023) - 512, q = 512 - (int)((raw >> 10) & 1023);
    if (q == 512)
      q = 511;
    unsigned word =
        ((i >> (10 - bits)) & mask) | (((q >> (10 - bits)) & mask) << bits);
    acc |= word << held;
    held += bits * 2;
    while (held >= 8) {
      out[k++] = acc;
      acc >>= 8;
      held -= 8;
    }
  }
  if (held)
    out[k++] = acc;
  return k;
}
static void capture(unsigned count, unsigned bits, unsigned div) {
  // SysTick is already running at 80 MHz on this fixture. Each operation
  // stays within its 160000-tick period; sum individual window durations.
  unsigned size = 0, ticks = 0;
  for (unsigned start = 0; start < count; start += 1024) {
    unsigned before = R(0xe000e018);
    if (!acquire(div)) {
      text("ERR dma\n");
      return;
    }
    unsigned after = R(0xe000e018);
    ticks += before >= after ? before - after : before + 160000 - after;
    unsigned len = count - start;
    size += pack(RAW, len > 1024 ? 1024 : len, bits, PAYLOAD + size);
  }
  text("DATA ");
  number(count, 10);
  send(' ');
  number(checksum(PAYLOAD, size), 16);
  send(' ');
  number((ticks + 40) / 80, 10);
  send('\n');
  for (unsigned j = 0; j < size; j++)
    send(PAYLOAD[j]);
}
__attribute__((section(".entry"))) void run(unsigned compat) {
  const unsigned div = 1, rate = 1;
  unsigned gain = 1;
  char line[80];
  unsigned pos = 0;
  while (1) {
    if (!(UART(28) & 0x3c0))
      continue;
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
    if (prefix(s, "SYNC ")) {
      text(s);
      send('\n');
    } else if (eq(s, "INFO"))
      text(compat ? "ESP32SDR 6 burst 4096\n" : "W600SDR 6 burst 1024\n");
    else if (eq(s, "CAPS"))
      text(compat ? "CAPS W600 SEGMENTS1024 GAIN RXLIMITS TUNEEXT\n"
                  : "CAPS W600 GAIN RXLIMITS TUNEEXT\n");
    else if (eq(s, "VERSION?"))
      text("VERSION {\"profile\":\"w600\",\"revision\":\"unknown\"}\n");
    else if (eq(s, "TRANSPORT?"))
      text("TRANSPORT UART 1000000\n");
    else if (eq(s, "RELEASE") || eq(s, "BANDWIDTH 0"))
      text("OK\n");
    else if (eq(s, "RANGE?"))
      text("RANGE 2412 2462 1\n");
    else if (eq(s, "LIMITS?")) {
      text("LIMITS {\"gain\":[0,1,1],\"bandwidth\":null,\"rates\":[");
      number(40000000 / div, 10);
      text("],\"bits\":[8,10]}\n");
    } else if (eq(s, "GAIN?")) {
      text("GAIN MANUAL ");
      number(gain, 10);
      text(" 0 1 1\n");
    } else if (eq(s, "GAIN MANUAL 0") || eq(s, "GAIN MANUAL 1")) {
      unsigned g = s[12] - '0';
      if (rf(g ? 0x166600 : 0x167e00)) {
        gain = g;
        text("OK\n");
      } else
        text("ERR rf\n");
    } else if (prefix(s, "FREQ ")) {
      s += 5;
      unsigned f = decimal(&s);
      if (*s || f < 2412 || f > 2462)
        text("ERR frequency\n");
      else
        text(tune(f) ? "OK\n" : "ERR rf\n");
    } else if (prefix(s, "CAP16 ") || prefix(s, "CAP20 ")) {
      unsigned bits = s[3] == '1' ? 8 : 10;
      s += 6;
      unsigned n = decimal(&s);
      if (!n || n > (compat ? 4096u : 1024u) || *s != ' ') {
        text("ERR samples\n");
        continue;
      }
      s++;
      unsigned code = decimal(&s);
      if (code != rate || *s) {
        text("ERR rate\n");
        continue;
      }
      capture(n, bits, div);
    } else
      text("ERR command\n");
  }
}
