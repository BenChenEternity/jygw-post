// The user supplies an example, never a schema. Save only the validated, reusable result.
function portable(t){
 if(!t.preset)return copyJson(t);
 const original=templates[t.preset],blocks=copyJson(original.blocks);
 if(original.intro)blocks.unshift(['固定','栏目引语',original.intro]);
 if(original.org)blocks.push(['固定','主办单位',original.org]);
 return {id:t.id,name:t.name,title:original.title,preface:markedRuns(original.fixedRuns.preface),
  blocks,credits:copyJson(original.credits),rules:''};
}
function downloadPack(pack,only){
 const data=copyJson(pack);
 if(only)data.columns=[{...only.column,templates:[only.edition]}];
 data.columns=data.columns.map(c=>({...c,templates:c.templates.map(portable)}));
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}));
 a.download='department.json';document.body.append(a);a.click();a.remove();
 setTimeout(()=>URL.revokeObjectURL(a.href),60000);
}
function githubSource(value){
 let u;
 try{u=new URL(value)}catch{return}
 if(u.protocol!=='https:'||u.username||u.password||u.port)return;
 const [owner,repo,...parts]=u.pathname.slice(1).split('/');
 if(u.hostname==='github.com'&&parts[0]==='blob')parts.shift();
 else if(u.hostname!=='raw.githubusercontent.com')return;
 if(parts.length<2||!parts.at(-1).endsWith('.json'))return;
 return {kind:'github',repo:owner+'/'+repo,branch:parts.shift(),path:decodeURIComponent(parts.join('/')),auto:true,editable:true};
}
const actionButton=(key,label)=>`<button class="btn" data-act="${key}">${label}</button>`;
function shell(title,content){
 const d=$('library');
 d.onclick=null;d.oncancel=null;
 d.innerHTML=`<header class="between"><h2>${esc(title)}</h2>
 <button class="close" data-act="close" aria-label="关闭">${icon('close',21)}</button></header>
 ${content}<div id="aiStatus" role="status" hidden></div>`;
 if(!d.open)d.showModal();
 return d;
}
function reportTemplate(message,fail=false){
 const el=$('aiStatus');el.hidden=false;el.className=fail?'bad':'';el.textContent=message;
}
function selectLearned(f,t){
 installFolder(f,keyOf(f,t));
 $('library').close();
 $('nav').querySelector('.active')?.scrollIntoView({block:'nearest',inline:'nearest'});
 $('panel').scrollTop=0;$('desk').scrollTop=0;
 toast('已保存并选用「'+f.pack.name+' / '+col().name+' / '+t.name+'」');
}
function variantName(name,existing){
 const names=new Set(existing.map(v=>v.name));
 let n=2,result=name;
 while(names.has(result))result=name.slice(0,24)+' '+n++;
 return result;
}
async function saveLearned(pack,target,edit){
 const c=pack.columns[0],t=c.templates[0];
 const matches=folders.filter(f=>f.pack.name.trim()===pack.name.trim()&&!f.source.kind);
 const folder=target||(matches.length===1?matches[0]:null);
 if(!folder||folder.source.kind&&!folder.source.editable){
  if(folder)pack.name=folder.pack.name.slice(0,32)+' · 本机';
  return selectLearned(await libraryCall({op:'save',pack}),t);
 }
 const updated=copyJson(folder.pack);
 const group=updated.columns.find(v=>edit?v.id===edit.column.id:v.name===c.name);
 if(edit&&!edit.edition.preset){
  const index=group.templates.findIndex(v=>v.id===edit.edition.id);
  t.id=edit.edition.id;
  t.name=variantName(t.name,group.templates.filter(v=>v.id!==t.id));
  group.templates[index]=t;
 }else if(group){
  t.name=variantName(t.name,group.templates);group.templates.push(t);
 }else updated.columns.push(c);
 const f=await libraryCall({op:'save',id:folder.id,revision:folder.revision,pack:updated});
 selectLearned(f,t);
}

