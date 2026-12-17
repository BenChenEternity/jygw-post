// Only the local writer receives the material. The launcher never takes arguments.
const loopback='http://127.0.0.1:51871';
const publishedOrigin='https://bencheneternity.github.io';
const wakeLink='jygw-post://start';
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const materialExt=/\.(txt|docx|pptx|pdf|md|csv|jpe?g|gif|png|webp|bmp)$/i;
const draftLink=/^https:\/\/xiumi\.us\/studio\/v5#\/paper\/for\/[1-9]\d*\/cube\/0$/;
const agents={codex:'Codex',workbuddy:'WorkBuddy 桌面版'};
const desktopMode='desktop-skill-v1';

function checkLoginSupport(info){
 if(info.xiumiLogin!=='official-v1')throw Error('请在「使用说明」下载并更新排版助手，重启后即可使用秀米官方登录。');
}

function checkAgent(info,agent){
 if(!Object.hasOwn(agents,agent))throw Error('请选择 Codex 或 WorkBuddy。');
 if(agent==='workbuddy'&&info.workbuddyMode!==desktopMode)throw Error('本机排版程序版本较旧，无法使用桌面技能。请更新并重启本机工作台。');
 if(!info[agent])throw Error('本机未找到 '+agents[agent]+' 的写稿工具，请检查安装。');
 if(agent==='workbuddy'&&!info.workbuddySkill)throw Error('请点击「下载写稿技能」，在 WorkBuddy 里通过「添加技能 → 上传技能」导入 ZIP。');
 if(info.nativeLayouts!==1)throw Error('本机排版助手版本较旧，无法套用新版秀米组件。请从「使用说明」下载新版排版助手并重启。');
 checkLoginSupport(info);
}

