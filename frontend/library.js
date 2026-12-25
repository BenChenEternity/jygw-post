// A folder has a stable local ID, independent of names or IDs in any other repository.
let folders=[{id:'employment',pack:employmentPack,source:{},history:[]}];
const directory=new Map(),folded=new Set();
const keyOf=(f,t)=>t.preset||`x.${f.id}.${t.id}`;
const libraryCall=body=>callHost('library',body);
const sourceName=f=>({local:'本地目录',github:'GitHub'}[f.source.kind]||'本机');
function rebuildDirectory(){
 for(const key of directory.keys())if(key.startsWith('x.')){delete templates[key];delete inkColors[key]}
 directory.clear();
 for(const folder of folders)for(const column of folder.pack.columns)for(const edition of column.templates){
  const key=keyOf(folder,edition);
  directory.set(key,{folder,column,edition});
  if(edition.preset)continue;
  const color=edition.color||column.color;
  const runs=markedParts(edition.preface||'',color);
  templates[key]={...edition,flexible:true,type:edition.name,note:'前言',text:plainRuns(runs),fixedRuns:{preface:runs}};
  inkColors[key]=color;
 }
 if(!directory.has(current))current=directory.keys().next().value;
}
function markedParts(value,color){
 const runs=[];
 for(const str of value.split(/(\*\*[^*\n]+\*\*)/g)){
  if(str.startsWith('**')&&str.endsWith('**')&&str.length>4)runs.push({text:str.slice(2,-2),style:'font-weight:700;color:'+color+';'});
  else runs.push({text:str});
 }
 return runs;
}
function samplePage(pack,c,t,disabled=new Set(),override=''){
 const color=t.color||c.color,kind=t.heading||'bar';
 const area=id=>`id="${id}"`;
 const text=s=>showRuns(markedParts(s||'',color)).replaceAll('\n','<br>');
 const picture=(id,width)=>pack[id]?`<section ${area(id)} style="text-align:center"><img src="${esc(pack[id])}" style="width:${width}%" alt="${id}"></section>`:'';
 const fixed=(id,s)=>s?`<section ${area(id)} style="color:${color};text-align:center">${text(s)}</section>`:'';
 const heading=kind==='bar'?`border-left:4px solid ${color};padding-left:10px;`:'';
 return `<div class="packPage" style="font-size:${t.fontSize||16}px;text-align:${t.align||'justify'}">
 ${picture('logo',34)}${picture('banner',100)}
 ${t.preface?`<section ${area('preface')}>${text(override||t.preface)}</section>`:''}
 ${t.blocks.map(([role,name,desc],i)=>{
  const id='block'+i;
  if(role==='固定')return fixed(id,desc);
  if(disabled.has(id))return '';
  return `<section ${area(id)}>${kind==='none'?'':`<h3 style="${heading}color:${color};text-align:${kind==='center'?'center':'left'}">${esc(name)}</h3>`}
   ${role==='选图'?`<div class="photoSlot">${icon('pic')} ${esc(desc||name)}</div>`:esc(desc||name).replaceAll('\n','<br>')}</section>`;
 }).join('')}
 ${fixed('signature',pack.signature)}${picture('qr',40)}
 <section ${area('credit')} class="byline">${Object.keys(t.credits).map(r=>esc(r)+'　|　　　').join('<br>')}</section></div>`;
}

function renderDirectory(){
 const {column,edition}=directory.get(current);
 $('nav').innerHTML=folders.map(f=>`<div class="folderLine">
  <button data-fold="${f.id}" aria-expanded="${!folded.has(f.id)}">${icon('arrow',13)}${icon('folder',18)}<b>${esc(f.pack.name)}</b>${f.available?'<small class="updateBadge">新版</small>':''}</button>
  <button data-manage="${f.id}" title="管理文件夹与模板" aria-label="管理${esc(f.pack.name)}">···</button></div>`+
  (folded.has(f.id)?'':f.pack.columns.map(c=>{
   const target=column===c?edition:c.templates.find(t=>t.name===edition.name)||c.templates[0];
   return `<button class="nav ${column===c?'active':''}" data-go="${keyOf(f,target)}" aria-pressed="${column===c}" style="--tint:${target.color||c.color}">
    ${icon(target.icon||c.icon,20)}<div><strong>${esc(c.name)}</strong><span>${esc(c.desc)}</span></div></button>`;
  }).join(''))).join('');
}
function showSync(){
 if(!tpl().flexible){syncLabel('共享文案');return}
 const f=directory.get(current).folder;
 syncLabel(sourceName(f)+(f.modified?' · 本机定制':'')+(f.error?' · '+f.error:f.available?' · 有新版本':''),f.error?'warn':'ok');
 $('syncState').title=f.error||f.revision;
}
function installFolder(f,selectKey){
 const i=folders.findIndex(v=>v.id===f.id);
 if(i!==-1&&folders[i].revision!==f.revision){
  const old=folders[i].pack;
  const sameBrand=['rules','signature','qr','banner','logo','name'].every(k=>old[k]===f.pack[k]);
  for(const [key,item] of directory){
   const s=states[key];
   if(item.folder.id!==f.id||!s)continue;
   const c=f.pack.columns.find(col=>col.id===item.column.id);
   const t=c?.templates.find(v=>keyOf(f,v)===key);
   if(sameBrand&&c&&c.color===item.column.color&&c.name===item.column.name&&JSON.stringify(t)===JSON.stringify(item.edition)){
    // Appending a sibling template must not make the current article stale.
    if(s.inputs?.revision===folders[i].revision)s.inputs.revision=f.revision;
   }else s.disabled.clear();
  }
 }
 if(i===-1)folders.push(f);else folders[i]=f;
 if(selectKey){current=selectKey;folded.delete(f.id)}
 rebuildDirectory();
 render(false);
}
function inUse(f){
 return [...directory].some(([k,item])=>{
  const s=states[k];
  return item.folder.id===f.id&&s&&(s.key||s.notes||s.supplement||s.files.length||s.checking);
 });
}
let scanning=false;
async function autoSync(){
 if(scanning||busy||document.hidden||$('library').open)return;
 scanning=true;
 try{
  for(const f of folders.slice()){
   if(!f.source.auto||f.modified||inUse(f)||busy||$('library').open||$('dialog').open)continue;
   try{
    const fresh=await libraryCall({op:'check',id:f.id});
    if(folders.includes(f)){
     f.available=fresh.revision!==f.revision;
     delete f.error;
     renderDirectory();
    }
   }catch(e){f.error='离线缓存 · '+e.message}
   if(directory.get(current).folder.id===f.id)showSync();
  }
 }finally{scanning=false}
}
function initLibrary(){
 rebuildDirectory();
 $('addFolder').innerHTML=icon('sparkle',18)+'AI 出模板';
 $('addFolder').onclick=()=>{if(!busy)openComposer()};
 $('nav').addEventListener('click',e=>{
  if(busy)return;
  const b=e.target.closest('button');if(!b)return;
  const {fold,manage}=b.dataset;
  if(fold){folded.has(fold)?folded.delete(fold):folded.add(fold);renderDirectory()}
  if(manage)openLibrary(folders.find(f=>f.id===manage));
 });
 libraryCall({op:'list'}).then(result=>{
  if(!result.folders?.length)return;
  folders=result.folders;rebuildDirectory();render(false);autoSync();
 }).catch(e=>toast('读取部门库失败，'+e.message));
 setInterval(autoSync,300000);
}
