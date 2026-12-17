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
   return Response.json({service:'jygw-studio',codex:true,account:true,ticket});
  }
  assert.equal(url,local+'/generate');
  assert.equal(options.headers['X-Local-Token'],ticket);
  assert.equal(JSON.parse(options.body).notes,'测试材料');
  posts++;
  return new Response(events.map(e=>JSON.stringify(e)).join('\n'));
 }};
const api=vm.runInNewContext(code+';({connect,writeDraft,checkAgent})',env);
async function test(){
 api.checkAgent({codex:false,workbuddy:true,account:true},'workbuddy');
 assert.throws(()=>api.checkAgent({codex:true,account:true},'workbuddy'),/版本较旧/);
 assert.throws(()=>api.checkAgent({workbuddy:false,codex:true,account:true},'workbuddy'),/未找到 WorkBuddy/);
 assert.throws(()=>api.checkAgent({workbuddy:true,codex:false,account:true},'codex'),/未找到 Codex/);
 assert.throws(()=>api.checkAgent({account:true},'__proto__'),/请选择/);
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
}
test().catch(err=>{console.error(err);process.exitCode=1});
