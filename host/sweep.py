"""One fixed WLAN divider per reset. Boot the W600 via its serial bridge."""
import argparse
from pathlib import Path
import subprocess
import time

import numpy as np
import serial

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("divider", type=int, choices=[1, 2, 4, 5, 6, 7])
parser.add_argument("channel", type=int, choices=[6, 7])
parser.add_argument("--dma", action="store_true", help="compare SRAM and peripheral DMA reads")
args = parser.parse_args()
device = "/dev/serial/by-id/usb-1a86_USB2.0-Serial-if00-port0"
try:
    with serial.Serial(device, 1000000, exclusive=True):
        time.sleep(1.3)
        subprocess.run(["node", "host/load.mjs", "sweep", str(args.divider),
                        str(args.channel)] + (["--dma"] if args.dma else []), check=True)
finally:
    # Opening this fixture's CH340 resets the shared WLAN/APB clock and BBP.
    time.sleep(.4)
    with serial.Serial(device, 1000000, exclusive=True):
        time.sleep(1.3)
        subprocess.run(["node", "host/load.mjs", "check"], check=True)

path = Path(f"build/ch{args.channel}-div{args.divider}.bin")
words = np.fromfile(path, "<u4").reshape(3, 1024)
if (words >> 20).any() or any(len(set(row)) == 1 for row in words):
    raise RuntimeError("Invalid ADC data")
z = (words % 1024).astype(float) + 1j * (words >> 10)
z -= z.mean(axis=1, keepdims=True)
power = abs(np.fft.fft(z * np.hanning(1024)))**2
print("Signed peak bins", (power.argmax(axis=1)+512)%1024-512)
print("Three separate windows written to", path)
