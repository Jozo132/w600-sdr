# W600-PICO USB burst receiver

Connect the board's own CH340 USB port to a Linux computer. Leave all
debug wiring and other supplies disconnected. The receiver uses UART0
over this cable for reset, RAM upload, control and I/Q. The tested board
boots WinnerMicro MicroPython v1.10-282-g6a9b3cb-dirty with uctypes and
ubinascii.crc32. It resets on serial open. Close other serial monitors.
The device path in host/usb.py assumes one matching CH340.

Install Python 3.10+, pyserial, Git and Make. Run from this directory.

```sh
make web
python3 host/view.py
```

Open [the viewer](http://127.0.0.1:8766) and select **Connect W600**.
Use 2437 MHz, 1024 FFT and 8 bits to start. Disconnect before running
bench tests. Idle sessions expire after two minutes. The upstream JS
is pinned by Makefile. After setup the local viewer works offline.

## Updating and recovery

Replace firmware/receiver.py and reconnect. The host checks the boot
banner at 115200 baud, stages compact source through raw REPL, checks
length and CRC32 before execution, and synchronizes at 1 Mbaud. CRC
detects accidental corruption only. Use trusted local files. The loader
retries bootstrap once. On failure close the session and reconnect, or
unplug and reconnect USB. STOP restores the UART and saved digital
registers. Reset for a clean RF state. No flash writes or boot file edits
are required. The existing boot.py on the test board prints an exception
before the REPL, which the loader tolerates.

For boards missing MicroPython, [WEMOS documents serial installation](https://www.wemos.cc/en/latest/tutorials/w600/get_started_with_micropython_w600.html).
Flashing replaces persistent firmware and was not tested here.

## Capture protocol

The receiver implements a subset of [ESP-SDR v6](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/docs/protocol.md).
Use host/usb.py receiver() for native W600SDR 6 burst 1024. FREQ
accepts 2412–2462 MHz in 1 MHz steps. GAIN MANUAL accepts 0 or 1
(uncalibrated). CAP16 or CAP20 takes a sample count and rate index 1.
DATA includes count, CRC32 and coarse acquisition microseconds, followed
by little-endian packed signed I and inverted Q. Timing excludes packing
and delivery. The nominal 40 MS/s gives 25.6 microseconds per window.

The local adapter presents ESP32SDR 6 burst 4096 for client compatibility
and reports W600 SEGMENTS1024 in CAPS. It checks each window and retries
duplicates or low-diversity data up to twice. Four windows have gaps.
Keep FFT at 1024 or below. No continuous I/Q, calibrated bandwidth,
transmit mode or direct public web client support.

## Verification

Run make test offline. With the viewer disconnected run each of
tests/bench.py native, tests/bench.py web, tests/recovery.py,
tests/soak.py and tests/spectrum.py with python3. Spectrum needs NumPy.
With the viewer running, node tests/browser.cjs needs Playwright and
Chromium. Set CHROME to use an installed browser. See MEASUREMENTS.md.
