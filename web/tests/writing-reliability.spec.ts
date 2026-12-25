import {test,expect} from '@playwright/test';
import {readFileSync} from 'node:fs';
import ts from 'typescript';
import {criteria,evidenceCandidates,validateModelReview,wordCount} from '../src/features/writing/contract';
import {writingSchema} from '../src/features/writing/schema';
import {writingPrompt} from '../src/features/writing/prompt';
import {groqAdapter} from '../src/lib/ai/adapters/groq';
import {ProviderError} from '../src/lib/ai/adapters/common';
import {ApiError} from '../src/lib/api/client';
import * as failures from '../src/features/writing/failure';
const essay='People has cars and people has cars. Public transport improves access to employment.';
function wire(){return {criteria:Object.fromEntries(criteria.map(name=>[name,{strength:'A specific relevant observation.',limitation:null,descriptor_fit:'Evidence-based adjacent descriptor fit.',evidence:['s0'],band:6,improvement:null}])),issues:[] as Record<string,unknown>[]};}
function compile(file:string,require:(name:string)=>unknown){const exports:Record<string,unknown>={};new Function('require','exports',ts.transpileModule(readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText)(require,exports);return exports;}

test('long unpunctuated essays retain bounded exact UTF-16 candidates',()=>{
 for(const source of ['A long sentence without punctuation '.repeat(180),'😀'.repeat(1101)+' supporting text.']){
  const anchors=evidenceCandidates(source);expect(anchors.length).toBeGreaterThan(1);
  for(const a of anchors){expect(a.quote.length).toBeLessThanOrEqual(1200);expect(source.slice(a.start,a.end)).toBe(a.quote);expect(a.quote).not.toMatch(/^[\uDC00-\uDFFF]|[\uD800-\uDBFF]$/);}
  const r=wire();r.criteria.task_response!.evidence=[`s${anchors.length-1}`];expect(validateModelReview(r,source).criteria[0]!.evidence[0]).toEqual(anchors.at(-1));
 }
 expect(wordCount('cafe\u0301 work')).toBe(wordCount('café work'));
});
test('repeated fragments require explicit occurrence; nullable advice may be absent',()=>{
 const r=wire();r.issues=[{candidate_id:'s0',original:'has',occurrence:1,correction:'have',category:'grammar_error',why:'The plural subject requires have.'}];
 expect(validateModelReview(r,essay).issues[0]!.start).toBe(essay.lastIndexOf('has'));
 for(const occurrence of [null,undefined,-1,2,0.5,'1']){r.issues[0]!.occurrence=occurrence;expect(()=>validateModelReview(r,essay)).toThrow('issue_source');}
 r.issues=[];delete (r.criteria.grammar as Record<string,unknown>).limitation;delete (r.criteria.grammar as Record<string,unknown>).improvement;expect(validateModelReview(r,essay).criteria[3]!.limitation).toBeNull();
});
test('mandatory fields, scores, JSON and evidence remain fail closed',()=>{
 for(const value of [undefined,null,-1,9.5,6.3,'6',NaN,Infinity]){const r=wire();(r.criteria.grammar as Record<string,unknown>).band=value;expect(()=>validateModelReview(r,essay)).toThrow();}
 for(const field of ['descriptor_fit','strength','evidence']){const r=wire();delete (r.criteria.grammar as Record<string,unknown>)[field];expect(()=>validateModelReview(r,essay)).toThrow();}
 expect(()=>validateModelReview('{bad json',essay)).toThrow();const r=wire();r.criteria.grammar!.evidence=['s999'];expect(()=>validateModelReview(r,essay)).toThrow('candidate_id');
});
test('Groq truncation and HTTP errors fail closed; Writing output may exceed shared 12k cap',async()=>{
 const input={messages:[{role:'user' as const,content:'Synthetic test'}],temperature:.1,maxTokens:5000,writingSchema};
 const run=(finish_reason:string,content:string)=>groqAdapter({GROQ_API_KEY:'mock'},'openai/gpt-oss-120b',input,new AbortController().signal,async()=>Response.json({choices:[{finish_reason,message:{content}}]}));
 await expect(run('length','{}')).rejects.toMatchObject({reason:'invalid_model_json'});expect((await run('stop','x'.repeat(13000))).response).toHaveLength(13000);
 for(const status of [401,429,500,503])await expect(groqAdapter({GROQ_API_KEY:'mock'},'openai/gpt-oss-120b',input,new AbortController().signal,async()=>Response.json({}, {status}))).rejects.toMatchObject({status});
});

function routeHarness(mode:string){
 let generations=0,reads=0;const completed:Record<string,unknown>[]=[],requests:Record<string,unknown>[]=[];
 const attempt={id:'11111111-2222-4333-8444-555555555555',status:'submitted',essay,assessment:null as unknown,task:{practice_prompt:'Discuss public transport.',essay_type:'opinion',task_requirements:['Give your opinion.']}};
 const result=compile('src/app/api/writing/assess/route.ts',name=>{
  if(name==='@opennextjs/cloudflare')return {getCloudflareContext:async()=>({env:{GROQ_API_KEY:'mock',WRITING_BRIDGE_SECRET:'mock-writing-secret-more-than-32-characters'}})};
  if(name.endsWith('/tasks'))return {candidates:()=>[{provider:'groq'}]};
  if(name.endsWith('/proxy'))return {proxyAlua:async()=>{reads++;return Response.json(attempt)}};
  if(name.endsWith('/bridge'))return {bridge:async(_auth:string,_id:string,action:string,payload:Record<string,unknown>)=>{
   if(action==='claim')return Response.json({cached:false,lease:'synthetic-lease',essay,task:attempt.task,failure_protocol:1,recovery_protocol:2,max_provider_calls:2});
   completed.push(payload);
   if(payload.review&&mode==='persistence-uncertain'){attempt.assessment={estimated_band:6};return new Response(null,{status:503});}
   if(payload.review&&mode==='persistence-rejected')return new Response(null,{status:422});
   if(payload.review&&mode==='persistence-lost-response'){attempt.assessment={estimated_band:6};throw Error('response lost');}
   if(payload.review&&mode==='persistence-down')throw Error('storage unreachable');
   return Response.json({...attempt,assessment:payload.review??null});
  }};
  if(name.endsWith('/orchestrator'))return {ProviderError,ai:{generate:async(options:{messages:unknown[];onAttempt:()=>void;onSuccess:(m:unknown)=>void})=>{generations++;requests.push(options as unknown as Record<string,unknown>);options.onAttempt();if(mode==='invalid'||mode==='repair'&&generations===1)throw new ProviderError(502,true,'invalid_output');if(mode==='timeout')throw new ProviderError(504,true,'timeout');if(mode==='unavailable')throw new ProviderError(503,true,'all_providers_unavailable');if(mode==='429')throw new ProviderError(429,true,'provider_rate_limited',60000);options.onSuccess({provider:'groq',model:'mock'});return validateModelReview(wire(),essay);}}};
  if(name.endsWith('/schema'))return {writingSchema};if(name.endsWith('/prompt'))return {writingPrompt};return {validateModelReview,evidenceCandidates};
 });
 return {run:()=> (result.POST as (r:Request)=>Promise<Response>)(new Request('http://localhost/api/writing/assess',{method:'POST',headers:{authorization:'Bearer fixture'},body:JSON.stringify({attempt_id:attempt.id})})),counts:()=>({generations,reads}),completed,requests};
}
for(const [mode,status,calls] of [['success',200,1],['repair',200,2],['invalid',502,2],['timeout',503,1],['429',429,1],['unavailable',503,1],['persistence-uncertain',200,1],['persistence-rejected',502,1],['persistence-down',503,1],['persistence-lost-response',200,1]] as const){
 test(`Writing route ${mode}: bounded inference and recovery`,async()=>{
  const h=routeHarness(mode),response=await h.run();expect(response.status).toBe(status);expect(h.counts().generations).toBe(calls);expect(h.completed[0]!.provider_calls).toBe(calls);
  const messages=h.requests[0]!.messages as {content:string}[];expect(JSON.parse(messages[1]!.content)).toMatchObject({essay_type:'opinion',task_requirements:['Give your opinion.']});
  if(mode==='invalid'){expect(h.completed.at(-1)).toMatchObject({failure_kind:'invalid_response',provider_calls:2});expect((await response.json()).error.retryable).toBe(true);}
  if(mode==='429')expect(response.headers.get('retry-after')).toBe('60');if(mode==='persistence-uncertain')expect(h.counts().reads).toBe(2);if(mode==='persistence-down')expect((await response.json()).error.retryable).toBe(true);
 });
}
for(const state of ['completed','pending','idle'] as const)test(`expired token reconciles ${state} before POST replay`,async()=>{
 let posts=0,gets=0,refresh=0;const saved={assessment:state==='completed'?{estimated_band:6}:null,ai_status:state};
 const mod=compile('src/features/writing/api.ts',name=>name.includes('/firebase/')?{getIdToken:async(force:boolean)=>{if(force)refresh++;return 'fixture'}}:name.endsWith('/client')?{ApiError,createApiClient:()=>async()=>{gets++;return saved}}:failures);
 const original=globalThis.fetch;globalThis.fetch=async()=>{posts++;return posts===1?Response.json({error:{code:'unauthorized'}},{status:401}):Response.json(saved)};
 try{expect(await (mod.assess as (uid:string,id:string)=>Promise<unknown>)('owner','essay')).toEqual(saved);expect(gets).toBe(1);expect(posts).toBe(state==='idle'?2:1);expect(refresh).toBeGreaterThan(0);}finally{globalThis.fetch=original;}
});

for(const operation of ['save','submit'] as const)for(const outcome of ['applied','unapplied','conflict'] as const)test(`${operation} HTTP 401 reconciles ${outcome} before a bounded replay`,async()=>{
 let mutations=0,reads=0,refresh=0;
 const body=operation==='save'?{essay:'Retained draft.',expected_version:1}:{expected_version:1};
 const saved={essay:outcome==='applied'?'Retained draft.':'Old draft.',version:outcome==='conflict'?2:1,status:operation==='submit'&&outcome==='applied'?'submitted':'draft'};
 const mod=compile('src/features/writing/api.ts',name=>name.includes('/firebase/')?{getIdToken:async(force:boolean)=>{if(force)refresh++;return 'fixture'}}:name.endsWith('/client')?{ApiError,createApiClient:()=>async(_path:string,_signal:unknown,options:unknown)=>{if(options){mutations++;if(mutations===1)throw new ApiError(401,'unauthorized');return saved;}reads++;return saved;}}:failures);
 const request=mod.api as (uid:string)=>(path:string,signal:unknown,options:unknown)=>Promise<unknown>;
 const result=request('owner')('/writing/attempts/id'+(operation==='submit'?'/submit':''),undefined,{method:operation==='save'?'PUT':'POST',body});
 if(outcome==='conflict')await expect(result).rejects.toMatchObject({status:401});else expect(await result).toEqual(saved);
 expect(reads).toBe(1);expect(mutations).toBe(outcome==='unapplied'?2:1);expect(refresh).toBe(1);
});
test('lost assessment response reconciles saved success without repeating inference',async()=>{
 let posts=0,reads=0;const saved={assessment:{estimated_band:6},ai_status:'completed'};
 const mod=compile('src/features/writing/api.ts',name=>name.includes('/firebase/')?{getIdToken:async()=> 'fixture'}:name.endsWith('/client')?{ApiError,createApiClient:()=>async()=>{reads++;return saved}}:failures);
 const original=globalThis.fetch;globalThis.fetch=async()=>{posts++;throw Error('response lost')};
 try{expect(await (mod.assess as (uid:string,id:string)=>Promise<unknown>)('owner','essay')).toEqual(saved);expect(posts).toBe(1);expect(reads).toBe(1);}finally{globalThis.fetch=original;}
});
for(const state of ['pending','completed'] as const)test(`transient storage HTTP 503 reconciles actual ${state} status without POST replay`,async()=>{
 let posts=0;const saved={assessment:state==='completed'?{estimated_band:6}:null,ai_status:state};
 const mod=compile('src/features/writing/api.ts',name=>name.includes('/firebase/')?{getIdToken:async()=> 'fixture'}:name.endsWith('/client')?{ApiError,createApiClient:()=>async()=>saved}:failures);
 const original=globalThis.fetch;globalThis.fetch=async()=>{posts++;return Response.json({error:{code:'writing_transport_error'}},{status:503})};
 try{expect(await (mod.assess as (uid:string,id:string)=>Promise<unknown>)('owner','essay')).toEqual(saved);expect(posts).toBe(1);}finally{globalThis.fetch=original;}
});
