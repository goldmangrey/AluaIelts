// Full local Next -> FastAPI -> signed Next internal route -> redeem -> fake adapter.
// Only copied sandbox auth, Cloudflare environment bindings and AI adapters are replaced.
import {mkdtemp,cp,symlink,mkdir,writeFile,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..'),require=createRequire(import.meta.url);
const fixture=JSON.parse(await readFile(process.env.ALUA_SECURE_BROWSER_FIXTURE,'utf8'));
const {chromium,webkit,expect}=require('@playwright/test');
const sandbox=await mkdtemp(join(tmpdir(),'alua-secure-browser-')),output=fixture.output;
await mkdir(output,{recursive:true});let server,log='',nudgeRetried=false;const checks=[];
async function file(name,text){const path=join(sandbox,name);await mkdir(dirname(path),{recursive:true});await writeFile(path,text);}
try{
 for(const name of ['src','public','package.json','tsconfig.json','next.config.ts','postcss.config.mjs'])await cp(join(root,name),join(sandbox,name),{recursive:true});
 await symlink(join(root,'node_modules'),join(sandbox,'node_modules'),'dir');
 await file('src/lib/firebase/client.ts',`import type {Auth} from 'firebase/auth';export function firebaseConfigured(){return true}export async function getFirebaseAuth():Promise<Auth>{throw Error('Local fixture only')}export async function getIdToken(){return ${JSON.stringify(fixture.token)}}`);
 await file('src/features/auth/session.ts',`'use client';import {useSyncExternalStore} from 'react';const initial={status:'loading' as const,user:null,profile:null,generation:0};const ready={status:'ready' as const,user:{uid:${JSON.stringify(fixture.uid)},email:null},profile:${JSON.stringify({uid:fixture.uid,display_name:"QA learner"})},generation:1};export function useSession(){return useSyncExternalStore(()=>()=>{},()=>ready,()=>initial)}export async function prepareGoogleAuth(){return async()=>{}}export async function retrySession(){}export async function logout(){}export async function authenticate(){}export function rejectSession(){}`);
 const env={AI_REVIEW_PROFILE:fixture.degraded?'SECURE_DEGRADED':fixture.secure?'SECURE_ENFORCED':'LEGACY_COMPAT',INTERNAL_AI_GATEWAY_ENABLED:'true',AI_GATEWAY_ENVIRONMENT:'local',AI_GATEWAY_INFERENCE_KEYS:JSON.stringify({'inference-test':'11'.repeat(32)}),AI_GATEWAY_CALLBACK_KEYS:JSON.stringify({'callback-test':'22'.repeat(32)}),AI_GATEWAY_CALLBACK_KID:'callback-test',AI_GATEWAY_CALLBACK_URL:'http://127.0.0.1:3428/api/v1/internal/ai/inference/redeem-context',GROQ_API_KEY:'local-fixture-only'};
 for(const name of ['src/app/api/internal/ai/reading/infer/route.ts','src/app/api/internal/ai/listening/infer/route.ts','src/app/api/reading/explain/route.ts','src/app/api/listening/explain/route.ts']){
  const source=await readFile(join(root,name),'utf8');
  await file(name,source.replaceAll('getCloudflareContext({async:true})',`(async()=>({env:${JSON.stringify(env)}}))()`));
 }
 const harness=await readFile(join(root,'scripts/test-ai-gateway.cjs'),'utf8');
 const provider=harness.slice(harness.indexOf('async function fakeProvider'),harness.indexOf('function load(filename)'));
 await file('src/lib/ai/adapters/groq.ts',`const directConfig={delay_ms:80};let providerCalls=0;let providerOutput:unknown;\n${provider}\nexport const groqAdapter=fakeProvider;`);
 const processEnv={...process.env,NEXT_PUBLIC_API_BASE_URL:'http://127.0.0.1:3428/api/v1'};
 for(const key of Object.keys(processEnv))if(key.startsWith('NEXT_PUBLIC_FIREBASE'))processEnv[key]='';
 async function launch(){
  server=spawn(process.execPath,[require.resolve('next/dist/bin/next'),'dev','--webpack','--hostname','127.0.0.1','--port','3328'],{cwd:sandbox,env:processEnv,stdio:['ignore','pipe','pipe']});
  server.stdout.on('data',v=>{log+=v});server.stderr.on('data',v=>{log+=v});
  for(let n=0;n<180;n++){
   if(server.exitCode!==null)throw Error('Next exited before readiness');
   try{if((await fetch(`http://127.0.0.1:3328/reading/attempts/${fixture.desktop.reading}/review`)).ok){await new Promise(r=>setTimeout(r,1200));if(server.exitCode===null)return;}}catch{}
   await new Promise(r=>setTimeout(r,250));
  }throw Error('Next readiness timed out');
 }
 try{await launch();}catch(error){
  if(server.exitCode!==1||!log.includes('This command stopped to show the upgrade recommendation. Retry the same command'))throw error;
  nudgeRetried=true;await launch();
 }
 for(const [name,engine,viewport]of [['desktop',chromium,{width:1366,height:768}],['mobile',webkit,{width:390,height:844}]]){
  const browser=await engine.launch({headless:true});
  try{
   const context=await browser.newContext({viewport}),page=await context.newPage();page.setDefaultTimeout(30000);
   await page.route('**/*',r=>r.request().url().startsWith('blob:')||['localhost','127.0.0.1'].includes(new URL(r.request().url()).hostname)?r.continue():r.abort());
   const ids=fixture[name];let reviews=0;console.log('Browser scenario',name,fixture.degraded?'degraded':fixture.secure?'secure':'legacy');
   if(fixture.secure){
    for(const kind of ['reading','listening'])for(const suffix of ['', '/', '?bypass=1']){
     const denied=await page.request.post(`http://127.0.0.1:3328/api/${kind}/explain${suffix}`,{headers:{Authorization:`Bearer ${fixture.token}`},data:{attempt_id:fixture[name][kind],question_id:'q1',question_number:1}});
     expect(denied.status()).toBe(410);
    }
    for(const kind of ['reading','listening']){
     const encoded=await page.request.post(`http://127.0.0.1:3328/api/${kind}/%65xplain`,{headers:{Authorization:`Bearer ${fixture.token}`},data:{}});expect([404,410]).toContain(encoded.status());
     for(const method of ['GET','PUT']){
      const wrong=await page.request.fetch(`http://127.0.0.1:3328/api/${kind}/explain`,{method,headers:{Authorization:`Bearer ${fixture.token}`}});expect(wrong.status()).toBe(405);
     }
    }
    for(const prefix of ['','api/v1/']){
     const denied=await page.request.post(`http://127.0.0.1:3328/api/alua/${prefix}internal/ai/inference/redeem-context`,{headers:{Authorization:`Bearer ${fixture.token}`},data:{}});expect(denied.status()).toBe(403);
    }
   }

   page.on('request',r=>{if(/\/api\/(reading|listening)\/review$/.test(r.url()))reviews++;});
   if(fixture.degraded){
    await page.goto(`http://127.0.0.1:3328/reading/attempts/${ids.reading}/review?question=cambridge-07-test-01-q-07`);
    await expect(page.getByRole('region',{name:'AI explanation for question 7'}).getByRole('button',{name:'Show in passage'})).toBeVisible();
    await go(6);await page.getByRole('button',{name:'Explain question 6 with AI',exact:true}).click();
    await expect(page.getByRole('region',{name:'AI explanation for question 6'}).getByRole('alert')).toBeVisible();
    await page.goto(`http://127.0.0.1:3328/listening/attempts/${ids.listening}/review?question=1`);
    const saved=page.locator('#question-1').getByRole('button',{name:'View AI Explanation'});await expect(saved).toHaveAttribute('aria-expanded','true');
    const panel=page.getByRole('region',{name:'AI explanation for question 1'});await expect(panel.getByRole('button',{name:'Play Moment',exact:true})).toBeVisible();
    await panel.getByRole('button',{name:'Play Moment',exact:true}).click();await expect.poll(()=>page.locator('audio').first().evaluate(el=>el.currentTime)).toBeGreaterThan(.4);
    await go(2);await expect.poll(()=>page.locator('audio').first().evaluate(el=>el.paused)).toBe(true);
    checks.push({name,mode:'degraded',passed:true,saved_reads:true,new_generation_denied:true});
    await context.close();continue;
   }

   async function go(number){await page.getByRole('button',{name:'Question navigator',exact:true}).click();await page.getByRole('button',{name:page.url().includes('/listening/')?`Go to question ${number}`:new RegExp('^Question '+number+','),exact:true}).click();}
   await page.goto(`http://127.0.0.1:3328/reading/attempts/${ids.reading}/review?question=cambridge-07-test-01-q-07`);
   await expect(page.getByRole('button',{name:'Question navigator',exact:true})).toBeVisible();
   await go(1);await expect(page.getByRole('button',{name:'Explain question 1 with AI',exact:true})).toHaveCount(0);
   await go(7);const explain=page.getByRole('button',{name:/^(Explain question 7 with AI|View AI explanation for question 7)$/});
   await explain.click();const card=page.getByRole('region',{name:'AI explanation for question 7',exact:true});
   await expect(card.getByRole('button',{name:'Show in passage'})).toBeVisible();
   const before=reviews;await explain.click();await explain.click();await expect(card).toBeVisible();expect(reviews).toBe(before);
   await page.reload();await expect(page.getByRole('region',{name:'AI explanation for question 7'}).getByRole('button',{name:'Show in passage'})).toBeVisible();expect(reviews).toBe(before);
   await go(8);await page.getByRole('button',{name:'Explain question 8 with AI',exact:true}).click();
   await expect(page.getByRole('region',{name:'AI explanation for question 8'}).getByRole('heading',{name:'Finding the answer'})).toBeVisible();
   await go(9);await page.getByRole('button',{name:'Explain question 9 with AI',exact:true}).click();
   await expect(page.getByRole('region',{name:'AI explanation for question 9'})).toContainText('Подсветка недоступна');
   await go(6);let fail=true;
   await page.route('**/api/reading/review',r=>fail?r.fulfill({status:503,json:{error:{code:'reading_ai_unavailable'}}}):r.continue());
   await page.getByRole('button',{name:'Explain question 6 with AI',exact:true}).click();
   const errorCard=page.getByRole('region',{name:'AI explanation for question 6'});await expect(errorCard.getByRole('alert')).toBeVisible();
   fail=false;await page.unroute('**/api/reading/review');
   await page.route('**/api/reading/review',r=>r.fulfill({status:429,headers:{'Retry-After':'1'},json:{error:{code:'ai_review_rate_limited'}}}));
   await errorCard.getByRole('button',{name:'Retry',exact:true}).click();await expect(errorCard.getByRole('alert')).toBeVisible();
   await page.unroute('**/api/reading/review');
   await errorCard.getByRole('button',{name:'Retry',exact:true}).click();await expect(errorCard.getByRole('button',{name:'Show in passage'})).toBeVisible();
   await page.unroute('**/api/reading/review');
   const historicalBefore=reviews;
   await page.goto(`http://127.0.0.1:3328/reading/attempts/${ids.reading_history}/review?question=cambridge-07-test-01-q-07`);
   await expect(page.getByRole('region',{name:'AI explanation for question 7'})).toContainText('Your answer is correct');expect(reviews).toBe(historicalBefore);
   await page.screenshot({path:join(output,`${name}-reading.png`),fullPage:true});
   await page.goto(`http://127.0.0.1:3328/listening/attempts/${ids.listening}/review?question=1`);
   await expect(page.getByRole('button',{name:'Question navigator',exact:true})).toBeVisible();
   const open=page.locator('#question-1').getByRole('button',{name:/^(Explain with AI|View AI Explanation)$/});
   if(await open.getAttribute('aria-expanded')!=='true')await open.click();
   const panel=page.getByRole('region',{name:'AI explanation for question 1',exact:true});await expect(panel.getByRole('button',{name:'Play Moment',exact:true})).toBeVisible();
   const audio=page.locator('audio').first();
   await page.getByRole('button',{name:'Forward 5 seconds',exact:true}).click();
   await expect.poll(()=>audio.evaluate(el=>!el.seeking&&el.readyState>=2)).toBe(true);
   const originTime=await audio.evaluate(el=>el.currentTime);expect(originTime).toBeGreaterThan(.4);
   await panel.getByRole('button',{name:'Play Moment',exact:true}).click();
   try{await expect.poll(()=>audio.evaluate(el=>el.currentTime)).toBeGreaterThan(.4);}catch(error){console.error('Audio playback diagnostic',await audio.evaluate(el=>({time:el.currentTime,paused:el.paused,ready:el.readyState,seeking:el.seeking,error:el.error?.code})));throw error;}
   await panel.getByRole('button',{name:'Loop Moment',exact:true}).click();await expect(panel.getByRole('button',{name:'Loop Moment'})).toHaveAttribute('aria-pressed','true');
   await go(2);await expect.poll(()=>audio.evaluate(el=>el.paused)).toBe(true);
   await expect.poll(async()=>Math.abs(await audio.evaluate(el=>el.currentTime)-originTime)).toBeLessThan(.3);
   const q2=page.locator('#question-2').getByRole('button',{name:/^(Explain with AI|View AI Explanation)$/});if(await q2.getAttribute('aria-expanded')!=='true')await q2.click();
   await expect(page.getByRole('region',{name:'AI explanation for question 2'}).getByRole('button',{name:'Play Moment'})).toBeVisible();
   await page.reload();await expect(page.getByRole('button',{name:'Question navigator',exact:true})).toBeVisible();
   await go(1);const saved=page.locator('#question-1').getByRole('button',{name:'View AI Explanation'});await expect(saved).toHaveAttribute('aria-expanded','true');
   await expect(page.getByRole('region',{name:'AI explanation for question 1'}).getByRole('button',{name:'Play Moment'})).toBeVisible();
   const beforeHistory=reviews;await page.goto(`http://127.0.0.1:3328/listening/attempts/${ids.listening_history}/review?question=1`);
   const historical=page.locator('#question-1').getByRole('button',{name:'View AI Explanation'});await expect(historical).toHaveAttribute('aria-expanded','true');
   await expect(page.getByRole('region',{name:'AI explanation for question 1'})).toContainText('Исторический');expect(reviews).toBe(beforeHistory);
   await page.screenshot({path:join(output,`${name}-listening.png`),fullPage:true});
   await page.goto(`http://127.0.0.1:3328/reading/attempts/${ids.reading_active}`);
   await expect(page.getByRole('button',{name:'Finish',exact:true})).toBeVisible();
   if(await page.getByRole('button',{name:'Questions',exact:true}).isVisible())await page.getByRole('button',{name:'Questions',exact:true}).click();
   await page.getByLabel('Answer 1',{exact:true}).fill('lettuces');
   await expect(page.locator('.save-status')).toHaveText('All changes saved');
   await page.reload();await expect(page.getByLabel('Answer 1',{exact:true})).toHaveValue('lettuces');
   await page.getByRole('button',{name:'Finish',exact:true}).click();await page.getByRole('button',{name:'Finish test',exact:true}).click();
   await page.waitForURL(/\/result$/);await expect(page.getByRole('region',{name:'Test result'})).toBeVisible();
   const readingScore=await page.request.get(`http://127.0.0.1:3428/api/v1/reading/attempts/${ids.reading_active}/result`,{headers:{Authorization:`Bearer ${fixture.token}`}});expect((await readingScore.json()).raw_score).toBe(1);
   await page.goto(`http://127.0.0.1:3328/listening/attempts/${ids.listening_active}`);
   await expect(page.getByRole('button',{name:'Finish',exact:true})).toBeVisible();
   if(await page.getByRole('button',{name:'Questions',exact:true}).isVisible())await page.getByRole('button',{name:'Questions',exact:true}).click();
   await page.getByLabel('Question 1',{exact:true}).fill('shopping');
   await page.waitForTimeout(400);await page.reload();await expect(page.getByLabel('Question 1',{exact:true})).toHaveValue('shopping');
   await page.getByRole('button',{name:'Finish',exact:true}).click();await page.getByRole('button',{name:'Finish and view results',exact:true}).click();
   await page.waitForURL(/\/results$/);
   const listeningScore=await page.request.get(`http://127.0.0.1:3428/api/v1/listening/attempts/${ids.listening_active}/result`,{headers:{Authorization:`Bearer ${fixture.token}`}});expect((await listeningScore.json()).correct_count).toBe(1);
   checks.push({name,mode:fixture.secure?'secure':'legacy',passed:true,review_requests:reviews,submit_autosave:true});
   await context.close();
  }finally{await browser.close();}
 }
 await writeFile(join(output,'results.json'),JSON.stringify({checks,nudgeRetried},null,2));console.log(JSON.stringify({checks,nudgeRetried}));
}finally{
 await writeFile(join(output,'next.log'),log);
 if(server){server.kill('SIGTERM');if(server.exitCode===null)await new Promise(r=>server.once('exit',r));}
 await rm(sandbox,{recursive:true,force:true});
}
