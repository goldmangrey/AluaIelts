/* Disposable browser QA. Auth is stubbed only in a copied UI; FastAPI auth/ownership are real. */
import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const __dirname=path.dirname(fileURLToPath(import.meta.url));
const web=path.resolve(__dirname,'..'),req=createRequire(web+'/package.json'),ts=req('typescript'),{chromium,webkit,expect}=req('@playwright/test');
const fixture=JSON.parse(fs.readFileSync(process.argv[2])),live=process.env.ALUA_WRITING_LIVE==='1',native=process.env.ALUA_WRITING_NATIVE==='1',output=process.env.ALUA_WRITING_QA_OUTPUT??path.resolve(web,process.env.ALUA_WRITING_INCIDENT==='1'?'../docs/writing-ai-incident':'../docs/writing-task2');fs.mkdirSync(output,{recursive:true});
process.env.NEXT_PUBLIC_API_BASE_URL='http://127.0.0.1:3439/api/v1';
if(process.env.ALUA_WRITING_INCIDENT==='1'&&live)throw Error('No live inference is authorized for this incident');
const modules=new Map(),events=[];let platform,ui,failed=false,modelCalls=0,routeCalls=0;
function load(file){if(modules.has(file))return modules.get(file);const exports={};modules.set(file,exports);const code=ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,esModuleInterop:true}}).outputText;new Function('require','exports','process',code)(id=>{
 if(id==='@opennextjs/cloudflare')return {getCloudflareContext:async()=>({env:platform?.env??{GROQ_API_KEY:'mock'}})};
 if(id.startsWith('.')||id.startsWith('@/')){const p=id.startsWith('@/')?web+'/src/'+id.slice(2):path.resolve(path.dirname(file),id);return load([p+'.ts',p+'/index.ts',p].find(f=>fs.existsSync(f)&&fs.statSync(f).isFile()));}return req(id);
},exports,process);return exports;}
(async()=>{const temp=fs.mkdtempSync('/tmp/alua-writing-ui-');const results=[];const counter=temp+'/model-count';const calls=()=>native?(fs.existsSync(counter)?Number(fs.readFileSync(counter,'utf8')):0):modelCalls;try{
 if(live&&!native){const config=temp+'/wrangler.json';fs.writeFileSync(config,JSON.stringify({name:'alua-writing-local-qa',compatibility_date:'2026-10-23',compatibility_flags:['nodejs_compat'],ai:{binding:'AI',remote:true}}));platform=await req('wrangler').getPlatformProxy({configPath:config,persist:false,remoteBindings:true,envFiles:[]});}
 const orchestrator=load(web+'/src/lib/ai/orchestrator.ts'),common=load(web+'/src/lib/ai/adapters/common.ts');
 if(live){const adapter=load(web+'/src/lib/ai/adapters/cloudflare.ts').cloudflareAdapter;orchestrator.ai=orchestrator.createAI({adapters:{cloudflare:async(...args)=>{if(modelCalls>=1)throw Error('Live run budget exhausted');modelCalls++;return adapter(...args)}},log:e=>{events.push(e);console.log('Writing live provider:',e.provider,e.outcome,e.fallback_reason)}});}
 if(!live){const mock=async()=>{modelCalls++;if(failed)throw new common.ProviderError(503,true,'synthetic_failure');const raw={criteria:Object.fromEntries(fixture.review.criteria.map(c=>[c.name,{strength:'An intelligible relevant point.',limitation:null,descriptor_fit:'Synthetic descriptor fit for lifecycle verification.',evidence:['s0'],band:c.band,improvement:{candidate_id:'s0',action:c.improvement}}])),issues:[]};return {response:JSON.stringify(raw)}};orchestrator.ai=orchestrator.createAI({adapters:{groq:mock,cloudflare:mock},log:e=>events.push(e)});}
 const contracts=load(web+'/src/features/writing/contract.ts');
 if(live){const original=contracts.validateModelReview??contracts.validateReview;const name=contracts.validateModelReview?'validateModelReview':'validateReview';contracts[name]=(raw,essay)=>{try{return original(raw,essay)}catch(e){fs.writeFileSync('/tmp/alua-writing-live-output.json',JSON.stringify({raw,reason:e.message}),{mode:0o600});console.log('Writing synthetic live validation:',e.message);throw e}};}
 const handler=load(web+'/src/app/api/writing/assess/route.ts').POST;
 const allTasks=(await (await fetch(process.env.NEXT_PUBLIC_API_BASE_URL+'/writing/tasks',{headers:{authorization:'Bearer '+fixture.token}})).json()).items;
 for(const name of ['src','public','package.json','tsconfig.json','next.config.ts','postcss.config.mjs'])fs.cpSync(web+'/'+name,temp+'/'+name,{recursive:true});fs.symlinkSync(web+'/node_modules',temp+'/node_modules','dir');
 if(native){fs.copyFileSync(web+'/wrangler.jsonc',temp+'/wrangler.jsonc');const adapterFile=temp+'/src/lib/ai/adapters/cloudflare.ts';let code=fs.readFileSync(adapterFile,'utf8').replace('export const cloudflareAdapter: Adapter','const underlyingAdapter: Adapter');code+=`export const cloudflareAdapter:Adapter=async(...args)=>{const fs=await import('node:fs');const counter=${JSON.stringify(counter)};const count=fs.existsSync(counter)?Number(fs.readFileSync(counter,'utf8')):0;if(count>=1)throw new ProviderError(503,false,'live_budget');fs.writeFileSync(counter,String(count+1),{mode:0o600});return underlyingAdapter(...args);};`;fs.writeFileSync(adapterFile,code);}

 fs.writeFileSync(temp+'/src/lib/firebase/client.ts',`import type {Auth} from 'firebase/auth';export function firebaseConfigured(){return true}export async function getFirebaseAuth():Promise<Auth>{throw Error('QA only')}export async function getIdToken(){return ${JSON.stringify(fixture.token)}}`);
 fs.writeFileSync(temp+'/src/features/auth/session.ts',`'use client';import {useSyncExternalStore} from 'react';const initial={status:'loading' as const,user:null,profile:null,generation:0};const ready={status:'ready' as const,user:{uid:${JSON.stringify(fixture.uid)},email:null},profile:null,generation:1};export function useSession(){return useSyncExternalStore(()=>()=>{},()=>ready,()=>initial)}export async function prepareGoogleAuth(){return async()=>{}}export async function retrySession(){}export async function logout(){}export async function authenticate(){}export function rejectSession(){}`);
 ui=spawn(process.execPath,[req.resolve('next/dist/bin/next'),'dev','--webpack','--hostname','127.0.0.1','--port','3339'],{cwd:temp,env:Object.fromEntries(Object.entries({...process.env,CI:'1'}).filter(([key])=>['PATH','HOME','TMPDIR','PLAYWRIGHT_BROWSERS_PATH','NEXT_PUBLIC_API_BASE_URL','CI','NEXT_TELEMETRY_DISABLED'].includes(key))),stdio:['ignore','pipe','pipe']});ui.stdout.on('data',d=>{if(native)fs.appendFileSync('/tmp/alua-writing-native.log',d)});ui.stderr.on('data',d=>{if(native)fs.appendFileSync('/tmp/alua-writing-native.log',d)});
 for(let n=0;n<150;n++){try{if((await fetch('http://127.0.0.1:3339')).ok)break;}catch{}await new Promise(r=>setTimeout(r,200));if(n===149)throw Error('UI unavailable');}
 const engines=live?[['live-desktop',chromium,{width:1366,height:900}]]:[['desktop',chromium,{width:1440,height:900}],['mobile',webkit,{width:390,height:844}]];
 for(const [name,engine,viewport]of engines){const browser=await engine.launch();try{
  const context=await browser.newContext({viewport,colorScheme:'dark'}),page=await context.newPage();page.setDefaultTimeout(30000);let uiFailure;const errors=[];page.on('pageerror',e=>errors.push(e.message));
  if(!native)await page.route('**/api/writing/assess',async r=>{routeCalls++;if(uiFailure)return r.fulfill(uiFailure);const request=r.request();const response=await handler(new Request(request.url(),{method:'POST',headers:request.headers(),body:request.postData()}));await r.fulfill({status:response.status,headers:Object.fromEntries(response.headers),body:await response.text()})});
  if(process.env.ALUA_WRITING_INCIDENT==='1'){for(const reference of ['','reading','listening']){await page.goto('http://127.0.0.1:3339/'+reference);await page.locator('main').waitFor();if(reference==='reading')await page.locator('a[href="/reading/cambridge-4"]').waitFor();if(reference==='listening')await page.getByRole('heading',{name:'Cambridge 04',exact:true}).waitFor();await page.screenshot({path:output+'/'+name+'-reference-'+(reference||'home')+'.png'});}}
  const targetTask=allTasks.find(t=>t.id==='writing-t2-000004');expect(targetTask).toBeTruthy();
  const taskCard=()=>page.getByRole('button').filter({has:page.getByRole('heading',{name:targetTask.title,exact:true})});
  await page.goto('http://127.0.0.1:3339/writing');await expect(page.locator('main button').filter({has:page.locator('h2')})).toHaveCount(new Set(allTasks.map(t=>t.topic_id)).size);
  await page.screenshot({path:output+'/'+name+'-topics.png',fullPage:false});
  await page.goto('http://127.0.0.1:3339/writing#topic='+targetTask.topic_id);await taskCard().click();
  const textarea=page.getByLabel('Your essay',{exact:true});await expect(textarea).toBeVisible();await textarea.fill('A short draft.');await expect(page.getByRole('button',{name:'Submit for AI Review',exact:true})).toBeDisabled();await expect(page.locator('#save-status')).toHaveText('All changes saved');
  await page.reload();await expect(textarea).toHaveValue('A short draft.');
  // Delay save response while typing a newer revision: no old response may replace it.
  let delayed=false;await page.route('**/api/alua/writing/attempts/*',async r=>{if(r.request().method()==='PUT'&&!delayed){delayed=true;const response=await r.fetch();await new Promise(resolve=>setTimeout(resolve,900));await r.fulfill({response});}else await r.continue()});
  await textarea.fill('An intermediate draft.');await page.waitForTimeout(800);await textarea.fill(fixture.essay);await expect(page.locator('#save-status')).toHaveText('All changes saved');await expect(textarea).toHaveValue(fixture.essay);
  await page.reload();await expect(textarea).toHaveValue(fixture.essay);await page.screenshot({path:output+'/'+name+'-editor.png',fullPage:false});
  if(!live)failed=true;
  await page.getByRole('button',{name:'Submit for AI Review',exact:true}).click();await expect(page).toHaveURL(/\/results$/,{timeout:90000});
  if(!live){const retry=page.getByRole('button',{name:'Try again',exact:true});await expect(retry).toBeVisible();await expect(page.getByText('We could not review your essay right now. Your work is saved, and you can try again.')).toBeVisible();await expect(page.getByText('AI_UNAVAILABLE',{exact:false})).toHaveCount(0);await page.screenshot({path:output+'/'+name+'-unavailable.png'});
   if(process.env.ALUA_WRITING_INCIDENT==='1'){
    uiFailure={status:502,json:{error:{code:'writing_invalid_response',kind:'invalid_response',source:'provider',retryable:true}}};await retry.click();await expect(page.getByText('AI could not prepare a reliable assessment. Your essay is saved.')).toBeVisible();
    uiFailure={status:429,headers:{'Retry-After':'2'},json:{error:{code:'writing_provider_rate_limited',kind:'rate_limited',source:'provider',retryable:true}}};await retry.click();await expect(retry).toBeDisabled();await page.screenshot({path:output+'/'+name+'-rate-limited.png'});const requests=routeCalls;await page.reload();await expect(page.getByText('AI review is temporarily unavailable because of a request limit. Your essay is saved.')).toBeVisible();expect(routeCalls).toBe(requests);await expect(retry).toBeEnabled({timeout:5000});uiFailure=undefined;
   }
   failed=false;await expect(retry).toBeEnabled({timeout:35000});await retry.click();}
  const band=page.locator('strong').filter({hasText:/^[1-9](?:\.\d)?$/});
  if(live){try{await expect(band).toBeVisible({timeout:80000})}catch{modelCalls=calls();results.push({name,valid:false,modelCalls});break;}}
  else await expect(band).toHaveText('6.0');
  const saved=await (await page.request.get(process.env.NEXT_PUBLIC_API_BASE_URL+'/writing/attempts/'+page.url().split('/').at(-2),{headers:{authorization:'Bearer '+fixture.token}})).json();expect(saved.assessment).toBeTruthy();
  console.log('Writing QA result',name);modelCalls=calls();const before=modelCalls;await page.reload();await expect(band).toBeVisible();expect(calls()).toBe(before);
  await page.getByRole('button',{name:'Review mistakes',exact:true}).click();if(saved.assessment.issues.length){await page.locator('button[data-kind]').first().click();await expect(page.getByRole('heading',{name:'Better version',exact:true})).toBeVisible();}
  await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:output+'/'+name+'-result.png',fullPage:false});
  const cached=await handler(new Request('http://127.0.0.1:3339/api/writing/assess',{method:'POST',headers:{authorization:'Bearer '+fixture.token,'Content-Type':'application/json'},body:JSON.stringify({attempt_id:saved.id})}));console.log('Writing QA cached',cached.status);expect(cached.status).toBe(200);expect(calls()).toBe(before);
  if(!live){
   const currentURL=page.url(),beforeRecovery=routeCalls;
   // Render recovery against synthetic saved states; this never starts inference.
   const endpoint='**/api/alua/writing/attempts/'+saved.id;
   let recoveryReads=0;
   await page.route(endpoint,r=>{recoveryReads++;return r.fulfill({json:{...saved,assessment:null,ai_status:recoveryReads<3?'pending':'transport_error',recovery:{retryable:recoveryReads>=3,retry_at:recoveryReads<3?new Date(Date.now()+3000).toISOString():null}}})});
   await page.reload();await expect(page.getByRole('button',{name:'Check saved result',exact:true})).toBeVisible();
   await page.screenshot({path:output+'/'+name+'-pending.png'});
   await expect(page.getByRole('button',{name:'Try again',exact:true})).toBeEnabled({timeout:15000});expect(routeCalls).toBe(beforeRecovery);
   await page.screenshot({path:output+'/'+name+'-recovered.png'});
   const failureKey=JSON.stringify(['alua:writing:failure:v1',fixture.uid,saved.id]);
   await page.evaluate(key=>sessionStorage.setItem(key,JSON.stringify({expires:Date.now()+60000,failure:{kind:'rate_limited',source:'application',retryable:true,retryAt:Date.now()+4000}})),failureKey);
   await page.reload();await expect(page.getByRole('button',{name:'Try again',exact:true})).toBeDisabled();
   await expect(page.getByRole('button',{name:'Try again',exact:true})).toBeEnabled({timeout:6000});
   await page.evaluate(key=>sessionStorage.setItem(key,JSON.stringify({expires:Date.now()+60000,failure:{kind:'rate_limited',source:'application',retryable:false,attemptLimit:true}})),failureKey);
   await page.reload();await expect(page.getByRole('button',{name:'Try again',exact:true})).toBeEnabled();
   expect(routeCalls).toBe(beforeRecovery);

   await page.unroute(endpoint);await page.goto(currentURL);await expect(band).toBeVisible();
   const tab=await context.newPage();await tab.goto(currentURL);await expect(tab.locator('strong').filter({hasText:/^[1-9](?:\.\d)?$/})).toBeVisible();expect(routeCalls).toBe(beforeRecovery);await tab.close();
  }
  console.log('Writing QA retake',name);await page.getByRole('button',{name:'Try again on this topic',exact:true}).click();await expect(page.getByLabel('Your essay',{exact:true})).toHaveValue('');
  await page.getByLabel('Your essay',{exact:true}).fill('Second version saved.');await expect(page.locator('#save-status')).toHaveText('All changes saved');await page.goto('http://127.0.0.1:3339/writing#topic='+targetTask.topic_id);await taskCard().click();await expect(page.getByLabel('Your essay',{exact:true})).toHaveValue('Second version saved.');
  if(!live&&name==='desktop'){await page.getByLabel('Your essay',{exact:true}).fill(fixture.essay+'\n\nThis revision includes an additional practical example.');await page.getByRole('button',{name:'Submit for AI Review',exact:true}).click();await expect(page).toHaveURL(/\/results$/,{timeout:30000});await expect(band).toHaveText('6.0');await page.getByLabel('Compare with a previous attempt',{exact:true}).selectOption(saved.id);await expect(page.getByLabel('Compare with a previous attempt',{exact:true})).toHaveValue(saved.id);}
  console.log('Writing QA navigation',name);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);expect(errors).toEqual([]);
  const visual=await page.evaluate(()=>({pageBackground:getComputedStyle(document.body).backgroundColor,mainBackground:getComputedStyle(document.querySelector('main')).backgroundColor,overflow:document.documentElement.scrollWidth>innerWidth}));expect(visual.pageBackground).toBe('rgb(255, 255, 255)');expect(visual.overflow).toBe(false);results.push({name,visual,valid:true,band:saved.assessment.estimated_band,provider:saved.assessment.provider,model:saved.assessment.model,issues:saved.assessment.issues.length,cached:true,modelCalls});
 }finally{await browser.close();}}
 fs.writeFileSync(output+'/'+(live?'live':'browser')+'-result.json',JSON.stringify({live,actualNewLiveCalls:live?modelCalls:0,modelCalls,routeCalls,events,results},null,2));console.log(JSON.stringify({live,modelCalls,results}));if(!results.length||results.some(r=>!r.valid))process.exitCode=1;
 }finally{if(ui&&ui.exitCode===null){ui.kill('SIGTERM');await new Promise(r=>ui.once('exit',r));}await platform?.dispose();fs.rmSync(temp,{recursive:true,force:true,maxRetries:5,retryDelay:200});}
})().catch(e=>{console.error('Writing QA:',e.message);process.exitCode=1});
