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
 if(busy)return; if(btn.dataset.go){current=btn.dataset.go;render();if(mobile())$('nav').querySelector('.active').scrollIntoView({block:'nearest',inline:'nearest'})}
 if(btn.dataset.jump)jump(btn.dataset.jump);
});
function modal(title,content){
 const d=$('dialog');d.innerHTML='<div class="between"><h2>'+esc(title)+'</h2><button class="close" id="close" aria-label="关闭">'+icon('close',22)+'</button></div>'+content;
 $('close').onclick=()=>d.close();if(!d.open)d.showModal();
}
const token='__SERVICE_TOKEN__', live=location.origin===loopback&&token.length>30;
const states={};let busy=false,syncing=false,revision=bundledRevision;
let agentId='codex';
const writerKey='jygw.writer.v1';
$('skillFile').href=skillDownload;
$('skillHelp').onclick=()=>$('connection').click();
function chooseAgent(value,remember){
 if(busy||!Object.hasOwn(agents,value))return;
 agentId=value;
 $('skillTools').hidden=value!=='workbuddy';
 for(const radio of document.querySelectorAll('input[name="agent"]'))radio.checked=radio.value===value;
 $('writerName').textContent=value==='workbuddy'?'在 WorkBuddy 桌面版发送本次口令，稿件返回后自动排版。':'Codex 撰稿选图，按模板自动排版。';
 if(remember){try{localStorage.setItem(writerKey,value)}catch{}}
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
 $('local').innerHTML=icon('shield',16)+(live?'本机工作台':'本机自动排版');
 $('localHint').textContent='首次生成时登录秀米，仅存草稿';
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
  let config;
  if(live){
   const response=await fetch(force?'/fixed?refresh=1':'/fixed',{headers:{'X-Local-Token':token},cache:'no-store'});
   if(!response.ok)throw Error();
   config=await response.json();
  }else config=await getShared();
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

function markChange(){const s=state();s.draft=null;s.pics={};s.error=false;s.status='';s.ok=false}
function fileSize(bytes){
 if(bytes<1024)return bytes+' B';
 if(bytes<1048576)return Number((bytes/1024).toFixed(1))+' KB';
 return Number((bytes/1048576).toFixed(2))+' MB';
}
function applySettings(){
 const s=state();
 $('notes').value=s.notes;
 $('send').disabled=busy;
 $('send').innerHTML=busy?'正在生成…':icon('route',16)+'生成到秀米';
 $('clear').hidden=!s.files.length&&!s.notes;
 $('fileList').innerHTML=s.files.map((file,i)=>'<div class="fileline row">'+(picture(file)?'<img alt="" src="'+file.preview+'">':icon('paper',17))+'<span title="'+esc(file.name)+'">'+esc(file.name)+'</span><small>'+fileSize(file.size)+'</small><svg class="fileDone" role="img" aria-label="已添加" width="17" height="17" viewBox="0 0 24 24"><path d="m4 12 5 5 11-11"/></svg><button aria-label="移除材料 '+esc(file.name)+'" data-remove-file="'+i+'">'+icon('close',15)+'</button></div>').join('');
 $('fileSum').textContent=s.files.length>1?s.files.length+' 个文件，共 '+fileSize(s.files.reduce((a,b)=>a+b.size,0)):'';
 statusView();
}
function statusView(){
 const s=state(),box=$('status');
 box.className='job '+(s.error?'fail':s.ok?'ok':'');
 box.hidden=!s.status&&!s.link;
 box.innerHTML='<div role="status">'+(s.ok?'✓ ':busy?'<i class="spin"></i>':'')+esc(s.status)+'</div>'+
 (s.link?'<a class="action" target="_blank" rel="noreferrer" href="'+esc(s.link)+'">'+(s.ok?'打开秀米新稿':s.error?'查看已保存的稿件':'查看最近一次保存的稿件')+icon('link',15)+'</a>':'')+
 (s.draft?.notices?.length?'<details><summary>有 '+s.draft.notices.length+' 项材料需要核对</summary>'+s.draft.notices.map(m=>'<div>'+esc(m)+'</div>').join('')+'</details>':'');
 if(busy&&s.desktop)showDesktop(box,s.desktop);
}
function showDesktop(box,desktop){
 const {key}=desktop,phrase=desktopPhrase(desktop);
 box.insertAdjacentHTML('beforeend',`<div class="desktopJob">
  <p>点击下方按钮，在 WorkBuddy 新建任务，按 Ctrl+V 粘贴口令并回车发送。保持网页打开，稿件返回后会自动排版并保存到秀米草稿。</p>
  <input aria-label="本次写稿口令" id="desktopPhrase" readonly value="${esc(phrase)}">
  <div class="between"><button class="btn solid" id="desktopOpen">复制口令并打开 WorkBuddy</button>
   <button class="action" id="desktopCancel">取消等待</button></div>
  <p id="desktopHint" role="status" class="subtle">口令 15 分钟内有效，无需附加材料。取消等待只会停止工作台建稿。</p>
 </div>`);
 const field=$('desktopPhrase'),hint=$('desktopHint'),open=$('desktopOpen'),cancel=$('desktopCancel');
 field.onclick=()=>field.select();
 open.onclick=async()=>{
  open.disabled=true;
  try{await navigator.clipboard.writeText(phrase)}
  catch{field.focus();field.select();hint.textContent='浏览器未允许复制。请手动复制选中的口令，在 WorkBuddy 中发送。';open.disabled=false;return}
  hint.textContent='口令已复制。请在 WorkBuddy 中粘贴并发送。';
  try{await desktopAction('open',key)}catch{hint.textContent='口令已复制，请手动打开 WorkBuddy 桌面版并发送。'}
  finally{open.disabled=false}
 };
 cancel.onclick=async()=>{
  cancel.disabled=true;
  try{await desktopAction('cancel',key);hint.textContent='正在停止等待。'}
  catch{cancel.disabled=false;hint.textContent='未能确认取消，请查看任务状态，避免重复提交。'}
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
 $('previewLabel').innerHTML=icon('phone')+(s.draft?'稿件预览':'版式预览')+'<small class="subtle">· '+c.name+' '+t.type+'</small>';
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
  h.textContent=draft.layout?draft.title:'本机排版助手版本较旧，当前显示模板示意。';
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
 modal(col().name+' · '+tpl().type+' / '+label(),'<p class="muted" style="margin:10px 0">按 Ctrl+B 加粗或取消。本机修改仅保存在此浏览器，会优先于共享文案。载入共享文案并保存即可恢复自动跟随。</p><div class="between" style="margin:8px 0"><button class="btn" id="bold" style="color:'+inkColors[current]+';font-weight:700">B　重点加粗</button><span class="subtle">仅影响当前版式的本机新稿</span></div><textarea aria-label="编辑固定文案" maxlength="6000" id="wording" rows="7">'+esc(prefaceEditor(currentText()))+'</textarea><div id="boldPreview" class="prose" style="font-size:13px;max-height:150px;overflow:auto"></div><div class="row dialogActions"><button class="btn" id="orig">载入共享文案</button><button class="btn solid" id="replace">保存到本机</button></div>');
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
 toast(persistent?(localText()?'已保存本机文案':'已恢复跟随共享文案'):'浏览器未允许本地保存，仅本次有效')};
 if(schedule[current]?.previous){
  const back=document.createElement('button');back.className='btn';back.textContent='载入上一版';back.onclick=()=>{w.value=prefaceEditor(schedule[current].previous);refresh()};$('orig').before(back);
 }
}
function readFile(f){return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve({name:f.name,data:r.result.split(',')[1]});r.onerror=()=>reject(Error('读取文件失败'));r.readAsDataURL(f)})}
async function generate(){
 if(busy)return;
 if(window.self!==window.top)return toast('请在独立窗口中打开工作台后生成。');
 const s=state();
 if(!s.files.length&&!s.notes.trim()){$('notes').focus();return toast('请先选择文件或填写活动材料')}
 if(!ids().some(id=>id!=='credit'))return toast('请启用至少一个正文模块');
 if(s.link&&!s.confirmNew){modal('已保存过这篇稿件','<p style="margin:14px 0">再次生成将创建另一篇秀米新稿。</p><div class="row dialogActions"><a href="'+esc(s.link)+'" class="btn" rel="noreferrer" target="_blank">打开原稿</a><button class="btn solid" id="again">再建一篇</button></div>');$('again').onclick=()=>{$('dialog').close();s.confirmNew=true;generate()};return}
 s.confirmNew=false;
 if(!live&&location.origin!==publishedOrigin){localOptions(true);return}
 const agent=agentId;
 busy=true;s.status='正在连接本机 '+agents[agent]+'…';s.error=false;s.ok=false;
 for(const id of ['editable','nav','heading','connection'])$(id).inert=true;
 applySettings();$('panel').scrollTop=0;
 if(mobile())$('panel').scrollIntoView({block:'start'});
 const report=message=>{s.status=message;statusView()};
 let submitted=false;
 try{
  const key=await connect(report,agent);
  if(!key){s.status='未连接本机，材料已保留在本页。';s.error=true;localOptions(false);return}
  report('正在读取本期材料和写稿规则…');
  const [files,shared]=await Promise.all([Promise.all(s.files.map(readFile)),getShared()]);
  applyConfig(shared);
  const body={agent,template:current,enabled:ids(),notes:s.notes,files,rules:writingRules,completion:'saved'};
  if(agent==='workbuddy')body.workbuddyMode=desktopMode;
  if(localText()&&tpl().text)body.preface=localText();
  s.link='';s.draft=null;s.pics={};submitted=true;
  report('正在准备秀米图文…');
  await writeDraft(key,body,e=>{
   s.desktop=e.desktop||null;
   if(e.config)applyConfig(e.config);
   if(e.plan){s.draft=e.plan;s.draft.layout=e.layout;s.pics=e.previews;updatePaper();$('desk').scrollTop=0}
   if(e.saved)s.link=e.saved;
   s.status=e.message;s.error=!!e.error;s.ok=!!(e.created||e.verified);statusView();
  });
 }catch(err){
  s.status=err.name==='TypeError'?(submitted?'本机连接中断，请先到「我的秀米」核对是否已有新稿。':'无法读取本期材料，请检查文件。'):err.message;
  s.error=true;
 }finally{
  busy=false;s.desktop=null;
  for(const id of ['editable','nav','heading','connection'])$(id).inert=false;
  controls();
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
function setupLinks(){
 return `<section class="installBox">
 <div class="between"><b>新电脑 · Windows 排版助手</b>
 <a class="action" href="https://bencheneternity.github.io/jygw-post/jygw-windows.zip" download="jygw-windows.zip">${icon('save',15)}下载排版助手</a></div>
 <p>首次使用或升级请下载新版。新电脑需 Python 3.11+ 和 Edge 或 Chrome。解压到固定目录，双击「首次配置.cmd」，按提示启用网页唤起。可同时安装写稿技能，无需填写秀米账号密码。</p>
 <div class="between"><b>仅安装 WorkBuddy 技能</b>
 <a class="action" href="${skillDownload}" download="jygw-draft.zip">${icon('save',15)}下载写稿技能</a></div>
 <p>在 WorkBuddy 桌面版依次打开「专家·技能·连接器 → 技能 → 添加技能 → 上传技能」，选择 jygw-draft.zip，无需解压。已安装的用户无需重复导入。</p>
 <p class="subtle">技能负责撰稿和选图。读取网页材料、排版和保存秀米草稿需要本机排版助手。</p>
 </section>`;
}
function localOptions(fileMode){
 if(fileMode){try{wake()}catch{}}
 modal(fileMode?'在本机工作台继续':'尚未连接本机排版程序',
  '<p class="localHelp">'+(fileMode?'双击打开的 HTML 需要在本机窗口确认生成。请允许浏览器打开排版程序，启动后点击下方按钮带入所选材料。':'本期材料仍在页面上。请允许浏览器打开「力工推文工作台」并访问本机。如果浏览器阻止了连接，也可以在本机窗口继续。')+'</p>'+
  setupLinks()+
  '<div class="row dialogActions"><a class="btn" href="'+wakeLink+'">启动排版程序</a><button class="btn '+(fileMode?'solid':'')+'" id="carry">带入本机窗口</button>'+
  (fileMode?'':'<button class="btn solid" id="retry">重新连接并生成</button>')+'</div>');
 $('carry').onclick=openLocalWithInputs;
 if(!fileMode)$('retry').onclick=()=>{$('dialog').close();generate()};
}
$('send').onclick=generate;
$('connection').onclick=()=>{
 modal('生成秀米草稿',`
 <ol class="instructions">
 <li>选择栏目、版式和写稿工具，拖入材料或粘贴文字，核对前言并关闭不需要的模块。</li>
 <li>点击「生成到秀米」。若浏览器询问，请允许打开本机排版程序和访问本机。生成期间保持此页面打开。</li>
 <li>首次生成或登录过期时，在弹出的秀米官方窗口扫码或按提示登录。成功后自动继续，关闭登录窗口可取消。</li>
 <li>本次使用 ${agents[agentId]} 撰稿选图，程序按模板新建图文。秀米返回新稿编号后，点击「打开秀米新稿」核对内容和排版。</li>
 </ol>
 <p class="muted">仅创建草稿，不发布、不覆盖旧稿。活动文字、文件名和图片缩略图会由所选工具的模型服务处理，选用的图片会上传到秀米。不会自动切换工具。材料与账号不会上传到 GitHub。</p>
 ${setupLinks()}
 <p class="localHelp">请先登录所选写稿工具。${agentId==='workbuddy'?'生成时复制口令，在 WorkBuddy 桌面版新建对话并发送。请在 15 分钟内完成。':''}</p>
 <section class="installBox">
 <div class="between"><b>秀米登录</b><div class="row" id="sessionActions">
 <button class="action" id="xiumiLogin">登录或切换账号</button>
 <button class="action" id="xiumiForget">清除本机登录</button></div></div>
 <p>首次生成时自动打开登录页。排版助手独立于常用浏览器，在当前 Windows 用户下加密保存登录状态。共用电脑用完请清除。</p>
 <p id="sessionNotice" role="status" hidden></p>
 </section>
 <p class="localHelp" role="status" id="diagnosis"></p>
 <div class="row dialogActions"><a class="action" target="_blank" rel="noreferrer" href="https://github.com/BenChenEternity/jygw-post#readme">查看配置说明 ↗</a><button class="btn" id="check">检测本机连接</button></div>`);
 const check=$('check'),box=$('diagnosis');
 const login=$('xiumiLogin'),forget=$('xiumiForget'),notice=$('sessionNotice');
 const sessionTask=async action=>{
  if(busy||window.self!==window.top)return;
  if(!live&&location.origin!==publishedOrigin){
   try{wake()}catch{}
   notice.hidden=false;
   notice.innerHTML='请允许启动排版助手，然后在 <a class="action" href="'+loopback+'/" target="_blank" rel="noreferrer">本机工作台 ↗</a> 的「使用说明」中管理登录。';
   return;
  }
  if(action==='forget'&&!window.confirm('清除排版助手保存的秀米登录状态？不会删除草稿或退出常用浏览器。'))return;
  const report=text=>{notice.hidden=false;notice.textContent=text};
  busy=true;
  for(const btn of [check,login,forget,$('close')])btn.disabled=true;
  const stay=e=>e.preventDefault();
  $('dialog').addEventListener('cancel',stay);
  report('正在连接本机排版助手…');
  try{await xiumiAction(action,report)}
  catch(err){report(err.name==='TypeError'?'未能连接本机排版助手。':err.message)}
  finally{
   busy=false;
   $('dialog').removeEventListener('cancel',stay);
   for(const btn of [check,login,forget,$('close')])btn.disabled=false;
  }
 };
 login.onclick=()=>sessionTask('login');
 forget.onclick=()=>sessionTask('forget');
 check.onclick=async()=>{
  const report=text=>{box.textContent=text};
  check.disabled=login.disabled=forget.disabled=true;
  report('正在检测本机连接，不提交材料。');
  try{
   if(!live&&location.origin!==publishedOrigin){
    return report('本地 HTML 需要在生成时通过本机窗口继续。');
   }else if(!await connect(report,agentId)){
    return report('尚未连接。请在 Edge 或 Chrome 中允许打开本机程序，或运行「启动工作台.cmd」。');
   }
   report('已连接本机排版助手并检测到 '+agents[agentId]+'。首次生成时会自动打开秀米官方登录页。');
  }catch(err){report(err.message)}
  finally{check.disabled=login.disabled=forget.disabled=false}
 };
};
window.onbeforeunload=e=>{if(busy){e.preventDefault();e.returnValue=''}};
localStatus();render(false);receiveInputs();
$('refreshText').onclick=()=>syncText(true);
syncLabel('正在同步 GitHub…');
syncText();
setInterval(()=>syncText(),30000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)syncText()});
$('dialog').addEventListener('close',()=>syncText());
