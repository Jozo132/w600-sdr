# Native USB receiver measurements

The W600-PICO used CH340 exclusively. SWD wires remained attached but
unused. Cold boot with every SWD wire removed remains unverified. The
user confirmed direct Chrome reception at 115200 baud on Scope. The
JavaScript loader also passed a physical serial harness check, including
fallback after a reset, low-resolution batches and four CAP20 windows.
The two Chrome regression pages used a simulated serial port. A physical
Chrome session on the ESP page has not been confirmed.

## Throughput and integrity

The direct Python bench changes baud in place to 1 Mbaud. Each cell below
is a single 32-frame batch in windows/s, including headers and payload.
All 320 frames passed sequence, length, CRC and within-batch uniqueness
checks after adding bounded retries for duplicate quantized frames.

| Averaging factor | Output pairs | 2+2 bits | 4+4 bits |
|---:|---:|---:|---:|
| 1 | 1024 | 119.7 | 69.3 |
| 2 | 512 | 211.5 | 128.9 |
| 4 | 256 | 343.0 | 225.7 |
| 8 | 128 | 501.5 | 361.8 |
| 16 | 64 | 648.3 | 501.2 |

At 648.3 windows/s, 25.6 µs windows cover about 1.66% of wall time.
At 115200 baud 8N1, even a perfect serial link can carry only 23040
2+2 bit pairs/s before headers. At 1 Mbaud the ceiling is 200000.
Even 16-fold averaging leaves 2.5 million pairs/s within a window.
Boxcar averaging provides limited alias rejection. Neither the displayed
span nor the clock divider establishes a usable filtered passband.

The two physical API regressions passed 18 captures each. The recovery
test rejected an incorrect bootstrap checksum and recovered after a
partial transfer. The host codec tests cover 24 in-place packing cases.
Ten signed FFT vectors check bin orientation at all output lengths.

## DMA and shared clock

The native diagnostic used DMA0, incrementing 32-bit words from
0x4001C000, 4096 bytes, control 0x1000CA and BBP bit 29 clear. For
each mode the board reset before changing the shared divisor and restored
the APB clock before replying. This run used an earlier native build
before adding compact-frame duplicate retries.

| WLAN divisor | Distinct pairs during capture | Distinct pairs after stop |
|---:|---:|---:|
| 1 | 1 | 1014 |
| 2 | 1 | 1015 |
| 4 | 1 | 1011 |
| 7 | 1 | 1012 |

Changing the divisor twice in the same session left the latch bit high
for D=2, 4 and 7. A bit-29-set acquisition lost the native response.
Do not infer continuous access from DMA completion. No independent
filtered radio decimator or running FIFO was confirmed. A larger
on-device output buffer produced repeated words even with valid CRCs.
The receiver now packs one window in place and the browser groups
individually checked segments. No root cause for the memory interaction
has been established.

## Earlier MicroPython loop measurements at 560ca60


The CH340 was the only transport used for the earlier receiver. The
board had its USB cable and SWD wiring attached. Power isolation still
needs a cold start with all SWD wires removed.

The USB tuning experiment found 20 distinct CAP16 windows. A line near
2440 MHz peaked at signed bins +205, +77, −51 and −179 at centers
2432, 2437, 2442 and 2447 MHz in 3/5, 5/5, 5/5 and 5/5 windows.
This is consistent with nominal 40 MS/s. Its source is unknown.
The peripheral window was readable with bit 29 clear in MicroPython.
A 4096-sample on-device buffer produced repeated patterns despite
correct CRCs. The earlier receiver limits each request to 1024 and
groups windows on the host.

The final tuning repeat gave 3/5, 4/5, 5/5 and 5/5 matching peaks.
At 2437 MHz, python3 tests/gain.py alternated gain codes six times each.
Median mean-removed complex RMS in 8-bit counts was 10.61 for code 0
and 20.16 for code 1. Ambient activity varied widely. No calibrated gain
or sensitivity is implied.

Both native and browser profiles passed 18 captures each. The alternating
8/10-bit soak passed 40 grouped frames in 48.00 seconds. Chrome reported
zero drops in the short two-format check. The loader rejected a wrong CRC
and reconnected after a deliberately incomplete raw REPL transfer.

## Historical SWD experiments at a34189b

These results describe the earlier C implementation only.

