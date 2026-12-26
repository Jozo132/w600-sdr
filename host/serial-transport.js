// The upstream radio.js and app.js use a Web Serial-shaped port. Keep the
// physical CH340 open across RAM loading because opening it resets this board.
const SerialConnection = {
  supported: () => true,
  onConnect() {},
  getPorts: async () => [],
  requestPort: async () => {
    let sink, token;
    async function post(path, body) {
      const response = await fetch('/' + path, {
        method: 'POST',
        headers: { 'X-Session': token || '-' },
        body,
      });
      if (!response.ok) throw Error(await response.text());
      return new Uint8Array(await response.arrayBuffer());
    }
    return {
      getInfo: () => ({}),
      setSignals: async () => {},
      async open() {
        token = new TextDecoder().decode(await post('open', '1'));
        this.readable = new ReadableStream({
          start(controller) {
            sink = controller;
          },
        });
        this.writable = new WritableStream({
          async write(data) {
            sink.enqueue(await post('command', data));
          },
        });
      },
      async close() {
        if (token) await post('close');
        token = null;
      },
    };
  },
};

// Do not interpret grouped windows as one phase-coherent FFT.
window.addEventListener('DOMContentLoaded', () => {
  const size = document.getElementById('fft');
  const enforce = () => {
    if (+size.value > 1024) size.value = '1024';
    for (const option of size.options) if (+option.value > 1024) option.disabled = true;
  };
  enforce();
  size.addEventListener('change', enforce, true);
});
