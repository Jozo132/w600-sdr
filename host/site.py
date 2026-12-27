"""Build static assets only. No serial access or server-side API."""
import base64
import json
from pathlib import Path
import shutil

out = Path('build/site')
out.mkdir(parents=True, exist_ok=True)
def encode(data):
    return base64.b64encode(data).decode()
source = Path('firmware/receiver.py').read_bytes()
source = b'\n'.join(line.replace(b'    ', b' ') for line in source.splitlines()
                    if line.strip() and not line.lstrip().startswith(b'#'))
(out/'receiver.json').write_text(json.dumps(dict(source=encode(source),literal=repr(source),
    clocked=encode(Path('build/clocked.bin').read_bytes()), image=encode(Path('build/radio.bin').read_bytes()))))
for name in ['link.js','index.html','scope.js','serial-transport.js']:
    shutil.copyfile(Path('host')/name,out/name)
web=Path('build/esp-web-sdr')
for name in ['radio.js','app.js','style.css','fonts.css','espargos-logo.svg','LICENSE',
             'favicon-32x32.png','favicon-16x16.png','favicon-194x194.png']:
    shutil.copyfile(web/name,out/name)
data=(web/'index.html').read_bytes()
data = data.replace(b"Raw IQ Capture with Espressif's ESP32 Chips",
    b'W600 &middot; 4 separate 1024-sample bursts &middot; use FFT &le;1024')
data = data.replace(b'<option>1024</option>',b'<option selected>1024</option>')
data = data.replace(b'<option selected>2048</option>',b'').replace(b'<option>4096</option>',b'')
data = data.replace(b'<button id="connect">Connect ESP-SDR',b'<button id="connect">Connect W600')
data = data.replace(b'I/Q Streaming', b'I/Q bursts')
data = data.replace(b'<body>', b"""<body><style>
    #openFlasher,#openOther,#openUSB,#firmwareWarning,#chipIdentity{display:none!important}
    </style>""")
data=data.replace(b'<script defer src="serial-transport.js"',b'<script defer src="link.js"></script><script defer src="serial-transport.js"')
data=data.replace(b'<body>',b'<body><div style="padding:8px"><a href="./">W600 Scope</a> &nbsp; <span id="usbStatus">Web Serial</span></div>')
(out/'esp.html').write_bytes(data)