Hardware tests used the RP2350 fixture from that revision, Node 22.22.3,
probe firmware 0.1.0 local, W600 JEDEC 0x146085, SWD GP8/GP7, output mask
zero and UART0 on the CH340. No radio TX mode or flash programming.
The RAM image SHA-256 was
`34a656ca968c4437d852036318c7170d7ca681df6a4e795a046de9476db662de`.
The clock and DMA path comparisons ran through SWD with the core halted,
independently of the RAM firmware.

## Shared clock divider

The [W60x clock driver](https://github.com/w600/sdk/blob/a3aa672e8fb87c1cda7420ab59e7cdf1b8271c3e/platform/drivers/wm_cpu.c)
identifies bits 7–4 of 0x40000710 as WLAN divisor D. We kept CPU divisor
2, set bits 11–8 to 2D and latched with bit 31. APB changes along with
WLAN. Values below are inferred rates based on nominal tuning and a
persistent line near 2440 MHz, possibly an internal harmonic. They are
not independently calibrated.

The historical sweep used one D per run. The 1024-point
complex FFT subtracts each burst mean and uses a Hann window. At the
2437 MHz center, a +3 MHz offset should appear near bin 76.8D modulo 1024.

| D | Nominal MS/s | Signed peak bins, three independent windows |
|---:|---:|---|
| 1 | 40 | −132, 77, 77 |
| 2 | 20 | 153, 154, 154 |
| 4 | 10 | 307, 307, 307 |
| 7 | 5.714 | −486, −486, −486 |

One baseline burst peaked elsewhere. A separate 2442 MHz check at D=2
and D=4 gave −102 and −205 in all three bursts per setting. With a
2439 MHz exploratory tuning, D=6 and D=7 gave the expected +154 and
+179 in 2/3 and 3/3 windows. D=5 was inconclusive. The wrapped peak at
D=7 is consistent with aliasing. We did not establish a separate filtered
decimator, out-of-band suppression or calibrated usable bandwidth.

Repeated clock changes sometimes left the latch busy or BBP readbacks at
zero. Changing the shared clock during command processing produced
UART timeouts and garbled replies. The firmware advertises only 40 MS/s.
The SWD tool uses one divider per boot and resets via the serial bridge
afterward. The baseline divider 0x20212 and idle BBP were verified after
all four final sweeps.

## Alternate buffer and DMA

The [SDK WLAN library](https://github.com/w600/sdk/blob/a3aa672e8fb87c1cda7420ab59e7cdf1b8271c3e/lib/libwlan.a)
contains tls_rx_data_from_adc. It selects 0x20008000 or 0x4001C000 by
bit 29 of 0x40000B08. DMA0 copied 4096 bytes with incrementing word
addresses, control 0x1000CA, destination 0x20040000. Each copy checked
completion. The stopped copy matched a direct SWD read in 8/8 cases.

- SRAM path, control 0x11FFE000. In all four sweeps the active buffer
  contained 56 unique words, both repeat reads were identical, and a
  second acquisition returned exactly the first stopped buffer. Some
  reads differed from pre-arm memory after changing the selector. An
  earlier isolated test found no update to 32 KiB at this address.
  Changes when selecting the other window did not resemble packed IQ.
- Peripheral path, control 0x31FFE000. Active reads returned one repeated
  word in all four sweeps. Both repeat reads matched. Setting bit 26
  exposed the captured data. Rearming and stopping produced a fresh
  block at all four rates.

These tests do not rule out other undocumented routing. Neither tested
path provided a running stream. Even the slowest setting would require
about 14.3 MB/s for packed 20-bit pairs. UART at 1 Mbaud 8N1 carries at
most 0.1 MB/s before headers. No overflow or gapless timing guarantee.

## Burst API agreement

- `make test` checked 14 combinations against a host reference encoder
  and zlib CRC32, including both ends of the ADC range and odd lengths.
- `python3 tests/bench.py native` and `python3 tests/bench.py web`
  passed 18/18 captures each at 2412, 2437 and 2462 MHz, with invalid
  command checks and both gain codes. Register and scratch checks passed.
- `CHROME=/usr/bin/google-chrome node tests/browser.cjs` with the local
  viewer and pinned upstream JS passed both 8- and 10-bit modes. Each
  reply decoded to 8192 interleaved floats, with zero dropped captures
  reported during those checks. This tests browser interoperability
  through the local adapter, not direct use of the public hosted page.
