// Execute the actual CH340 bench image after the MicroPython handoff.
const fs=require('node:fs')
const assert=require('node:assert/strict')
const wasm=fs.readFileSync(process.argv[2])
const ex=new WebAssembly.Instance(new WebAssembly.Module(wasm),{env:{cortex_emu_custom_v1:()=>0}}).exports
ex.initialize()
const h=ex.cortex_emu_create(), start=0x20030000
const write=(addr,value)=>ex.cortex_emu_write32(h,addr,value)
const set=(reg,v)=>ex.cortex_emu_set_reg(h,reg,v)
function input(s){for(const b of Buffer.from(s))ex.cortex_emu_uart_receive(h,0,b)}
function output(n) {
  const values=[]
  for(let i=0;i<2000000;i++){
    ex.cortex_emu_step(h)
    const b=ex.cortex_emu_uart_read_tx(h,0)
    if(b<0)continue
    values.push(b)
    if(n?values.length===n:b===10)return Buffer.from(values)
  }
  throw Error('UART timeout, PC '+ex.cortex_emu_get_reg(h,15).toString(16)+' after '+values.length+' bytes')
}
try{
  assert.equal(ex.cortex_emu_configure_memory(h,2,0x08000000,1048576,0x20000000,288*1024,80000000),0)
  assert.equal(ex.cortex_emu_set_device(h,15),0)
  const code=fs.readFileSync('build/rearm.bin')
  code.forEach((v,i)=>ex.cortex_emu_write8(h,start+i,v))
  write(0xe000ed08,0x20010000)
  write(0x40000710,0x80020212)
  write(0xe000e014,159999)
  write(0xe000e018,0)
  write(0xe000e010,5)
  set(13,0x20040000)
  set(15,start)
  set(16,0x01000000)
  assert.equal(output().toString(),'NATIVE READY\n')
  for(const s of ['FAST','API REARM']){
    input(s+'\n')
    assert.equal(output().toString(),'OK\n')
  }
  for(const mode of [4,32,0,1,2,3,16,17]){
    input('RUN '+mode+'\n')
    const header=output().toString().trim()
    console.log(mode,header)
    assert.match(header,/^\d+ 0 0 8192 (8192|32768) 1[15]ffe000$/)
    const data=output(6144)
    const ring=i=>data.readUInt32LE(4*i)
    const frozen=i=>data.readUInt32LE(2048+4*i)
    if(mode===4){for(let i=0;i<512;i++)assert.equal(ring(i),frozen(1023));continue}
    if(mode===32){assert.equal(ring(511),frozen(0));continue}
    const period=mode&1?128:64
    const n=mode&16?period/4-1:mode&2?period-4:period-2
    for(let i=0;i<n;i++){
      const index=mode&16?7+Math.floor(68*i/3):mode&2?7+30*(i>>2)+2*(i%4):Math.min(1023,1+13*i)
      const sample=ring(512-n+i)
      if(mode&16)assert.ok([index-1,index,index+1].some(k=>frozen(k)===sample))
      else assert.equal(sample,frozen(index))
    }
  }
}finally{ex.cortex_emu_destroy(h)}
