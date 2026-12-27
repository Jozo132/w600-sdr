#pragma once
// W600-PICO SRAM-only image. The loader installs run as the SysTick
// vector. No RTOS calls or flash writes. STOP resets to the factory runtime.
// VTOR points to 512 bytes of vectors and a 4096-byte DMA buffer.
// Pack in place: the output cursor stays behind the unread input words.
#include <stdbool.h>
#include <stdint.h>
#define R(a) (*(volatile uint32_t *)(a))
#define UART(off) R(0x40010800u + (off))
#define DMA(off) R(0x40000400u + (off))
#define CTRL R(0x40000b08)
#define RF_MODE R(0x400014cc)
#define RAW ((volatile uint32_t *)(uintptr_t)(R(0xe000ed08) + 512))
#define PAYLOAD ((uint8_t *)RAW)

static void delay(unsigned n) {
  while (n--)
    __asm volatile("nop");
}
static void halt(void) {
  R(0xe000ed0c) = 0x05fa0004;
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
static inline void number(unsigned v, unsigned radix) {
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
