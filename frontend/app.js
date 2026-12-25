const icons={
 sparkle:'M10 3c0 6-2 8-8 9 6 1 8 3 8 9 1-6 3-8 9-9-6-1-8-3-9-9zM19 2v6M16 5h6M20 16v5M17.5 18.5h5',
 folder:'M2 6V4h7l2 2h11v14H2zM2 9h20',
 cap:'M2 9l10-5 10 5-10 5zM6 12v5q6 5 12 0v-5M22 9v7',
 star:'M12 2l3 7 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1z',
 book:'M12 6C9 3 5 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-3-1-7-1-10 2v15',
 wave:'M2 12h3l3-8 4 16 4-14 3 6h3',
 compass:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM16.5 7.5l-3 6-6 3 3-6z',
 route:'M3 12 21 3l-6 18-4-8-8-1Zm8 1L21 3',
 stack:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
 gem:'M6 3h12l4 7-10 11L2 10zM2 10h20M12 3l-4 7 4 11 4-11z',
 paper:'M5 2h9l5 5v15H5zM14 2v6h5M8 12h8M8 16h6',
 lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3',
 phone:'M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2ZM10 18h4',
 link:'M10 5H4v15h15v-6M13 4h7v7M20 4l-10 10',
 arrow:'m9 6 6 6-6 6',close:'M6 6l12 12M18 6 6 18',
 save:'M12 3v12M7 10l5 5 5-5M4 15v5h16v-5',
 edit:'M4 16 16 4l4 4L8 20H4zM13 7l4 4',pic:'M3 4h18v16H3zM3 16l5-5 4 4 4-5 5 6M15 7h-1',
 shield:'M12 2 3 5v6c0 5 4 8 9 11 5-3 9-6 9-11V5zM8 12l3 3 5-6',clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2'
};
const $=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon=(k,n=17)=>'<svg aria-hidden="true" width="'+n+'" height="'+n+'" viewBox="0 0 24 24"><path d="'+icons[k]+'"/></svg>';
const storageKey='pku-me.templates.fixed.v2';
let current='yl1',schedule={},persistent=true,timer;
try{schedule=JSON.parse(localStorage.getItem(storageKey)||'{}');localStorage.setItem(storageKey,JSON.stringify(schedule))}catch{persistent=false;schedule={}}
function persist(){
 try{localStorage.setItem(storageKey,JSON.stringify(schedule));persistent=true}catch{persistent=false}
 localStatus();
}
function toast(text){
 $('message').textContent=text;$('message').style.visibility='visible';clearTimeout(timer);
 timer=setTimeout(()=>$('message').style.visibility='hidden',3000);
}
const col=()=>directory.get(current).column,tpl=()=>templates[current],label=()=>tpl().note||'编者按';
const mobile=()=>matchMedia('(max-width:880px)').matches;
function jump(id){
 const desk=$('desk'),target=$(id);if(!target)return;
 if(mobile()){target.scrollIntoView({behavior:'instant',block:'start'});window.scrollBy(0,-115)}
 else{desk.scrollTo({top:target.getBoundingClientRect().top-desk.getBoundingClientRect().top+desk.scrollTop-84,behavior:'smooth'})}
 target.animate?.([{boxShadow:'0 0 0 3px #c1994f'},{boxShadow:'0 0 0 4px transparent'}],{duration:1250});
}
$('back').onclick=()=>{if(mobile())$('panel').scrollIntoView();else $('desk').scrollTop=0};
const img=(id,alt,extra='')=>'<img alt="'+esc(alt)+'" '+extra+' src="'+assets[id]+'">';
function titleLine(text,tail=''){
 return '<div class="between"><h2 class="row"><i class="marker"></i>'+text+'</h2>'+tail+'</div>';
}
function labelChip(kind){
 const t={'固定':'fixed','选图':'photo','写稿':'writing','核对':'ready'};
 return '<span class="chip '+t[kind]+'">'+kind+'</span>';
}
function buildRows(t){
 if(t.flexible){
  const p=directory.get(current).folder.pack,rows=[];
  if(p.logo)rows.push(['固定','部门标志',p.name,'logo']);
  if(p.banner)rows.push(['固定','头图',p.name,'banner']);
  t.blocks.forEach((b,i)=>rows.push([...b,'block'+i]));
  if(p.signature)rows.push(['固定','落款',p.signature,'signature']);
  if(p.qr)rows.push(['固定','二维码',p.name,'qr']);
  rows.push(['固定','署名','','credit']);
  return rows;
 }
 const rows=t.intro?[['固定','栏目引语',t.intro,'intro']]:[];
 const afterTail=[];
 t.blocks.forEach((b,i)=>(b[1]==='尾部二维码'?afterTail:rows).push([...b,'block'+i]));
 if(['回顾','通用'].includes(t.type))rows.push(['固定','结束标记','END','end']);
 if(t.tail)rows.push(['固定','尾图',t.tail===tower?'博雅塔水彩插画':'校门分隔线','tail']);
 rows.push(...afterTail);
 if(t.org)rows.push(['固定','主办单位',t.org,'org']);
 rows.push(['固定','署名',t.credit||(t.type==='回顾'?'文字、摄影、编辑、审核':'文字、编辑、审核'),'credit']);
 return rows;
}
function render(reset=true){
 const c=col(),t=tpl(),{folder,edition}=directory.get(current);
 document.documentElement.style.setProperty('--accent',edition.color||c.color);
 document.documentElement.style.setProperty('--wash',(edition.color||c.color)+'10');
 renderDirectory();
 $('heading').innerHTML='<div class="between"><div class="title row"><h1>'+esc(c.name)+'</h1><span>'+esc(c.desc)+'</span></div>'+(c.templates.length>1?'<div class="segments">'+c.templates.map(v=>'<button aria-pressed="'+(v===edition)+'" data-go="'+keyOf(folder,v)+'">'+esc(v.name)+'</button>').join('')+'</div>':'<span class="chip fixed">'+esc(edition.name)+'</span>')+'</div>'+
 (t.ref?'<a class="meta" target="_blank" rel="noreferrer" href="https://xiumi.us/studio/v5#/paper/for/'+t.ref+'/cube/0">查看秀米样稿 '+icon('link',13)+'</a>':'<p class="warning">'+esc(t.warning||'')+'</p>');
 document.querySelector('#fixedInfo a').hidden=!!t.flexible;
 $('refreshText').textContent=t.flexible?'AI 调整模板':'立即同步';
 $('fixedInfo').hidden=!t.flexible&&!usesSharedText(t);
 if(!$('fixedInfo').hidden)showSync();
 controls();
 if(usesSharedText(t))syncText();
 if(reset){$('panel').scrollTop=0;$('desk').scrollTo({top:0,behavior:'instant'});if(mobile())$('panel').scrollIntoView({block:'start'})}
}
document.addEventListener('click',e=>{
 const btn=e.target.closest('button');if(!btn)return;
 if(busy)return; if(btn.dataset.go){current=btn.dataset.go;render();refreshDraft();if(mobile())$('nav').querySelector('.active').scrollIntoView({block:'nearest',inline:'nearest'})}
 if(btn.dataset.jump)jump(btn.dataset.jump);
});
function modal(title,content){
 const d=$('dialog');d.innerHTML='<div class="between"><h2>'+esc(title)+'</h2><button class="close" id="close" aria-label="关闭">'+icon('close',22)+'</button></div>'+content;
 $('close').onclick=()=>d.close();if(!d.open)d.showModal();
}
const states={};let busy=false,syncing=false,revision=bundledRevision;
let agentId='codex',operation='';
let generating=null;
const writerKey='jygw.writer.v1';
const compactBar=window.matchMedia('(max-width:880px)');
function positionWriter(){
 (compactBar.matches?$('materials'):$('send')).before($('writerChoice'));
}
compactBar.addEventListener('change',positionWriter);
positionWriter();
function chooseAgent(value,remember){
 if(busy||!Object.hasOwn(agents,value))return;
 agentId=value;
 for(const radio of document.querySelectorAll('input[name="agent"]'))radio.checked=radio.value===value;
 if(remember){try{localStorage.setItem(writerKey,value)}catch{}}
}
try{chooseAgent(localStorage.getItem(writerKey),false)}catch{}
for(const radio of document.querySelectorAll('input[name="agent"]')){
 radio.onchange=()=>{if(radio.checked)chooseAgent(radio.value,true)};
}
const state=()=>states[current]??={files:[],notes:'',supplement:'',disabled:new Set(),draft:null,status:'',link:'',ok:false,error:false};
const picture=f=>/\.(jpe?g|png|gif|webp|bmp|wxpic)$/i.test(f.name);
const activeRows=()=>buildRows(tpl()).filter(r=>r[0]!=='固定'&&!state().disabled.has(r[3]));
const ids=()=>activeRows().map(r=>r[3].replace('block','b'));
function localStatus(){
 $('local').innerHTML=icon('shield',16)+'桌面工作台';
 $('localHint').textContent='生成可改稿，发布只存秀米草稿';
}
function editablePreface(){return tpl().flexible||usesSharedText(tpl())}
function localText(){return editablePreface()?(state().imported||schedule[current]?.active||''):''}
function currentText(){return localText()||tpl().text}
function syncLabel(message,kind=''){
 const el=$('syncState');
 el.textContent=message;el.dataset.kind=kind;el.title='固定文案版本 '+revision;
}
function applyConfig(config){
 if(!usesSharedText(tpl()))return false;
 const changed=revision!==config.revision;
 if(changed){
  for(const [key,t] of Object.entries(config.templates))if(usesSharedText(originalTemplates[key]))templates[key]=t;
  revision=config.revision;
  controls();
 }
 if(config.error)syncLabel(config.error+'，使用'+config.source+'文案','warn');
 else syncLabel('已同步','ok');
 return changed;
}
async function syncText(force=false){
 if(syncing||busy||!usesSharedText(tpl())||$('library').open||$('dialog').open||document.hidden&&!force)return;
 syncing=true;$('refreshText').disabled=true;
 if(force)syncLabel('正在同步 GitHub…');
 try{
  const config=await getShared();
  if(busy||!usesSharedText(tpl()))return;
  if($('dialog').open){syncLabel('编辑结束后同步');return}
  const changed=applyConfig(config);
  if(force&&!config.error)toast(changed?'已载入新版固定文案和署名岗位':'固定文案已是最新版本');
 }catch{if(!busy&&usesSharedText(tpl()))syncLabel('无法连接工作台，保留当前文案','warn')}
 finally{syncing=false;$('refreshText').disabled=false}
}
function showRuns(runs){
 return runs.map(r=>r.style?'<strong style="'+esc(r.style)+'">'+esc(r.text)+'</strong>':esc(r.text)).join('');
}
function showMarked(text){
 return esc(text).replace(/\*\*([^*\n]+)\*\*/g,'<strong style="font-weight:700;color:'+inkColors[current]+'">$1</strong>');
}
function prefaceHTML(value=currentText()){
 return value===tpl().text?showRuns(tpl().fixedRuns.preface):showMarked(value);
}
function prefaceEditor(text){
 return text===tpl().text?tpl().fixedRuns.preface.map(r=>r.style?'**'+r.text+'**':r.text).join(''):text;
}

