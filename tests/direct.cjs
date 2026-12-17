const vm=require('node:vm');
const fs=require('node:fs');
const assert=require('node:assert/strict');
const code=fs.readFileSync(__dirname+'/../frontend/direct.js','utf8');
const draft='https://xiumi.us/studio/v5#/paper/for/12345/cube/0';
const site='https://bencheneternity.github.io';
const local='http://127.0.0.1:51871';
const ticket='t'.repeat(43);
let connections=0,wakes=0,posts=0;
let events=[{message:'拟稿'},{saved:draft},{verified:true,saved:draft}];
const env={live:false,location:{origin:site},AbortSignal,TextDecoderStream,setTimeout:fn=>fn(),
 document:{body:{append(){}},createElement:()=>({click(){wakes++},remove(){}})},
 fetch:async (url,options)=>{
  assert.equal(options.credentials,'omit');
  if(url===local+'/connect'){
   if(!connections++)throw Error('local program is cold');
   return Response.json({service:'jygw-studio',nativeLayouts:1,xiumiLogin:'official-v1',codex:true,account:false,ticket});
  }
  assert.equal(url,local+'/generate');
  assert.equal(options.headers['X-Local-Token'],ticket);
  assert.equal(JSON.parse(options.body).notes,'测试材料');
  posts++;
  return new Response(events.map(e=>JSON.stringify(e)).join('\n'));
 }};
