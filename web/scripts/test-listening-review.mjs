// Disposable frontend sandbox: no database, backend server or real Firebase session.
import {mkdtemp,cp,symlink,mkdir,writeFile,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..'),require=createRequire(import.meta.url);
let server,launch,nudgeRetried=false,serverLog='';
const sandbox=await mkdtemp(join(tmpdir(),'alua-listening-review-'));
const env={...Object.fromEntries(Object.entries(process.env).filter(([k])=>['PATH','HOME','TMPDIR','LANG','LC_ALL','PLAYWRIGHT_BROWSERS_PATH'].includes(k)||k.startsWith('ALUA_REVIEW_'))),CI:'1',NEXT_TELEMETRY_DISABLED:'1',ALUA_REVIEW_TEST_APP:sandbox,NEXT_PUBLIC_API_BASE_URL:'http://127.0.0.1:3312/api/v1'};
for(const name of Object.keys(env))if(name.startsWith('NEXT_PUBLIC_FIREBASE'))env[name]='';
async function file(name,text){const path=join(sandbox,name);await mkdir(dirname(path),{recursive:true});await writeFile(path,text);}
try {
 for(const name of ['src','public','package.json','tsconfig.json','next.config.ts','postcss.config.mjs'])await cp(join(root,name),join(sandbox,name),{recursive:true});
 await file('next.config.ts',(await readFile(join(root,'next.config.ts'),'utf8')).replace('const config: NextConfig = {','const config: NextConfig = { devIndicators: false,'));
 await symlink(join(root,'node_modules'),join(sandbox,'node_modules'),'dir');
 await file('src/lib/firebase/client.ts',`import type {Auth} from 'firebase/auth';
export function firebaseConfigured(){return true}
export async function getFirebaseAuth():Promise<Auth>{throw Error('Isolated review fixture')}
export async function getIdToken(_force=false,_expectedUid?:string){return 'review-fixture-only'}`);
 await file('src/features/auth/session.ts',`"use client";
import {useSyncExternalStore} from 'react';
export interface Session {status:'loading'|'signed_out'|'ready'|'error';user:{uid:string;email:string|null}|null;profile:import('./api').LearnerProfile|null;error?:unknown;generation:number}
const initial:Session={status:'loading',user:null,profile:null,generation:0};
const ready:Session={status:'ready',user:{uid:'review-fixture',email:null},profile:null,generation:1};
export function useSession(){return useSyncExternalStore(()=>()=>{},()=>ready,()=>initial)}
export async function prepareGoogleAuth(_mode?:string){return async()=>{}};export async function retrySession(){};export async function logout(){};export async function authenticate(..._args:unknown[]){};export function rejectSession(_generation:number){};`);
 if(process.env.ALUA_REVIEW_PRODUCTION==='1')await new Promise((done,fail)=>{const child=spawn(process.execPath,[require.resolve('next/dist/bin/next'),'build','--webpack'],{cwd:sandbox,env,stdio:'inherit'});child.on('error',fail);child.on('exit',code=>code===0?done():fail(Error(`Sandbox build exited ${code}`)));});
 if(process.env.ALUA_REVIEW_PRODUCTION!=='1'){
  launch=async()=>{
   server=spawn(process.execPath,[require.resolve('next/dist/bin/next'),'dev','--webpack','--hostname','127.0.0.1','--port','3312'],{cwd:sandbox,env,stdio:['ignore','pipe','pipe']});
   server.stdout.on('data',d=>{serverLog+=d;});server.stderr.on('data',d=>{serverLog+=d;});
   server.on('exit',(code,signal)=>{serverLog+=`\nEXIT ${code} ${signal}\n`;});
   for(let n=0;n<120;n++){
    if(server.exitCode!==null)throw Error('Review server exited');
    try{if((await fetch('http://127.0.0.1:3312/listening/attempts/00000000-0000-4000-8000-000000000001/review')).ok){await new Promise(r=>setTimeout(r,1000));if(server.exitCode===null)return;}}catch{}
    await new Promise(r=>setTimeout(r,250));
   }throw Error('Review server readiness timeout');
  }
  try{await launch();}catch(error){
   if(server.exitCode!==1||!serverLog.includes('This command stopped to show the upgrade recommendation. Retry the same command'))throw error;
   nudgeRetried=true;
   console.warn('Next security reminder: one supported retry in the same sandbox; upgrade remains a release gate.');
   await launch();
  }
  env.ALUA_REVIEW_TEST_SERVER_READY='1';
 }
 const run=()=>new Promise((done,fail)=>{const child=spawn(process.execPath,[join(dirname(require.resolve('@playwright/test/package.json')),'cli.js'),'test','--config=playwright.listening-review.config.ts',...process.argv.slice(2)],{cwd:root,env,stdio:'inherit'});child.on('error',fail);child.on('exit',code=>code===0?done():fail(Error(`Review browser checks exited ${code}`)));});
 try{await run();}catch(error){
  if(nudgeRetried||!launch||!serverLog.includes('This command stopped to show the upgrade recommendation. Retry the same command'))throw error;
  if(server.exitCode===null)await Promise.race([new Promise(r=>server.once('exit',r)),new Promise(r=>setTimeout(r,3000))]);
  if(server.exitCode!==1)throw error;
  nudgeRetried=true;
  console.warn('Next stopped after readiness for its security reminder; retrying once in the same sandbox.');
  await launch();await run();
 }
} finally {
 await writeFile(process.env.ALUA_REVIEW_SERVER_LOG||join(tmpdir(),'alua-stage41-listening-server.log'),serverLog);
 if(server){server.kill('SIGTERM');if(server.exitCode===null)await new Promise(r=>server.once('exit',r));}
 await rm(sandbox,{recursive:true,force:true});
}
