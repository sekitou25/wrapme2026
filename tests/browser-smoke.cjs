// Optional offline UI smoke test. Chrome uses a fresh temporary profile and a pipe, not an HTTP port.
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {pathToFileURL} = require('node:url');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const file = pathToFileURL(path.join(root,'examples/wrapped-demo.html')).href;
const temp = fs.mkdtempSync(path.join(root,'.wrapped-browser-'));
const chrome = process.env.CHROME_BIN || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const proc = spawn(chrome, [
  '--headless=new','--user-data-dir='+path.join(temp,'profile'),'--remote-debugging-pipe',
  '--no-first-run','--no-default-browser-check','--disable-sync','--disable-background-networking',
  '--disable-component-update','--disable-default-apps','--disable-extensions','--disable-breakpad',
  '--disable-crash-reporter','--host-resolver-rules=MAP * ~NOTFOUND','--disable-client-side-phishing-detection',
  '--disable-features=OptimizationHints,MediaRouter,Translate,AutofillServerCommunication','about:blank'
], {stdio:['ignore','ignore','pipe','pipe','pipe'], env:{HOME:temp,TMPDIR:temp,PATH:'/usr/bin:/bin',LANG:'en_US.UTF-8'}});
let num=0, pipe='', sessionId, err='';
const pending=new Map(), failures=[], network=[];
const timer=setTimeout(()=>{ console.error('Browser timeout'); proc.kill(); process.exitCode=1; },30000);
proc.stderr.on('data',data=>{err=(err+data).slice(-800);});
proc.on('error',e=>{console.error(e.message);process.exitCode=1;});
proc.on('close',()=>{
  clearTimeout(timer);
  fs.rmSync(temp,{recursive:true,force:true,maxRetries:4});
  if (pending.size || !sessionId) { console.error('Chrome closed',err); process.exitCode=1; }
});
proc.stdio[4].setEncoding('utf8');
proc.stdio[4].on('data',chunk=>{
  pipe+=chunk;
  while (pipe.includes('\0')) {
    const boundary=pipe.indexOf('\0');
    const msg=JSON.parse(pipe.slice(0,boundary));
    pipe=pipe.slice(boundary+1);
    if(msg.id && pending.has(msg.id)){
      const [resolve,reject]=pending.get(msg.id);pending.delete(msg.id);
      if(msg.error) reject(new Error(msg.error.message)); else resolve(msg.result);
    } else if(msg.method==='Network.requestWillBeSent' && /^(https?|wss?):/.test(msg.params.request.url)){
      network.push(msg.params.request.url);
    } else if(msg.method==='Runtime.exceptionThrown'){
      failures.push(msg.params.exceptionDetails.exception?.description || 'runtime error');
    } else if(msg.method==='Log.entryAdded' && msg.params.entry.level==='error'){
      failures.push(msg.params.entry.text);
    }
  }
});
function send(method,params={},browser=false){
  const id=++num;
  const data=JSON.stringify({id,method,params,sessionId:browser?undefined:sessionId})+'\0';
  return new Promise((resolve,reject)=>{
    pending.set(id,[resolve,reject]);proc.stdio[3].write(data);
  });
}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function evaluate(expression){
  const out=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
  if(out.exceptionDetails)throw Error(out.exceptionDetails.exception?.description);
  return out.result.value;
}
async function loaded(expr){
  for(let attempt=0;attempt<40;attempt++){
    if(await evaluate(expr))return;
    await wait(75);
  }
  throw new Error('not ready '+expr+' '+failures.join(' '));
}
async function snap(name){
  if(!process.argv.includes('--capture'))return;
  const {data}=await send('Page.captureScreenshot',{format:'png'});
  fs.writeFileSync(path.join(__dirname,'preview-'+name+'.png'),Buffer.from(data,'base64'));
}
async function test(){
  const {targetId}=await send('Target.createTarget',{url:'about:blank'});
  sessionId=(await send('Target.attachToTarget',{targetId,flatten:true})).sessionId;
  for (const api of ['Runtime','Page','Network','Log'])await send(api+'.enable');
  await send('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
  for(const [width,height,hash] of [[1280,800,''],[390,844,'#card=0&flat']]){
    await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<600});
    await send('Page.navigate',{url:'about:blank'});
    await loaded("location.href==='about:blank'");
    await send('Page.navigate',{url:file+hash});
    await loaded("document.readyState==='complete' && document.querySelectorAll('.card:not(.inter)').length>4");
    await wait(120);
    const count=await evaluate("document.querySelectorAll('.card:not(.inter)').length");
    assert.equal(count,9);
    const active="document.querySelector('.card.on:not(.inter)')";
    assert.equal(await evaluate(active+'.dataset.sec'),'intro');
    await snap(width+'-cover');
    if(width>600){
      await send('Input.dispatchKeyEvent',{type:'keyDown',key:'ArrowRight',code:'ArrowRight'});
    }else{
      await evaluate("for(const [type,x] of [['pointerdown',345],['pointerup',32]])document.dispatchEvent(new PointerEvent(type,{pointerType:'touch',clientX:x,clientY:100,bubbles:true}))");
    }
    await loaded(active+"?.dataset.sec==='numbers'");
    await snap(width+'-numbers');
    await send('Input.dispatchKeyEvent',{type:'keyDown',key:'ArrowLeft',code:'ArrowLeft'});
    await loaded(active+"?.dataset.sec==='intro'");
    await evaluate("document.getElementById('openBtn').click()");
    await loaded(active+"?.dataset.sec==='numbers'");
    await evaluate("document.getElementById('shareBtn').click()");
    await loaded("document.getElementById('shareImg').naturalWidth===1080");
    assert.equal(await evaluate("document.getElementById('sharePriv').hidden"),false);
    await evaluate("document.getElementById('shareX').click();document.getElementById('planBtn').click()");
    assert.equal(await evaluate("document.getElementById('planBody').textContent.includes('推断')"),true);
    await evaluate("document.getElementById('planX').click()");
    const visible=[];
    for(let i=1;i<count;i++){
      await wait(60);
      const size=await evaluate("(()=>{const el="+active+", c=el.querySelector('.col'), r=c.getBoundingClientRect();return [el.dataset.sec,r.top,r.bottom,c.scrollWidth,c.clientWidth]})()");
      visible.push(size[0]);
      assert.ok(size[1]>=0 && size[2]<height-50 && size[3]<=size[4]+2,'overflow '+size);
      if(size[0]==='plan'&&!visible.slice(0,-1).includes('plan'))await snap(width+'-plan');
      if(i<count-1)await evaluate("document.getElementById('next-btn').click()");
    }
    assert.equal(await evaluate("document.getElementById('next-btn').disabled"),true);
    assert.ok(visible.includes('plan'));
    console.log(width, 'cards', count, visible.join(','));
  }
  // Exercise the same offline template with narrow evidence and no plan.
  const template=fs.readFileSync(path.join(root,'examples/wrapped-demo.html'),'utf8');
  const block=/(<script type="application\/json" id="wrap-data">)([\s\S]*?)(<\/script>)/;
  const base=JSON.parse(template.match(block)[2]);
  for (const variant of ['empty','unknown','energy']) {
    const data={kind:base.kind,year:base.year,label:base.label,name:'You',tagline:'合成示例',reportMeta:base.reportMeta};
    if (variant!=='empty') data.numbers=base.numbers;
    if (variant==='unknown') data.unfinished={items:[{title:'整理',status:'unknown'},{title:'验收',status:'done'}]};
    if (variant==='energy') data.energy={drained:['重复录入'],private:true};
    const target=path.join(temp,variant+'.html');
    fs.writeFileSync(target,template.replace(block,(_,start,body,end)=>start+JSON.stringify(data)+end));
    await send('Page.navigate',{url:pathToFileURL(target).href+'#flat'});
    await loaded("location.pathname.endsWith('/"+variant+".html') && document.readyState==='complete'");
    await evaluate("document.getElementById('openBtn').click()");
    await loaded("document.querySelector('.card.on')?.dataset.sec==='numbers'");
    const text=await evaluate("document.body.textContent");
    if(variant==='empty'){
      assert.ok(text.includes('本期没有可统计的输入'));
      assert.equal(await evaluate("document.getElementById('next-btn').disabled"),true);
      assert.equal(await evaluate("document.getElementById('planBtn').hidden"),true);
    }else if(variant==='unknown'){
      assert.ok(text.includes('已核实 1 项，完成 1 项') && text.includes('未核实'));
    }else{
      assert.ok(await evaluate("document.getElementById('planBody').textContent.includes('重复录入')"));
    }
  }
  assert.deepEqual(network,[]);
  assert.deepEqual(failures,[]);
  console.log('Offline navigation, private PNG, plan, layout and CSP passed.');
}
test().catch(e=>{console.error(e,failures);process.exitCode=1;})
  .finally(()=>send('Browser.close',{},true).catch(()=>proc.kill()));