const api=vm.runInNewContext(code+';({connect,writeDraft,checkAgent,desktopAction,desktopPhrase,xiumiAction})',env);
function testSelection(){
 // Run the rendered page offline, with only the DOM operations used during file selection.
 const html=fs.readFileSync(process.argv.includes('--stdin')?0:__dirname+'/../docs/index.html','utf8');
 const fields={};
 const get=id=>fields[id]??={style:{},dataset:{},addEventListener(){},
  replaceChildren(tree){this.innerHTML=tree.credit.innerHTML}};
 const createElement=name=>{
  assert.equal(name,'template');
  const credit={dataset:{fixed:'credit'}};
  return {content:{credit,querySelectorAll:selector=>selector==='[data-fixed]'?[credit]:[]},
          set innerHTML(markup){assert.match(markup,/data-fixed="credit"/)}};
 };
 const page={document:{hidden:true,createElement,getElementById:get,querySelectorAll:()=>[],addEventListener(){},
                       documentElement:{style:{setProperty(){}}}},
             location:{origin:site},window:{},setTimeout(){},clearTimeout(){},setInterval(){}};
 const choose=vm.runInNewContext(html.split('<script>')[1].split('</script>')[0]+';chooseAgent',page);
 assert.doesNotMatch(html,/配置秀米账号\.cmd/);
 assert.match(html,/登录或切换账号/);
 assert.match(fields.modules.innerHTML,/data-jump="credit"/);
 assert.doesNotMatch(fields.modules.innerHTML,/data-toggle="credit"/);
 assert.match(fields.paper.innerHTML,/文字  \|  \u3000\u3000/);
 choose('workbuddy',false);
 assert.equal(fields.skillTools.hidden,false);
 assert.match(fields.skillFile.href,/^data:application\/zip;base64,UEs/);
 choose('codex',false);
 assert.equal(fields.skillTools.hidden,true);
 const pick=(size,name='测试.docx')=>{
  fields.files.files=[{name,size,lastModified:1}];
  fields.files.onchange();
 };
 pick(40960);
 assert.match(fields.fileList.innerHTML,/<small>40 KB<\/small>/);
 assert.equal(fields.fileSum.textContent,'');
 assert.match(fields.fileList.innerHTML,/class="fileDone"/);
 pick(40960);
 assert.match(fields.message.textContent,/已在材料列表/);
 pick(0,'空白.docx');
 assert.match(fields.message.textContent,/空文件/);
 pick(40960,'附件.pdf');
 assert.equal(fields.fileSum.textContent,'2 个文件，共 80 KB');
 assert.equal(fields.fileList.innerHTML.match(/class="fileDone"/g).length,2);
 fields.clear.onclick();
 assert.equal(fields.fileList.innerHTML,'');
 assert.equal(fields.fileSum.textContent,'');
 pick(1,'小文件.txt');
 assert.match(fields.fileList.innerHTML,/<small>1 B<\/small>/);
 fields.clear.onclick();
 pick(1572864);
 assert.match(fields.fileList.innerHTML,/<small>1.5 MB<\/small>/);
}
async function test(){
 testSelection();
 const ready={nativeLayouts:1,xiumiLogin:'official-v1',codex:false,workbuddy:true,workbuddyMode:'desktop-skill-v1',workbuddySkill:true,account:false};
 api.checkAgent(ready,'workbuddy');
 api.checkAgent({nativeLayouts:1,xiumiLogin:'official-v1',codex:true},'codex');
 assert.throws(()=>api.checkAgent({nativeLayouts:1,codex:true},'codex'),/秀米官方登录/);
 assert.throws(()=>api.checkAgent({account:false,codex:true},'codex'),/新版秀米组件/);
 assert.throws(()=>api.checkAgent({workbuddy:true,account:false},'workbuddy'),/版本较旧/);
 assert.throws(()=>api.checkAgent({...ready,workbuddySkill:false},'workbuddy'),/下载写稿技能/);
 assert.throws(()=>api.checkAgent({codex:true,account:false},'workbuddy'),/版本较旧/);
 assert.throws(()=>api.checkAgent({...ready,workbuddy:false},'workbuddy'),/未找到 WorkBuddy/);
 assert.throws(()=>api.checkAgent({workbuddy:true,codex:false,account:false},'codex'),/未找到 Codex/);
 assert.throws(()=>api.checkAgent({account:false},'__proto__'),/请选择/);
 const key=await api.connect(()=>{});
 assert.equal(key,ticket);
 assert.equal(wakes,1);
 const run=()=>api.writeDraft(key,{notes:'测试材料'},()=>{});
 await run();
 assert.equal(posts,1);
 events=[{saved:draft}];
 await assert.rejects(run,/连接提前结束/);
 assert.equal(posts,2);
 events=[{saved:'https://example.org/',verified:true}];
 await assert.rejects(run,/链接异常/);
 events=[{verified:true}];
 await assert.rejects(run,/未收到新稿链接/);
 assert.equal(posts,4);
 events=[{created:true,saved:draft}];
 await run();
 events=[{created:true}];
 await assert.rejects(run,/未收到新稿链接/);
 events=[{created:true,saved:'https://example.org/'}];
 await assert.rejects(run,/链接异常/);
 const desktop={key:'k'.repeat(43),code:'12AF89C0'};
 assert.equal(api.desktopPhrase(desktop),'力工写稿 12AF89C0');
 const requestPath='D:/本地资料/JygwDrafts/12AF89C0/request.md';
 assert.ok(api.desktopPhrase({...desktop,requestPath}).includes(requestPath));
 for(const p of ['https://example.org/',requestPath.replace('12AF89C0','FFFFFFFF'),requestPath+'/../other']){
  assert.throws(()=>api.desktopPhrase({...desktop,requestPath:p}),/任务路径无效/);
 }
 const received=[];
 events=[{desktop},{heartbeat:true},{verified:true,saved:draft}];
 await api.writeDraft(key,{notes:'测试材料',agent:'workbuddy'},e=>received.push(e));
 assert.equal(received.length,2);
 assert.equal(received[0].desktop.code,desktop.code);
 await assert.rejects(run,/桌面任务标识/);
 events=[{desktop:{...desktop,code:'invalid'}}];
 await assert.rejects(()=>api.writeDraft(key,{notes:'测试材料',agent:'workbuddy'},()=>{}),/桌面任务标识/);
 const loginCalls=[];
 env.fetch=async(url,options)=>{
  if(url===local+'/connect')return Response.json({service:'jygw-studio',xiumiLogin:'official-v1',ticket});
  assert.equal(options.headers['X-Local-Token'],ticket);
  loginCalls.push([url,JSON.parse(options.body)]);
  return new Response(JSON.stringify({done:true,message:'已完成'}));
 };
 const report=m=>assert.equal(m,'已完成');
 await api.xiumiAction('login',report);
 await api.xiumiAction('forget',report);
 await assert.rejects(()=>api.xiumiAction('other',report),/无效操作/);
 assert.deepEqual(loginCalls,[[local+'/xiumi/login',{}],[local+'/xiumi/forget',{confirm:true}]]);
 env.fetch=async(url,options)=>{
  assert.equal(url,local+'/desktop/open');
  assert.equal(options.method,'POST');
  assert.equal(options.headers['X-Local-Token'],desktop.key);
  assert.equal(options.body,undefined);
  return Response.json({ok:true});
 };
 await api.desktopAction('open',desktop.key);
 await assert.rejects(()=>api.desktopAction('other',desktop.key),/无效操作/);
}
test().catch(err=>{console.error(err);process.exitCode=1});
