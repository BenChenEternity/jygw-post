const icons={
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
const col=()=>columns.find(c=>current.startsWith(c.key)),tpl=()=>templates[current],label=()=>tpl().note||'编者按';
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
 const c=col(),t=tpl(),tabs=Object.keys(templates).filter(k=>k.startsWith(c.key));
 document.documentElement.style.setProperty('--accent',c.color);
 document.documentElement.style.setProperty('--wash',c.color+'10');
 $('nav').innerHTML=columns.map(n=>'<button class="nav '+(n.key===c.key?'active':'')+'" style="--tint:'+n.color+'" data-go="'+(templates[n.key+current.slice(-1)]?n.key+current.slice(-1):n.key+'1')+'" aria-pressed="'+(n.key===c.key)+'">'+icon(n.icon,20)+'<div><strong>'+n.name+'</strong><span>'+n.desc+'</span></div></button>').join('');
 $('heading').innerHTML='<div class="between"><div class="title row"><h1>'+c.name+'</h1><span>'+c.desc+'</span></div>'+(tabs.length>1?'<div class="segments">'+tabs.map(k=>'<button aria-pressed="'+(k===current)+'" data-go="'+k+'">'+templates[k].type+'</button>').join('')+'</div>':'<span class="chip fixed">'+t.type+'</span>')+'</div>'+
 (t.ref?'<a class="meta" target="_blank" rel="noreferrer" href="https://xiumi.us/studio/v5#/paper/for/'+t.ref+'/cube/0">查看秀米样稿 '+icon('link',13)+'</a>':'<p class="warning">'+t.warning+'</p>');
 controls();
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
let agentId='codex',writerPicked=false,operation='';
const writerKey='jygw.writer.v1';
function chooseAgent(value,remember){
 if(busy||!Object.hasOwn(agents,value))return;
 agentId=value;
 for(const radio of document.querySelectorAll('input[name="agent"]'))radio.checked=radio.value===value;
 $('writerName').textContent=value==='workbuddy'?'生成时自动复制指令并打开 WorkBuddy，请在新任务中粘贴并发送。':'Codex 撰稿选图，按模板自动排版。';
 if(remember){writerPicked=true;try{localStorage.setItem(writerKey,value)}catch{}}
}
try{chooseAgent(localStorage.getItem(writerKey),false)}catch{}
for(const radio of document.querySelectorAll('input[name="agent"]')){
 radio.onchange=()=>{if(radio.checked)chooseAgent(radio.value,true)};
}
const state=()=>states[current]??={files:[],notes:'',disabled:new Set(),draft:null,pics:{},status:'',link:'',ok:false,error:false};
const picture=f=>/\.(jpe?g|png|gif|webp|bmp)$/i.test(f.name);
const activeRows=()=>buildRows(tpl()).filter(r=>r[0]!=='固定'&&!state().disabled.has(r[3]));
// The byline is always present. Only unconfigured names need to be extracted.
const ids=()=>[...activeRows().map(r=>r[3].replace('block','b')),'credit'];
function localStatus(){
 $('local').innerHTML=icon('shield',16)+'桌面工作台';
 $('localHint').textContent='生成可改稿，发布只存秀米草稿';
}
function localText(){return state().imported||schedule[current]?.active||''}
function currentText(){return localText()||tpl().text}
function syncLabel(message,kind=''){
 const el=$('syncState');
 el.textContent=message;el.dataset.kind=kind;el.title='固定文案版本 '+revision;
}
function applyConfig(config){
 if(config.rules)writingRules=config.rules;
 const changed=revision!==config.revision;
 if(changed){
  Object.assign(templates,config.templates);revision=config.revision;
  controls();
 }
 if(config.error)syncLabel(config.error+'，使用'+config.source+'文案','warn');
 else syncLabel('GitHub 已同步 · '+config.checked,'ok');
 return changed;
}
async function syncText(force=false){
 if(syncing||busy||$('dialog').open||document.hidden&&!force)return;
 syncing=true;$('refreshText').disabled=true;
 if(force)syncLabel('正在同步 GitHub…');
 try{
  const config=await getShared();
  if(busy)return;
  if($('dialog').open){syncLabel('编辑结束后同步');return}
  const changed=applyConfig(config);
  if(force&&!config.error)toast(changed?'已载入新版固定文案和署名':'固定文案已是最新版本');
 }catch{if(!busy)syncLabel('无法连接工作台，保留当前文案','warn')}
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
function clearPreview(s,discard=true){
 if(discard&&s.key)callHost('discard',{template:current,key:s.key}).catch(()=>{});
 Object.assign(s,{key:null,version:0,desktop:null,draft:null,pics:{},error:false,status:'',ok:false,link:'',blocked:false,checking:''});
 trackLocal();
}
function markChange(){clearPreview(state());buttons()}
function buttons(){
 const s=state(),waiting=s.desktop&&!s.version;
 $('send').disabled=busy||!!waiting;
 $('send').innerHTML=operation==='generate'?'正在生成…':waiting?(s.desktop.copied?'等待回稿…':'待复制'):icon('edit',16)+(s.draft?'重新生成':'生成');
 const publish=$('publish');
 publish.disabled=busy||!s.key||!s.version||s.blocked||!!s.link;
 publish.innerHTML=operation==='publish'?(s.checking?'正在核对…':'正在发布…'):s.link?'已存入秀米':s.checking?'重新核对原稿':icon('route',16)+'发布到秀米';
 publish.title=s.link?'已保存，请点击稿件链接查看':s.checking?'只回读同一编号的稿件，不会再次创建':s.version?'仅新建秀米草稿，不群发':'请先生成并查看稿件';
}
function fileSize(bytes){
 if(bytes<1024)return bytes+' B';
 if(bytes<1048576)return Number((bytes/1024).toFixed(1))+' KB';
 return Number((bytes/1048576).toFixed(2))+' MB';
}
function applySettings(){
 const s=state();
 $('notes').value=s.notes;
 buttons();
 $('clear').hidden=!s.files.length&&!s.notes;
 $('fileList').innerHTML=s.files.map((file,i)=>'<div class="fileline row">'+(picture(file)?'<img alt="" src="'+file.preview+'">':icon('paper',17))+'<span title="'+esc(file.name)+'">'+esc(file.name)+'</span><small>'+fileSize(file.size)+'</small><svg class="fileDone" role="img" aria-label="已添加" width="17" height="17" viewBox="0 0 24 24"><path d="m4 12 5 5 11-11"/></svg><button aria-label="移除材料 '+esc(file.name)+'" data-remove-file="'+i+'">'+icon('close',15)+'</button></div>').join('');
 $('fileSum').textContent=s.files.length>1?s.files.length+' 个文件，共 '+fileSize(s.files.reduce((a,b)=>a+b.size,0)):'';
 statusView();
}
function statusView(){
 const s=state(),box=$('status');
 buttons();
 box.className='job '+(s.error?'fail':s.ok?'ok':'');
 box.hidden=!s.status&&!s.link;
 box.innerHTML='<div role="status">'+(s.ok?'✓ ':busy?'<i class="spin"></i>':'')+esc(s.status)+'</div>'+
 (s.link?'<a class="action" target="_blank" rel="noreferrer" href="'+esc(s.link)+'">'+(s.ok?'打开秀米新稿':s.error?'查看已保存的稿件':'查看最近一次保存的稿件')+icon('link',15)+'</a>':'')+
 (s.checking&&!busy?'<a class="action" target="_blank" rel="noreferrer" href="'+esc(s.checking)+'">查看待核对稿件'+icon('link',15)+'</a>':'')+
 (s.draft?.notices?.length?'<details><summary>有 '+s.draft.notices.length+' 项材料需要核对</summary>'+s.draft.notices.map(m=>'<div>'+esc(m)+'</div>').join('')+'</details>':'');
 if(s.desktop&&!busy&&!s.checking)showDesktop(box,s);
}
function handoff(s,desktop){
 s.desktop=desktop;
 s.blocked=false;s.ok=false;s.error=!desktop.copied;
 s.status=!desktop.copied?'指令未复制，请点击下方按钮重试。':
   desktop.opened?'写稿指令已复制，请在 WorkBuddy 新任务中粘贴并发送。':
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
function showDesktop(box,s){
 const ready=!!s.version;
 const info=ready?'在 WorkBuddy 原会话继续提出修改，预览会自动刷新。请确认新版后再发布。':
   s.desktop.copied?'按 <kbd>Ctrl</kbd> + <kbd>V</kbd> 粘贴，再按 <kbd>Enter</kbd> 发送。已发送请等待回稿，无需重复操作。':
   '请先重新复制，成功后再粘贴。材料和任务码会保留。';
 box.insertAdjacentHTML('beforeend','<div class="desktopJob"><p>'+info+'</p>'+
  '<div class="between">'+(ready?'':'<button class="action" data-recopy>重新复制并打开 WorkBuddy</button>')+
  '<span class="subtle">任务 '+esc(s.desktop.code)+'</span>'+
  '<button class="action" data-stop>'+(ready?'放弃本稿':'取消等待')+'</button></div></div>');
 if(!ready)box.querySelector('[data-recopy]').onclick=()=>recopy(s);
 box.querySelector('[data-stop]').onclick=()=>{
  if(ready&&!window.confirm('放弃这份预览并停止接收本次修改？本期材料将保留。'))return;
  clearPreview(s);controls();
 };
}
function addFiles(files){
 if(busy)return;
 const s=state(),before=s.files.length,problems=[];
 for(const f of files){
  if(!materialExt.test(f.name)){problems.push('暂不支持 '+f.name);continue}
  if(!f.size){problems.push(f.name+' 是空文件，请检查后重新添加。');continue}
  if(s.files.some(x=>x.size===f.size&&x.name===f.name&&x.lastModified===f.lastModified)){problems.push(f.name+' 已在材料列表中。');continue}
  if(f.size>40*1048576||s.files.length>=100||s.files.reduce((a,x)=>a+x.size,0)+f.size>120*1048576){problems.push('单个文件限 40 MB，合计限 120 MB、100 个文件。');continue}
  if(picture(f))f.preview=URL.createObjectURL(f);s.files.push(f);
 }
 if(s.files.length!==before){markChange();applySettings();updatePaper()}
 if(problems.length)toast(problems[0]);
}
function updatePaper(){
 const t=tpl(),c=col(),s=state();
 $('previewLabel').innerHTML=icon('phone')+(s.draft?'稿件预览 · 第 '+s.version+' 版':'版式预览')+'<small class="subtle">· '+c.name+' '+t.type+'</small>';
 const paper=$('paper'), template=document.createElement('template');
 const draft=s.draft;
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
    el.innerHTML=Object.entries(t.credits).map(([role,person])=>'<p>'+esc(role)+'  |  '+esc(person||'\u3000\u3000')+'</p>').join('');
    continue;
   }
   const html=name==='preface'?prefaceHTML():showRuns(t.fixedRuns[name]||[]);
   el.innerHTML=html.split('\n').map((line,i)=>{
    const style=name==='preface'?'text-indent:2em':name==='org'?(i?'color:black':''):'text-align:center';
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
  const source=assets[ref]||s.pics?.[ref];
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
 '<p class="subtle" style="margin:4px 0 6px">关闭的模块不会交给 AI 撰写，也不会出现在新稿中。</p>'+
 rows.map(([kind,title,desc,id])=>{
 const fixed=kind==='固定',off=!fixed&&s.disabled.has(id);
 if(id==='credit')desc=Object.entries(t.credits).map(([role,person])=>person?role+' '+person:role).join('、');
 return '<div class="lineitem row '+(off?'off':'')+'">'+labelChip(kind)+'<button class="mid" '+(s.draft||off?'disabled':'data-jump="'+id+'"')+'><b>'+esc(title)+'</b><small>'+esc(desc.split('\n')[0])+(desc.includes('\n')?'…':'')+'</small></button>'+(fixed?'<span class="locked">'+icon('lock',16)+'</span>':'<button type="button" class="toggle" role="switch" data-toggle="'+id+'" aria-label="'+esc(title)+'" aria-checked="'+(!off)+'"><i></i></button>')+'</div>';
 }).join('');
 $('prefaceCard').innerHTML=t.text?'<div class="between"><h3>'+esc(label())+(localText()?'<span class="localBadge">本机自定义</span>':'')+'</h3><button class="action" id="versions">'+icon('edit',14)+'维护固定文案</button></div><button class="textclip" data-jump="preface">'+prefaceHTML()+'</button>':'';
 if(t.text)$('versions').onclick=manageText;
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
 persist();$('dialog').close();markChange();controls();
 toast(persistent?(localText()?'已保存本机文案':'已恢复跟随共享文案'):'未能保存本机设置，仅本次有效')};
 if(schedule[current]?.previous){
  const back=document.createElement('button');back.className='btn';back.textContent='载入上一版';back.onclick=()=>{w.value=prefaceEditor(schedule[current].previous);refresh()};$('orig').before(back);
 }
}
function readFile(f){return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve({name:f.name,data:r.result.split(',')[1]});r.onerror=()=>reject(Error('读取文件失败'));r.readAsDataURL(f)})}
function lockTask(action){
 busy=!!action;operation=action;
 for(const id of ['editable','nav','heading','connection'])$(id).inert=busy;
 if(busy){
  $('panel').scrollTop=0;
  if(mobile())$('panel').scrollIntoView({block:'start'});
 }
}
function receivePreview(s,result){
 s.draft={...result.plan,layout:result.layout};
 s.pics=result.previews;s.version=result.version;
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
  if(result.plan){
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
async function generate(){
 if(busy)return;
 const s=state();
 if(!s.files.length&&!s.notes.trim()){$('notes').focus();return toast('请先选择文件或填写活动材料')}
 if(!ids().some(id=>id!=='credit'))return toast('请启用至少一个正文模块');
 if(s.key&&!window.confirm('重新生成会替换当前预览，并停止接收旧会话的修改。继续吗？'))return;
 const agent=agentId;
 lockTask('generate');
 const report=message=>{s.status=message;statusView()};
 s.error=false;s.ok=false;report('正在准备 '+agents[agent]+'…');
 try{
  await checkWriter(agent);
  report('正在读取本期材料和写稿规则…');
  const [files,shared]=await Promise.all([Promise.all(s.files.map(readFile)),getShared()]);
  applyConfig(shared);
  const body={agent,template:current,enabled:ids(),notes:s.notes,files,rules:writingRules};
  if(localText()&&tpl().text)body.preface=localText();
  const result=await callHost('generate',body,e=>{
   if(e.config)applyConfig(e.config);
   report(e.message);
  });
  clearPreview(s,false);
  s.key=result.key;trackLocal();
  if(result.desktop){
   handoff(s,result.desktop);
  }else{
   receivePreview(s,result);$('desk').scrollTop=0;
  }
 }catch(err){
  s.status=err.message;s.error=true;
 }finally{
  lockTask('');controls();refreshDraft();
 }
}
async function publish(){
 const s=state();
 if(busy||s.blocked||!s.key||!s.version||s.link)return;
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
  if(result.plan){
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
for(const ev of ['dragover','drop','dragleave'])drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.toggle('hover',ev==='dragover');if(ev==='drop')addFiles([...e.dataTransfer.files])});
$('clear').onclick=()=>{const s=state();for(const f of s.files)if(f.preview)URL.revokeObjectURL(f.preview);s.notes='';s.files=[];markChange();controls()};
$('notes').oninput=()=>{state().notes=$('notes').value;markChange();$('clear').hidden=false;statusView();updatePaper()};
document.addEventListener('click',e=>{
 if(busy)return;let btn=e.target.closest('button');if(!btn)return;
 const d=btn.dataset,s=state();
 if(d.toggle){s.disabled.has(d.toggle)?s.disabled.delete(d.toggle):s.disabled.add(d.toggle);markChange();controls();$('modules').querySelector('[data-toggle="'+d.toggle+'"]').focus({preventScroll:true})}
 if(d.removeFile!==undefined){const i=+d.removeFile,f=s.files.splice(i,1)[0];if(f.preview)URL.revokeObjectURL(f.preview);markChange();controls()}
});
$('send').onclick=generate;
$('publish').onclick=publish;
setInterval(refreshDraft,1400);
window.addEventListener('focus',refreshDraft);
initHelp();
localStatus();render(false);detectWriters();
$('refreshText').onclick=()=>syncText(true);
syncLabel('正在同步 GitHub…');
syncText();
setInterval(()=>syncText(),30000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden){refreshDraft();syncText()}});
$('dialog').addEventListener('close',()=>syncText());
