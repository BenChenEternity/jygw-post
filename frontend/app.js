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
 t.blocks.forEach((b,i)=>rows.push([...b,'block'+i]));
 if(t.org)rows.push(['固定','主办单位',t.org,'org']);
 if(t.type==='回顾')rows.push(['固定','结束标记','END','end']);
 if(t.tail)rows.push(['固定','尾图',t.tail===tower?'博雅塔水彩插画':'校门分隔线','tail']);
 rows.push(['核对','署名',t.credit||(t.type==='回顾'?'文字、摄影、编辑、审核':'文字、编辑、审核'),'credit']);
 return rows;
}
function paperRows(rows){
 return rows.map(([kind,title,desc,id])=>{
  if(id==='tail')return img(tpl().tail,'尾图','id="tail"');
  if(id==='end')return '<div class="end" id="end">END</div>';
  if(id==='credit')return '<div class="credit" id="credit">'+desc.split('、').map(t=>esc(t)+'  |  '+esc(tpl().credits?.[t]||'从材料提取')).join('<br>')+'</div>';
  if(kind==='固定')return '<div id="'+id+'" class="poem">'+showRuns(tpl().fixedRuns[id==='org'||id==='intro'?id:'closing'])+'</div>';
  return '<section class="slot" id="'+id+'">'+icon(kind==='选图'?'pic':kind==='写稿'?'edit':'paper',15)+esc(title)+'<p>'+esc(desc)+'</p></section>';
 }).join('');
}
function render(reset=true){
 const c=col(),t=tpl(),tabs=Object.keys(templates).filter(k=>k.startsWith(c.key));
 const hasTheme=c.theme&&!t.noTheme;
 const rows=buildRows(t),intro=rows.filter(r=>r[3]==='intro'),rest=rows.filter(r=>r[3]!=='intro');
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
const token='__SERVICE_TOKEN__', live=location.origin==='http://127.0.0.1:51871'&&token.length>30;
const states={};let busy=false,syncing=false,revision=bundledRevision;
const state=()=>states[current]??={files:[],notes:'',disabled:new Set(),draft:null,pics:{},status:'',link:'',ok:false,error:false};
const picture=f=>/\.(jpe?g|png|gif|webp|bmp)$/i.test(f.name);
const activeRows=()=>buildRows(tpl()).filter(r=>r[0]!=='固定'&&!state().disabled.has(r[3]));
const ids=()=>activeRows().map(r=>r[3]==='credit'?'credit':r[3].replace('block','b'));
function localStatus(){
 $('local').innerHTML=icon('shield',16)+(live?'本机工作台':'在浏览器内打包');
 $('localHint').textContent=live?'支持本机直连和任务包':'只生成草稿，不发布';
}
function localText(){return schedule[current]?.active||''}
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
function prefaceView(heading,html){
 const title=current==='yl2'?'#ac0c0c':inkColors[current];
 return '<section id="preface"><div class="cap" style="color:'+title+'">'+esc(heading)+'</div><div class="prose" style="color:'+(['qc2','yl2'].includes(current)?'#6b6b6b':'#3e3e3e')+'">'+html.split('\n').map(q=>'<p>'+q+'</p>').join('')+'</div></section>';
}
function clearTransfer(s){
 if(s.pack)URL.revokeObjectURL(s.pack.url);
 s.pack=null;
 $('transferInfo').hidden=true;
}
function markChange(){const s=state();clearTransfer(s);s.draft=null;s.pics={};s.error=false;s.status='';s.ok=false}
function applySettings(){
 const s=state();
 $('notes').value=s.notes;
 $('send').disabled=busy;
 $('send').innerHTML=busy?'正在处理…':icon('save',16)+'生成任务包';
 $('direct').hidden=!live;
 $('direct').disabled=busy;
 $('transferInfo').hidden=!s.pack;
 if(s.pack){
  $('transferInfo').innerHTML='<span>'+esc(s.pack.name)+'</span><button class="action" id="reopen">继续交给 AI '+icon('arrow',15)+'</button>';
  $('reopen').onclick=()=>handoff(s.pack);
 }
 $('clear').hidden=!s.files.length&&!s.notes;
 $('fileList').innerHTML=s.files.map((file,i)=>'<div class="fileline row">'+(picture(file)?'<img alt="" src="'+file.preview+'">':icon('paper',17))+'<span title="'+esc(file.name)+'">'+esc(file.name)+'</span><small>'+Math.max(.01,file.size/1048576).toFixed(2)+' MB</small><button aria-label="移除材料 '+esc(file.name)+'" data-remove-file="'+i+'">'+icon('close',15)+'</button></div>').join('');
 $('fileSum').textContent=s.files.length?'已选 '+s.files.length+' 个文件，共 '+(s.files.reduce((a,b)=>a+b.size,0)/1048576).toFixed(1)+' MB':'';
 statusView();
}
function statusView(){
 const s=state(),box=$('status');
 box.className='job '+(s.error?'fail':s.ok?'ok':'');
 box.hidden=!s.status&&!s.link;
 box.innerHTML='<div role="status">'+(busy?'<i class="spin"></i>':'')+esc(s.status)+'</div>'+
 (s.link?'<a class="action" target="_blank" rel="noreferrer" href="'+esc(s.link)+'">'+(s.ok?'打开秀米新稿':s.error?'查看已保存的稿件':'查看最近一次保存的稿件')+icon('link',15)+'</a>':'')+
 (s.draft?.notices?.length?'<details open><summary>有 '+s.draft.notices.length+' 项需要核对</summary>'+s.draft.notices.map(m=>'<div>'+esc(m)+'</div>').join('')+'</details>':'');
}
function addFiles(files){
 if(busy)return;
 const s=state();let problems=[];
 for(const f of files){
  if(!materialExt.test(f.name)){problems.push('暂不支持 '+f.name);continue}
  if(f.size>40*1048576||s.files.length>=100||s.files.reduce((a,x)=>a+x.size,0)+f.size>120*1048576){problems.push('单个文件限 40 MB，合计限 120 MB、100 个文件。');continue}
  if(s.files.find(x=>x.size===f.size&&x.name===f.name&&x.lastModified===f.lastModified))continue;
  if(picture(f))f.preview=URL.createObjectURL(f);s.files.push(f);
 }
 markChange();applySettings();updatePaper();
 if(problems.length)toast(problems[0]);
}
function updatePaper(){
 const t=tpl(),c=col(),s=state();
 $('previewLabel').innerHTML=icon('phone')+(s.draft?'稿件预览':'版式预览')+'<small class="subtle">· '+c.name+' '+t.type+'</small>';
 if(s.draft){
  $('paper').innerHTML='<h2 style="margin:0 0 14px">'+esc(s.draft.title)+'</h2>'+s.draft.flow.map(o=>{
   if(o.kind==='image')return '<img style="margin:12px 0" alt="配图" src="'+(assets[o.ref]||s.pics[o.ref])+'">';
   if(o.kind==='preface')return prefaceView(o.title,showRuns(o.runs));
   if(o.kind==='list')return '<ol>'+o.items.map(i=>'<li>'+showRuns(i.runs)+(i.links.length?' <span style="color:#3369a3">点此前往</span>':'')+'</li>').join('')+'</ol>';
   if(o.kind==='heading'||o.kind==='sub')return '<div class="cap" style="font-weight:700;color:'+inkColors[current]+'">'+esc(o.text)+'</div>';
   return '<div class="'+({caption:'caption',credit:'credit',poem:'poem',end:'end'}[o.kind]||'prose')+'">'+(o.runs?showRuns(o.runs):esc(o.text))+'</div>';
  }).join('');return;
 }
 const rows=buildRows(t).filter(r=>!s.disabled.has(r[3]));
 const intro=rows.filter(r=>r[3]==='intro'),rest=rows.filter(r=>r[3]!=='intro');
 $('paper').innerHTML=img(brand,'学院统一头图','id="head"')+(c.theme&&!t.noTheme?img(c.theme,c.name+'主题图','class="topic" id="theme"'):'')+paperRows(intro)+
 (t.text?prefaceView(label(),prefaceHTML()):'')+paperRows(rest);
}
function controls(){
 const t=tpl(),s=state(),rows=buildRows(t);
 let all=rows.filter(r=>r[0]!=='固定');
 $('modules').innerHTML=titleLine('内容模块','<span class="subtle">已启用 '+activeRows().length+' / '+all.length+'</span>')+
 '<p class="subtle" style="margin:4px 0 6px">关闭的模块不会交给 AI 撰写，也不会出现在新稿中。</p>'+
 rows.map(([kind,title,desc,id])=>{
 const off=s.disabled.has(id),fixed=kind==='固定';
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
 const s=state();
 if(!live)return;
 if(!s.files.length&&!s.notes.trim())return toast('请先选择文件或填写活动材料');
 if(!ids().some(id=>id!=='credit'))return toast('请启用至少一个正文模块');
 if(s.ok){modal('已生成过这篇稿件','<p style="margin:14px 0">再次生成将创建另一篇秀米新稿。</p><div class="row dialogActions"><a href="'+esc(s.link)+'" class="btn" rel="noreferrer" target="_blank">打开原稿</a><button class="btn solid" id="again">再建一篇</button></div>');$('again').onclick=()=>{$('dialog').close();s.ok=false;generate()};return}
 busy=true;s.status='正在整理上传材料…';s.error=false;s.link='';s.ok=false;
 $('direct').disabled=true;$('send').disabled=true;$('direct').textContent='正在生成…';$('editable').inert=true;$('nav').inert=true;$('heading').inert=true;
 statusView();$('panel').scrollTop=0;
 try{
  const body={template:current,enabled:ids(),notes:s.notes,files:await Promise.all(s.files.map(readFile))};
  if(localText()&&tpl().text)body.preface=localText();
  const r=await fetch('/generate',{method:'POST',headers:{'Content-Type':'application/json','X-Local-Token':token},body:JSON.stringify(body)});
  if(!r.ok)throw Error(r.status===403?'连接已过期。请从启动窗口重新打开网页。':'本地服务拒绝了请求，请检查材料大小。');
  const reader=r.body.pipeThrough(new TextDecoderStream()).getReader();let pending='';
  for(;;){
   const {value,done}=await reader.read();if(done)break;
   const chunks=(pending+value).split('\n');pending=chunks.pop();
   for(const line of chunks){
    if(!line)continue;
    const e=JSON.parse(line);
    if(e.config)applyConfig(e.config);
    if(e.plan){s.draft=e.plan;s.pics=e.previews;updatePaper();$('desk').scrollTop=0}
    if(e.saved&&/^https:\/\/xiumi\.us\/studio\/v5#\/paper\/for\/\d+\/cube\/0$/.test(e.saved))s.link=e.saved;
    s.status=e.message;s.error=!!e.error;s.ok=!!e.verified;statusView();
   }
  }
  if(!s.ok&&!s.error)throw Error('连接提前结束，请先到「我的秀米」核对是否已保存。');
 }catch(err){s.status=err.name==='TypeError'?'本机服务连接中断，请检查启动窗口。若已进入保存阶段，请先核对「我的秀米」。':err.message;s.error=true}
 finally{busy=false;$('direct').textContent='本机直连';$('editable').inert=false;$('nav').inert=false;$('heading').inert=false;controls()}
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
function handoff(pack){
 modal('任务包已生成',`
  <div class="between package"><div><strong>${esc(pack.title)}</strong><p class="subtle">${esc(pack.name)} · ${pack.size} MB</p></div>
   <a class="action" id="download" download="${pack.name}" href="${pack.url}">${icon('save',15)}下载 ZIP</a></div>
  <p class="muted">${pack.warning?esc(pack.warning)+'。':''}请确认 ZIP 已下载。它包含本期材料，请只交给可信的 Agent。</p>
  <div class="agents segments"><button id="codex" aria-pressed="true">Codex</button><button id="buddy" aria-pressed="false">WorkBuddy</button></div>
  <p id="next"></p>
  <details id="manual"><summary>查看写稿指令</summary><textarea readonly rows="5" aria-label="写稿指令" id="prompt">${esc(pack.prompt)}</textarea></details>
  <p class="muted" id="copyResult" role="status"></p>
  <div class="row dialogActions"><button class="btn" id="copy">复制指令</button>
   <a class="btn solid" href="${esc(pack.href)}" id="openCodex">打开 Codex ${icon('link',15)}</a></div>
 `);
 function select(codex){
  $('codex').setAttribute('aria-pressed',String(codex));
  $('buddy').setAttribute('aria-pressed',String(!codex));
  $('next').textContent=codex?'打开 Codex 后核对预填指令，确认发送。若没有唤起，请手动复制指令。若找不到文件，请附上刚下载的 ZIP。':'复制指令，打开 WorkBuddy 新对话，粘贴指令并附上刚下载的 ZIP，核对后发送。';
  $('openCodex').hidden=!codex;
  $('copy').classList.toggle('solid',!codex);
  $('copyResult').textContent='';
 }
 $('codex').onclick=()=>select(true);
 $('buddy').onclick=()=>select(false);
 $('copy').onclick=async()=>{
  const result=$('copyResult'),manual=$('manual'),field=$('prompt');
  try{await navigator.clipboard.writeText(pack.prompt);result.textContent='已复制，请在 Agent 中粘贴并确认发送。'}
  catch{manual.open=true;field.focus();field.select();result.textContent='已选中指令，请手动复制。'}
 };
 select(true);
}
async function createTransfer(){
 if(busy)return;
 const s=state();
 if(!s.files.length&&!s.notes.trim()){toast('请先选择文件或填写活动材料');$('notes').focus();return}
 if(!ids().some(id=>id!=='credit'))return toast('请启用至少一个正文模块');
 busy=true;
 for(const id of ['editable','nav','heading','connection'])$(id).inert=true;
 applySettings();syncLabel('正在核对 GitHub 文案和规则…');
 try{
  const config=await getShared();
  applyConfig(config);
  $('send').textContent='正在打包…';
  const {name,blob,prompt,href}=await buildTask(current,ids(),s.files,s.notes,localText(),revision);
  clearTransfer(s);
  s.pack={name,prompt,href,url:URL.createObjectURL(blob),size:(blob.size/1048576).toFixed(1),
    title:col().name+' · '+tpl().type,warning:config.error?config.error+'，已使用'+config.source+'版本':''};
  handoff(s.pack);
  $('download').click();
 }catch(err){toast(err.name==='Error'?err.message:'无法读取材料，请重新选择文件后重试')}
 finally{
  busy=false;
  for(const id of ['editable','nav','heading','connection'])$(id).inert=false;
  controls();
 }
}
$('send').onclick=createTransfer;
$('direct').onclick=generate;
$('connection').onclick=()=>modal('用自己的 AI 生成秀米草稿',`
 <ol class="instructions">
 <li>选择栏目和版式，加入材料，核对前言并关闭不需要的模块。</li>
 <li>点击「生成任务包」。把下载的 ZIP 和指令交给 Codex 或 WorkBuddy，在应用中确认发送，使用自己的账号和额度。</li>
 <li>授权 Agent 操作已登录秀米的浏览器。保存后在对话中打开新稿链接。没有操作权限时，先取得成稿和配图清单。</li>
 </ol>
 <p class="muted">网页只从 GitHub 读取公开配置和写作规则。材料在浏览器内打包，刷新后清空，已下载的 ZIP 会保留。发送给 Agent 后，材料可能由其模型服务处理。只创建秀米草稿，不发布。</p>
 ${live?'<p class="localHelp">已配置本机 Codex CLI 和秀米账号时，也可用「本机直连」直接写入新稿。文字和图片缩略图由本机配置的模型服务处理，选用的图片会上传到秀米。</p>':''}`);
window.onbeforeunload=e=>{if(busy){e.preventDefault();e.returnValue=''}};
localStatus();render(false);
$('refreshText').onclick=()=>syncText(true);
syncLabel('正在同步 GitHub…');
syncText();
setInterval(()=>syncText(),30000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)syncText()});
$('dialog').addEventListener('close',()=>syncText());