function openComposer(folder=null,edit=null){
 const d=shell(edit?'用 AI 调整模板':'AI 一键出模板',`
  <div class="aiIntro">${edit?'当前版式 · '+esc(edit.column.name)+' / '+esc(edit.edition.name):
   folder?'添加到「'+esc(folder.pack.name)+'」':'给一篇范文，自动识别部门、栏目和版式。'}</div>
  <div id="exampleDrop">
   <textarea id="exampleText" aria-label="${edit?'修改要求':'范文链接或正文'}" maxlength="90000" rows="5" placeholder="${edit?'比如，把报名模块放到最后，主色改成深蓝。':'粘贴公开范文链接（每行一个）或范文正文…'}"></textarea>
   <input type="file" id="exampleFile" hidden multiple accept=".docx,.pdf,.pptx,.txt,.md,.png,.jpg,.jpeg,.webp,.gif,.bmp,.wxpic,.json">
   <div class="between"><button id="pickExample" class="action">${icon('pic')}上传范文或截图</button><small>支持拖入文件和微信图片</small></div>
   <div id="exampleList"></div>
  </div>
  ${edit?'':'<input id="exampleNote" maxlength="3000" placeholder="还可以补充一句，比如「放到学术部，保留原文配色」" aria-label="补充说明（选填）">'}
  <p class="privacy">${edit?.edition.preset?'专用版式将保留原版，并新增可调整的通用副本。':edit?'会更新本机模板，旧版可在版本历史恢复。':'AI 根据范文生成版式。也可直接粘贴正文或截图。模板仅保存到本机。'}</p>
  <div class="between aiBottom"><small id="templateAgent">${esc(agents[agentId])}</small>
   <button class="btn solid" id="makeTemplate">${icon('sparkle')}${edit?'应用修改':'一键生成模板'}</button></div>`);
 const field=$('exampleText'),drop=$('exampleDrop'),button=$('makeTemplate');
 const originalButton=button.innerHTML;
 let files=[],clipboard='',task=null;
 function showFiles(){
  if(!d.open||!field.isConnected)return;
  button.disabled=files.some(f=>f.loading);
  $('exampleList').innerHTML=files.map((f,i)=>`<button data-remove="${i}" title="移除">${f.preview?'<img alt="" src="'+f.preview+'">':''}${esc(f.name)}${f.loading?' · 解码中…':''} ×</button>`).join('');
 }
 function attach(incoming){
  attachFiles(files,incoming,{example:true,refresh:showFiles,report:message=>{
   if(d.open&&field.isConnected)reportTemplate(message,true);
  }});
 }
 d.addEventListener('close',()=>clearFiles(files),{once:true});
 $('exampleList').onclick=e=>{
  const b=e.target.closest('button');if(b){removeFile(files,+b.dataset.remove);showFiles()}
 };
 $('pickExample').onclick=()=>$('exampleFile').click();
 $('exampleFile').onchange=e=>{attach([...e.target.files]);e.target.value=''};
 for(const name of ['dragover','dragleave','drop'])drop.addEventListener(name,e=>{
  if(name==='drop'&&!e.dataTransfer.files.length)return;
  e.preventDefault();drop.classList.toggle('hover',name==='dragover');
  if(name==='drop')attach([...e.dataTransfer.files]);
 });
 field.oninput=()=>{clipboard=''};
 field.onpaste=e=>{
  const data=e.clipboardData,plain=data.getData('text/plain'),rich=data.getData('text/html');
  if(!plain&&data.files.length){e.preventDefault();attach([...data.files]);return}
  if(!edit&&rich&&plain&&rich.length<=2000000&&field.selectionEnd-field.selectionStart===field.value.length){
   e.preventDefault();field.value=plain;clipboard=rich;
  }
 };
 async function stop(){
  if(!task)return d.close();
  if(task.saving)return;
  task.controller.abort();button.disabled=true;
  if(task.id)await callHost('cancel',{target:task.id}).catch(e=>reportTemplate(e.message,true));
 }
 d.querySelector('.close').onclick=stop;
 d.oncancel=e=>{if(task){e.preventDefault();stop()}};
 function saving(){
  task.saving=true;button.disabled=true;button.textContent='正在保存…';
 }
 button.onclick=async()=>{
  if(task)return stop();
  const value=field.value.trim(),note=$('exampleNote')?.value.trim()||'';
  if(!value&&!files.length&&!note){field.focus();return reportTemplate(edit?'请说说要怎么改。':'请粘贴链接、正文或上传范文。',true)}
  task={controller:new AbortController()};
  const signal=task.controller.signal;
  drop.inert=true;if($('exampleNote'))$('exampleNote').disabled=true;
  busy=true;button.textContent='取消生成';
  try{
   const source=githubSource(value);
   if(!edit&&(source||files.some(f=>/\.json$/i.test(f.name)))){
    saving();
    if(files.length>1)throw Error('一次只能导入一个共享模板包。');
    const f=await libraryCall(source?{op:'link',source}:{op:'import',raw:decodeText(await files[0].arrayBuffer())});
    return selectLearned(f,f.pack.columns[0].templates[0]);
   }
   const agent=agentId;
   reportTemplate('正在准备 '+agents[agent]+'…');
   await checkWriter(agent);
   signal.throwIfAborted();
   $('templateAgent').textContent=agents[agent];
   const previous=edit?{department:folder.pack.name,column:edit.column.name,description:edit.column.desc,
    color:edit.column.color,icon:edit.column.icon,...portable(edit.edition)}:null;
   const body={agent,previous,department:folder?.pack.name||'',sample:edit?'':value,
    instruction:edit?value:note,html:clipboard,files:await Promise.all(files.map(f=>readFile(f,signal)))};
   signal.throwIfAborted();
   const result=await callHost('makeTemplate',body,e=>{
    if(signal.aborted)return;
    reportTemplate(e.message,!!e.desktop&&!e.desktop.copied);
    if(!e.desktop)return;
    const box=$('aiStatus');
    showInstruction(box,e.desktop,async event=>{
     const retry=event.currentTarget;
     retry.disabled=true;retry.textContent='正在重新复制…';
     try{
      const result=await callHost('recopyTemplate',{target:task.id});
      if(!result.queued&&retry.isConnected)retry.textContent='任务已结束';
     }catch(err){
      retry.disabled=false;retry.textContent='重新复制并打开 WorkBuddy';
      toast(err.message);
     }
    });
    box.scrollIntoView({block:'nearest'});
   },task);
   if(result.cancelled||signal.aborted){reportTemplate('已取消，范文保留在这里。');return}
   saving();await saveLearned(result.pack,folder,edit);
  }catch(e){
   reportTemplate(signal.aborted?'已取消，范文保留在这里。':e.message,!signal.aborted);
  }finally{
   $('aiStatus')?.querySelector('.desktopJob')?.remove();
   task=null;busy=false;button.innerHTML=originalButton;button.disabled=false;drop.inert=false;
   if($('exampleNote'))$('exampleNote').disabled=false;
   controls();
  }
 };
 field.focus();
}

