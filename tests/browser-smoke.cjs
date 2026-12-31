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
const timer=setTimeout(()=>{ console.error('Browser timeout'); proc.kill(); process.exitCode=1; },180000);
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
const preview=process.argv.includes('--preview');
const examples=path.join(root,'examples');
const title='AI 员工年度匿名调查';
const instruction=fs.readFileSync(path.join(root,'README.md'),'utf8').split('\n')[0];
async function viewport(width,height,reduced=true,dpr=1){
  await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:reduced?'reduce':'no-preference'}]});
  await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:dpr,mobile:width<600});
  await send('Emulation.setTouchEmulationEnabled',{enabled:width<600});
}
async function navigate(url){
  assert.ok(url.startsWith('file:'));
  await send('Page.navigate',{url:'about:blank'});await loaded("location.href==='about:blank'");
  await send('Page.navigate',{url});
  await loaded("document.readyState==='complete'&&location.href==="+JSON.stringify(url)+"&&document.querySelector('.slide.current')&&document.getElementById('total').textContent.length");
  assert.equal(await evaluate('document.title'),title);
  assert.equal(await evaluate(byId('instruction')+'.value'),instruction);
  assert.equal(await evaluate("document.querySelectorAll('script[src], link[href], [style]').length"),0);
}
async function assertVisible(checkHeight=true){
  const values=await evaluate("(()=>{const r=document.getElementById('reader'),el=document.querySelector('.current'),f=document.querySelector('footer'),h=document.querySelector('header');return [innerWidth,innerHeight,el.id,document.documentElement.scrollWidth-innerWidth,r.scrollWidth-r.clientWidth,f.scrollWidth-f.clientWidth,h.scrollWidth-h.clientWidth,r.scrollHeight-r.clientHeight,Math.ceil(f.getBoundingClientRect().bottom-innerHeight),document.querySelectorAll('.current').length]})()");
  assert.equal(values[9],1);
  assert.ok(values.slice(3,7).every(n=>n<=1)&&values[8]<=1,'width overflow '+values);
  if(checkHeight)assert.ok(values[7]<=2,'clipped page '+values);
}
async function screenshot(label,publish){
  if(!capture&&!preview)return;
  const buf=Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64');
  if(capture)fs.writeFileSync(path.join(capture,label+'.png'),buf);
  if(preview&&publish)fs.writeFileSync(path.join(examples,publish+'.png'),buf);
  return buf;
}
const worlds={
  demo:[['23条本人发言','小墨','11 条','47.8%','3 段会话','17 / 23','仅在本机生成'],['02:18','还书箱','入睡'],['4次','往里收一点','括号'],['6条发言','车把太宽','直车把','门框'],['书签也会休假','文具组'],['连车铃','掌声'],['车把改弯','门缝测绘员','窄门'],['书签','周末也往里收']],
  workshop:[['17条本人发言','没有可靠的具名记录'],['01:47','燕尾旗','夜班'],['赶得上午饭吗','任务就凉了'],['5条发言','海苔桥','垫高了','承重'],['晕船','救生圈','加菜'],['做成了','饭团','松了口气'],['航海图','饭盒船长'],['海苔桥','趁热吃']]
};
async function inspectWorld(name,width,high){
  await navigate(pathToFileURL(path.join(examples,'wrapped-'+name+'.html')).href);
  for(let i=0;i<8;i++){
    const text=await evaluate(active+'.innerText');
    for(const phrase of worlds[name][i])assert.ok(text.includes(phrase),[name,width,i,phrase,text].join(' '));
    assert.ok(!/WrapMe|人格|名人|王家卫|鲁班/.test(text));
    assert.equal(await evaluate(byId('counter')+'.innerText'),(i+1)+' / 8');
    assert.equal(await evaluate("document.querySelectorAll('.slide[inert]').length"),7);
    await assertVisible();
    if(i===6){
      assert.ok(await evaluate(byId('annual')+'.getBoundingClientRect().height>=44'));
      assert.equal(await evaluate("getComputedStyle(document.querySelector('.surprise')).visibility"),'visible');
    }
    const label=high&&name==='demo'?(i===0?'wrapped-demo-first':i===7?'wrapped-demo-last':null):null;
    if(capture||label||preview&&(high&&name==='workshop'||width===1280&&name==='demo'&&!i)){
      const buf=await screenshot(name+'-'+width+'-'+(i+1),label);
      if(high&&name==='workshop'&&preview)workshopShots.push(buf);
      if(preview&&name==='demo'&&width===1280&&!i)fs.writeFileSync(path.join(root,'skills/wrapped/assets/thumb.png'),buf);
    }
    if(i<7){
      if(i%2)await key('ArrowRight');else await click('next');
    }
  }
  await click('previous');await click('menu');
  const menu=await evaluate(byId('directory')+'.innerText');
  assert.ok(!/饭盒船长|门缝测绘员/.test(menu)&&menu.includes('最后')===false);
  await evaluate("document.querySelector('#directory button').click()");
  assert.equal(await evaluate(active+'.id'),'q1');
  await click('why');
  const details=await evaluate(byId('method')+'.innerText');
  assert.ok(details.includes('token')&&details.includes('工具来源'));
  if(name==='demo'){
    for(const t of ['小墨','青豆','阿松','Orca · 17 条','Claude Code','豆包','3 条'])assert.ok(details.includes(t),t+' '+details);
    if(high)await snap('ranks');
  }else assert.ok(details.includes('仅识别到 豆包')&&!details.includes('小墨'));
  await click('dismiss');
  await click('copyPrompt');assert.equal(await evaluate('window.__copied'),instruction);
  await evaluate('window.__failCopy=true');await click('copyPrompt');await loaded(byId('notes')+'.open');
  await click('dismiss');await evaluate('window.__failCopy=false');
}
async function swipe(){
  for(const [type,x] of [['touchStart',274],['touchMove',209],['touchMove',74],['touchEnd',0]])
    await send('Input.dispatchTouchEvent',{type,touchPoints:x?[{x,y:350}]:[]});
}
async function animation(){
  await viewport(390,844,false);
  await navigate(file);
  await swipe();await loaded(active+".id==='q2'");
  await viewport(1280,800,false);
  await navigate(file);await click('next');await wait(420); // Wait for the slide-in transform to stop affecting scrollHeight.
  await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:200,y:290});
  await send('Input.dispatchMouseEvent',{type:'mouseWheel',x:200,y:290,deltaX:0,deltaY:100});
  await wait(350);
  await loaded(active+".id==='q3'");
  await key('End');await key('ArrowLeft');
  const hidden="document.querySelector('#q7 .punch').getAttribute('aria-hidden')==='true'&&getComputedStyle(document.querySelector('#q7 .punch')).visibility==='hidden'";
  assert.ok(await evaluate(hidden));
  assert.ok(!(await evaluate("document.body.innerText")).includes('门缝测绘员'));
  await wait(200);assert.ok(await evaluate(hidden));
  await wait(190);assert.ok(!(await evaluate(hidden)));
  await loaded(active+".innerText.includes('门缝测绘员')");
  await wait(250);
  await key('ArrowLeft');await key('ArrowRight');
  await click('q7');assert.ok(!(await evaluate(hidden)));
  await click('annual');await click('sheetClose');
  await key('Home');await click('next');await key('ArrowLeft');assert.equal(await evaluate(active+'.id'),'q1');
  console.log('Direct file UI, swipe, wheel, keyboard, reveal delay, skip and assistive hiding passed.');
}
async function saveImage(mode,id,publish=false,instant=false){
  const personal=mode==='private';
  const name=title+'-2026-'+(personal?'私藏':'分享')+'.png';
  const dest=path.join(temp,name);
  if(!personal){
    await evaluate('window.__painted=[]');
    await click(await evaluate(active+".id==='q7'")?'annual':'finishSave');
    assert.ok(await evaluate(byId('publicMode')+'.getAttribute("aria-pressed")==="true"'));
  }else{
    await evaluate('window.__painted=[]');
    await click('privateMode');
  }
  if(instant)await click('download');
  const link=byId('download'),img=byId('coverPreview');
  await loaded(img+'.complete && '+img+'.naturalWidth===1080 && '+link+'.href==='+img+'.src');
  assert.equal(await evaluate(link+'.download'),name);
  assert.equal(await evaluate(link+'.innerText'),personal?'保存私藏图':'保存分享图');
  assert.ok((await evaluate(byId('notice')+'.innerText')).includes('私人'));
  const rect=await evaluate("(()=>{const b=document.getElementById('coverPreview').getBoundingClientRect(),c=document.querySelector('#sheet .bar').getBoundingClientRect(),s=document.getElementById('sheet');return [b.left,b.top,b.right,b.bottom,Math.abs(b.width*16/9-b.height),c.top,c.bottom,s.scrollHeight-s.clientHeight,s.scrollWidth-s.clientWidth,innerWidth,innerHeight,Math.min(...[...s.querySelectorAll('button,a')].map(x=>x.getBoundingClientRect().height)),b.height]})()");
  const [l,t,r,b,ratio,controls,end,sy,sx,w,h,minH,imgH]=rect;
  assert.ok(l>=-1&&t>=-1&&r<=w+1&&b<=controls&&end<=h+1&&sy<=1&&sx<=1&&minH>=44&&ratio<1.5&&imgH>=Math.min(w*16/9,h-92)-1,id+' '+rect);
  const png=Buffer.from((await evaluate(img+'.src')).split(',')[1],'base64');
  if(!instant)await click('download');
  for(let i=0;i<90&&fs.statSync(dest,{throwIfNoEntry:false})?.size!==png.length;i++)await wait(60);
  const saved=fs.readFileSync(dest);
  assert.ok(saved.equals(png),'download differs from preview');
  fs.unlinkSync(dest);
  assert.deepEqual([saved.readUInt32BE(16),saved.readUInt32BE(20)],[1080,1920]);
  if(capture)fs.writeFileSync(path.join(capture,id+'.png'),saved);
  if(preview&&publish)fs.writeFileSync(path.join(examples,id+'.png'),saved);
  await snap(id+'-screen');
  const words=await evaluate("window.__painted.join('')");
  assert.ok(words.includes(title)&&words.includes('合成示例'));
  return {saved,words};
}
async function exportPair(name,high,instant=false){
  await key('End');
  const prefix=(high?'wrapped-':'small-')+name;
  const safe=await saveImage('public',prefix+'-share',high,instant);
  const mine=await saveImage('private',prefix+'-personal',high,instant);
  assert.ok(!safe.saved.equals(mine.saved));
  assert.ok(!/窄门|书车|车把|海苔|饭盒|饭团|便当|航海|门缝|小墨|替换|鲸鱼|卷尺|fiction|包装|上午|凌晨/.test(safe.words),safe.words);
  await click('sheetClose');
  assert.ok(await evaluate('!'+byId('coverPreview')+'.hasAttribute("src")&&!'+byId('download')+'.hasAttribute("href")'));
  await click('finishSave');
  assert.equal(await evaluate(byId('download')+'.textContent'),'保存分享图');
  assert.ok(safe.saved.equals(Buffer.from((await evaluate(byId('coverPreview')+'.src')).split(',')[1],'base64')));
  await click('sheetClose');
  return {safe,mine};
}
const workshopShots=[];
async function contactSheet(){
  if(!preview)return;
  assert.equal(workshopShots.length,8);
  const images=workshopShots.map(v=>'data:image/png;base64,'+v.toString('base64'));
  const png=await evaluate("(async()=>{const c=document.createElement('canvas');c.width=2052;c.height=2206;const g=c.getContext('2d');g.fillStyle='#181629';g.fillRect(0,0,c.width,c.height);const images="+JSON.stringify(images)+";for(const [i,url] of images.entries()){const im=new Image();im.src=url;await im.decode();g.drawImage(im,10+(i%4)*510,12+Math.floor(i/4)*1096,500,1082)}return c.toDataURL('image/png')})()");
  fs.writeFileSync(path.join(examples,'wrapped-workshop-preview.png'),Buffer.from(png.split(',')[1],'base64'));
}
async function scenarios(ref){
  const fixtures=JSON.parse(execFileSync(process.env.PYTHON||'python3',
    ['-EBS',path.join(root,'tests/test_survey.py')],{encoding:'utf8',cwd:temp,maxBuffer:6<<20,
      env:{PATH:process.env.PATH,HOME:temp,TMPDIR:temp,LANG:'en_US.UTF-8'}}));
  for(const [name,html] of Object.entries(fixtures)){
    const target=path.join(temp,name+'.html');
    fs.writeFileSync(target,html);
    await viewport(name==='other'?390:320,name==='other'?844:568,true,name==='other'?2:1);
    await navigate(pathToFileURL(target).href);
    const body=await evaluate(active+'.innerText'),n=await evaluate('route.length');
    await assertVisible(false);
    if(name==='tie')assert.ok(body.includes('5 位并列')&&body.includes('星轨🌟'),body);
    if(name==='unknown')assert.ok(!body.includes('第一')&&body.includes('来源未知'),body);
    if(name==='summary'||name==='empty')assert.equal(n,1);
    if(name==='summary')assert.ok(body.includes('仅有月度汇总')&&!html.includes('大风车'));
    if(name==='empty')assert.ok(body.includes('未找到会话文件'));
    if(name==='alt1'||name==='alt2')assert.equal(n,2);
    if(name==='only')assert.ok(!body.includes('第一')&&body.includes('没有可靠'));
    if(name==='long')assert.ok(body.includes('星轨🌻'));
    await snap('first-'+name);
    await click('why');
    const details=await evaluate(byId('method')+'.innerText');
    if(name==='tie')assert.ok(details.includes('〔5〕')&&details.split('并列 1　').length===6);
    if(name==='tools')assert.ok(details.includes('3 条来源未知')&&details.includes('20%')&&details.includes('Codex'));
    if(name==='injection')assert.ok(details.includes('</script>')&&!(await evaluate(byId('method')+'.querySelector("img")')));
    await click('dismiss');
    if(name==='long')await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
    for(let i=0;i<n;i++){
      if(i)await key('ArrowRight');
      await assertVisible(false);
      const q=await evaluate(active+'.id'),txt=await evaluate(active+'.innerText');
      assert.equal(await evaluate(byId('counter')+'.innerText'),(i+1)+' / '+n);
      if(name==='redacted'&&i===1)assert.ok(txt.includes('因为不能说脏话所以我不能展示。')&&!txt.includes('@'));
      if(name==='long'&&q==='q2'){
        assert.ok(txt.includes('节选')&&txt.includes('展开原话'),txt);
        await evaluate("document.querySelector('.current .expand').click()");
        assert.ok((await evaluate(active+'.innerText')).includes('让借书的人看清书名呢'));
        await assertVisible(false);
      }
      if(name==='long'&&q==='q7'){
        assert.ok(await evaluate("(()=>{const a=document.querySelector('.alias');return a.offsetHeight<=2*parseFloat(getComputedStyle(a).lineHeight)+1})()"));
        await assertVisible();
        await snap('long-alias');
      }
      if(name==='alt1'&&i===1)assert.ok(txt.includes('小溪边的橘子树'));
      if(name==='alt2'&&i===1)assert.ok(txt.includes('阁楼里的野猫'));
      if(i===n-1){
        await evaluate("reader.scrollTop=reader.scrollHeight");
        const clipped=await evaluate("(()=>{const r=document.getElementById('reader');const e=document.querySelector('.current .under')||document.querySelector('.current .aside');return e?e.getBoundingClientRect().bottom-r.getBoundingClientRect().bottom:0})()");
        assert.ok(clipped<=1,name+' footer obscured '+clipped);
      }
    }
    if(name==='other'||name==='long'){
      const pair=await exportPair(name,false,true);
      if(name==='other'){
        assert.equal(pair.safe.words,ref.safe.words);
        assert.ok(pair.safe.saved.equals(ref.safe.saved),'Private text changed shared PNG');
        assert.ok(!pair.mine.saved.equals(ref.mine.saved));
        assert.ok(pair.mine.words.includes('房车调度员'));
      }
    }
    if(name==='long'){
      // Exercise both user font settings and explicit magnification.
      await send('Page.setFontSizes',{fontSizes:{standard:22}});
      await navigate(pathToFileURL(target).href);
      assert.equal(await evaluate('getComputedStyle(document.documentElement).fontSize'),'22px');
      for(let page=0;page<n;page++){
        if(page)await key('ArrowRight');
        await assertVisible(false);
        await evaluate("reader.scrollTop=reader.scrollHeight");
        await snap('large-font-'+page);
      }
      await send('Page.setFontSizes',{fontSizes:{standard:16}});
      await send('Emulation.setPageScaleFactor',{pageScaleFactor:1.4});
      await key('Home');await key('End');await assertVisible(false);
      await send('Emulation.setPageScaleFactor',{pageScaleFactor:1});
    }
    if(n===1)assert.ok(await evaluate(byId('next')+'.hidden&&'+byId('previous')+'.hidden'));
  }
  console.log('Sparse, empty, protected, summary, ties, unknown, mixed, emoji, long text, injection and privacy variants passed.');
}
async function run(){
  const {targetId}=await send('Target.createTarget',{url:'about:blank'});
  sessionId=(await send('Target.attachToTarget',{targetId,flatten:true})).sessionId;
  for(const api of ['Runtime','Page','Network','Log'])await send(api+'.enable');
  await send('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:temp},true);
  await send('Page.addScriptToEvaluateOnNewDocument',{source:
    "window.__painted=[];const testPaint=CanvasRenderingContext2D.prototype.fillText;CanvasRenderingContext2D.prototype.fillText=function(...args){window.__painted.push(args[0]);return testPaint.apply(this,args)};Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{if(window.__failCopy)throw Error('disabled');window.__copied=t}}});"});
  const pics={};
  for(const [width,height] of [[320,568],[375,667],[390,844],[1280,800]]){
    const high=width===390;
    await viewport(width,height,true,high?2:1);
    for(const name of ['demo','workshop']){
      await inspectWorld(name,width,high);
      if(high||width===320){
        const pair=await exportPair(name,high,width===320);
        if(high)pics[name]=pair;
        const [shared,privateName]=name==='demo'?['循环播放键','门缝测绘员']:['对话续杯王','饭盒船长'];
        assert.ok(pair.safe.words.includes(shared)&&pair.mine.words.includes(privateName));
      }
    }
    console.log(width+'x'+height+' both local files opened, filled, navigated, 16 answers and controls fit.');
  }
  assert.ok(!pics.demo.safe.saved.equals(pics.workshop.safe.saved));
  await contactSheet();
  await animation();
  await scenarios(pics.demo);
  assert.deepEqual(network,[]);assert.deepEqual(failures,[]);
  console.log('PNG 1080x1920. Both editions downloaded byte-identical to preview. Share stable after private changes. Zero external requests, CSP and runtime failures.');
}
run().catch(e=>{console.error(e,failures);process.exitCode=1})
  .finally(()=>send('Browser.close',{},true).catch(()=>proc.kill()));
