'use strict'
const el=id=>document.getElementById(id)
const trace=el('trace').getContext('2d'), water=el('water').getContext('2d')
let running=false, total=0
function grid(center,d) {
  trace.fillStyle='#0c1520'
  trace.fillRect(0,0,1280,300)
  trace.strokeStyle='#213040'
  trace.beginPath()
  for(let x=0;x<=1280;x+=80){trace.moveTo(x,0);trace.lineTo(x,300)}
  for(let y=0;y<300;y+=60){trace.moveTo(0,y);trace.lineTo(1280,y)}
  trace.stroke()
  trace.fillStyle='#8faabe'
  trace.font='15px monospace'
  for(let y=0;y<300;y+=60) trace.fillText(-y*65/300+' dB',8,y+18)
  trace.fillStyle='#efb779'
  trace.fillRect(640,0,1,300)
}
function reset(center,d) {
  grid(center,d)
  water.fillStyle='#09121e'
  water.fillRect(0,0,1024,320)
  el('axis').replaceChildren(...[-2,-1,0,1,2].map(i=>{
    const s=document.createElement('span')
    s.textContent=d===2048?(i*10000/d).toFixed(2)+' kHz':center+i*10/d
    return s
  }))
  el('peak').textContent='—'
}
// Radix-2 FFT on just one hardware window. Undo the wire Q inversion.
function spectrum(data,bits) {
  const n=data.length*4/bits, x=new Float64Array(n), y=new Float64Array(n)
  const mask=(1<<bits)-1, top=1<<(bits-1)
  let a=0,b=0
  for(let i=0;i<n;i++){
    const offset=i*2*bits, v=bits===8?data[2*i]|(data[2*i+1]<<8):data[offset>>3]>>(offset%8)
    x[i]=((v&mask)^top)-top
    y[i]=top-(((v>>bits)&mask)^top)
    a+=x[i];b+=y[i]
  }
  for(let i=0;i<n;i++){
    const w=0.5-0.5*Math.cos(2*Math.PI*i/n)
    x[i]=(x[i]-a/n)*w; y[i]=(y[i]-b/n)*w
  }
  for(let i=1,j=0;i<n;i++){
    let k=n>>1
    while(j&k){j^=k;k>>=1}
    j^=k
    if(i<j){[x[i],x[j]]=[x[j],x[i]];[y[i],y[j]]=[y[j],y[i]]}
  }
  for(let m=2;m<=n;m*=2)for(let j=0;j<m/2;j++){
    const c=Math.cos(-2*Math.PI*j/m),s=Math.sin(-2*Math.PI*j/m)
    for(let i=j;i<n;i+=m){
      const k=i+m/2,r=x[k]*c-y[k]*s,t=x[k]*s+y[k]*c
      x[k]=x[i]-r;y[k]=y[i]-t;x[i]+=r;y[i]+=t
    }
  }
  return x.map((_,i)=>{
    const k=(i+n/2)%n
    return 20*Math.log10(Math.max(1e-6,Math.hypot(x[k],y[k])*2/(n*top)))
  })
}
function draw(data,bits,d,center) {
  const p=spectrum(data,bits),n=p.length
  const norm=v=>Math.min(1,Math.max(0,1+v/65))
  const row=water.createImageData(1024,1)
  const palette=[[9,18,30],[17,71,140],[13,171,161],[255,228,138]]
  for(let i=0;i<1024;i++){
    const v=norm(p[Math.floor(i*n/1024)])*3,k=Math.min(2,Math.floor(v))
    for(let j=0;j<3;j++)row.data[4*i+j]=palette[k][j]+(v-k)*(palette[k+1][j]-palette[k][j])
    row.data[i*4+3]=255
  }
  water.drawImage(water.canvas,0,1)
  water.putImageData(row,0,0)
  grid(center,d)
  trace.beginPath()
  p.forEach((v,i)=>trace.lineTo(i*1280/n,300-300*norm(v)))
  trace.strokeStyle='#67ebc3';trace.lineWidth=1.6;trace.stroke()
  trace.lineTo(1280,300);trace.lineTo(0,300)
  trace.fillStyle='#5eebc418';trace.fill()
  const offset=(p.indexOf(Math.max(...p))/n-.5)*40/d
  el('peak').textContent=d===2048?(offset*1000).toFixed(3):(center+offset).toFixed(3)
}
el('mode').onchange=()=>{
  const clock=el('mode').value==='CLOCK'
  for(const id of ['bits','divisor']) el(id).parentElement.hidden=clock
  el('note').textContent=clock?'32 samples averaged every 51.2 µs · Sparse RF coverage':'Separate 25.6 µs windows · Gaps between captures'
  el('peakLabel').textContent=clock?'Aliased offset · kHz':'Strongest bin · MHz'
  reset(+el('freq').value,clock?2048:1)
}
el('mode').onchange()
el('connect').onclick=async()=>{
  const btn=el('connect')
  if(running){running=false;btn.disabled=true;return}
  let link
  const status=s=>el('message').textContent=s
  try{
    btn.disabled=true
    link=await W600.choose()
    el('mode').disabled=true
    const clock=el('mode').value==='CLOCK'
    await link.start(el('mode').value,status)
    running=true;btn.disabled=false;btn.textContent='Disconnect'
    el('badge').textContent='● RECEIVING'
    let config='',last=performance.now(),frames=0
    total=0
    while(running){
      const [f,g,b,d]=['freq','gain','bits','divisor'].map(id=>Number(el(id).value))
      if(!Number.isInteger(f)||f<2412||f>2462){
        status('Enter 2412–2462 MHz');await sleep(150);continue
      }
      const key=[f,g,b,d].join()
      if(config!==key){
        for(const s of ['FREQ '+f,'GAIN MANUAL '+g]) if(await link.command(s)!=='OK') throw Error('Tuning failed')
        reset(f,clock?2048:d);config=key
      }
      if(clock){
        let maxLate=0
        await link.clocked(()=>running && +el('freq').value===f && +el('gain').value===g,(data,late)=>{
          maxLate=Math.max(maxLate,late)
          total+=256
          draw(data,8,2048,f)
          el('count').textContent=total+' pairs'
          el('speed').textContent='19.531 kS/s · 8+8 bits'
          status(link.baud+' baud · max lateness '+(maxLate*12.5)+' ns')
        })
        continue
      }
      status(link.baud+' baud · '+1024/d+' samples/window')
      await link.burst(b,d,link.baud>115200?8:2,data=>{
        draw(data,b,d,f);frames++;total++
        el('count').textContent=total+' windows'
        const now=performance.now()
        if(now-last>750){
          el('speed').textContent=(1000*frames/(now-last)).toFixed(1)+' windows/s'
          last=now;frames=0
        }
      })
    }
    status('Disconnected')
  }catch(e){status(e.message)}
  finally{
    running=false
    await link?.stop().catch(()=>{})
    el('mode').disabled=false
    btn.disabled=false;btn.textContent='Connect USB';el('badge').textContent='● OFFLINE'
    el('speed').textContent='— windows/s'
  }
}
