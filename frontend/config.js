// Validate shared GitHub text without uploading any material.
const copyJson = value => JSON.parse(JSON.stringify(value));
const originalTemplates = copyJson(templates);
const usesSharedText = t => !t.flexible && t.type==='回顾';
const cacheName = 'jygw.shared.v1.' + projectRepo + '.' + projectBranch;
const decodeText = bytes => new TextDecoder('utf-8',{fatal:true}).decode(bytes);

function requireValid(ok, message='共享文案格式有误') {
  if (!ok) throw Error(message);
}
function inlineRuns(text,color){
  const matches = text.matchAll(/\*\*([^*\n]+)\*\*/g);
  const runs=[];
  let pos=0;
  for(const m of matches){
    if(pos<m.index)runs.push({text:text.slice(pos,m.index)});
    runs.push({text:m[1],style:'font-weight:700;color:'+color+';'});
    pos=m.index+m[0].length;
  }
  if(pos<text.length)runs.push({text:text.slice(pos)});
  requireValid(!runs.some(r=>r.text.includes('**')));
  return runs;
}
const markedRuns = runs => runs.map(r=>r.style?'**'+r.text+'**':r.text).join('');
const plainRuns = runs => runs.map(r=>r.text).join('');
function compileFixed(data){
  const editions=copyJson(originalTemplates);
  const line=(s,max)=>typeof s==='string'&&s.length<=max&&!/[\x00-\x1f]/.test(s);
  const roles=value=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length<=20&&
    Object.entries(value).every(([r,n])=>/^[\p{L}\p{N}_· -]{1,16}$/u.test(r)&&r.trim()===r&&line(n,140));
  requireValid(data?.格式版本===1&&roles(data.通用署名)&&Object.keys(data.版式).length===Object.keys(editions).length);
  for(const [key,t] of Object.entries(editions)){
    const column=columns.find(c=>key.startsWith(c.key));
    const item=data.版式[column.name+(key==='pt1'?'':t.type)];
    requireValid(item&&roles(item.署名));
    const block=(field,role)=>{
      const lines=item[field];
      requireValid(Array.isArray(lines)&&lines.length<=250&&lines.every(v=>line(v,6000)));
      const content=lines.map(s=>s.trim()).join('\n');
      requireValid(content.length<=6000&&(content.trim()||(key==='pt1'&&!lines.length)));
      if(markedRuns(t.fixedRuns[role])!==content)t.fixedRuns[role]=inlineRuns(content,inkColors[key]);
      return plainRuns(t.fixedRuns[role]);
    };
    if(usesSharedText(t)){
      const previous=t.text;
      t.text=block(t.note,'preface');
      if(t.text!==previous)delete t.warning;
    }
    if(t.intro)t.intro=block('栏目引语','intro');
    for(const b of t.blocks)if(b[0]==='固定')b[2]=block(b[1],'closing');
    if(t.org){
      requireValid(line(item.主办单位,240)&&item.主办单位.trim());
      t.org=item.主办单位.trim();
      t.fixedRuns.org=[t.fixedRuns.org[0],{text:'\n'+t.org}];
    }
    const order=item.署名顺序, all={...data.通用署名,...item.署名};
    requireValid(Array.isArray(order)&&order.length&&order.length<=20&&new Set(order).size===order.length&&
      order.every(k=>typeof k==='string'&&Object.hasOwn(all,k))&&Object.keys(item.署名).every(k=>order.includes(k)));
    t.credits=Object.fromEntries(order.map(k=>[k,all[k].trim()]));
    t.credit=order.join('、');
  }
  return editions;
}
async function sharedBytes(file,limit,signal){
  const path='config/'+file;
  const urls=['https://raw.githubusercontent.com/'+projectRepo+'/'+projectBranch+'/'+path+'?t='+Date.now(),
              'https://api.github.com/repos/'+projectRepo+'/contents/'+path+'?ref='+projectBranch];
  for(const url of urls){
    signal?.throwIfAborted();
    try{
      const timeout=AbortSignal.timeout(4500);
      const res=await fetch(url,{credentials:'omit',cache:'no-store',referrerPolicy:'no-referrer',
        signal:signal&&AbortSignal.any?AbortSignal.any([signal,timeout]):timeout,headers:{Accept:'application/vnd.github.raw+json'}});
      if(!res.ok||Number(res.headers.get('Content-Length'))>limit)continue;
      const bytes=await res.arrayBuffer();
      if(bytes.byteLength&&bytes.byteLength<=limit)return bytes;
    }catch{}
  }
  throw Error('GitHub 连接失败');
}
function validateRules(guide){
  requireValid(typeof guide==='string'&&guide.trim()&&!guide.includes('\0')&&!guide.trim().startsWith('<'));
  return guide;
}
// Writing instructions are independent of the review-only shared preface.
async function getWritingRules(signal){
  try{
    const guide=validateRules(decodeText(await sharedBytes('writing-rules.md',32768,signal)));
    try{localStorage.setItem(cacheName+'.rules',guide)}catch{}
    return guide;
  }catch{
    signal?.throwIfAborted();
    try{
      return validateRules(localStorage.getItem(cacheName+'.rules')||JSON.parse(localStorage.getItem(cacheName))?.guide);
    }catch{return defaultRules}
  }
}
async function getShared(signal){
  try{
    const raw=await sharedBytes('fixed-text.json',192*1024,signal);
    const data=JSON.parse(decodeText(raw)), compiled=compileFixed(data);
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),b=>b.toString(16).padStart(2,'0')).join('').slice(0,12);
    signal?.throwIfAborted();
    try{
      localStorage.setItem(cacheName,JSON.stringify({data,hash}));
    }catch{}
    return {templates:compiled,revision:hash,source:'GitHub',checked:new Date().toTimeString().slice(0,8)};
  }catch(err){
    signal?.throwIfAborted();
    const error=err.message==='GitHub 连接失败'?err.message:'共享文案格式有误';
    try{
      const {data,hash}=JSON.parse(localStorage.getItem(cacheName));
      requireValid(/^[a-f0-9]{12}$/.test(hash));
      return {templates:compileFixed(data),revision:hash,source:'缓存',error};
    }catch{return {templates:originalTemplates,revision:bundledRevision,source:'内置',error}}
  }
}
