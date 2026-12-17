// Exercise the exact JavaScript packaged into the static page without a browser or a network.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const [page, config] = process.argv.slice(2);
const raw = fs.readFileSync(config, 'utf8');
const js = fs.readFileSync(page, 'utf8').split('<script>')[1].split('const icons=')[0]+fs.readFileSync(__dirname+'/legacy-fixture.js','utf8');
const storage = new Map();
const env = {Blob, TextEncoder, TextDecoder, atob, AbortSignal, crypto:require('node:crypto').webcrypto,
  localStorage:{setItem:(k,v)=>storage.set(k,v),getItem:k=>storage.get(k)},
  fetch:async(url,opts)=>{
    assert.equal(opts.credentials,'omit');
    if(url.includes('fixed-text.json'))return new Response(raw);
    if(url.includes('writing-rules.md'))return new Response('共享测试规则');
    throw Error('unexpected URL');
  }};
const api=vm.runInNewContext(js+'\n;({templates,compileFixed,buildTask,getShared})',env);
async function test(){
  const config=JSON.parse(raw);
  assert.deepEqual(JSON.parse(JSON.stringify(api.compileFixed(config))),JSON.parse(JSON.stringify(api.templates)));
  config.版式['阅·力预告'].编者按=['修订**内容**'];
  config.版式['阅·力预告'].署名={'编辑':'测试编辑'};
  const changed=api.compileFixed(config);
  assert.equal(changed.yl1.credits.编辑,'测试编辑');
  assert.ok(changed.yl1.fixedRuns.preface[1].style.includes('700'));
  const sync=await api.getShared();
  assert.equal(sync.source,'GitHub');
  assert.equal(sync.rules,'共享测试规则');
  env.fetch=async()=>new Response('invalid');
  assert.equal((await api.getShared()).source,'缓存');
  storage.clear();
  assert.equal((await api.getShared()).source,'内置');
  const f=Object.assign(new Blob(['**测试** https://example.org/a']),{name:'../原始文件.TXT'});
  const image=Object.assign(new Blob([fs.readFileSync('image.png')]),{name:'合影.png'});
  for(const [key,t] of Object.entries(api.templates)){
    const ids=t.blocks.flatMap(([role],i)=>role==='固定'?[]:['b'+i]);
    if(key==='yl1')ids.splice(0,1);
    else ids.push('credit');
    const pack=await api.buildTask(key,ids,[f,image],'用户写稿备注',key==='yl1'?'**自定义**前言':'',sync.revision);
    assert.match(pack.name,/^jygw-\d{8}-[a-f0-9]{12}\.zip$/);
    assert.ok(pack.prompt.includes(pack.name));
    assert.equal(new URL(pack.href).searchParams.get('prompt'),pack.prompt);
    assert.doesNotMatch(pack.prompt,/用户写稿备注|原始文件|合影|自定义/);
    fs.writeFileSync(key+'.zip',Buffer.from(await pack.blob.arrayBuffer()));
  }
}
test().catch(err=>{console.error(err);process.exitCode=1});