function desktopPhrase({code,requestPath}){
 const phrase='力工写稿 '+code;
 if(requestPath===undefined)return phrase;
 if(typeof requestPath!=='string'||!/^[A-Za-z]:\/(?:[^\\\/:\x00-\x1f"<>|?*]+\/)*JygwDrafts\/[0-9A-F]{8}\/request\.md$/.test(requestPath)||
    !requestPath.endsWith('/'+code+'/request.md')||/\/\.{1,2}\//.test(requestPath))throw Error('本机任务路径无效，已停止。');
 return phrase+'。本次任务文件为「'+requestPath+'」。';
}

async function desktopAction(action,key){
 if(!['open','cancel'].includes(action))throw Error('无效操作');
 const response=await fetch(loopback+'/desktop/'+action,{method:'POST',credentials:'omit',
  headers:{'X-Local-Token':key},redirect:'error',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(5000)});
 if(!response.ok)throw Error('本次桌面任务已结束或本机无法响应。');
}

async function ticket(timeout){
 const response=await fetch(loopback+'/connect',{
  headers:{'X-Jygw-Client':'direct-v1'},cache:'no-store',credentials:'omit',redirect:'error',
  referrerPolicy:'no-referrer',signal:AbortSignal.timeout(timeout)
 });
 if(!response.ok)throw Error('无法连接本机排版程序');
 const info=await response.json();
 if(info.service!=='jygw-studio'||!/^[-_a-zA-Z0-9]{40,64}$/.test(info.ticket))throw Error('本机排版程序版本不匹配');
 return info;
}

function wake(){
 const a=document.createElement('a');
 a.href=wakeLink;
 document.body.append(a);
 a.click();a.remove();
}

async function connect(report,agent='codex'){
 const validate=agent===null?checkLoginSupport:info=>checkAgent(info,agent);
 if(live){
  const response=await fetch('/status',{cache:'no-store'});
  if(!response.ok)throw Error('本机连接已过期，请刷新页面。');
  validate(await response.json());
  return token;
 }
 if(location.origin!==publishedOrigin)return null;
 let info;
 try{info=await ticket(1300)}catch{
  report('等待本机排版程序启动。若浏览器询问，请允许打开应用并访问本机。');
  try{wake()}catch{}
  for(let i=0;i<22&&!info;i++){
   await pause(650);
   try{info=await ticket(1300)}catch{}
  }
 }
 if(!info)return null;
 validate(info);
 return info.ticket;
}

async function* requestEvents(path,key,body){
 // Never retry an interrupted submission automatically.
 const r=await fetch(loopback+path,{method:'POST',credentials:'omit',redirect:'error',
   referrerPolicy:'no-referrer',headers:{'Content-Type':'application/json','X-Local-Token':key},
   body:JSON.stringify(body)});
 if(!r.ok)throw Error(r.status===403?'本次连接已过期，请重新连接。':'本机排版程序拒绝了请求，请检查当前版本及材料大小。');
 const reader=r.body.pipeThrough(new TextDecoderStream()).getReader();
 let pending='';
 try{
  for(;;){
   const {value,done}=await reader.read();
   const chunks=(pending+(value||'')).split('\n');
   pending=done?'':chunks.pop();
   for(const line of chunks){
    if(!line.trim())continue;
    const event=JSON.parse(line);
    if(!event.heartbeat)yield event;
   }
   if(done)break;
  }
 }finally{reader.cancel().catch(()=>{})}
}

async function xiumiAction(action,report){
 if(!['login','forget'].includes(action))throw Error('无效操作。');
 const key=await connect(report,null);
 if(!key)throw Error('未连接本机排版助手，请先启动工作台。');
 const body=action==='forget'?{confirm:true}:{};
 for await(const event of requestEvents('/xiumi/'+action,key,body)){
  report(event.message);
  if(event.done||event.error)return;
 }
 throw Error('登录操作中断，请重新连接排版助手。');
}

async function writeDraft(key,body,receive){
 let saved='',finished=false;
 for await(const event of requestEvents('/generate',key,body)){
   if(event.desktop&&(body.agent!=='workbuddy'||!/^[0-9A-F]{8}$/.test(event.desktop.code)||
      !/^[-_a-zA-Z0-9]{40,64}$/.test(event.desktop.key)))throw Error('桌面任务标识无效，已停止。');
   if(event.saved){
    if(!draftLink.test(event.saved)||saved&&saved!==event.saved)throw Error('新稿链接异常，请在「我的秀米」核对。');
    saved=event.saved;
   }
   if((event.created||event.verified)&&!saved)throw Error('未收到新稿链接，请在「我的秀米」核对。');
   if(event.error&&saved)event.message='秀米草稿已保存，请打开已有稿件核对内容和排版，无需重复生成。';
   receive(event);
   if(event.created)return;
   if(event.error||event.verified)finished=true;
 }
 if(!finished)throw Error('连接提前结束，请先到「我的秀米」核对是否已保存。');
}

// A file: page has no trustworthy origin. Hand the inputs to a visible local tab
// and let the user initiate the write there. No CORS grant for opaque origins.
function openLocalWithInputs(){
 const s=state();
 const target=window.open(loopback+'/#receive','_blank');
 if(!target){toast('请允许打开本机工作台窗口');return}
 const message={kind:agentId==='workbuddy'?'jygw-desktop-inputs':'jygw-inputs',agent:agentId,template:current,disabled:[...s.disabled],
                files:s.files,notes:s.notes,preface:localText()};
 function send(event){
  if(event.origin!==loopback||event.source!==target||event.data!=='jygw-ready')return;
  window.removeEventListener('message',send);
  target.postMessage(message,loopback);
  $('dialog').close();
 }
 window.addEventListener('message',send);
 setTimeout(()=>window.removeEventListener('message',send),30000);
}
function receiveInputs(){
 if(!live||location.hash!=='#receive'||!window.opener)return;
 const from=window.opener;
 function receive(e){
  if(e.source!==from||!['null',publishedOrigin].includes(e.origin))return;
  window.removeEventListener('message',receive);
  window.opener=null;
  const data=e.data;
  if(!data||data.kind!==(data.agent==='workbuddy'?'jygw-desktop-inputs':'jygw-inputs')||!Object.hasOwn(templates,data.template)||
     !Array.isArray(data.files)||!data.files.every(f=>f instanceof File)||
     !Array.isArray(data.disabled)||typeof data.notes!=='string'||typeof data.preface!=='string')return;
  if(!Object.hasOwn(agents,data.agent))return;
  chooseAgent(data.agent,false);
  current=data.template;
  const s=state();
  s.notes=data.notes.slice(0,18000);
  s.disabled=new Set(data.disabled);
  if(data.preface)s.imported=data.preface.slice(0,6000);
  render();
  addFiles(data.files);
  s.status='已带入本期材料，核对后请点「生成到秀米」。';
  statusView();
 }
 window.addEventListener('message',receive);
 // Only a readiness signal is sent to the opener. No token or personal data.
 from.postMessage('jygw-ready','*');
}
