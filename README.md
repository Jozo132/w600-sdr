# W600 I/Q capture research

This project came to be when capturing and calibrating the W600 behavior for my hardware emulator.
Using [cortex-probe](https://github.com/Jozo132/cortex-probe) to examine a
physical W600 and [cortex-emu](https://github.com/Jozo132/cortex-emu) to run
the same diagnostic firmware, the investigation found a usable receive I/Q
capture path in the W600 baseband. The result is a model of a **triggered,
finite capture**, not evidence of a continuous sample FIFO.

The repository also turns that finding into a RAM-only receiver for the
W600-PICO, with browser-based spectrum displays over its CH340 serial
connection. It does not transmit or modify flash.

<img width="1411" height="1127" alt="image" src="https://github.com/user-attachments/assets/32f17a96-72ab-4a41-82e8-658ad3df9ee7" />

## The W600 MCU

The WinnerMicro W600 is a 32-bit Wi-Fi microcontroller combining an Arm
Cortex-M3 core with a 2.4 GHz radio, baseband and MAC. Its published
specifications include:

- 80 MHz CPU and 288 KB of on-chip data memory.
- IEEE 802.11 b/g/n Wi-Fi with an integrated 2.4 GHz transceiver.
- Eight-channel DMA and interfaces including UART, SPI, I2C, I2S, SDIO,
  GPIO and PWM.

The tested [W600-PICO](https://www.wemos.cc/en/latest/w600/w600_pico.html)
board has 1 MB flash, operates at 3.3 V, exposes 15 digital I/O pins, and
ships with MicroPython. Its CH340 USB-to-serial bridge provides the
connection used here. See the [W600 hardware reference](https://w.electrodragon.com/w/W600)
for chip specifications. The I/Q capture behavior below is an experimental
finding, not a claim about a documented continuous SDR interface.

## The discovered path

The tested receive setup tunes the 2.4 GHz radio and selects the BBP
capture window at `0x4001c000`. A capture holds 1024 32-bit words. Each
word contains two offset-binary 10-bit values: I in bits 0-9 and Q in
bits 10-19. The receiver subtracts 512 from I and inverts Q around 512
for its signed output convention. The nominal capture rate is 40 million
complex pairs per second, or about 25.6 microseconds per window; the
rate is inferred from frequency-offset measurements, not independently
calibrated.

```text
2.4 GHz RF -> receiver/baseband -> triggered 1024-pair capture
                                         |
                                0x4001c000 window
                                         |
                           CPU or DMA -> RAM -> UART -> browser
```

The control register is `0x40000b08`. In the tested configuration,
`0x11ffe000` enables acquisition and `0x15ffe000` holds it; bit 26
distinguishes these states. After a hold, clearing bit 26 rearms the
capture. Bit 29 affects routing between the peripheral window and an
alternate `0x20008000` route; the current receiver uses the peripheral
window with bit 29 clear. These are observations of the tested settings,
not a complete specification of the BBP.

While a capture fills, reads from the fixed address `0x4001c000` can
observe a changing live head. After the capture fills, that address holds
the last captured word. Holding the capture makes its indexed words
available for reading from `0x4001c000 + 4 * index`. Freezing early leaves
later words from the previous capture, so a full buffer of varying words
alone does not prove that the entire buffer is fresh.

## Evidence and emulator model

- Physical sweeps found a persistent line at frequency offsets consistent
  with a nominal 40 MS/s capture and with rates scaled by the shared WLAN
  clock divider. The signal source and absolute clock rate were not
  independently established.
- After a capture filled, the live held value matched frozen word 1023 in
  12 of 12 toggles. Earlier freezes changed progressively more of the
  1024-word window; later words retained the previous acquisition.
- Paired DMA experiments read the live head while repeatedly holding and
  rearming the capture. At one tested arbitration setting, single-beat
  reads aligned with frozen sample indices 1, 14, 27, 40 and onward.
  Other burst settings produced different, uneven spacing. These are
  observed bus-timing effects, not a filtered decimator.
- The same compiled diagnostic ran on silicon and in cortex-emu, using
  synthetic samples and fitted bus timing in the emulator. For the
  single-beat test, measured completion was 53284 CPU ticks on silicon
  and 53288 in the emulator. This is a match for the tested workload,
  not validation of all W600 peripherals or timing conditions.

The alternate SRAM route did not demonstrate a running I/Q stream in the
tested sweeps. Neither it nor the peripheral route established continuous
RF coverage, an independent receive filter, calibrated bandwidth, or
gapless low-rate I/Q. The serial receiver sends separate windows or
periodic snapshots; a valid checksum alone does not establish freshness
or continuity. See [measurements](MEASUREMENTS.md) for experimental
conditions, additional results, and limitations.

The implementation is in [firmware/radio.c](firmware/radio.c),
[firmware/clocked.c](firmware/clocked.c), and
[firmware/rearm.c](firmware/rearm.c). The paired silicon and emulator
checks are [tests/rearm.py](tests/rearm.py) and
[tests/emu-rearm.cjs](tests/emu-rearm.cjs).

## W600-PICO receiver

Open the [W600 Scope](https://jozo132.github.io/w600-sdr/) or
[ESP-SDR dashboard](https://jozo132.github.io/w600-sdr/esp.html) in a
desktop browser with Web Serial support, such as Chrome. Connect a
W600-PICO running the supported MicroPython firmware with a USB data
cable, select **Connect USB** or **Connect W600**, and choose the CH340
serial port. No local build or server is required. Close other serial
monitors and use one dashboard at a time.

Burst mode can fall back to 115200 baud if the board resets when the
port reopens. Clocked mode requires a working 1 Mbaud connection and may
need the Linux serial configuration described below. The loader's
MicroPython requirements and recovery instructions are also below.

The site is built and published by GitHub Actions when changes are pushed
to `master`. Repository Pages settings must use **GitHub Actions** as the
deployment source.

Use the board's CH340 cable for power, reset, firmware loading, control
and data. Both pages use Web Serial directly. The server serves static
files only. No debugger, serial daemon or WebSocket transport is needed.
Use a trusted localhost or HTTPS origin. The device executes the code
supplied by the page.

## Local build

Build with GNU Arm Embedded GCC and binutils, Python 3, Git, Make, a host
C compiler and Node.js. The first build fetches the pinned ESP Web SDR
client. Later offline builds can use make serve with the checkout present.

```sh
make web
make serial-fast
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

## Web Serial at 1 Mbaud

On Linux, close any active dashboard connection and run `make serial-fast`
after plugging in the board. It disables HUPCL on this CH340 only so that
reopening the serial port at 1000000 baud preserves RAM execution. Chrome
reception at this speed was confirmed on the bench. No serial helper
runs during capture. USB replugging and some other serial clients can
restore HUPCL. To restore it manually, disconnect and run
`make serial-default`. Both targets use the CH340 by-id path in Makefile.

If the board resets on reopen, burst mode reloads at 115200 baud. Clocked
mode requires 1 Mbaud. Select the desired mode before connecting.

## Clocked I/Q in Scope

Select **Clocked · 19.53 kS/s**. The second RAM image schedules one output
pair every 4096 CPU ticks (51.2 µs nominal), averaging the first 32 pairs
of each newly triggered window. It sends signed 8+8-bit pairs continuously
while the browser drains the stream. Changing gain or frequency restarts
the stream. The FFT covers 256 output pairs and labels offsets in kHz.
A 32-sample average covers only 0.8 µs per interval. Strong signals can
alias anywhere in the plot. A peak here cannot by itself establish the
RF frequency. This mode does not provide gapless RF coverage or a
calibrated 19.53 kHz receive filter.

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

Send ASCII commands ending in LF, one request at a time. The RAW and ESP profiles
accept INFO, CAPS, SYNC token, FREQ 2412 through 2462 in integer MHz,
GAIN MANUAL 0 or 1, GAIN?, LIMITS?, RELEASE and STOP. Errors start with
ERR. Binary data immediately follows its header, without a trailing LF.
Checksums are hexadecimal CRC32 of the payload.

### API CLOCK

The clocked image accepts FAST, SYNC, API CLOCK, FREQ, GAIN MANUAL,
CLOCK and STOP. CLOCK returns `CLOCK 4096 256` followed by fixed 520-byte
packets. Bytes 0–511 are interleaved I and inverted Q. The little-endian
trailer contains a 16-bit wrapping packet counter starting at zero,
16-bit maximum scheduling lateness in CPU ticks, and payload CRC32.
Send a single + byte at least every 320 packets (Scope uses 64) to keep
receiving. A single ! byte or heartbeat timeout ends transmission at a
packet boundary followed by END and LF. STOP resets from command mode.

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
python3 tests/clocked.py
python3 tests/dma.py
python3 tests/spectrum.py
python3 tests/gain.py
```

## Paired DMA research

The separate rearm image is a bench diagnostic. It does not replace
Scope's clocked receiver. Disconnect the browser before a physical run.

```sh
make build/rearm.bin
python3 tests/rearm.py
make serial-fast
```

With a built cortex-emu WASM module, run the same RAM image without
hardware. Pass the file path as the first argument. For sibling checkouts
the command is

```sh
node tests/emu-rearm.cjs ../cortex-probe/tools/cortex-emu/wasm/dist/cortex_emu.wasm
```

The Python test checks physical transfer counts, partial freezes and
sample positions in the final retained ring. The emulator test executes
the compiled image starting at native entry after RAM upload. It models
UART bytes, synthetic samples and fitted bus timing. Neither test proves
continuous RF coverage. See MEASUREMENTS.md for the observed stale word.

## License

This project is licensed under the [GNU General Public License, version 3](LICENSE).
The fetched ESP Web SDR client retains its upstream license and notices.
