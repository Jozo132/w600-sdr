# W600-SDR

Receive-only experiments for W600-PICO. This project runs firmware from
SRAM and speaks a subset of the [ESP-SDR v6 burst protocol](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/docs/protocol.md).
It does not provide gapless samples. Use the native profile for calculations
that require a single contiguous window.

## Open the receiver

This checkout targets the Linux bench with an RP2350A Blackpill
CF6088FCDF03D1A3, saved w600-pico policy (GP8 SWDIO, GP7 SWCLK, outputs
zero), and the W600-PICO CH340 USB bridge. Use Node 22, Python 3 with
pyserial and NumPy, Make, a host C compiler and Arm GNU bare-metal tools.
The loader imports the sibling cortex-probe checkout with its host
dependencies installed. Set PROBE_ROOT to select another checkout.

Run from this project root:

```sh
make test
make web
python3 host/view.py
```

Open [the viewer](http://127.0.0.1:8766/) and choose **Connect W600**.
Allow several seconds for loading. Try 2437 MHz, 1024 FFT bins and 10-bit
I/Q. Use **Disconnect** before switching to another tool. The loader ends
each run after 120 seconds. Wait for cleanup before reconnecting. Use
only one receiver at a time, including the previous dashboard on port 8765.

The viewer uses the pinned [ESP Web SDR](https://github.com/ESPARGOS/esp-web-sdr/tree/6995ed78915a034be54be68abf986d608d7624c4)
app.js and radio.js unmodified. A local transport keeps the CH340 open
while the RP2350 loads RAM. The local page labels the hardware, removes
ESP flashing controls and restricts FFT sizes. The public website's reset
sequence can discard the RAM image. Do not flash an ESP32 binary to this board.

## Serial API

UART0 at 1 Mbaud, 8N1. Send one ASCII line with LF and consume its entire
reply before the next command. The target handles parsing, retuning, gain,
DMA, packing and CRC. The host relays serial data. The firmware requires
the loader to initialize clocks, RF and the halted CPU context.

| Loader profile | INFO | Samples per reply |
| --- | --- | --- |
| native | W600SDR 6 burst 1024 | 1–1024 in one acquisition |
| web | ESP32SDR 6 burst 4096 | Up to four separate windows |

The web identity is a compatibility alias. The upstream client accepts
only listed families and requires at least 4096 samples. CAPS includes
W600 and, in web mode, SEGMENTS1024. Every 1024-sample boundary in the
web payload is discontinuous. Preserve these boundaries when saving data.
No padding or replay is used to extend a capture.

Supported commands include SYNC with a nonce, INFO, CAPS, LIMITS?,
RANGE?, VERSION?, TRANSPORT?, FREQ (2412–2462 whole MHz), GAIN MANUAL
0 or 1, GAIN?, BANDWIDTH 0, CAP16, CAP20 and RELEASE. Gain 0 is reduced,
1 is standard. No hardware AGC, calibrated gain scale, adjustable analog
bandwidth, on-chip SPEC, continuous IQS or TX is advertised. RELEASE
acknowledges the single UART client. Closing the host session releases
the probe. Unsupported commands reply ERR.

Example request sequence:

```text
SYNC 123
INFO
FREQ 2437
GAIN MANUAL 1
CAP20 1024 1
```

The last response starts with DATA, sample count, hexadecimal CRC32 and
elapsed microseconds, then 2560 bytes. The time sums acquisition and DMA
intervals measured on SysTick, excluding packing and serial gaps. The
nominal 80 MHz clock and one-wrap assumption are fixture-specific.
CAP16 sends signed 8-bit I and negated Q. CAP20 packs signed 10-bit I
and negated Q consecutively LSB first. Negate the decoded second component.
Only rate code 1 (nominal 40 MS/s) is supported on UART.

## Bench tests

Opening the CH340 resets this board. Use a dedicated test board. The
loader halts the existing application and uses DMA0, UART0, RF SPI and
SRAM 0x20040000–0x20044FFF. It verifies the CPU registers and saved SRAM
on return, leaving the target halted. It does not preserve application
timing, all interrupt state, or exact analog state. Reset before returning
to application use. On connection loss power-cycle before retrying.

```sh
python3 tests/bench.py native
python3 tests/bench.py web
python3 host/sweep.py 4 6 --dma
```

The sweep takes a divider and channel (6 or 7). It writes three separate
1024-word acquisitions under build and resets the board to recover the
shared clock. The optional DMA comparison reports counts, without saving
the application's SRAM. See [measurements](MEASUREMENTS.md).
The optional browser test needs Playwright, Chrome and the running viewer.
Run `CHROME=/usr/bin/google-chrome node tests/browser.cjs` with the
playwright module installed. Upstream web files and builds stay under
ignored build/. The firmware image is not a standalone bootloader or flash image.
