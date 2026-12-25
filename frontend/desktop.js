// The WinForms host accepts messages only from the packaged index.html.
const agents = {codex:'Codex',workbuddy:'WorkBuddy 桌面版'};
const materialExt = /\.(txt|docx|pptx|pdf|md|csv|jpe?g|gif|png|webp|bmp|wxpic)$/i;
const draftLink = /^https:\/\/xiumi\.us\/studio\/v5#\/paper\/for\/[1-9]\d*\/cube\/0$/;
const pending = new Map();
let seq=0, incoming=[];
const host=window.chrome.webview;
let folderCallback;
function chooseDirectory(){
 return new Promise(resolve=>{folderCallback=resolve;host.postMessage('choose-directory')});
}
host.addEventListener('message',ev=>{
 const packet=ev.data;
 if(packet.startsWith('directory:')){folderCallback?.(packet.slice(10));folderCallback=null;return}
 incoming.push(packet.slice(1));
 if(packet[0]==='+')return;
 const msg=JSON.parse(incoming.join(''));
 incoming=[];
 const req=pending.get(msg.id);
 if(!req)return;
 if(msg.done)pending.delete(msg.id);
 if(msg.failure){req.reject(Error(msg.failure));return}
 try{
  if(msg.done)req.resolve(msg.data);
  else if(!msg.data.heartbeat)req.receive(msg.data);
 }catch(error){
  pending.delete(msg.id);
  req.reject(error);
 }
});

function callHost(action,body={},receive=()=>{},task=null){
 const id=++seq;
 if(task)task.id=id;
 const track=['generate','makeTemplate','publish','login','forget'].includes(action);
 if(track)host.postMessage('busy');
 return new Promise((resolve,reject)=>{
  pending.set(id,{resolve,reject,receive});
  try{
   const raw=JSON.stringify({id,action,body});
   // Bounded frames handle large photo collections without a local file share or HTTP server.
   for(let i=0;i<raw.length;){
    let end=Math.min(i+524288,raw.length);
    if(end<raw.length && /[\uD800-\uDBFF]/.test(raw[end-1]))end--;
    host.postMessage((end===raw.length?'!':'+')+raw.slice(i,end));
    i=end;
   }
  }catch(e){pending.delete(id);reject(e)}
 }).finally(()=>{if(track)host.postMessage('idle')});
}
document.addEventListener('click',ev=>{
 const link=ev.target.closest('a[href]');
 if(!link||link.download==='department.json'&&link.protocol==='blob:')return;
 ev.preventDefault();
 if(ev.isTrusted)callHost('link',{url:link.href}).catch(e=>toast(e.message));
});

async function checkWriter(agent){
 const info=await callHost('tools');
 if(!info[agent])throw Error('未检测到 '+agents[agent]+'，请打开并登录该工具，或选择另一种写稿工具。');
 return true;
}

function initHelp(){
 $('accounts').onclick=openAccounts;
 $('connection').onclick=()=>{
  modal('使用说明',
   '<ol class="instructions"><li>左侧「AI 出模板」粘贴范文链接、正文或上传截图，点击生成后会自动归入对应文件夹。可在「AI 调整模板」里用一句话修改。</li>'+
   '<li>选择栏目和版式，拖入本期文档、照片或粘贴文字。本期通知和报名方式放在「本期材料」，官网、往期报道等放在「补充资料」。关闭不需要的模块。</li>'+
   '<li>选择已登录的写稿工具，点击「生成」。再次点击同一按钮可取消生成，保留材料和上一稿。等待 WorkBuddy 回稿时可取消等待，已发送的任务仍由 WorkBuddy 管理。</li>'+
   '<li>选择 WorkBuddy 后，可展开「查看完整指令」核对任务目录。写稿或生成模板时，在 WorkBuddy 新任务中按 Ctrl+V，确认有 request.md 的完整路径后按回车发送一次。如果只有任务码，请点「重新复制并打开 WorkBuddy」。修改稿件可在原会话继续提出要求。选择 Codex 会自动开启单独的稿件会话，可在原会话中继续修改。</li>'+
   '<li>就业工委的预告使用内置编者按，回顾可同步和修改前言。改动材料、模块或本机前言后，右侧保留上一稿供对照。点击「重新生成」，新稿返回后再核对并发布。</li>'+
   '<li>等待右侧显示最新版本，核对图文。点击「发布到秀米」才会建稿，首次使用或登录过期时请在秀米官方窗口登录。署名栏留空，请在秀米草稿中填写姓名。关闭工作台会清除未发布的本机预览。</li></ol>'+
   '<p class="muted">发布到秀米只创建草稿，不向公众号群发，不覆盖旧稿。材料文字、文件名和图片缩略图会由所选模型处理，选中的图片上传到秀米。活动材料不会提交到 GitHub。</p>'+
   '<div class="dialogActions row"><button class="btn" id="helpAccounts">管理秀米账号与写稿工具</button></div>');
  $('helpAccounts').onclick=openAccounts;
 };
}

function openAccounts(){
  if(busy)return;
  modal('账号与登录',
   '<section class="accountBox"><div class="between"><b>秀米账号</b><span id="savedState" class="subtle"></span></div>'+
   '<p>点击下方按钮，在秀米官方窗口扫码或输入账号密码。工作台不保存密码，只在当前 Windows 用户下加密保存登录状态。</p>'+
   '<div class="row" id="sessionActions"><button class="btn solid" id="xiumiLogin">登录或切换账号</button>'+
   '<button class="action" id="xiumiForget">清除本机登录</button></div>'+
   '<p id="sessionNotice" role="status" hidden></p></section>'+
   '<section class="accountBox"><b>AI 写稿工具</b><p>在 Codex 或 WorkBuddy 中登录即可使用，无需填写密码文件。</p>'+
   '<div class="between writerState"><span>Codex</span><span id="codexState"></span></div>'+
   '<div class="between writerState"><span>WorkBuddy 桌面版</span><span id="workbuddyState"></span></div></section>');
  const badge=$('savedState');
  let changed=false;
  function showSaved(saved){
   badge.textContent=saved?'已保存登录状态，使用时验证':'本机未保存登录状态';
  }
  callHost('accounts').then(info=>{
   if(badge!==$('savedState'))return;
   if(!changed)showSaved(info.xiumiSaved);
   for(const tool of ['codex','workbuddy'])$(tool+'State').textContent=info[tool]?'已检测到应用':'未检测到应用';
  }).catch(()=>{if(!changed)badge.textContent='暂时无法读取本机状态'});
  const sessionTask=async action=>{
   if(busy)return;
   if(action==='forget'&&!window.confirm('清除本机保存的秀米登录状态？已有草稿会保留。'))return;
   const d=$('dialog'),buttons=[$('xiumiLogin'),$('xiumiForget'),$('close')];
   const report=m=>{const el=$('sessionNotice');el.hidden=false;el.textContent=m};
   const hold=ev=>ev.preventDefault();
   busy=true;buttons.forEach(b=>b.disabled=true);d.addEventListener('cancel',hold);
   try{
    report('正在处理…');
    const result=await callHost(action,{},ev=>report(ev.message));
    changed=true;showSaved(action==='login');
    report(result.message);
   }catch(e){report(e.message)}
   finally{busy=false;buttons.forEach(b=>b.disabled=false);d.removeEventListener('cancel',hold)}
  };
  $('xiumiLogin').onclick=()=>sessionTask('login');
  $('xiumiForget').onclick=()=>sessionTask('forget');
}
