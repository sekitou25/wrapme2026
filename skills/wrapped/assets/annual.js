// Original spot illustrations. Objects are drawing primitives, not a personality catalog.
const tau=2*Math.PI;
function object(g,role,x,y,width,nightMode=false){
  g.save();g.translate(x,y);g.scale(width/800,width/800);
  g.lineCap='round';g.lineJoin='round';
  const ink='#19172a',cream='#fff9e7',red='#ff5947',blue='#3258ed',mint='#5fd8aa',gold='#ffce3c',
    rose='#ffadd3',sky='#92d0ff',lilac='#b29aff',edge=nightMode?cream:ink;
  const fill=(p,color,stroke=ink,w=10)=>{
    if(color){g.fillStyle=color;g.fill(p)}
    if(stroke){g.strokeStyle=stroke;g.lineWidth=w;g.stroke(p)}
  };
  const path=(d,...args)=>fill(new Path2D(d),...args);
  const oval=(x,y,rx,ry,...args)=>{
    const p=new Path2D();p.ellipse(x,y,rx,ry,0,0,tau);fill(p,...args);
  };
  const dot=(x,y,r,...args)=>oval(x,y,r,r,...args);
  const box=(x,y,w,h,r,...args)=>{
    const p=new Path2D();
    p.moveTo(x+r,y);p.arcTo(x+w,y,x+w,y+h,r);p.arcTo(x+w,y+h,x,y+h,r);
    p.arcTo(x,y+h,x,y,r);p.arcTo(x,y,x+w,y,r);p.closePath();fill(p,...args);
  };
  const shift=(x,y,rot,fn)=>{g.save();g.translate(x,y);g.rotate(rot);fn();g.restore()};
  const star=(x,y,r,color,n=4,ratio=.26,stroke=null)=>{
    const p=new Path2D();
    for(let i=0;i<n*2;i++){
      const a=Math.PI*i/n,k=i%2?r*ratio:r;
      p.lineTo(x+Math.sin(a)*k,y+Math.cos(a)*k);
    }
    p.closePath();fill(p,color,stroke,7);
  };
  const face=(x,y,size=1,kind='smile')=>{
    g.save();g.translate(x,y);g.scale(size,size);
    for(const i of [-1,1]){
      if(kind==='tired'){
        path('M'+(i*52-23)+' -3h46',null,ink,12);
        oval(i*52,6,10,11,ink,null);
      }else if(kind==='happy'){
        path('M'+(i*52-19)+' 0q19 -38 38 0',null,ink,11);
      }else{
        oval(i*52,0,13,35,ink,null);dot(i*52+3,-13,5,cream,null);
      }
      oval(i*88,28,21,10,red,null);
    }
    if(kind==='surprise')oval(0,38,16,21,ink,null);
    else if(kind==='tired')path('M-19 48q23 -13 38 0',null,ink,9);
    else path('M-27 29q24 43 54 0',null,ink,10);
    g.restore();
  };
  if(role==='heart'){
    dot(0,0,315,red,red);
    dot(0,0,283,null,cream,12);
    path('M0 155C-390 -126 -94 -242 0 -102C98 -242 390 -126 0 155Z',cream,null);
    g.restore();return;
  }
  // A printed shadow, registration marks and an irregular screen of dots.
  g.save();g.globalAlpha=.67;
  for(let j=0;j<9;j++)for(let i=0;i<24;i++){
    if((i-11.5)**2/148+(j-4)**2/27<=1)dot((i-11.5)*26,148+j*13,3.6,edge,null);
  }
  g.restore();
  star(267,-143,55,edge);star(319,-74,22,edge);star(-296,75,38,edge);
  star(-253,137,17,edge);
  const rays=()=>path('M-295 -110l-51 -21M-274 -160l-39 -48M-223 -191l-9 -54',null,edge,12);
  if(role!=='boat'&&role!=='kite')rays();
  const paper=(color=cream)=>{
    path('M-151 -190H89L155 -119V190H-151Z',color);
    path('M88 -190V-119H155Z',gold);
  };
  const pencil=()=>shift(188,8,.4,()=>{
    path('M-39 -158H39V141L0 219L-39 141Z',gold);
    box(-39,-224,78,66,15,red);box(-41,-177,82,36,3,cream);
    path('M-38 139Q-15 109 0 139Q18 109 38 139L0 218Z',cream);
    path('M-13 194H13L0 217Z',ink,ink,7);
    path('M-12 -113V98',null,cream,9);
  });
  shift(0,0,-.105,()=>{
    switch(role){
    case 'mail':
      path('M-218 -93L-14 -239Q0 -249 14 -239L218 -93V166H-218Z',blue);
      shift(-10,-29,.15,()=>{paper();face(-9,-62,1.04);path('M-93 34H95M-93 70H30',null,blue,11)});
      path('M-220 -100L0 31L220 -100V173H-220Z',sky);
      path('M-219 174L0 13L219 174Z',blue);
      star(9,83,70,gold,12,.8,ink);
      path('M-15 84L1 98L34 62',null,ink,10);
      break;
    case 'tape':
      path('M-163 90H308V192H-174Z',gold);
      for(let i=-2;i<10;i++)path('M'+(i*30)+' 95v'+(i%3?28:50),null,ink,7);
      box(287,85,34,113,5,cream);
      shift(-60,-21,0,()=>{
        box(-55,-219,107,44,12,blue);
        box(-184,-184,368,368,108,ink);box(-198,-197,368,368,108,red);
        dot(-15,-15,136,gold);dot(-15,-15,111,cream,ink,6);
        face(-10,-28,.8);
        path('M-131 -144h58',null,cream,12);
      });
      break;
    case 'boat':
      path('M-290 198q55 -45 110 0t110 0t110 0t110 0t110 0',null,ink,12);
      path('M-2 58V-247',null,ink,13);
      path('M-2 -250H141L86 -215L139 -173H-2Z',red);
      path('M-28 -196L-210 39H-28Z',cream);
      path('M25 -142L189 37H25Z',gold);
      path('M-255 55H263L149 186H-145Z',blue);
      path('M-226 89H232',null,cream,12);
      shift(-2,46,0,()=>{dot(0,0,99,cream);face(0,-11,.72)});
      for(const i of [-1,1])dot(i*143,125,16,gold,ink,6);
      break;
    case 'clock':
      for(const i of [-1,1]){
        shift(i*132,-155,i*.6,()=>{
          path('M-79 -13Q-72 -116 0 -113Q74 -111 80 -13Z',gold);
          path('M0 -10v56',null,cream,11);
        });
        path('M'+(i*105)+' 170l'+(i*28)+' 53',null,edge,24);
      }
      dot(0,3,192,red);dot(0,3,161,cream);
      for(let i=0;i<12;i++)shift(0,3,i*tau/12,()=>path('M0 -135V-119',null,ink,7));
      path('M-65 -76L0 -33L67 -92',null,blue,15);
      dot(0,-33,14,gold,ink,7);face(0,51,.9,'tired');
      break;
    case 'radio':
      path('M-160 -114L142 -236',null,ink,11);dot(142,-236,19,gold,ink,7);
      box(-221,-131,455,329,55,ink);box(-237,-148,455,326,55,red);
      box(-203,-113,318,64,20,cream);
      for(let i=0;i<10;i++)path('M'+(-179+29*i)+' -102v'+(i%3?18:31),null,ink,6);
      dot(159,-82,29,gold,ink,6);dot(-103,57,90,cream);
      face(-100,42,.72);
      for(let j=0;j<5;j++)for(let i=0;i<6;i++)dot(31+i*28,-7+j*30,7,ink,null);
      break;
    case 'pencil':
      shift(-20,0,-.12,()=>paper(lilac));shift(-8,10,.04,()=>paper());
      path('M-110 -128H5M-110 -88H43',null,blue,11);face(-1,-2,1,'tired');
      path('M-111 116q35 -30 70 -2t70 -3t51 6',null,red,10);
      pencil();break;
    case 'light':
      path('M-74 134C-79 13 -185 49 -177 -87C-173 -276 168 -282 174 -87C180 36 78 12 71 134Z',gold);
      box(-82,111,158,91,22,cream);box(-48,196,88,28,13,red);
      path('M-58 157H56',null,ink,9);face(0,-66,1.12,'surprise');
      path('M-121 -104Q-114 -155 -60 -173',null,cream,15);break;
    case 'sprout':
      path('M0 42Q-57 -180 134 -220Q247 -106 30 -62M0 -55Q-65 -253 -226 -119Q-169 8 0 -55',mint);
      path('M-9 48Q-3 -101 102 -175M-166 -109Q-47 -108 -9 -58',null,ink,9);
      path('M-167 -23H170L129 200H-124Z',red);box(-191,-32,385,62,16,gold);
      face(0,86,.9,'happy');break;
    case 'book':
      path('M-231 -132Q-97 -184 0 -94Q106 -184 231 -132V179Q100 129 0 212Q-102 129 -231 179Z',red);
      path('M-210 -165Q-100 -212 0 -131Q98 -213 210 -165V131Q99 91 0 177Q-98 91 -210 131Z',cream);
      path('M0 -130V171',null,ink,7);face(0,-20,1.36);path('M78 -176V-55L111 -89L142 -54V-187Z',gold);break;
    case 'kite':
      path('M-8 153Q-48 250 145 204T304 70',null,ink,9);
      path('M-207 -72L0 -231L198 -72L-8 175Z',gold);
      path('M0 -230L-8 173L-206 -72H198Z',red);
      dot(-2,-60,97,cream);face(-2,-74,.74);star(171,208,46,blue,5,.6,ink);break;
    case 'gear':
      star(0,0,221,mint,13,.77,ink);dot(0,0,133,cream);
      face(0,-17,1.09);break;
    case 'lens':
      path('M87 78L249 211',null,ink,77);path('M87 78L249 211',null,red,51);
      dot(-48,-43,181,blue);dot(-48,-43,145,sky);
      face(-47,-58,1.1,'surprise');path('M-163 -70Q-151 -124 -98 -143',null,cream,12);break;
    case 'cup':
    case 'refill':
      oval(5,170,245,40,red);
      oval(168,32,95,86,gold);oval(168,32,48,38,cream,ink,6);
      path('M-197 -75H156V16Q156 161 57 166H-95Q-197 161 -197 16Z',cream);
      oval(-21,-75,175,38,gold);
      face(-21,38,1);
      for(const i of [-1,0,1])path('M'+(-22+90*i)+' -146c-47 -41 30 -61 -4 -101',null,ink,10);
      break;
    case 'loop':
      box(-227,-142,480,338,40,ink);box(-246,-162,480,338,40,red);
      box(-210,-127,408,215,20,cream);
      path('M-157 173L-131 113H124L148 173Z',gold,ink,8);
      for(const i of [-1,1]){
        star(i*104-6,-24,70,blue,10,.82,ink);dot(i*104-6,-24,34,cream,ink,8);
        oval(i*104-6,-22,12,22,ink,null);
      }
      path('M-30 38Q-5 71 20 38',null,ink,10);break;
    case 'balloon':
      path('M12 126q116 109 215 60',null,ink,10);
      oval(2,-53,168,189,red);path('M0 132l-26 37H25Z',gold);
      face(0,-69,1.06,'happy');path('M-107 -134Q-82 -181 -55 -183',null,cream,11);break;
    default:
      star(0,0,240,gold,14,.81,ink);face(0,-14,1.25,'happy');
    }
  });
  g.restore();
}
function paint(canvas){
  const role=canvas.dataset.role;
  canvas.width=800;canvas.height=role==='heart'?800:650;
  object(canvas.getContext('2d'),role,400,canvas.height/2,800,role==='clock'&&canvas.closest('#q2'));
}
// This branch has no free-text parameter. Private aliases, illustrations and reasons
// never enter its display list. Pick solely by the coarse behavior and its count.
function shareArt(repeats,turns,days){
  if(repeats>=2)return {name:'循环播放键',art:'loop',bg:'#ffba97',
    lines:['同一句说了 '+number(repeats)+' 次，','我已经会在心里跟唱了。']};
  if(turns>=2)return {name:'对话续杯王',art:'refill',bg:'#b5ddff',
    lines:['一场就发了 '+number(turns)+' 条，','我的话还没凉，又续满了。']};
  return {name:'气氛打气筒',art:'balloon',bg:'#bcefb9',
    lines:['有 '+number(days)+' 天来跟我说话，','气球跟我都鼓足了劲。']};
}
function privateArt(){
  const line=letters(cards.get(6).line);
  let k=Math.ceil(line.length/2);
  for(let i=0;i<line.length;i++)if(/[，。！、]/.test(line[i])&&Math.max(i+1,line.length-i-1)<=14&&i>=line.length*.31&&i<line.length*.7){k=i+1;break}
  return {name:s.alias,art:s.motif,bg:s.motif==='boat'?'#b2e9db':'#ffdc64',lines:[line.slice(0,k).join(''),line.slice(k).join('')]};
}
function coverPNG(personal){
  const repeat=cards.get(2)?.kind==='repeat'?cards.get(2).count:0;
  const design=personal?privateArt():shareArt(repeat,cards.get(3)?.count||0,v.activeDays);
  const canvas=document.createElement('canvas');
  canvas.width=1080;canvas.height=1920;
  const g=canvas.getContext('2d',{willReadFrequently:true});
  const ink='#19172a',cream='#fff9ea';
  function text(value,x,y,size,max=964,weight=800,color=ink,align='center'){
    const font=()=>{g.font=weight+' '+size+'px "Helvetica Neue",Arial,"PingFang SC","Microsoft YaHei",sans-serif'};
    font();while(g.measureText(value).width>max&&size>30){size--;font()}
    g.textAlign=align;g.textBaseline='middle';g.fillStyle=color;
    if(size>=125){g.strokeStyle=color;g.lineWidth=4;g.lineJoin='round';g.strokeText(value,x,y)}
    g.fillText(value,x,y);
  }
  function rect(x,y,w,h,c=ink){g.fillStyle=c;g.fillRect(x,y,w,h)}
  rect(0,0,1080,1920,design.bg);
  text('AI 员工年度匿名调查',58,86,53,700,840,ink,'left');
  text(meta.periodKey,1022,86,57,285,850,ink,'right');
  rect(58,143,964,4);
  text('✦    我给老板起的外号    ✦',540,239,46,962,740);
  text(design.name,540,420,design.name.length<=4?204:182,985,950);
  object(g,design.art,540,886,956);
  rect(0,1232,1080,688,cream);
  for(let x=0;x<=1080;x+=40){g.beginPath();g.arc(x,1232,20,0,tau);g.fill()}
  design.lines.forEach((t,i)=>text(t,540,1333+i*98,69,970,760));
  for(let i=58;i<1020;i+=27)rect(i,1534,13,4);
  const metrics=[[v.inputs,'条发言'],[v.sessions,v.unknownSession?'段可核对会话':'段会话'],[v.activeDays,'天活跃']];
  metrics.forEach(([n,u],i)=>{
    text(number(n)+u,207+i*333,1650,59,316,840);
    if(i!==2)rect(372+i*333,1617,4,66);
  });
  rect(0,1766,1080,154);
  text((sample?'合成示例  /  ':'')+(personal?'私藏版 · 含私人内容':'分享版 · 仅含统计与趣味解读'),540,1840,44,960,700,cream);
  try{return canvas.toDataURL('image/png')}finally{canvas.width=canvas.height=0}
}
function clearPNG(){
  $('coverPreview').removeAttribute('src');
  $('download').removeAttribute('href');$('download').removeAttribute('download');$('download').hidden=true;
}
function preview(personal){
  clearPNG();
  const link=$('download'),img=$('coverPreview');
  sheet.classList.toggle('private',personal);
  $('publicMode').setAttribute('aria-pressed',String(!personal));
  $('privateMode').setAttribute('aria-pressed',String(personal));
  put('download',personal?'保存私藏图':'保存分享图');
  put('notice',personal?'含私人内容，请勿转发。可长按图片保存。':'只分享这张 PNG。私藏版含私人内容。可长按保存。');
  try{
    const url=coverPNG(personal);
    if(!url.startsWith('data:image/png;'))throw Error();
    img.alt=personal?'私藏画像，含私人内容':'分享画像，不含私人原话';
    img.src=link.href=url;
    link.download='AI 员工年度匿名调查-'+meta.periodKey+(personal?'-私藏':'-分享')+'.png';
    link.hidden=!('download' in link);
  }catch{put('notice','无法绘制图片，请用本机浏览器重新打开 HTML。')}
}
function showImage(){preview(false);modal(sheet)}
$('publicMode').onclick=()=>preview(false);
$('privateMode').onclick=()=>preview(true);
$('sheetClose').onclick=()=>{clearPNG();dismiss(sheet)};
sheet.addEventListener('close',()=>{if(!sheet.open)clearPNG()});
