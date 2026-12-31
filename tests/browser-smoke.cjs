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
  // Some Chrome builds create an empty destination before completing the download.
  const expected=await evaluate(byId('poster')+'.toDataURL()');
  const bytes=Buffer.from(expected.split(',')[1],'base64').length;
  for(let n=0;n<80;n++){
    const stat=fs.statSync(target,{throwIfNoEntry:false});
    if(stat && stat.size===bytes)break;
    await wait(75);
  }
  const saved=fs.readFileSync(target);
  assert.equal(saved.length,bytes);
  assert.equal(saved.readUInt32BE(16),1080);assert.equal(saved.readUInt32BE(20),1440);
  assert.equal('data:image/png;base64,'+saved.toString('base64'),expected);
  fs.unlinkSync(target);
  const painted=await evaluate("window.__painted.join('')");
  for(const phrase of ['完美主义者','王家卫','首席修改官','终于懂了'])assert.ok(painted.includes(phrase),phrase);
  for(const phrase of ['换个角度试试','汽笛','录音','灯塔','封面','水面上','Claude','01-07','10-17','PRIVATE','02:13'])assert.ok(!painted.includes(phrase));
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
async function comparisons(){
  // Identical schedules. Check actual first-screen text, without opening the notes dialog.
  const pair=JSON.parse(execFileSync(process.env.PYTHON || 'python3',
    ['-EBS',path.join(root,'tests/story_examples.py')],{encoding:'utf8',cwd:temp,
      env:{PATH:process.env.PATH,HOME:temp,TMPDIR:temp,LANG:'en_US.UTF-8'}}));
  const subjects=[
    [['窗台','木框'],['蓝晒书签','更深','3 段会话'],['01:42','牛皮纸','银河'],
      ['我先试试','四个角','翘起来'],['四个角','夹起来','废相纸'],['回声','迷路','路标'],
      ['2026.01.06','发灰','2026.08.03','旧相纸'],['完美主义者','荷叶','邮戳']],
    [['合奏','长笛'],['旧手风琴','风箱','3 段会话'],['01:42','口琴独奏'],
      ['请慢一点','长笛','音量'],['音量','前排','最后一排'],['闹钟','打盹','叫醒'],
      ['2026.01.06','漏气','2026.08.03','手风琴'],['侦探','三拍子','圆舞曲']]
  ];
  for(const [n,html] of pair.entries()){
    const target=path.join(temp,'side-'+n+'.html');
    fs.writeFileSync(target,html);
    for(const [width,height] of [[1440,900],[390,844],[320,568]]){
      await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<600});
      await navigate(pathToFileURL(target).href);
      for(let i=1;i<=8;i++){
        await page(i);
        const state=await evaluate("(()=>{const a="+active+";return [a.innerText,a.scrollHeight-a.clientHeight,a.scrollWidth-a.clientWidth]})()");
        assert.ok(state[1]<=3&&state[2]<=2,'overflow '+[n,width,i,...state.slice(1)]);
        for(const phrase of subjects[n][i-1])assert.ok(state[0].includes(phrase),'missing '+[n,width,i,phrase]);
        assert.ok(!state[0].includes(n?'蓝晒书签':'手风琴'));
        if(i<8)await key('ArrowRight');
      }
    }
  }
  console.log('Two synthetic worlds, same calendar, 48 visible pages matched source facts.');
}
async function shortReports(){
  const docs=JSON.parse(execFileSync(process.env.PYTHON || 'python3',
    ['-EBS',path.join(root,'tests/test_matching.py')],{encoding:'utf8',cwd:temp,
      env:{PATH:process.env.PATH,HOME:temp,TMPDIR:temp,LANG:'en_US.UTF-8'}}));
  assert.equal(docs.length,4);
  for(const [i,html] of docs.entries()){
    const target=path.join(temp,'sparse-'+i+'.html');
    fs.writeFileSync(target,html);
    for(const [width,height] of [[320,568],[390,844],[1440,900]]){
      await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<600});
      await send('Emulation.setTouchEmulationEnabled',{enabled:width<600});
      await navigate(pathToFileURL(target).href);
      const pages=i<2?2:1;
      assert.equal(await evaluate(byId('pageTotal')+'.innerText.trim()'),'/ '+pages);
      assert.equal(await evaluate("document.querySelectorAll('.chips button:not([hidden])').length"),pages);
      const first=await evaluate(active+'.innerText');
      assert.ok(!/报名册|山路|银河|@/.test(first));
      if(pages===2){
        assert.ok(first.includes('精简回顾'));
        if(width<600)await swipe();else await key('End');
        await page(2);
        const second=await evaluate(active+'.innerText');
        for(const line of i===0?['两则独立片段','山路','晨练报名册']:['银河']){
          assert.equal(second.split(line).length,2);
        }
        assert.ok(!second.includes('又问了一次'));
        await click('next');await page(1);
        await key('ArrowRight');await page(2);
        await click('previous');await page(1);
      }else{
        assert.ok(await evaluate("document.querySelector('.control').hidden"));
        await key('ArrowRight');await page(1);
        assert.ok(first.includes(i===2?'0 个':'没有适合引用'));
      }
      await click('why');
      const fits=await evaluate(`(()=>{
        const notes=document.getElementById('notes'), button=document.getElementById('copyPrompt');
        button.scrollIntoView({block:'nearest'});
        const label=document.createRange();label.selectNodeContents(button);
        const text=label.getBoundingClientRect(), box=button.getBoundingClientRect(), panel=notes.getBoundingClientRect();
        return label.getClientRects().length===1 && button.scrollWidth<=button.clientWidth+1 &&
          text.width>60 && text.left>=box.left && text.right<=box.right && text.top>=box.top &&
          text.bottom<=box.bottom && box.left>=panel.left && box.right<=panel.right &&
          box.top>=panel.top && box.bottom<=panel.bottom && notes.scrollWidth<=notes.clientWidth+1 &&
          notes.querySelector('small').getBoundingClientRect().bottom<box.top;
      })()`);
      assert.ok(fits,'Compact copy label must fit on one line: '+width+' case '+i);
      if(i===0||i===2)await snap('compact-'+width+'-'+i);
      await click('copyPrompt');
      assert.equal(await evaluate('window.__copied'),await evaluate(byId('instruction')+'.value'));
      await click('dismiss');
    }
  }
  console.log('Two independent scenes, single line, no input and filtered input: compact routes and copy passed.');
}
// The preview contains actual mobile viewports of the checked-in synthetic
// example. Build the contact sheet locally, with no report text supplied by JS.
async function workshop(){
  const create=process.argv.includes('--preview');
  const width=390,height=844,scale=create?2:1;
  await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:scale,mobile:true});
  await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
  await navigate(pathToFileURL(path.join(root,'examples/wrapped-workshop.html')).href);
  assert.equal(await evaluate("JSON.parse(document.getElementById('wrap-data').textContent).source"),'sample');
  const images=[];
  const facts=[['22','工作台'],['托盘','4 段会话，4 次相近提问'],['02:29','旧毛线袜'],['歇会儿吧','花架'],
    ['台板缩短','花架留在原地'],['树桩','年轮翻页'],['2026.01.08','2026.10.21','烘干后'],['发明家','鲁班','旧窗帘','旧木板']];
  for(let i=1;i<=8;i++){
    await page(i);
    await evaluate("document.fonts.ready.then(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true)))))");
    const text=await evaluate(active+'.innerText');
    assert.ok(facts[i-1].every(word=>text.includes(word)),'workshop evidence page '+i);
    assert.ok(await evaluate(active+'.scrollHeight<='+active+'.clientHeight+2 && '+active+'.scrollWidth<='+active+'.clientWidth+2'));
    if(create)images.push((await send('Page.captureScreenshot',{format:'png'})).data);
    if(i<8)await click('next');
  }
  if(create){
    await send('Page.navigate',{url:'about:blank'});
    await loaded("location.href==='about:blank'");
    const w=width*4+3*14+2*24, h=height*2+14+2*24+62;
    await send('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:scale,mobile:false});
    const html=`<!doctype html><meta charset="utf-8"><style>
      *{margin:0;box-sizing:border-box}body{background:#131423;color:#fff;font:24px system-ui;padding:24px}
      header{height:62px;display:flex;align-items:baseline;justify-content:space-between}
      b{font-size:32px;letter-spacing:-1px}small{font-size:22px;color:#ffdc72}
      main{display:grid;grid-template-columns:repeat(4,390px);gap:14px}img{display:block;width:390px;height:844px}
      </style><header><b>WrapMe 2026　·　这一年，AI 眼里的你</b><small>木工手作社　/　八页合成示例</small></header><main>`+
      images.map(png=>'<img src="data:image/png;base64,'+png+'">').join('')+'</main>';
    const tree=await send('Page.getFrameTree');
    await send('Page.setDocumentContent',{frameId:tree.frameTree.frame.id,html});
    await loaded("document.images.length===8 && Array.from(document.images).every(x=>x.naturalWidth===780 && x.naturalHeight===1688)");
    const sheet=Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64');
    assert.equal(sheet.readUInt32BE(16),w*scale);
    assert.equal(sheet.readUInt32BE(20),h*scale);
    fs.writeFileSync(path.join(root,'examples/wrapped-workshop-preview.png'),sheet);
  }
  console.log('Workshop: eight real mobile screens verified'+(create?', local PNG preview saved.':'.'));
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
    await loaded(byId('total')+".innerText==='46'");
    assert.equal(await evaluate("document.getAnimations().length===0"),reduced);
    assert.equal(await evaluate(byId('previous')+'.disabled'),true);
    for(let i=1;i<=8;i++){
      await page(i);
      await wait(reduced?50:890);
      const size=await evaluate("(()=>{const el="+active+";return [el.scrollWidth-el.clientWidth,el.scrollHeight-el.clientHeight,document.documentElement.scrollWidth-innerWidth]})()");
      assert.ok(size[0]<=2&&size[1]<=3&&size[2]<=1,'overflow '+[width,i,...size].join('/'));
      assert.equal(await evaluate(byId('page')+'.innerText.replace(/\\s/g,"")'),i+'/8');
      const evidence=[
        ['旧收音机','6 月 22 日','7 条'],['海边录音','大风','人踩沙子','4 段会话'],
        ['02:13','末班渡轮','汽笛'],['换个角度试试','5 次','背对着风'],
        ['旋钮','木框','挪半寸'],['灯塔','月亮','值夜班'],
        ['2026.01.07','风噪太重','2026.11.05','远处的浪花'],
        ['提出迭代修改要求','封面','水面上','保存海报']
      ];
      const text=await evaluate(active+'.innerText');
      for(const phrase of evidence[i-1])assert.ok(text.includes(phrase),'missing '+i+' '+phrase+' '+text);
      if(i===8&&width<600)assert.ok(text.includes('完美主义者')&&text.includes('王家卫'));
      await snap(width+'-'+i);
      if(i===2){
        assert.ok(text.includes('4 段会话，4 次相近提问。'));
        await click('why');
        assert.equal(await evaluate("document.querySelectorAll('#sourceList li').length"),4);
        assert.ok(await evaluate(byId('sourceList')+".innerText.includes('2026-01-07 · 会话 1 · 第 1 条')"));
        await click('dismiss');
      }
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
  await comparisons();
  await shortReports();
  const template=fs.readFileSync(path.join(root,'examples/wrapped-demo.html'),'utf8');
  const block=/(<script type="application\/json" id="wrap-data">)([\s\S]*?)(<\/script>)/;
  const base=JSON.parse(template.match(block)[2]);
  for(const variant of ['empty','long','yearBoundary','historic']){
    let d=JSON.parse(JSON.stringify(base));
    if(variant==='empty'){
      delete d.evidence;
      d.diagnostic={code:'absent',files:0,read:0};
      d={...d,overview:{inputs:0,sessions:0,activeDays:0,unknownSession:0},live:0,sources:[],hours:Array(24).fill(0),curiosities:[]};
      for(const field of ['quote','question','latest','conversation','portrait','timeline'])delete d[field];
    }else if(variant==='yearBoundary'){
      d.evidence.night=[];
      d.latest={time:'02:13:05',date:'2026-01-01',tied:2};
    }else if(variant==='historic'){
      delete d.evidence;
      d.diagnostic={code:'history',files:0,read:0};
      d.live=0;d.hours=Array(24).fill(0);d.curiosities=[];
      for(const field of ['quote','question','latest','conversation','portrait','timeline'])delete d[field];
    }else{
      const body='请把这段内容再说得简洁一点保留最重要的信息并让表达更自然更清晰';
      d.quote.text=body; d.timeline.first.text=body;d.timeline.last.text=body;d.curiosities=[body];
      const long=body+'一点点，读起来就像一封真正的来信。';
      for(const field of ['busy','ask','night','adjacent','turns','wonder']){
        for(const point of d.evidence[field])point.text=long;
      }
      for(const point of d.evidence.observation.lines)point.text=long;
      d.question.text=long;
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
      if(variant==='historic'||variant==='empty')
        assert.ok(!/收音机|海边录音|末班渡轮|灯塔|封面/.test(await evaluate(active+'.innerText')));
      if(variant==='historic'&&i>1)assert.ok(await evaluate(active+".innerText.includes('月度汇总')"));
      assert.ok(await evaluate(active+".scrollWidth<="+active+".clientWidth+2"));
      if(variant!=='long')assert.ok(await evaluate(active+'.scrollHeight<='+active+'.clientHeight+3'),variant+' '+i);
      else assert.ok(await evaluate(active+".scrollTop===0"),'unreachable text '+i);
      if(i<8)await click('next');
    }
    if(variant==='empty')assert.ok(await evaluate(byId('save')+'.hidden && '+byId('posterBox')+'.hidden'));
  }
  await workshop();
  assert.deepEqual(network,[]);assert.deepEqual(failures,[]);
  console.log('Empty/long/injection, CSP, zero external requests and zero runtime errors passed.');
}
test().catch(e=>{console.error(e,failures);process.exitCode=1;})
  .finally(()=>send('Browser.close',{},true).catch(()=>proc.kill()));
