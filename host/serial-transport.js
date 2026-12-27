const SerialConnection = {
  kind: () => "webserial",
  supported: () => !!navigator.serial,
  onConnect() {},
  getPorts: async () => [],
  requestPort: async () => {
    const link=await W600.choose()
    let sink
    return {
      getInfo:()=>({}),
      setSignals:async()=>{},
      async open() {
        await link.start('ESP',s=>document.querySelector('#usbStatus').textContent=s)
        this.readable = new ReadableStream({start(c){sink=c}})
        this.writable = new WritableStream({
          async write(data) { sink.enqueue(await link.esp(dec.decode(data).trim())) }
        })
      },
      async close() { await link.stop() }
    }
  }
}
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
