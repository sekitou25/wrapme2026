// Optional offline UI smoke test. Chrome uses a fresh temporary profile and a pipe, not an HTTP port.
const fs = require('node:fs');
const path = require('node:path');
const {spawn,execFileSync} = require('node:child_process');
const {pathToFileURL} = require('node:url');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const file = pathToFileURL(path.join(root,'examples/wrapped-demo.html')).href;
const temp = fs.mkdtempSync(path.join(require('node:os').tmpdir(),'wrapped-browser-'));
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
const timer=setTimeout(()=>{ console.error('Browser timeout'); proc.kill(); process.exitCode=1; },100000);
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
    } else if(msg.method==='Runtime.consoleAPICalled' && ['error','warning','assert'].includes(msg.params.type)){
      failures.push('console '+msg.params.type);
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
const snapshots=process.argv.indexOf('--capture');
const capture=snapshots>0 ? process.argv[snapshots+1] : null;
async function snap(name){
  if(!capture)return;
  const {data}=await send('Page.captureScreenshot',{format:'png'});
  fs.writeFileSync(path.join(capture,name+'.png'),Buffer.from(data,'base64'));
}
const byId=id=>"document.getElementById('"+id+"')";
const click=id=>evaluate(byId(id)+'.click()');
const key=key=>send('Input.dispatchKeyEvent',{type:'keyDown',key,code:key});
const active="document.querySelector('.slide.current')";
async function page(i){
  await loaded("document.getElementById('pageNumber')?.textContent==='"+i+"' && document.querySelectorAll('.slide.current').length===1");
  assert.equal(await evaluate(active+".getAttribute('aria-hidden')"),'false');
}
async function navigate(url){
  await send('Page.navigate',{url:'about:blank'});
  await loaded("location.href==='about:blank'");
  await send('Page.navigate',{url});
  await loaded("document.readyState==='complete' && document.querySelectorAll('.slide').length===8 && document.getElementById('edition').textContent.length");
  assert.equal(await evaluate("document.querySelectorAll('.slide[inert]').length"),7);
  await page(1);
}
async function swipe(){
  for(const [type,x] of [['touchStart',274],['touchMove',209],['touchMove',74],['touchEnd',0]]){
    await send('Input.dispatchTouchEvent',{type,touchPoints:x?[{x,y:350}]:[]});
  }
}
async function poster(width){
  await click('why');
  assert.ok(await evaluate(byId('method')+".innerText.includes('次') && document.querySelectorAll('#tags span').length===3"));
  await click('dismiss');
  await click('save');
  await loaded(byId('posterPreview')+'.naturalWidth===1080');
  const target=path.join(temp,'WrapMe-2026.png');
  for(let n=0;n<60&&!fs.existsSync(target);n++)await wait(75);
  const saved=fs.readFileSync(target);
  assert.equal(saved.readUInt32BE(16),1080);assert.equal(saved.readUInt32BE(20),1440);
  assert.equal('data:image/png;base64,'+saved.toString('base64'),await evaluate(byId('poster')+'.toDataURL()'));
  fs.unlinkSync(target);
  const painted=await evaluate("window.__painted.join('')");
  for(const phrase of ['完美主义者','王家卫','首席修改官','终于懂了'])assert.ok(painted.includes(phrase),phrase);
  for(const phrase of ['再给我一版','章鱼','手机屏幕','Claude','01-02','10-17','PRIVATE','02:13'])assert.ok(!painted.includes(phrase));
  if(capture&&width===390)fs.writeFileSync(path.join(capture,'poster.png'),saved);
  await click('dismiss');
  await click('copyPrompt');
  const instruction=fs.readFileSync(path.join(root,'README.md'),'utf8').split('\n').find(x=>x.includes('github.com/')&&x.includes('skills/wrapped/SKILL.md'));
  assert.ok(instruction);assert.equal(await evaluate('window.__copied'),instruction);
  assert.ok((await evaluate('window.__copied')).includes('skills/wrapped/SKILL.md'));
  await evaluate('window.__failCopy=true');
  await click('copyPrompt');
  await loaded(byId('notes')+'.open && !'+byId('instruction')+'.hidden');
  await click('dismiss');
  await evaluate('window.__failCopy=false');
}
async function posters(){
  // Render the actual twelve catalog entries. No implicit user environment or source discovery.
  const catalog=JSON.parse(execFileSync(process.env.PYTHON || 'python3',
    ['-EBS','-c','import json, personality; print(json.dumps(personality.PROFILES))'],
    {encoding:'utf8',cwd:path.join(root,'skills/wrapped/scripts'),
     env:{PATH:process.env.PATH,HOME:temp,TMPDIR:temp,LANG:'en_US.UTF-8'}}));
  assert.equal(catalog.length,12);
  const result=await evaluate(`(()=>{
    const grid=document.createElement('canvas');grid.width=1080;grid.height=1080;
    const g=grid.getContext('2d'), canvas=document.getElementById('poster'), ctx=canvas.getContext('2d');
    const values=`+JSON.stringify(catalog)+`.map(([title,celebrity,partner,joke],index)=>{
      window.__painted.length=0;
      paintPoster({index,title,celebrity,partner,joke});
      g.drawImage(canvas,(index%4)*270,Math.floor(index/4)*360,270,360);
      const words=window.__painted.join('');
      return {ok:[title,celebrity,partner,joke].every(t=>words.includes(t)),palette:ctx.getImageData(0,0,1,1).data.join(',')};
    });
    return [values,grid.toDataURL()];
  })()`);
  assert.ok(result[0].every(v=>v.ok));
  assert.equal(new Set(result[0].map(v=>v.palette)).size,12);
  if(capture)fs.writeFileSync(path.join(capture,'catalog.png'),Buffer.from(result[1].split(',')[1],'base64'));
  console.log('12 poster drawings, names, partners, asides and palettes passed.');
}
async function test(){
  const {targetId}=await send('Target.createTarget',{url:'about:blank'});
  sessionId=(await send('Target.attachToTarget',{targetId,flatten:true})).sessionId;
  for (const api of ['Runtime','Page','Network','Log'])await send(api+'.enable');
  await send('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:temp},true);
  // Keep synthetic clipboard contents in the test tab. Do not modify the computer's clipboard.
  await send('Page.addScriptToEvaluateOnNewDocument',{source:`
    window.__painted=[];
    const paint=CanvasRenderingContext2D.prototype.fillText;
    CanvasRenderingContext2D.prototype.fillText=function(...args){window.__painted.push(args[0]);return paint.apply(this,args)};
    Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{if(window.__failCopy)throw Error('disabled');window.__copied=t}}});
  `});
  for(const [width,height,reduced] of [[1280,800,false],[390,844,true],[320,568,true]]){
    await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:reduced?'reduce':'no-preference'}]});
    await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<600});
    await send('Emulation.setTouchEmulationEnabled',{enabled:width<600});
    await navigate(file);
    await loaded(byId('total')+".innerText==='1,284'");
    assert.equal(await evaluate("document.getAnimations().length===0"),reduced);
    assert.equal(await evaluate(byId('previous')+'.disabled'),true);
    for(let i=1;i<=8;i++){
      await page(i);
      await wait(reduced?50:890);
      const size=await evaluate("(()=>{const el="+active+";return [el.scrollWidth-el.clientWidth,el.scrollHeight-el.clientHeight,document.documentElement.scrollWidth-innerWidth]})()");
      assert.ok(size[0]<=2&&size[1]<=3&&size[2]<=1,'overflow '+[width,i,...size].join('/'));
      assert.equal(await evaluate(byId('page')+'.innerText.replace(/\\s/g,"")'),i+'/8');
      await snap(width+'-'+i);
      if(i===3){
        assert.ok(await evaluate(byId('nightOwner')+".textContent.includes('2026 年 10 月 16 日')"));
        assert.ok(await evaluate(byId('date')+".textContent.includes('2026 年 10 月 17 日')"));
      }
      if(i===1){
        if(width>600)await key('ArrowRight'); else await swipe();
      }else if(i===2&&width>600){
        await send('Input.dispatchMouseEvent',{type:'mouseWheel',x:475,y:330,deltaY:120,deltaX:0});
      }else if(i<8)await click('next');
    }
    await poster(width);
    assert.equal(await evaluate(byId('nextText')+'.innerText'),'从头看');
    await click('next');await page(1);
    await key('End');await page(8);await key('ArrowLeft');await page(7);await click('previous');await page(6);
    await key('Home');await page(1);
    console.log(width+'x'+height,'8 pages · '+(reduced?'reduced motion':'animated')+' · navigation, PNG and copy/fallback passed');
  }

  await posters();
  const template=fs.readFileSync(path.join(root,'examples/wrapped-demo.html'),'utf8');
  const block=/(<script type="application\/json" id="wrap-data">)([\s\S]*?)(<\/script>)/;
  const base=JSON.parse(template.match(block)[2]);
  for(const variant of ['empty','long','yearBoundary','historic']){
    let d=JSON.parse(JSON.stringify(base));
    if(variant==='empty'){
      d={...d,overview:{inputs:0,sessions:0,activeDays:0,unknownSession:0},live:0,sources:[],hours:Array(24).fill(0),curiosities:[]};
      for(const field of ['quote','question','latest','conversation','portrait','timeline'])delete d[field];
    }else if(variant==='yearBoundary'){
      d.latest={time:'02:13:05',date:'2026-01-01',tied:2};
    }else if(variant==='historic'){
      d.live=0;d.hours=Array(24).fill(0);d.curiosities=[];
      for(const field of ['quote','question','latest','conversation','portrait','timeline'])delete d[field];
    }else{
      const body='请把这段内容再说得简洁一点保留最重要的信息并让表达更自然更清晰';
      d.quote.text=body; d.timeline.first.text=body;d.timeline.last.text=body;d.curiosities=[body];
      d.reportMeta.coverageText='</script><img src=x onerror=alert(1)>';
    }
    const target=path.join(temp,variant+'.html');
    fs.writeFileSync(target,template.replace(block,(_,start,body,end)=>start+JSON.stringify(d).replaceAll('<','\\u003c')+end));
    await navigate(pathToFileURL(target).href);
    if(variant==='empty')assert.ok(await evaluate(byId('headline')+".textContent.includes('没有')"));
    else if(variant==='long'){await click('why');assert.equal(await evaluate(byId('coverage')+".querySelectorAll('img').length"),0);await click('dismiss');}
    for(let i=1;i<=8;i++){
      await page(i);
      if(i===3&&variant==='yearBoundary'){
        assert.ok(await evaluate(byId('nightOwner')+".textContent.includes('2025 年 12 月 31 日')"));
        assert.ok(await evaluate(byId('date')+".textContent.includes('2026 年 1 月 1 日')"));
      }
      if(variant==='historic'&&i>1)assert.ok(await evaluate(active+".innerText.includes('月度汇总')"));
      assert.ok(await evaluate(active+".scrollWidth<="+active+".clientWidth+2"));
      if(i<8)await click('next');
    }
    if(variant==='empty')assert.ok(await evaluate(byId('save')+'.hidden && '+byId('posterBox')+'.hidden'));
  }
  assert.deepEqual(network,[]);assert.deepEqual(failures,[]);
  console.log('Empty/long/injection, CSP, zero external requests and zero runtime errors passed.');
}
test().catch(e=>{console.error(e,failures);process.exitCode=1;})
  .finally(()=>send('Browser.close',{},true).catch(()=>proc.kill()));
