// Chrome UI regression against make serve, using a simulated CH340.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const b=await chromium.launch({headless:true,executablePath:process.env.CHROME})
 const p=await b.newPage({viewport:{width:1350,height:940}})
 const failures=[]
 p.on('pageerror',err=>failures.push(err.message))
 p.on('response',r=>{if(r.status()>=400) failures.push(r.status()+' '+r.url())})
 try {
  await p.addInitScript({path:'tests/serial-mock.js'})
  await p.goto('http://127.0.0.1:8766')
  await p.click('#connect')
  await p.waitForFunction(()=>total>=8)
  await p.selectOption('#bits','4')
  await p.selectOption('#divisor','16')
  await p.waitForFunction(()=>document.querySelector('#message').textContent.includes('64 samples'))
  await p.click('#connect')
  await p.waitForFunction(()=>document.querySelector('#connect').textContent==='Connect USB')
  console.log('Scope received both bit depths')
  await p.goto('http://127.0.0.1:8766/esp.html?reset')
  await p.waitForTimeout(600)
  await p.click('#connect')
  for(const bits of [8,10]){
   await p.waitForFunction(()=>radio.last,{},{timeout:25000})
   await p.selectOption('#bits',String(bits))
   await p.waitForFunction(v=>radio.last?.bits===v,bits)
   await p.waitForTimeout(2000)
   const result=await p.evaluate(()=>[radio.identity,radio.rxRates,radio.last.iq.length,radio.droppedCaptures,document.querySelector('#fft').value,radio.last.bits])
   console.log(result)
   assert.equal(await p.textContent('#usbStatus'),'115200 baud')
   assert.deepEqual(result,['ESP32SDR 6 burst 4096',[40000000],8192,0,'1024',bits])
  }
  await p.screenshot({path:'build/dashboard.png'})
 }finally{
  if(await p.evaluate(()=>typeof radio!=="undefined"&&!!radio.port))await p.click('#connect')
  await p.waitForTimeout(500)
  await b.close()
 }
 assert.deepEqual(failures,[])
})()
