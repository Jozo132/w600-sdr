# W600-PICO native USB burst receiver

Use the board's CH340 cable for power, reset, firmware loading, control
and data. Both pages use Web Serial directly. The server serves static
files only. No debugger, serial daemon or WebSocket transport is needed.
Use a trusted localhost or HTTPS origin. The device executes the code
supplied by the page.

## Quick start

Build with GNU Arm Embedded GCC and binutils, Python 3, Git, Make, a host
C compiler and Node.js. The first build fetches the pinned ESP Web SDR
client. Later offline builds can use make serve with the checkout present.

```sh
make web
make serve
```

Open one dashboard at a time in Chrome. Select the CH340 (1a86:7523)
using **Connect USB** or **Connect W600**. Close other serial monitors.
Disconnect before switching dashboards.

- [W600 Scope](http://127.0.0.1:8766/) displays low-bit-depth snapshots,
  peak frequency and waterfall. Start with 2437 MHz, gain 1 and 2+2 bits.
  Smaller spans average adjacent samples and reduce the FFT length.
- [ESP-SDR](http://127.0.0.1:8766/esp.html) uses the upstream app and radio
  JavaScript with a W600 transport. Select 8 or 10 bits and FFT ≤1024.

Chrome on the test machine received at **115200 baud**. After boot the
page tries 1 Mbaud. Changing the Web Serial baud requires reopening the
port. If that resets the target, the page reloads at 115200 and stays
there. The 1 Mbaud bench results use an in-place baud change. The speed
shown by Scope is the active connection rate. No raw WebUSB driver is
required or included.

## RAM boot and recovery

This targets the tested WinnerMicro MicroPython v1.10-282-g6a9b3cb-dirty
with raw REPL, uctypes, ubinascii and the default W600-PICO clock.
The loader checks the boot banner, verifies staged source length and
CRC32, and compares the Cortex-M3 image CRC32 with the local bytes.
The Python bootstrap allocates the image and a 512-byte aligned vector
table plus 4096-byte DMA buffer, initializes RF, then redirects SysTick
to the position-independent native entry. Native code takes over the
MCU with interrupts masked. Capture, DMA, averaging, packing, CRC and UART
are C code. The receiver resets on STOP or prolonged command inactivity.
No flash or boot files are changed. Reconnect after an interrupted load.
Power cycle the board if it no longer responds.

The installed boot.py prints an exception before the prompt. The loader
accepts this as long as the expected banner and prompt arrive. Other
MicroPython builds and heap layouts are unqualified. The image and DMA
buffer must remain accessible when the BBP capture window is selected.
For boards without MicroPython see [WEMOS serial installation](https://www.wemos.cc/en/latest/tutorials/w600/get_started_with_micropython_w600.html).
Persistent flashing was not tested.

## Wire APIs

Send ASCII commands ending in LF, one request at a time. Both modes
accept INFO, CAPS, SYNC token, FREQ 2412 through 2462 in integer MHz,
GAIN MANUAL 0 or 1, GAIN?, LIMITS?, RELEASE and STOP. Errors start with
ERR. Binary data immediately follows its header, without a trailing LF.
Checksums are hexadecimal CRC32 of the payload.

### API RAW

BURST b d n returns n frames. Choose b = 2 or 4 bits per component,
d = 1, 2, 4, 8 or 16 and n = 1 through 32. Each frame has a header
`IQ sequence byteCount crc`, starting at sequence zero. Each new
1024-pair capture yields 1024/d averaged pairs, packed low bits first,
signed I then inverted Q. Quantization uses 32 ADC counts per step at
2 bits and 8 counts at 4 bits, with saturation. Duplicate CRCs within
a batch trigger up to three recaptures. BURST is bounded for responsive
control. The browser requests another batch after draining the last one.

DMA d LIVE and DMA d STOP are experimental diagnostics, absent from the
UI. Use tests/dma.py to reset between shared clock changes. The LIVE
diagnostic stops capture only after the DMA transfer.

### API ESP

Implements the burst subset of [ESP-SDR v6](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/docs/protocol.md).
CAP16 n 1 and CAP20 n 1 return 1–1024 complex samples at nominal
40 MS/s. Header `DATA n crc microseconds` precedes signed 8+8 or packed
10+10 bits per pair. The browser checks each segment, then groups four
distinct windows and recomputes CRC for the client's 4096 minimum.
CAPS identifies W600 SEGMENTS1024. The upstream hosted page alone does
not load the W600. No transmission, continuous IQ or calibrated RF
bandwidth is claimed. See [measurements](MEASUREMENTS.md).

## Verification

Run make test for host codecs and FFT. With make serve running, use
`CHROME=/usr/bin/google-chrome node tests/browser.cjs` with Playwright
installed for the simulated Web Serial regression. No hardware is used
by this test. For physical bench tests only, install pyserial and NumPy,
disconnect the browser and run the following against the Linux CH340
path in host/usb.py.

```sh
make native
python3 tests/bench.py native
python3 tests/bench.py web
python3 tests/recovery.py
python3 tests/soak.py
python3 tests/dma.py
python3 tests/spectrum.py
python3 tests/gain.py
```
