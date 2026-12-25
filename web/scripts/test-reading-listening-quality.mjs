/** Real React question renderers, real browser inputs, no production/auth/AI network.
 * First run backend/scripts/validate_reading_listening.py --fixtures work/stage1/fixtures.json.
 * Writes browser-entered answers for the real API roundtrip test.
 */
import {mkdtemp,cp,symlink,mkdir,writeFile,readFile,rm} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {tmpdir} from 'node:os';
import {resolve,dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
const web=resolve(dirname(fileURLToPath(import.meta.url)),'..'),repo=dirname(web),out=join(repo,'work/stage1');
const require=createRequire(join(web,'package.json')),{chromium}=require('@playwright/test');
const fixtures=JSON.parse(await readFile(join(out,'fixtures.json'),'utf8')).filter(f=>f.open);
const temp=await mkdtemp(join(tmpdir(),'alua-quality-'));let server,browser;
const port=3491,base=`http://127.0.0.1:${port}`;
const answers=[],results=[];
try{
 for(const name of ['src','public','package.json','tsconfig.json','next.config.ts','postcss.config.mjs'])await cp(join(web,name),join(temp,name),{recursive:true});
 await symlink(join(web,'node_modules'),join(temp,'node_modules'),'dir');
 await writeFile(join(temp,'src/lib/firebase/client.ts'),"export const firebaseConfigured=()=>false;export const getIdToken=async()=> 'stage1-fixture'; export async function getFirebaseAuth(){throw Error('No Firebase in quality tests')}");
 await mkdir(join(temp,'src/app/stage1-quality'),{recursive:true});
 await writeFile(join(temp,'src/app/stage1-quality/page.tsx'),`"use client";
import {useEffect,useState} from 'react';
import {QuestionGroup} from '@/features/reading/exam/question-renderer';
import {WorkspaceQuestions} from '@/features/listening/workspace-questions';
import {AssetLoaderContext} from '@/features/reading/exam/asset-image';
const loadAsset=async(id:string)=>{const r=await fetch('/__quality_asset/'+encodeURIComponent(id));if(!r.ok)throw Error('Missing asset');return r.blob()};
export default function Quality(){
 const [fixture,setFixture]=useState<any>(),[answers,setAnswers]=useState<Record<string,string>>({});
 useEffect(()=>{const handler=(e:Event)=>{setFixture((e as CustomEvent).detail);setAnswers({})};window.addEventListener('quality-exam',handler);return()=>window.removeEventListener('quality-exam',handler)},[]);
 if(!fixture)return <main id="quality-ready">Ready</main>;
 const change=(changes:Record<string,string>)=>setAnswers(old=>({...old,...changes}));
 const actions={answers,review:new Set<string>(),locked:new Set<string>(),disabled:false,change,toggleReview:()=>{},register:()=>{},focus:()=>{}};
 return <main data-quality-exam={fixture.id}><AssetLoaderContext.Provider value={loadAsset}>
 {fixture.skill==='reading'?fixture.exam.passages.flatMap((p:any)=>p.question_groups.map((g:any)=><div key={g.id} data-quality-group={g.id}><QuestionGroup group={g} uid="stage1" active actions={actions}/></div>)):
 fixture.exam.parts.map((p:any)=><WorkspaceQuestions key={p.part_number} exam={fixture.exam} part={p.part_number} current={(p.part_number-1)*10+1} navigation={0} uid="stage1" id={fixture.id} answers={answers} onAnswer={(id,value)=>change({[id]:value})} onFocus={()=>{}} disabled={false}/>)}
 </AssetLoaderContext.Provider><output id="quality-answers">{JSON.stringify(answers)}</output></main>;
}`);
 const log=await import('node:fs');const logfile=log.openSync(join(out,'browser-server.log'),'w');
 server=spawn(process.execPath,[require.resolve('next/dist/bin/next'),'dev','--webpack','--hostname','127.0.0.1','--port',String(port)],{cwd:temp,env:{PATH:process.env.PATH,HOME:process.env.HOME,TMPDIR:temp,LC_ALL:'C',CI:'1',NEXT_TELEMETRY_DISABLED:'1',NEXT_PUBLIC_API_BASE_URL:`${base}/api/v1`},stdio:['ignore',logfile,logfile]});
 for(let n=0;n<120;n++){try{if((await fetch(base+'/stage1-quality')).ok)break}catch{}await new Promise(r=>setTimeout(r,500));if(n===119)throw Error('Sandbox did not start')}
 browser=await chromium.launch({headless:true});
 const context=await browser.newContext({viewport:{width:1440,height:900},serviceWorkers:'block'}),page=await context.newPage();
 let fixture;const pageErrors=[];page.on('pageerror',e=>pageErrors.push(e.message));
 await page.route('**/*',async route=>{
  const u=new URL(route.request().url());if(u.hostname!=='127.0.0.1')return route.abort();
  let asset;
  if(u.pathname.startsWith('/__quality_asset/')){
   const id=decodeURIComponent(u.pathname.split('/').at(-1));asset=fixture?.exam.passages.flatMap(p=>p.question_groups.flatMap(g=>g.assets)).find(a=>a.id===id);
   if(asset)return route.fulfill({path:join(repo,'backend/app/content/reading_v1',asset.path),contentType:'image/png'});
   return route.fulfill({status:404});
  }
  if(u.pathname.startsWith('/api/alua/')){
   const id=decodeURIComponent(u.pathname.split('/').at(-1));asset=fixture?.exam.assets?.find(a=>a.asset_id===id);
   if(asset)return route.fulfill({path:join(repo,'backend/app/content/listening_v1',asset.relative_path),contentType:asset.relative_path.endsWith('.jpg')?'image/jpeg':'image/png'});
   return route.fulfill({status:404,json:{error:{code:'fixture_route_not_found'}}});
  }
  return route.continue();
 });
 await page.goto(base+'/stage1-quality');await page.waitForSelector('#quality-ready');
 for(fixture of fixtures){
  console.log('Checking',fixture.skill,fixture.id);const fail=[];await page.evaluate(f=>window.dispatchEvent(new CustomEvent('quality-exam',{detail:{id:f.id,skill:f.skill,exam:f.exam}})),fixture);
  await page.waitForSelector(`[data-quality-exam="${fixture.id}"]`);
  if(fixture.skill==='reading'){
   for(const p of fixture.exam.passages)for(const g of p.question_groups){
    const group=page.locator(`div[data-quality-group="${g.id}"]`);
    const multi=g.type==='multiple_choice_multiple'&&g.options.length>0;
    if(multi){
     for(const value of new Set(g.questions.map(q=>fixture.answers[q.id]))){const target=group.locator('label').filter({hasText:new RegExp('^'+value+'\\s')}).locator('input[type="checkbox"]');await target.check();}
     continue;
    }
    for(const q of g.questions){
     const value=fixture.answers[q.id],field=page.locator(`input[aria-label="Answer ${q.number}"]`),buttons=page.locator(`span.answer-choices[aria-label="Answer ${q.number}"]`);
     if(await field.count())await field.fill(value);
     else if(await buttons.count())await buttons.getByRole('button',{name:value,exact:true}).click();
     else {const radio=page.locator(`input[type="radio"][name="${q.id}"][value="${value}"]`);if(await radio.count())await radio.check();else fail.push(q.id+': no input');}
    }
   }
  }else{
   for(const p of fixture.exam.parts)for(const g of p.groups)for(const q of g.questions){
    const value=fixture.answers[q.question_id];
    if(q.input_type==='text')await page.locator(`input[id="${q.question_id}"]`).fill(value);
    else for(const choice of value.split(/\s+/)){const target=page.locator(`input[name="${q.question_id}"][value="${choice}"]`);await target.check();}
   }
  }
  const actual=JSON.parse(await page.locator('#quality-answers').innerText());
  for(const [id,value]of Object.entries(fixture.answers))if(actual[id]!==value)fail.push(id+': saved control value differs');
  await page.waitForTimeout(30);
  const broken=await page.locator('img').evaluateAll(images=>images.filter(i=>!i.complete||i.naturalWidth===0).length);
  const alerts=(await page.getByRole('alert').allTextContents()).filter(s=>s.trim());
  if(fail.length||alerts.length||pageErrors.length||broken)throw Error(JSON.stringify({exam:fixture.id,fail,alerts,pageErrors,broken}));
  answers.push({skill:fixture.skill,id:fixture.id,answers:actual});results.push({skill:fixture.skill,id:fixture.id,questions:40,brokenImages:broken});
  await writeFile(join(out,'browser-answers.json'),JSON.stringify(answers));
  if(results.length%10===0)console.log('Browser controls verified:',results.length,'/',fixtures.length);
 }
 await writeFile(join(out,'browser-validation.json'),JSON.stringify({exams:results.length,questions:results.length*40,pageErrors,results},null,2));console.log('Browser answer reachability: PASS',results.length,'exams');
}finally{if(browser)await browser.close();if(server)server.kill('SIGTERM');await rm(temp,{recursive:true,force:true});}
