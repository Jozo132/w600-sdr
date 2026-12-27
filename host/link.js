// Direct Web Serial. HTTP only serves immutable application assets.
const enc = new TextEncoder(), dec = new TextDecoder()
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms))
function w600Crc(data) {
  let c = -1
  for (const x of data) {
    c ^= x
    for (let i=0;i<8;i++) c = (c>>>1) ^ ((c&1) ? 0xedb88320 : 0)
  }
  return (~c)>>>0
}
class W600 {
  static async choose() {
    if (!navigator.serial) throw Error('Use HTTPS or localhost in a Web Serial browser such as Chrome.')
    return new W600(await navigator.serial.requestPort({filters:[{usbVendorId:0x1a86,usbProductId:0x7523}]}))
  }
  constructor(port) { this.port = port }
  async open(baudRate) {
    await this.port.open({baudRate, bufferSize:65536})
    this.baud = baudRate
    this.reader = this.port.readable.getReader()
    this.writer = this.port.writable.getWriter()
    this.buf = new Uint8Array()
  }
  async close() {
    if (!this.reader) return
    await this.reader.cancel().catch(()=>{})
    this.reader.releaseLock()
    this.writer.releaseLock()
    this.reader = null
    await this.port.close()
  }
  async stop() {
    try { if (this.reader) await this.write('STOP\n') }
    finally { await this.close() }
  }
  write(s) { return this.writer.write(enc.encode(s)) }
  async read(n,deadline=Date.now()+3500) {
    const out = new Uint8Array(n)
    for (let i=0;i<n;) {
      if (!this.buf.length) {
        let timer
        try {
          const r = await Promise.race([this.reader.read(),new Promise((_,reject)=>{
            timer=setTimeout(()=>reject(Error('Serial timeout')),Math.max(0,deadline-Date.now()))
          })])
          if (r.done) throw Error('Serial disconnected')
          this.buf = r.value
        } finally { clearTimeout(timer) }
      }
      const k = Math.min(n-i,this.buf.length)
      out.set(this.buf.subarray(0,k),i)
      this.buf = this.buf.subarray(k)
      i += k
    }
    return out
  }
  async until(end,max=1024,ms=3500) {
    const deadline=Date.now()+ms
    let s=''
    while (s.length<max) {
      s+=String.fromCharCode((await this.read(1,deadline))[0])
      if (s.endsWith(end)) return s
    }
    throw Error('Invalid serial response')
  }
  async command(cmd) {
    await this.write(cmd+'\n')
    return (await this.until('\n')).trim()
  }
  async upload(script,end='\x04>') {
    for(let i=0;i<script.length;i+=100){
      await this.write(script.slice(i,i+100))
      await sleep(15)
    }
    await this.write('\x04')
    if(dec.decode(await this.read(2))!=='OK') throw Error('Raw REPL rejected upload')
    const result = await this.until(end)
    if(result.includes('Traceback')) throw Error(result)
    return result.replace(/\r/g,'')
  }
  async boot(bundle) {
    await this.open(115200)
    for(const state of [false,true]){
      await this.port.setSignals({dataTerminalReady:state,requestToSend:state})
      await sleep(150)
    }
    await this.until('WinnerMicro module with W600',4096)
    await this.until('>>> ')
    await this.write('\r\x03\x03\r\x01')
    await this.until('raw REPL; CTRL-B to exit')
    await this.until('>')
    for(const [name,b64] of [['_source',bundle.source],['image',bundle.image]]){
      const bytes=Uint8Array.from(atob(b64),x=>x.charCodeAt(0))
      const code = name==='_source' ?
        "import ubinascii\n_source="+bundle.literal+"\nprint(len(_source), ubinascii.crc32(_source))" :
        "image=bytearray(ubinascii.a2b_base64(b'"+b64+"'))\nprint(ubinascii.crc32(image))"
      const prefix = name==='_source' ? bytes.length+' ' : ''
      if(await this.upload(code)!==prefix+w600Crc(bytes)+'\n\x04\x04>') throw Error('RAM verification failed')
      if(name==='_source') await this.upload('import gc\ngc.collect()\nexec(_source.decode())')
    }
    await this.upload('launch()','NATIVE READY\n')
  }
  async start(api,progress=()=>{}) {
    try {
      const bundle=await (await fetch('receiver.json',{cache:'no-store'})).json()
      if(api==='CLOCK') bundle.image=bundle.clocked
      progress('Loading receiver into RAM')
      await this.boot(bundle)
      try {
        if(await this.command('FAST')!=='OK') throw Error('Speed rejected')
        await sleep(60)
        await this.close()
        await this.open(1000000)
        await this.write('SYNC link\n')
        if(await this.until('\n',256,650)!=='SYNC link\n') throw Error('Reset on reopen')
      } catch {
        await this.close()
        if(api==='CLOCK') throw Error('Clocked mode requires 1 Mbaud. Disconnect, run make serial-fast and retry.')
        progress('Bridge reset · reloading at 115200')
        await this.boot(bundle)
      }
      if(await this.command('API '+api)!=='OK') throw Error('API unavailable')
      progress(this.baud+' baud')
    } catch(e) { await this.close(); throw e }
  }
  async clocked(active,onFrame) {
    if(await this.command('CLOCK')!=='CLOCK 4096 256') throw Error('Clocked stream unavailable')
    let stopping=false
    for(let j=0;;j++) {
      if(!stopping&&!active()) { await this.write('!'); stopping=true }
      if(!stopping && j%64===63) await this.write('+')
      const prefix=await this.read(4)
      if(stopping && dec.decode(prefix)==='END\n') return
      const packet=new Uint8Array(520)
      packet.set(prefix)
      packet.set(await this.read(516),4)
      const tail=new DataView(packet.buffer,512)
      const iq=packet.subarray(0,512)
      if(tail.getUint16(0,true)!==(j&65535)||tail.getUint32(4,true)!==w600Crc(iq))
        throw Error('Clocked sequence or CRC error')
      const late=tail.getUint16(2,true)
      if(late>=4096) throw Error('Sample deadline missed')
      if(!stopping) onFrame(iq,late)
    }
  }
  async burst(bits,d,n,onFrame) {
    await this.write('BURST '+bits+' '+d+' '+n+'\n')
    for(let j=0;j<n;j++){
      const [tag,seq,len,crc]=(await this.until('\n')).trim().split(' ')
      if(tag!=='IQ'||+seq!==j||+len!==256*bits/d) throw Error('Invalid IQ header')
      const data=await this.read(+len)
      if(w600Crc(data)!==parseInt(crc,16)) throw Error('IQ checksum failed')
      onFrame(data)
    }
  }
  async esp(cmd) {
    const match=/^CAP(16|20) (\d+) 1$/.exec(cmd)
    if(!match) {
      const answer=await this.command(cmd)
      return enc.encode(answer.replace('ESP32SDR 6 burst 1024','ESP32SDR 6 burst 4096')+'\n')
    }
    const bits=+match[1], count=+match[2]
    if(!count||count>4096) throw Error('Invalid capture size')
    const payload=new Uint8Array(Math.ceil(count*bits/8))
    let us=0
    const seen=new Set()
    for(let i=0;i<count;i+=1024) {
      const n=Math.min(1024,count-i)
      const [tag,size,crc,t]=(await this.command('CAP'+bits+' '+n+' 1')).split(' ')
      if(tag!=='DATA'||+size!==n) throw Error('Invalid window')
      const bytes=await this.read(Math.ceil(n*bits/8))
      if(w600Crc(bytes)!==parseInt(crc,16)||seen.has(crc)) throw Error('Bad or duplicate window')
      seen.add(crc)
      payload.set(bytes,i*bits/8)
      us+=Number(t)
    }
    const head=enc.encode('DATA '+count+' '+w600Crc(payload).toString(16)+' '+us+'\n')
    const frame=new Uint8Array(head.length+payload.length)
    frame.set(head); frame.set(payload,head.length)
    return frame
  }
}
