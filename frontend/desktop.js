// The WinForms host accepts messages only from the packaged index.html.
const agents = {codex:'Codex',workbuddy:'WorkBuddy 桌面版'};
const materialExt = /\.(txt|docx|pptx|pdf|md|csv|jpe?g|gif|png|webp|bmp)$/i;
const draftLink = /^https:\/\/xiumi\.us\/studio\/v5#\/paper\/for\/[1-9]\d*\/cube\/0$/;
const pending = new Map();
let seq=0, incoming=[];
const host=window.chrome.webview;
host.addEventListener('message',ev=>{
 const packet=ev.data;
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

function callHost(action,body={},receive=()=>{}){
 const id=++seq;
 const track=['generate','publish','login','forget'].includes(action);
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
 if(!link)return;
 ev.preventDefault();
 if(ev.isTrusted)callHost('link',{url:link.href}).catch(e=>toast(e.message));
});

async function detectWriters(){
 try{
  const info=await callHost('tools');
  if(!writerPicked&&!busy&&!info[agentId]){
   const other=agentId==='codex'?'workbuddy':'codex';
   if(info[other])chooseAgent(other,false);
  }
 }catch(e){toast(e.message)}
}

async function checkWriter(agent){
 const info=await callHost('tools');
 if(!info[agent])throw Error('未检测到 '+agents[agent]+'，请打开并登录该工具，或选择另一种写稿工具。');
 return true;
}

function initHelp(){
 $('connection').onclick=()=>{
  modal('使用说明',
   '<ol class="instructions"><li>选择栏目和版式，拖入文档、照片或粘贴文字。关闭不需要的模块。</li>'+
   '<li>选择已登录的写稿工具，点击「生成」。这一步只生成本机预览，不需要秀米登录。</li>'+
   '<li>选择 WorkBuddy 后，工作台会自动复制指令并打开桌面版。在新任务中按 Ctrl+V 粘贴，按回车发送一次。后续在原会话直接提出修改要求，工作台会自动更新预览。选择 Codex 时由工作台直接调用本机 Codex。</li>'+
   '<li>等待右侧显示最新版本，核对图片和署名。点击「发布到秀米」才会建稿，首次使用或登录过期时请在秀米官方窗口登录。关闭工作台会清除未发布的本机预览。</li></ol>'+
   '<p class="muted">发布到秀米只创建草稿，不向公众号群发，不覆盖旧稿。材料文字、文件名和图片缩略图会由所选模型处理，选中的图片上传到秀米。活动材料不会提交到 GitHub。</p>'+
   '<section class="accountBox"><div class="between"><b>秀米账号</b><div class="row" id="sessionActions">'+
   '<button class="action" id="xiumiLogin">登录或切换账号</button><button class="action" id="xiumiForget">清除本机登录</button></div></div>'+
   '<p>登录状态加密保存在当前 Windows 账户下。在共用电脑上使用后请清除。</p>'+
   '<p id="sessionNotice" role="status" hidden></p></section>');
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
    report(result.message);
   }catch(e){report(e.message)}
   finally{busy=false;buttons.forEach(b=>b.disabled=false);d.removeEventListener('cancel',hold)}
  };
  $('xiumiLogin').onclick=()=>sessionTask('login');
  $('xiumiForget').onclick=()=>sessionTask('forget');
 };
}
