"""Hardware-only native and web profile regression. Run from repository root."""
import json
import subprocess
import sys
import time
import zlib
import serial

mode = sys.argv[1]
assert mode in ("native", "web")
limit = 1024 if mode == "native" else 4096
device = "/dev/serial/by-id/usb-1a86_USB2.0-Serial-if00-port0"
with serial.Serial(device, 1000000, timeout=1, exclusive=True) as port:
    time.sleep(1.3)
    proc = subprocess.Popen(["node", "host/load.mjs", mode], stdout=subprocess.PIPE, text=True)
    try:
        for line in proc.stdout:
            if line.strip() == "READY":
                break
        else:
            raise RuntimeError("SWD setup failed")
        port.reset_input_buffer()

        def request(op):
            port.write((op+"\n").encode())
            reply = port.readline()
            assert reply.endswith(b"\n"), (op, reply)
            return reply.decode().strip()

        assert request("SYNC abc123") == "SYNC abc123"
        assert request("INFO") == ("W600SDR 6 burst 1024" if mode == "native" else "ESP32SDR 6 burst 4096")
        assert "W600" in request("CAPS")
        assert json.loads(request("LIMITS?").removeprefix("LIMITS "))["rates"] == [40000000]
        for op in ["CAP20 0 1", f"CAP16 {limit+1} 1", "CAP20 1024 2", "GAIN MANUAL 2",
                   "FREQ 2463", "FREQ 2411", "FREQ 2412x", "X"*90, "IQS"]:
            assert request(op).startswith("ERR "), op
        for g in [0, 1]:
            assert request(f"GAIN MANUAL {g}") == "OK"
            assert request("GAIN?").split()[2] == str(g)
        for freq in (2412, 2437, 2462):
            assert request(f"FREQ {freq}") == "OK"
            for bits in (16, 20):
                for n in (1, 513, limit):
                    tag, length, crc, us = request(f"CAP{bits} {n} 1").split()
                    assert tag == "DATA" and int(length) == n and int(us) > 0
                    size = (n*bits+7)//8
                    data = port.read(size)
                    assert len(data) == size and zlib.crc32(data) == int(crc,16)
                    if n > 1:
                        assert len(set(data)) > 8
                    if n == 4096:
                        step = size//4
                        assert len({data[i:i+step] for i in range(0,size,step)}) == 4
        assert request("RELEASE") == "OK"
        print(mode, "18 captures passed")
    finally:
        proc.terminate()
        log = proc.communicate(timeout=25)[0]
        print(log)
        assert proc.returncode == 0 and "Restored CPU and scratch" in log
