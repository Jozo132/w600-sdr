const assert = require('node:assert/strict')
const text = require('node:fs').readFileSync('host/scope.js','utf8')
const fft = eval('('+text.slice(text.indexOf('function spectrum'),text.indexOf('function draw'))+')')
for (const bits of [2,4,8]) for (const n of [64,128,256,512,1024]) {
  const packed=new Uint8Array(n*bits/4)
  const mask=(1<<bits)-1
  for(let i=0;i<n;i++){
    const t=i*2*Math.PI*11/n
    const amplitude=(1<<(bits-1))-1
    const x=Math.round(amplitude*Math.cos(t))&mask
    const y=Math.round(-amplitude*Math.sin(t))&mask
    const pos=i*bits*2
    if(bits===8)packed[(pos>>3)+1]=y
    packed[pos>>3]|=(x|(y<<bits))<<(pos%8)
  }
  const p=fft(packed,bits)
  assert.equal(p.indexOf(Math.max(...p)),n/2+11)
}
console.log('15 signed FFT vectors passed')
