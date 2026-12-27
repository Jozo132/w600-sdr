// Test-only Web Serial device. The host sees a successful baud reopen.
Object.defineProperty(navigator,'serial',{value:{requestPort:async()=>{
  let sink,source='',frame=0,gain=1,api,interval
  function reply(value) {
    sink.enqueue(typeof value==='string'?new TextEncoder().encode(value):value)
  }
  function payload(n){
    const data=Uint8Array.from({length:n},(_,i)=>(i+frame)%256)
    frame++
    return data
  }
  return {
    async open({baudRate}){
      this.baud=baudRate
      this.readable=new ReadableStream({start(c){sink=c}})
      this.writable=new WritableStream({async write(bytes){
        const s=new TextDecoder().decode(bytes)
        if(s.endsWith('\x01')) return reply('raw REPL; CTRL-B to exit\n>')
        if(s==='\x04'){
          const bundle=await (await fetch('/receiver.json')).json()
          reply('OK')
          for(const [name,key] of [['_source','source'],['image','image']]){
            if(source.includes(name+'=')){
              if(key==='image'&&source.includes(bundle.clocked))bundle.image=bundle.clocked
              const data=Uint8Array.from(atob(bundle[key]),c=>c.charCodeAt(0))
              reply((key==='source'?data.length+' ':'')+w600Crc(data)+'\n')
            }
          }
          reply('\x04\x04>')
          if(source==='launch()')reply('NATIVE READY\n')
          source=''
          return
        }
        if(source||s.startsWith('import ')||s.startsWith('image=')||s==='launch()'){
          source+=s
          return
        }
        const cmd=s.trim(),[op,a,b,n]=cmd.split(' ')
        if(op==='SYNC'&&baudRate===1000000&&location.search==='?reset')return reply('reset\n')
        if(op==='SYNC')return reply(cmd+'\n')
        if(op==='API')api=a
        if(op==='GAIN')gain=+b
        if(op==='CLOCK'){
          if(api!=='CLOCK')throw Error('wrong profile')
          reply('CLOCK 4096 256\n')
          let seq=0
          interval=setInterval(()=>{
            const data=payload(512), tail=new DataView(new ArrayBuffer(8))
            tail.setUint16(0,seq++,true)
            tail.setUint16(2,16,true)
            tail.setUint32(4,w600Crc(data),true)
            reply(data)
            reply(new Uint8Array(tail.buffer))
          },13)
          return
        }
        if(op==='+')return
        if(op==='!'){clearInterval(interval);reply('END\n');return}
        if(op==='BURST'){
          await new Promise(resolve=>setTimeout(resolve,30))
          if(api!=='RAW')throw Error('wrong profile')
          for(let i=0;i<+n;i++){
            const data=payload(256*a/b)
            reply('IQ '+i+' '+data.length+' '+w600Crc(data).toString(16)+'\n')
            reply(data)
          }
          return
        }
        if(op==='CAP16'||op==='CAP20'){
          if(api!=='ESP'||a>1024)throw Error('wrong capture')
          const data=payload(Math.ceil(a*op.slice(3)/8))
          reply('DATA '+a+' '+w600Crc(data).toString(16)+' 400\n')
          reply(data)
          return
        }
        const answers={INFO:'ESP32SDR 6 burst 1024',CAPS:'CAPS W600 SEGMENTS1024 GAIN RXLIMITS TUNEEXT',
          'LIMITS?':'LIMITS {"gain":[0,1,1],"bandwidth":null,"rates":[40000000],"bits":[8,10]}',
          'GAIN?':'GAIN MANUAL '+gain+' 0 1 1','RANGE?':'RANGE 2412 2462 1'}
        reply((answers[op]||'OK')+'\n')
      }})
    },
    async setSignals(s){if(s.dataTerminalReady)reply('WinnerMicro module with W600\n>>> ')},
    async close(){clearInterval(interval)}
  }
}}})