function openLibrary(folder){
 const info=directory.get(current),active=info.folder===folder;
 const d=shell(folder.pack.name,`<div class="between aiBottom">
  <span class="muted">${sourceName(folder)} · ${folder.pack.columns.length} 个栏目</span>
  ${actionButton('add','＋ 用范文新增模板')}</div>
  ${active?`<div class="activeEdition"><b>${esc(info.column.name)} · ${esc(info.edition.name)}</b><div class="row">
    ${actionButton('edit','AI 调整模板')}${actionButton('exportOne','导出模板')}
    ${!info.edition.preset&&!folder.source.kind?actionButton('remove','移除模板'):''}</div></div>`:''}
  <details><summary>版本历史</summary>${folder.history.map((r,i)=>`<div class="record between"><span>${r.stamp} · ${r.revision.slice(0,8)}</span>
   ${i?`<button class="action" data-act="rollback" data-index="${r.seq}">恢复</button>`:'当前版本'}</div>`).join('')}
   ${folder.id==='employment'?actionButton('reset','恢复内置目录'):''}</details>
  <details ${folder.available?'open':''}><summary>共享与同步${folder.available?' · 发现新版':''}</summary>
  <p class="privacy">可直接在 AI 出模板窗口粘贴 GitHub 模板 JSON 链接或拖入模板包。专用版式导出为通用版本。</p>
  <div class="row">${actionButton('export','导出部门包')}${actionButton('local','关联本地模板目录')}
   ${folder.source.kind?actionButton('sync','同步最新版本'):''}</div></details>
  <div class="between aiBottom"><div class="row">${folders[0]!==folder?actionButton('up','上移'):''}${folders.at(-1)!==folder?actionButton('down','下移'):''}</div>
   ${folders.length>1?'<button class="subtle" data-act="delete">移除文件夹</button>':''}</div>`);
 d.oncancel=null;
 d.onclick=async e=>{
  const b=e.target.closest('[data-act]');if(!b)return;
  const {act,index}=b.dataset;
  if(act==='close')return d.close();
  if(act==='add'||act==='edit'){d.onclick=null;return openComposer(folder,act==='edit'?info:null)}
  if(act==='export'||act==='exportOne')return downloadPack(folder.pack,act==='exportOne'?info:null);
  try{
   const request={op:act,id:folder.id,revision:folder.revision};
   if(act==='local'){
    const path=await chooseDirectory();if(!path)return;
    const added=await libraryCall({op:'link',source:{kind:'local',path,auto:true,editable:true}});
    return selectLearned(added,added.pack.columns[0].templates[0]);
   }
   if(act==='up'||act==='down'){request.op='move';request.step=act==='up'?-1:1}
   else{
    if(inUse(folder))throw Error('请先结束该部门的稿件并清空本期材料，再更换模板。');
    if(!confirm(({delete:'从本机移除该文件夹和版本历史？',remove:'从本机移除当前模板？',sync:'用共享配置覆盖本机版本？'})[act]||'恢复此版本并替换当前配置？'))return;
    if(act==='rollback')request.seq=Number(index);
    if(act==='remove'){
     const pack=copyJson(folder.pack);
     const group=pack.columns.find(c=>c.id===info.column.id);
     group.templates=group.templates.filter(t=>t.id!==info.edition.id);
     pack.columns=pack.columns.filter(c=>c.templates.length);
     if(!pack.columns.length)throw Error('这是最后一套模板，可直接移除该文件夹。');
     request.op='save';request.pack=pack;
    }
   }
   d.inert=true;
   const result=await libraryCall(request);
   if(result.order){
    folders=result.order.map(id=>folders.find(f=>f.id===id));rebuildDirectory();render(false);
   }else installFolder(result);
   d.close();
  }catch(err){reportTemplate(err.message,true)}
  finally{d.inert=false}
 };
}