function trackLocal(){
 host.postMessage(Object.values(states).some(s=>s.key)?'draft':'empty');
}
// The inputs belong to the active request, even when WorkBuddy returns a later revision.
function draftInputs(){
 const s=state();
 return {notes:s.notes.trim(),supplement:s.supplement.trim(),files:s.files.slice(),enabled:ids(),preface:tpl().text?localText():'',revision:directory.get(current).folder.revision};
}
function inputsChanged(s){
 if(!s.inputs)return false;
 const now=draftInputs(),then=s.inputs;
 return then.revision!==now.revision||then.notes!==now.notes||then.supplement!==now.supplement||then.preface!==now.preface||
  then.enabled.join(',')!==now.enabled.join(',')||then.files.length!==now.files.length||
  then.files.some((file,i)=>file!==now.files[i]);
}
function canPublish(s,changed=inputsChanged(s)){
 // A pending receipt only re-reads the existing Xiumi draft, even after local edits.
 return !busy&&!!s.key&&!!s.version&&!s.blocked&&!s.link&&(!!s.checking||!changed);
}
function buttons(s,changed){
 const waiting=s.desktop&&!s.version;
 const heading=!s.draft?'版式预览':!s.version?'上一稿预览':changed?'上一稿 · 有新改动':'稿件预览 · 第 '+s.version+' 版';
 $('previewLabel').innerHTML=icon('phone')+heading+'<small class="subtle">· '+esc(col().name)+' '+esc(directory.get(current).edition.name)+'</small>';
 const send=$('send'),stopping=generating?.stopping;
 send.disabled=(busy&&!generating)||!!stopping||!!s.checking||s.files.some(f=>f.loading);
 send.classList.toggle('cancel',!!generating||!!waiting);
 send.title=generating?'正在生成，点击取消本次生成':waiting?'停止同步本次 AI 回稿':'';
 send.innerHTML=stopping?'正在取消…':generating?icon('close',16)+'取消生成':
  waiting?icon('close',16)+'取消等待':icon('edit',16)+(s.draft?'重新生成':'生成');
 const publish=$('publish');
 publish.disabled=!canPublish(s,changed);
 publish.innerHTML=operation==='publish'?(s.checking?'正在核对…':'正在发布…'):s.link?'已存入秀米':s.checking?'重新核对原稿':icon('route',16)+'发布到秀米';
 publish.title=s.link?'已保存，请点击稿件链接查看':s.checking?'只回读同一编号的稿件，不会再次创建':changed?'材料有改动，请重新生成后再发布':s.version?'仅新建秀米草稿，不群发':'请先生成并查看稿件';
}
function fileSize(bytes){
 if(bytes<1024)return bytes+' B';
 if(bytes<1048576)return Number((bytes/1024).toFixed(1))+' KB';
 return Number((bytes/1048576).toFixed(2))+' MB';
}
function applySettings(){
 const s=state();
 $('notes').value=s.notes;
 $('supplement').value=s.supplement;
 $('clearSupplement').hidden=!s.supplement;
 $('clear').hidden=!s.files.length&&!s.notes;
 $('fileList').innerHTML=s.files.map((file,i)=>'<div class="fileline row">'+(file.preview?'<img alt="" src="'+file.preview+'">':icon('paper',17))+'<span title="'+esc(file.name)+'">'+esc(file.name)+'</span>'+(file.loading?'<small>微信图片解码中…</small>':'<small>'+fileSize(file.size)+'</small><svg class="fileDone" role="img" aria-label="已添加" width="17" height="17" viewBox="0 0 24 24"><path d="m4 12 5 5 11-11"/></svg>')+'<button aria-label="移除材料 '+esc(file.name)+'" data-remove-file="'+i+'">'+icon('close',15)+'</button></div>').join('');
 $('fileSum').textContent=s.files.length>1?s.files.length+' 个文件，共 '+fileSize(s.files.reduce((a,b)=>a+b.size,0)):'';
 statusView();
}
function statusView(){
 const s=state(),box=$('status'),changed=inputsChanged(s);
 buttons(s,changed);
 let hint='';
 if(changed){
  if(s.checking)hint='有新的改动。重新核对只检查之前保存的稿件。';
  else if(s.desktop&&!s.version)hint='材料或设置已修改。当前任务仍按之前提交的内容写稿。';
  else hint='材料或设置已修改。请重新生成，右侧保留上一稿供对照。';
 }else if(s.draft&&s.desktop&&!s.version)hint='等待新稿时，右侧保留上一稿供对照。';
 box.className='job '+(s.error?'fail':s.ok?'ok':'');
 box.hidden=!s.status&&!s.link;
 box.innerHTML='<div role="status">'+(s.ok?'✓ ':busy?'<i class="spin"></i>':'')+esc(s.status)+'</div>'+
 (hint?'<p class="warning">'+hint+'</p>':'')+
 (s.link?'<a class="action" target="_blank" rel="noreferrer" href="'+esc(s.link)+'">'+(s.ok?'打开秀米新稿':s.error?'查看已保存的稿件':'查看最近一次保存的稿件')+icon('link',15)+'</a>':'')+
 (s.checking&&!busy?'<a class="action" target="_blank" rel="noreferrer" href="'+esc(s.checking)+'">查看待核对稿件'+icon('link',15)+'</a>':'')+
 (s.draft?.notices?.length?'<details><summary>有 '+s.draft.notices.length+' 项材料需要核对</summary>'+s.draft.notices.map(m=>'<div>'+esc(m)+'</div>').join('')+'</details>':'');
 const sources=s.draft?.sources;
 if(sources?.length&&s.version){
  box.insertAdjacentHTML('beforeend','<details class="sources"><summary>资料与图片来源 · '+sources.length+' 项</summary>'+
   sources.map((item,i)=>'<div><button class="action" data-source="'+i+'" title="'+esc(item.url)+'">'+esc(item.title)+icon('link',13)+'</button>'+
    '<small>'+esc(new URL(item.url).hostname)+'</small><p>'+esc(item.fact)+'</p></div>').join('')+'</details>');
  for(const btn of box.querySelectorAll('[data-source]'))btn.onclick=e=>{
   if(e.isTrusted)callHost('source',{template:current,version:s.version,url:sources[btn.dataset.source].url}).catch(err=>toast(err.message));
  };
 }
 if(s.desktop&&!busy&&!s.checking)showDesktop(box,s);
 if(s.key&&!s.desktop&&!busy&&!s.checking){
  const discard=document.createElement('button');
  discard.className='action';discard.textContent='放弃本稿';
  discard.onclick=()=>stopDesktop(s);
  box.append(discard);
 }
}
function handoff(s,desktop){
 s.desktop=desktop;
 if(desktop.agent==='codex'){
  s.blocked=false;s.ok=false;s.error=false;
  s.status=desktop.opened?'已发送到 Codex，等待成稿。':'已发送到 Codex，请打开会话查看进度。';
  return;
 }
 s.blocked=false;s.ok=false;s.error=!desktop.copied;
 s.status=!desktop.copied?'自动复制失败，请重试或手动复制下方完整指令。':
   desktop.opened?'请在 WorkBuddy 新任务中按 Ctrl+V 粘贴，按回车发送。':
   '写稿指令已复制。请自行打开 WorkBuddy，在新任务中粘贴并发送。';
}
async function recopy(s){
 if(busy||s!==state()||!s.desktop||s.version||!s.key)return;
 lockTask('recopy');
 s.status='正在重新复制本次指令…';s.error=false;statusView();
 try{
  const result=await callHost('recopy',{template:current,key:s.key,version:s.version});
  if(result.plan){receivePreview(s,result);$('desk').scrollTop=0}
  else handoff(s,result.desktop);
 }catch(err){s.error=true;s.status=err.message}
 finally{lockTask('');controls();refreshDraft()}
}
function showInstruction(box,desktop,retry){
 const job=document.createElement('div');
 job.className='desktopJob';
 job.innerHTML='<details class="jobInstruction"'+(desktop.copied?'':' open')+'><summary>查看完整指令</summary>'+
  (desktop.copied?'':'<p>点击指令框，按 <kbd>Ctrl+C</kbd> 复制，粘贴到 WorkBuddy 新任务中并发送。</p>')+
  '<div class="workFolder">任务目录 <span></span></div>'+
  '<label>发给 WorkBuddy 的完整指令<textarea readonly rows="4" spellcheck="false"></textarea></label></details>'+
  '<div class="between"><button class="action" data-recopy>重新复制并打开 WorkBuddy</button></div>';
 job.querySelector('.workFolder span').textContent=desktop.folder;
 const field=job.querySelector('textarea');
 field.value=desktop.phrase;
 field.onclick=()=>field.select();
 job.querySelector('[data-recopy]').onclick=retry;
 box.append(job);
 return job.querySelector('.between');
}
function showDesktop(box,s){
 const codex=s.desktop.agent==='codex';
 let actions;
 if(!codex&&!s.version){
  actions=showInstruction(box,s.desktop,()=>recopy(s));
 }else{
  const job=document.createElement('div');
  job.className='desktopJob';
  actions=document.createElement('div');actions.className='between';
  job.append(actions);box.append(job);
 }
 const open=document.createElement('button');
 open.className='action';open.dataset.conversation='';
 open.textContent=codex?'打开 Codex 会话 ↗':'打开 WorkBuddy ↗';
 open.onclick=async()=>{
  open.disabled=true;
  try{await callHost('openConversation',{template:current,key:s.key})}
  catch(err){toast(err.message)}
  finally{open.disabled=false}
 };
 actions.prepend(open);
 const stop=document.createElement('button');
 stop.className='action';stop.dataset.stop='';stop.textContent=s.version?'放弃本稿':'取消等待';
 stop.onclick=()=>stopDesktop(s);
 actions.append(stop);
}
function stopDesktop(s){
 if(busy||s!==state()||!s.key||s.checking)return;
 const ready=!!s.version;
 if(ready&&!window.confirm('放弃这份预览并结束本次写稿？本期材料将保留。'))return;
 callHost('discard',{template:current,key:s.key}).catch(()=>{});
 if(ready)s.draft=null;
 Object.assign(s,{key:null,inputs:null,desktop:null,error:false,ok:false,blocked:false,
   status:ready?'':'已取消等待，不再同步本次 AI 回稿。',version:0});
 trackLocal();controls();
}
function removeFile(files,i){
 const [f]=files.splice(i,1);
 if(f?.preview)URL.revokeObjectURL(f.preview);
}
function clearFiles(files){
 while(files.length)removeFile(files,files.length-1);
}
// Reserve the original position while decoding. A second drop, a removal or
// switching templates must not reorder or resurrect pending pictures.
let wechatQueue=Promise.resolve();
function attachFiles(files,incoming,{example=false,refresh,report}){
 const count=example?10:100,total=example?80:120,mb=1048576;
 const limit='单个文件限 40 MB，合计限 '+total+' MB、'+count+' 个文件。';
 const used=()=>files.reduce((n,x)=>n+x.size,0);
 for(const f of incoming){
  if(!materialExt.test(f.name)&&!(example&&/\.json$/i.test(f.name))){report('暂不支持 '+f.name);continue}
  if(!f.size){report(f.name+' 是空文件，请检查后重新添加。');continue}
  if(f.size>40*mb||files.length>=count||used()+f.size>total*mb){report(limit);continue}
  if(!/\.wxpic$/i.test(f.name)){
   if(!example&&files.some(x=>x.size===f.size&&x.name===f.name&&x.lastModified===f.lastModified)){
    report(f.name+' 已在材料列表中。');continue;
   }
   if(picture(f))f.preview=URL.createObjectURL(f);
   files.push(f);continue;
  }
  const item={name:f.name,size:f.size,loading:true};
  files.push(item);
  wechatQueue=wechatQueue.then(async()=>{
   if(!files.includes(item))return;
   try{
    const result=await callHost('wechatImage',await readFile(f));
    if(!files.includes(item))return;
    // WeChat often names every picture 640.wxpic, even in one batch.
    if(files.some(x=>x.digest===result.digest))throw Error(f.name+' 已添加过这张图片。');
    const raw=atob(result.data),bytes=new Uint8Array(raw.length);
    if(used()-item.size+bytes.length>total*mb)throw Error(limit);
    for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
    const image=new File([bytes],f.name,{type:result.type,lastModified:f.lastModified});
    image.digest=result.digest;
    image.preview=URL.createObjectURL(image);
    files[files.indexOf(item)]=image;
   }catch(err){
    if(!files.includes(item))return;
    removeFile(files,files.indexOf(item));
    report(err.message);
   }
   refresh();
  });
 }
 refresh();
}
function addFiles(files){
 if(busy)return;
 const s=state();
 attachFiles(s.files,files,{refresh:()=>{if(s===state())applySettings()},report:toast});
}
function updatePaper(){
 const t=tpl(),s=state();
 const paper=$('paper'), template=document.createElement('template');
 const draft=s.draft;
 if(!draft&&t.flexible){
  const {folder,column,edition}=directory.get(current);
  paper.innerHTML=samplePage(folder.pack,column,edition,s.disabled,localText());
  return;
 }
 template.innerHTML=draft?.layout||paperTemplates[current];
 const tree=template.content;
 if(draft?.layout){
  // A local writer response may contain escaped material. Keep the preview inert.
  for(const node of tree.querySelectorAll('*')){
   if(!/^(section|div|span|strong|b|p|br|img|svg|path|circle|ol|li|a)$/i.test(node.tagName)){node.remove();continue}
   for(const attr of [...node.attributes]){
    if(!/^(style|class|alt|viewBox|d|cx|cy|r|data-(component|asset|background))$/i.test(attr.name))node.removeAttribute(attr.name);
   }
  }
 }else{
  const seen=new Set();
  for(const el of tree.querySelectorAll('[data-area]')){
   const id=el.dataset.area;
   if(s.disabled.has(id)||(id==='preface'&&!t.text)){el.remove();continue}
   if(!seen.has(id)){seen.add(id);el.id=id}
  }
  for(const el of tree.querySelectorAll('[data-fixed]')){
   const name=el.dataset.fixed;
   if(name==='credit'){
    el.innerHTML=Object.keys(t.credits).map(role=>'<p>'+esc(role)+'  |  　　</p>').join('');
    continue;
   }
   const html=name==='preface'?prefaceHTML():showRuns(t.fixedRuns[name]||[]);
   el.innerHTML=html.split('\n').map((line,i,lines)=>{
    const mode=el.dataset.mode;
    if(mode?.startsWith('spaces')){
     const spaces=mode==='spaces6'?'&nbsp; '.repeat(3):'&nbsp;'.repeat(Number(mode.slice(-1)));
     return '<p>'+(line?spaces+line:'<br>')+'</p>';
    }
    if(mode==='training-intro'&&lines[i-1]&&line.replace(/<[^>]+>/g,'')==='砺锋')return '<p><br></p><p style="text-align:center">'+line+'</p>';
    if(mode==='visit-preface')return '<p style="text-indent:2.2857em"><span style="font-size:15px">'+(line||'<br>')+'</span></p>';
    const style=mode==='indented'?'text-indent:2.2857em':name==='preface'?'text-indent:2em':name==='org'?(i?'color:black':''):'text-align:center';
    return '<p style="'+style+'">'+(line||'<br>')+'</p>';
   }).join('');
  }
  for(const el of tree.querySelectorAll('[data-img-slot]')){
   const [,title,desc]=t.blocks[+el.dataset.imgSlot];
   if(title==='嘉宾介绍'){
    el.innerHTML=icon('pic',16)+'嘉宾照片';
    continue;
   }
   el.innerHTML=icon('pic',16)+esc(title)+'<p>'+esc(desc)+'</p>';
  }
  for(const el of tree.querySelectorAll('[data-component="layout/row1-r1c1"],[data-component="card/001-cd1-base"]')){
   if(!el.querySelector('img,.photoSlot,[data-component]')&&!el.textContent.trim())el.remove();
  }
 }
 for(const el of tree.querySelectorAll('[data-asset]')){
  const ref=el.dataset.asset;
  const source=assets[ref]||draft?.pics?.[ref];
  if(typeof source==='string'&&/^data:image\/(?:webp|jpeg|png|gif);base64,/.test(source))el.src=source;
 }
 for(const el of tree.querySelectorAll('[data-background]')){
  const src=assets[el.dataset.background];
  if(src)el.style.backgroundImage='url("'+src+'")';
 }
 paper.replaceChildren(tree);
 if(draft){
  const h=document.createElement('h2');
  h.textContent=draft.title;
  paper.prepend(h);
 }
}
function controls(){
 const t=tpl(),s=state(),rows=buildRows(t);
 let all=rows.filter(r=>r[0]!=='固定');
 $('modules').innerHTML=titleLine('内容模块','<span class="subtle">已启用 '+activeRows().length+' / '+all.length+'</span>')+
 rows.map(([kind,title,desc,id])=>{
 const fixed=kind==='固定',off=!fixed&&s.disabled.has(id);
 if(id==='credit')desc=Object.keys(t.credits).join('、')+'（姓名留空，在秀米填写）';
 return '<div class="lineitem row '+(off?'off':'')+'" title="'+esc(desc)+'">'+labelChip(kind)+'<button class="mid" aria-description="'+esc(desc)+'" '+(s.draft||off?'disabled':'data-jump="'+id+'"')+'><b>'+esc(title)+'</b></button>'+(fixed?'<span class="locked">'+icon('lock',16)+'</span>':'<button type="button" class="toggle" role="switch" data-toggle="'+id+'" aria-label="'+esc(title)+'" aria-checked="'+(!off)+'"><i></i></button>')+'</div>';
 }).join('');
 const canEdit=editablePreface()&&t.text;
 $('prefaceCard').innerHTML=canEdit?'<div class="between"><h3>'+esc(label())+(localText()?'<span class="localBadge">本机自定义</span>':'')+'</h3><button class="action" id="versions">'+icon('edit',14)+'维护固定文案</button></div><button class="textclip" data-jump="preface">'+prefaceHTML()+'</button>':'';
 if(canEdit)$('versions').onclick=manageText;
 $('hint').textContent=t.ref&&t.warning&&!localText()?t.warning:'';
 applySettings();updatePaper();
}
function manageText(){
 modal(col().name+' · '+tpl().type+' / '+label(),'<p class="muted" style="margin:10px 0">按 Ctrl+B 加粗或取消。修改仅保存在当前电脑，会优先于共享文案。载入共享文案并保存即可恢复自动跟随。</p><div class="between" style="margin:8px 0"><button class="btn" id="bold" style="color:'+inkColors[current]+';font-weight:700">B　重点加粗</button><span class="subtle">仅影响当前版式的本机新稿</span></div><textarea aria-label="编辑固定文案" maxlength="6000" id="wording" rows="7">'+esc(prefaceEditor(currentText()))+'</textarea><div id="boldPreview" class="prose" style="font-size:13px;max-height:150px;overflow:auto"></div><div class="row dialogActions"><button class="btn" id="orig">载入共享文案</button><button class="btn solid" id="replace">保存到本机</button></div>');
 const w=$('wording'),refresh=()=>{$('boldPreview').innerHTML=showMarked(w.value)};
 w.oninput=refresh;refresh();
 function toggleBold(){
  let a=w.selectionStart,b=w.selectionEnd;
  if(a===b){w.focus();return}
  const v=w.value,t=v.slice(a,b);
  if(a>=2&&v.slice(a-2,a)==='**'&&v.slice(b,b+2)==='**'){w.setRangeText(t,a-2,b+2,'select')}
  else if(/^\*\*[^*\n]+\*\*$/.test(t)){w.setRangeText(t.slice(2,-2),a,b,'select')}
  else{
   const before=v.slice(0,a).split('\n').at(-1).split('**').length;
   const after=v.slice(b).split('\n')[0].split('**').length;
   if(before%2===0||after%2===0){w.setSelectionRange(a,b);w.focus();return}
   const value=t.replace(/\*\*/g,'').replace(/[^\n]+/g,x=>'**'+x+'**');
   w.setRangeText(value,a,b,'select');
  }
  w.focus();refresh();
 }
 $('bold').onclick=toggleBold;
 w.onkeydown=e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='b'){e.preventDefault();toggleBold()}};
 $('orig').onclick=()=>{w.value=prefaceEditor(tpl().text);refresh()};
 $('replace').onclick=()=>{if(!$('wording').value.trim()){$('wording').focus();return}
 if(w.value.replace(/\*\*([^*\n]+)\*\*/g,'$1').includes('**')){$('boldPreview').textContent='请检查成对的加粗标记。';return}
 const old=prefaceEditor(currentText());
 delete state().imported;
 schedule[current]={active:w.value===prefaceEditor(tpl().text)?'':w.value,previous:old};
 persist();$('dialog').close();controls();
 toast(persistent?(localText()?'已保存本机文案':'已恢复跟随共享文案'):'未能保存本机设置，仅本次有效')};
 if(schedule[current]?.previous){
  const back=document.createElement('button');back.className='btn';back.textContent='载入上一版';back.onclick=()=>{w.value=prefaceEditor(schedule[current].previous);refresh()};$('orig').before(back);
 }
}
function readFile(f,signal=new AbortController().signal){
 return new Promise((resolve,reject)=>{
  const r=new FileReader(),stop=()=>r.abort();
  signal.addEventListener('abort',stop,{once:true});
  r.onloadend=()=>signal.removeEventListener('abort',stop);
  r.onload=()=>resolve({name:f.name,data:r.result.split(',')[1]});
  r.onerror=()=>reject(Error('读取文件失败'));
  r.onabort=()=>reject(signal.reason);
  r.readAsDataURL(f);
 });
}
function lockTask(action){
 busy=!!action;operation=action;
 for(const id of ['editable','nav','heading','connection','accounts','writerChoice'])$(id).inert=busy;
 if(busy){
  $('panel').scrollTop=0;
  if(mobile())$('panel').scrollIntoView({block:'start'});
 }
}
function receivePreview(s,result){
 s.draft={...result.plan,layout:result.layout,pics:result.previews};
 s.version=result.version;
 s.error=false;s.ok=true;s.blocked=false;
 s.status='第 '+s.version+' 版已生成，请核对右侧预览。尚未上传秀米。';
}
async function refreshDraft(){
 const template=current,s=state(),key=s.key;
 if(busy||!key||!s.desktop||s.checking||s.polling||document.hidden)return;
 s.polling=true;
 try{
  const result=await callHost('refresh',{template,key,version:s.version});
  if(key!==s.key||busy)return;
  if(result.waiting){
   if(!s.blocked){
    s.blocked=true;s.ok=false;s.error=false;
    s.status=s.version?'正在等待完整修改，保留上一版预览。':'正在等待完整稿件。';
    if(current===template)statusView();
   }
  }else if(result.plan){
   receivePreview(s,result);
   if(current===template){controls();$('desk').scrollTop=0}
  }else if(s.blocked){
   s.blocked=false;s.error=false;s.ok=!!s.version;
   if(s.version)s.status='已恢复第 '+s.version+' 版预览。';else handoff(s,s.desktop);
   if(current===template)statusView();
  }
 }catch(err){
  if(key!==s.key||busy||s.blocked&&err.message===s.status)return;
  s.blocked=true;s.ok=false;s.error=true;s.status=err.message;
  if(current===template)statusView();
 }finally{s.polling=false}
}
function finishGeneration(task,cancelled=false){
 if(task!==generating)return;
 if(cancelled){
  const s=state();
  s.status=s.draft?'已取消生成，保留上一稿。':'已取消生成，材料已保留。';
  s.error=false;s.ok=false;
 }
 generating=null;
 lockTask('');controls();refreshDraft();
 if(state().desktop&&!state().version)$('status').scrollIntoView({block:'nearest'});
}
async function cancelGeneration(task){
 if(task.stopping)return;
 task.stopping=true;
 if(!task.id){
  task.controller.abort();
  finishGeneration(task,true);
  return;
 }
 statusView();
 try{
  // The host settles the original request. If it already committed, show that result.
  await callHost('cancel',{target:task.id});
 }catch(err){
  if(task!==generating)return;
  task.stopping=false;statusView();toast(err.message);
 }
}
async function generate(){
 const s=state();
 if(generating)return cancelGeneration(generating);
 if(busy||s.checking||s.files.some(f=>f.loading))return;
 if(s.desktop&&!s.version)return stopDesktop(s);
 if(!s.files.length&&!s.notes.trim()){$('notes').focus();return toast('请先上传或粘贴本期材料')}
 if(!ids().length)return toast('请启用至少一个正文模块');
 if(s.key&&!window.confirm('新稿生成后会替换当前预览。开始新任务后将停止接收旧会话的修改。继续吗？'))return;
 const agent=agentId;
 const task=generating={controller:new AbortController(),id:null,stopping:false};
 const signal=task.controller.signal;
 lockTask('generate');
 const report=message=>{s.status=message;statusView()};
 s.error=false;s.ok=false;report('正在准备 '+agents[agent]+'…');
 try{
  await checkWriter(agent);
  if(task!==generating)return;
  report('正在读取本期材料和写稿规则…');
  const inputs=draftInputs();
  const [files,rules]=await Promise.all([Promise.all(inputs.files.map(f=>readFile(f,signal))),tpl().flexible?'':getWritingRules(signal)]);
  if(task!==generating)return;
  const body={agent,conversation:true,template:current,enabled:inputs.enabled,notes:inputs.notes,supplement:inputs.supplement,files,rules,revision:inputs.revision};
  if(inputs.preface)body.preface=inputs.preface;
  const result=await callHost('generate',body,e=>{
   if(task!==generating||task.stopping)return;
   if(e.config)applyConfig(e.config);
   report(e.message);
  },task);
  if(result.cancelled)return finishGeneration(task,true);
  // Keep the displayed layout and its images until there is a complete replacement.
  Object.assign(s,{key:result.key,inputs,version:0,desktop:null,link:'',blocked:false});
  trackLocal();
  if(result.desktop){
   handoff(s,result.desktop);
  }else{
   receivePreview(s,result);$('desk').scrollTop=0;
  }
 }catch(err){
  if(task!==generating)return;
  s.status=err.message;s.error=true;
 }finally{
  finishGeneration(task);
 }
}
async function publish(){
 const s=state();
 if(!canPublish(s))return;
 const body={template:current,key:s.key,version:s.version};
 lockTask('publish');
 s.error=false;s.ok=false;
 const report=message=>{s.status=message;statusView()};
 report(s.checking?'正在核对原稿，不会新建草稿…':'正在确认预览版本…');
 try{
  const result=await callHost('publish',body,e=>{
   if(draftLink.test(e.checking))s.checking=e.checking;
   report(e.message);
  });
  if(result.waiting){
   if(!s.blocked){
    s.blocked=true;s.ok=false;s.error=false;
    s.status=s.version?'正在等待完整修改，保留上一版预览。':'正在等待完整稿件。';
    if(current===template)statusView();
   }
  }else if(result.plan){
   receivePreview(s,result);$('desk').scrollTop=0;
   s.status='收到第 '+s.version+' 版修改，尚未发布。请看新版预览，确认后再次点击发布。';
   s.ok=false;return;
  }
  if(!result.verified||!draftLink.test(result.saved)){
   if(draftLink.test(result.checking))s.checking=result.checking;
   throw Error(result.message||'保存结果未经核对，已保留本机预览。');
  }
  s.checking='';s.link=result.saved;s.desktop=null;s.key=null;trackLocal();
  s.status='第 '+s.version+' 版已保存并核对秀米草稿，未群发。';s.ok=true;
 }catch(err){
  s.error=true;s.status=err.message;
 }finally{
  lockTask('');controls();refreshDraft();
 }
}
const input=$('files'),drop=$('drop');
input.onchange=()=>{addFiles([...input.files]);input.value=''};
drop.onclick=()=>input.click();
const primaryInput=$('primaryInput');
for(const ev of ['dragover','drop','dragleave'])primaryInput.addEventListener(ev,e=>{
 if(ev!=='dragleave'&&!e.dataTransfer.types.includes('Files'))return;
 e.preventDefault();
 primaryInput.classList.toggle('hover',ev==='dragover');
 if(ev==='drop')addFiles([...e.dataTransfer.files]);
});
$('clear').onclick=()=>{const s=state();clearFiles(s.files);s.notes='';controls()};
$('clearSupplement').onclick=()=>{state().supplement='';controls()};
$('supplement').oninput=()=>{state().supplement=$('supplement').value;$('clearSupplement').hidden=!state().supplement;statusView()};
$('notes').oninput=()=>{state().notes=$('notes').value;$('clear').hidden=!state().notes&&!state().files.length;statusView()};
document.addEventListener('click',e=>{
 if(busy)return;let btn=e.target.closest('button');if(!btn)return;
 const d=btn.dataset,s=state();
 if(d.toggle){s.disabled.has(d.toggle)?s.disabled.delete(d.toggle):s.disabled.add(d.toggle);controls();$('modules').querySelector('[data-toggle="'+d.toggle+'"]').focus({preventScroll:true})}
 if(d.removeFile!==undefined){removeFile(s.files,+d.removeFile);controls()}
});
$('send').onclick=generate;
$('publish').onclick=publish;
setInterval(refreshDraft,1400);
window.addEventListener('focus',refreshDraft);
initHelp();
initLibrary();
localStatus();render(false);
$('refreshText').onclick=()=>tpl().flexible?openComposer(directory.get(current).folder,directory.get(current)):syncText(true);
setInterval(()=>syncText(),30000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden){refreshDraft();syncText()}});
$('dialog').addEventListener('close',()=>syncText());
