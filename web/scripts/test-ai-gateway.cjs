/* eslint-disable @typescript-eslint/no-require-imports -- CommonJS loader executes real TypeScript modules in Node. */
/** Local-only execution of real TS protocol/routes; HMAC is never mocked. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),http=require('node:http');
const {createRequire}=require('node:module');
const root=path.resolve(__dirname,'..'),requireWeb=createRequire(path.join(root,'package.json')),ts=requireWeb('typescript');
const cache=new Map();let environment={},providerOutput,routerEntries=0,providerCalls=0;
const directConfig=process.argv.includes('--direct')?JSON.parse(fs.readFileSync(process.argv[process.argv.indexOf('--direct')+1],'utf8')):null;
if(directConfig)environment=directConfig.env;
const nativeFetch=globalThis.fetch;
globalThis.fetch=(url,init)=>{
 const parsed=new URL(typeof url==='string'?url:url.url??String(url));
 if(!['127.0.0.1','localhost'].includes(parsed.hostname))throw Error('External network forbidden in gateway harness');
 return nativeFetch(url,init);
};
async function fakeProvider(_env,_model,input,signal){
 providerCalls++;
 if(directConfig?.invalid_output)return {response:JSON.stringify({invalid:'output'})};
 if(directConfig?.delay_ms)await new Promise((resolve,reject)=>{const timer=setTimeout(resolve,directConfig.delay_ms);signal.addEventListener('abort',()=>{clearTimeout(timer);reject(Error('Test provider cancelled'));},{once:true});});
 if(!directConfig)return {response:JSON.stringify(providerOutput)};
 const content=input.messages.find(m=>m.role==='user').content;
 const data=JSON.parse(content.slice(content.indexOf('\n')+1));
 let raw;
 if(data.segments){
  raw={what_happened:'В ответе указано другое слово.',why:'Сравните сохранённый ответ с точной цитатой.',next_time:'Проверьте форму слова по записи.',segment_ids:[data.segments[0].id],quote:data.segments[0].text};
 }else{
  const candidates=[...data.candidates].filter(c=>!['heading','paragraph'].includes(data.grounding.mode)||data.grounding.targets.includes(data.blocks[c.block_index].label));
  candidates.sort((a,b)=>data.grounding.targets.filter(t=>b.quote.toLowerCase().includes(t.toLowerCase())).length-data.grounding.targets.filter(t=>a.quote.toLowerCase().includes(t.toLowerCase())).length);
  raw={why_user_answer_wrong:'Сравните сохранённый ответ с цитатой.',why_correct_answer_works:'Цитата показывает контекст сохранённого ключа.',ielts_tip:'Проверьте форму слова и условие задания.',evidence_status:'found',evidence:[{candidate_id:candidates[0].id,kind:data.not_given?'relevant_context':['FALSE','NO'].includes(data.correct_answer)?'contradiction':'support'}]};
 }
 return {response:JSON.stringify(raw)};
}
function load(filename){
 filename=path.resolve(filename);if(cache.has(filename))return cache.get(filename).exports;
 const mod={exports:{}};cache.set(filename,mod);
 const code=ts.transpileModule(fs.readFileSync(filename,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
 const req=name=>{
  if(name==='@opennextjs/cloudflare')return {getCloudflareContext:async()=>({env:environment})};
  if(name.endsWith('/adapters/groq')||name==='./adapters/groq')return {groqAdapter:fakeProvider};
  if(name.endsWith('/adapters/cloudflare')||name==='./adapters/cloudflare')return {cloudflareAdapter:fakeProvider};
  if(name.startsWith('@/')||name.startsWith('.')){
   const target=name.startsWith('@/')?path.join(root,'src',name.slice(2)):path.resolve(path.dirname(filename),name);
   const result=load(target+'.ts');
   if(target===path.join(root,'src/lib/ai/orchestrator')){
    return {...result,ai:{generate:options=>{routerEntries++;return result.ai.generate(options);}}};
   }
   return result;
  }return requireWeb(name);
 };
 new Function('require','module','exports',code)(req,mod,mod.exports);return mod.exports;
}
const protocol=load(path.join(root,'src/lib/ai/internal/protocol.ts'));
async function protocolTests(){
 const vectors=JSON.parse(fs.readFileSync(path.join(root,'../tests/fixtures/alua-ai-v1.json'),'utf8'));let count=0;
 for(const direction of ['inference','callback']){
  const v=vectors[direction],raw=Uint8Array.from(Buffer.from(v.raw_base64,'base64')),callback=direction==='callback';
  const obj=protocol.parse(raw,callback),inference=callback?obj.inference:obj;
  const keys=protocol.keyring(JSON.stringify({[v.kid]:v.test_secret_hex}));
  assert.equal(await protocol.sha(raw),v.body_sha256);count++;
  const canonical=protocol.canonical(inference,v.kid,String(vectors.timestamp),v.path,v.audience,v.body_sha256);
  assert.equal(new TextDecoder().decode(canonical),v.canonical);assert.equal(Buffer.from(canonical).toString('hex'),v.canonical_hex);count+=2;
  const headers=await protocol.sign(raw,inference,v.kid,keys,v.path,v.audience,vectors.timestamp);
  assert.deepEqual(headers,v.headers);assert.equal(Buffer.from(headers['x-alua-ai-signature'],'base64url').toString('hex'),v.hmac_hex);count+=2;
  const verify=(body=raw,h=headers,overrides={})=>protocol.verify(body,new Headers(h),overrides.method??'POST',overrides.path??v.path,overrides.query??'',v.path,overrides.audience??v.audience,overrides.keys??keys,overrides.now??vectors.timestamp,callback);
  await verify();count++;
  for(const [body,h,options]of [
   [Buffer.concat([raw,Buffer.from(' ')]),headers,{}],
   [Buffer.from(Buffer.from(raw).toString().replace('reading','\\u0072eading')),headers,{}],
   [raw,headers,{method:'GET'}],[raw,headers,{path:v.path+'/'}],[raw,headers,{query:'?a=1'}],
   [raw,headers,{audience:v.audience+'x'}],[raw,headers,{keys:{[v.kid]:new Uint8Array(32)}}],
   [raw,{...headers,'x-alua-ai-kid':'unknown'},{}],
   [raw,{...headers,'x-alua-ai-signature':'!'.repeat(43)},{}],
   [raw,{...headers,'x-alua-ai-signature':headers['x-alua-ai-signature']+'='},{}],
   [raw,{...headers,'x-alua-ai-ticket':inference.ticket_id+', duplicate'},{}],
   [raw,{...headers,'x-alua-ai-timestamp':'0'+headers['x-alua-ai-timestamp']},{}],
   [raw,{...headers,'x-alua-ai-timestamp':'-1'},{}],
   [raw,headers,{now:vectors.timestamp+16}],[raw,headers,{now:vectors.timestamp-3}],
  ]){await assert.rejects(()=>verify(body,h,options));count++;}
  for(const delta of [-2,15]){await verify(raw,headers,{now:vectors.timestamp+delta});count++;}
  for(const name of ['x-alua-ai-kid','x-alua-ai-timestamp','x-alua-ai-ticket','x-alua-ai-signature']){
   const missing={...headers};delete missing[name];await assert.rejects(()=>verify(raw,missing));count++;
   const duplicate=new Headers(headers);duplicate.append(name,headers[name]);await assert.rejects(()=>verify(raw,duplicate));count++;
  }
  // Directional rotation, real WebCrypto verification under old/next/retired keyrings.
  const next=new Uint8Array(32).fill(110),old=keys[v.kid],overlap={old,next};
  for(const kid of ['old','next']){
   const signed=await protocol.sign(raw,inference,kid,overlap,v.path,v.audience,vectors.timestamp);
   await verify(raw,signed,{keys:overlap});count++;
   if(kid==='old'){await assert.rejects(()=>verify(raw,signed,{keys:{next}}));count++;}
  }
  assert.throws(()=>protocol.independent({old},{other:old}));count++;
 }
 for(const raw of [Buffer.from([255]),Buffer.from('{"x":1,"x":2}'),Buffer.from('{"claim":{"x":1,"\\u0078":2}}'),Buffer.from('{}'.repeat(5000)),Buffer.from('null'),Buffer.from('[]'),Buffer.from('{"x":NaN}')]){assert.throws(()=>protocol.parse(raw));count++;}
 for(const field of ['module','scope','question_id','context_digest','input_hash']){
  const raw=Buffer.from(vectors.inference.raw_base64,'base64');const obj=JSON.parse(raw);
  obj[field]=field==='context_digest'?'e'.repeat(64):field==='input_hash'?'malformed':'tampered';
  await assert.rejects(()=>protocol.verify(Buffer.from(JSON.stringify(obj)),new Headers(vectors.inference.headers),'POST',vectors.inference.path,'',vectors.inference.path,vectors.inference.audience,{[vectors.inference.kid]:Buffer.from(vectors.inference.test_secret_hex,'hex')},vectors.timestamp));count++;
 }
 console.log(JSON.stringify({protocol_checks:count,status:'passed'}));
}
async function securityTests(){
 let count=0;
 const reading=load(path.join(root,'src/app/api/reading/explain/route.ts'));
 const listening=load(path.join(root,'src/app/api/listening/explain/route.ts'));
 const proxy=load(path.join(root,'src/app/api/alua/[...path]/route.ts'));
 const prompt=load(path.join(root,'src/lib/ai/listening-prompt.ts'));
 const alias=load(path.join(root,'src/lib/ai/internal/listening-prompt.ts'));
 assert.equal(prompt.listeningPrompt,alias.listeningPrompt);count++;
 const before=routerEntries;
 const releasePolicy=load(path.join(root,'src/lib/ai/release-policy.ts'));
 const handler=load(path.join(root,'src/lib/ai/internal/handler.ts'));
 assert.equal(releasePolicy.reviewProfile({AI_REVIEW_PROFILE:'LEGACY_COMPAT'}),'LEGACY_COMPAT');count++;
 assert.equal(releasePolicy.denyExplain({AI_REVIEW_PROFILE:'LEGACY_COMPAT'},'reading'),null);count++;
 for(const profile of ['SECURE_ENFORCED','SECURE_DEGRADED','bad-profile','','secure_enforced','LEGACY',undefined]){
  environment=profile===undefined?{}:{AI_REVIEW_PROFILE:profile};
  for(const [kind,route] of [['reading',reading],['listening',listening]]){
   for(const bearer of ['', 'Bearer valid-learner-fixture']){
    for(const suffix of ['', '?arbitrary=1','/']){
     const response=await route.POST(new Request('http://localhost/api/'+kind+'/explain'+suffix,{method:'POST',headers:{Authorization:bearer,'Content-Type':'application/json'},body:JSON.stringify({attempt_id:'00000000-0000-0000-0000-000000000001',question_id:'q1',question_number:1})}));
     assert.equal(response.status,['SECURE_ENFORCED','SECURE_DEGRADED'].includes(profile)?410:503);count++;
    }
   }
  }
 }
 // Callback origin & fail-closed profile checks on internalInference.
 const vInf=JSON.parse(fs.readFileSync(path.join(root,'../tests/fixtures/alua-ai-v1.json'),'utf8')).inference;
 const infRaw=Uint8Array.from(Buffer.from(vInf.raw_base64,'base64'));
 const infObj=protocol.parse(infRaw,false);
 const freshInf={...infObj,generation_deadline:Date.now()+30_000};
 const freshRaw=new TextEncoder().encode(JSON.stringify(freshInf));
 const infKeys=protocol.keyring(JSON.stringify({[vInf.kid]:vInf.test_secret_hex}));
 const cbKeyHex='33'.repeat(32);
 const baseEnv={
  AI_REVIEW_PROFILE:'SECURE_ENFORCED',
  INTERNAL_AI_GATEWAY_ENABLED:'true',
  AI_GATEWAY_INFERENCE_KEYS:JSON.stringify({[vInf.kid]:vInf.test_secret_hex}),
  AI_GATEWAY_CALLBACK_KEYS:JSON.stringify({'cb-1':cbKeyHex}),
  AI_GATEWAY_CALLBACK_KID:'cb-1',
 };
 const mkReq=async(envName)=>{
  const hdrs=await protocol.sign(freshRaw,freshInf,vInf.kid,infKeys,vInf.path,`alua-worker:${envName}`);
  return new Request('https://alua.study'+vInf.path,{method:'POST',headers:hdrs,body:freshRaw});
 };
 for(const [envName,cbUrl,fetcherStatus,expectedStatus,expectFetch] of [
  ['production','https://alua-api.flora-flowers.kz/api/v1/internal/ai/inference/redeem-context',200,200,true],
  ['production','https://api.alua.study/api/v1/internal/ai/inference/redeem-context',200,503,false],
  ['production','https://evil.example/api/v1/internal/ai/inference/redeem-context',200,503,false],
  ['production','http://alua-api.flora-flowers.kz/api/v1/internal/ai/inference/redeem-context',200,503,false],
  ['production','https://alua-api.flora-flowers.kz/api/v1/wrong',200,503,false],
  ['production','https://alua-api.flora-flowers.kz/api/v1/internal/ai/inference/redeem-context',302,503,true],
  ['local','http://127.0.0.1:8000/api/v1/internal/ai/inference/redeem-context',200,200,true],
 ]){
  let fetchCalls=0;
  const fetcher=async(_url,init)=>{
   fetchCalls++;
   if(fetcherStatus!==200)return new Response(null,{status:fetcherStatus});
   const cb=JSON.parse(new TextDecoder().decode(init.body));
   return new Response(JSON.stringify({
    ticket_id:freshInf.ticket_id,redemption_id:cb.redemption_id,module:'reading',scope:'personal',
    context_digest:freshInf.context_digest,source_digest:null,generation_deadline:freshInf.generation_deadline,
    context:{fingerprint:freshInf.context_fingerprint,category:'INCORRECT',question_id:freshInf.question_id,question_type:'true_false_not_given',blocks:[{type:'paragraph',text:'Sample passage.'}],candidates:[{id:'c1',block_index:0,quote:'Sample'}]},
   }),{status:200,headers:{'Content-Type':'application/json'}});
  };
  const res=await handler.internalInference(await mkReq(envName),'reading',{...baseEnv,AI_GATEWAY_ENVIRONMENT:envName,AI_GATEWAY_CALLBACK_URL:cbUrl},{fetcher,generate:async()=>({review:{evidence_status:'found'},fingerprint:freshInf.context_fingerprint,generation:{}})});
  assert.equal(res.status,expectedStatus);
  assert.equal(fetchCalls>0,expectFetch);
  count+=2;
 }
 // Missing/empty/unknown profile must fail closed on internalInference too.
 for(const badProfile of [undefined,'','bad-profile','secure_enforced']){
  const envCopy={...baseEnv,AI_GATEWAY_ENVIRONMENT:'local',AI_GATEWAY_CALLBACK_URL:'http://127.0.0.1:8000/api/v1/internal/ai/inference/redeem-context'};
  if(badProfile===undefined)delete envCopy.AI_REVIEW_PROFILE;else envCopy.AI_REVIEW_PROFILE=badProfile;
  const res=await handler.internalInference(await mkReq('local'),'reading',envCopy,{fetcher:async()=>{throw Error('Must not fetch');}});
  assert.equal(res.status,503);count++;
 }
 environment={AI_REVIEW_PROFILE:'SECURE_ENFORCED'};
 for(const prefix of [[],['api','v1']]){
  const response=await proxy.POST(new Request('http://localhost/api/alua/internal/ai/inference/redeem-context',{method:'POST',headers:{Authorization:'Bearer valid-learner-fixture'},body:'{}'}),{params:Promise.resolve({path:[...prefix,'internal','ai','inference','redeem-context']})});
  assert.equal(response.status,403);count++;
 }
 assert.equal(routerEntries,before);assert.equal(providerCalls,0);count+=2;
 console.log(JSON.stringify({security_checks:count,status:'passed'}));
}
async function server(){
 const reading=load(path.join(root,'src/app/api/internal/ai/reading/infer/route.ts'));
 const listening=load(path.join(root,'src/app/api/internal/ai/listening/infer/route.ts'));
 const server=http.createServer(async(req,res)=>{
  if(req.url==='/stats'){res.end(JSON.stringify({routerEntries,providerCalls}));return;}
  try{
   if(directConfig){
    const chunks=[];for await(const chunk of req)chunks.push(chunk);
    const reviewModule=req.url.includes('/reading/')?'reading':'listening';
    const request=new Request('http://localhost'+req.url,{method:req.method,headers:req.headers,body:Buffer.concat(chunks)});
    const response=await (reviewModule==='reading'?reading:listening).POST(request);
    res.statusCode=response.status;for(const [key,value]of response.headers)res.setHeader(key,value);
    res.end(Buffer.from(await response.arrayBuffer()));return;
   }
   const chunks=[];for await(const chunk of req)chunks.push(chunk);
   const command=JSON.parse(Buffer.concat(chunks));environment=command.env;providerOutput=command.provider_output;
   const url=command.url??`http://localhost/api/internal/ai/${command.module}/infer`;
   const request=new Request(url,{method:command.method??'POST',headers:command.headers,body:Buffer.from(command.raw_base64,'base64')});
   const response=await (command.module==='reading'?reading:listening).POST(request);
   res.setHeader('Content-Type','application/json');res.end(JSON.stringify({status:response.status,body:await response.json(),routerEntries,providerCalls}));
  }catch(error){res.statusCode=500;res.end(JSON.stringify({error:error.message}));}
 });
 server.listen(0,'127.0.0.1',()=>console.log(JSON.stringify({port:server.address().port})));
}
if(process.argv.includes('--server')||directConfig)server();else (process.argv.includes('--security')?securityTests():protocolTests()).catch(error=>{console.error(error);process.exitCode=1;});
