/** Decode/seek/resume real, selectively copied MP3/M4A media entirely on loopback. */
import {createRequire} from 'node:module';
import {readFileSync,createReadStream,statSync,writeFileSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createServer} from 'node:http';
import assert from 'node:assert/strict';
const web=resolve(dirname(fileURLToPath(import.meta.url)),'..'),repo=dirname(web),require=createRequire(resolve(web,'package.json'));
const {chromium}=require('@playwright/test');
const files=JSON.parse(readFileSync(resolve(repo,'work/stage1/audio-verification.json'),'utf8'));
const ranges=[];
const server=createServer((req,res)=>{
 const n=Number(req.url.slice(1));if(!Number.isInteger(n)||!files[n]){res.writeHead(404);return res.end()}
 const path=resolve(repo,files[n].file),size=statSync(path).size;let start=0,end=size-1;
 const range=/^bytes=(\d+)-(\d*)$/.exec(req.headers.range||'');
 if(range){start=Number(range[1]);end=range[2]?Math.min(Number(range[2]),end):end;ranges.push([n,start,end])}
 const headers={'Content-Type':path.endsWith('.m4a')?'audio/mp4':'audio/mpeg','Accept-Ranges':'bytes','Content-Length':end-start+1,'Access-Control-Allow-Origin':'*'};
 if(range)headers['Content-Range']=`bytes ${start}-${end}/${size}`;
 res.writeHead(range?206:200,headers);if(req.method==='HEAD')return res.end();createReadStream(path,{start,end}).pipe(res);
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));let browser;
try{
 browser=await chromium.launch({headless:true});const page=await browser.newPage();
 await page.setContent('<audio id="audio" controls muted></audio>');const report=[];
 for(let n=0;n<files.length;n++){
  const url=`http://127.0.0.1:${server.address().port}/${n}`;
  const row=await page.evaluate(async url=>{const a=document.getElementById('audio');a.src=url;await new Promise((r,j)=>{a.onloadedmetadata=r;a.onerror=()=>j(Error('Media decode failed'))});await a.play();await new Promise(r=>setTimeout(r,300));a.pause();const duration=a.duration;a.currentTime=15;await new Promise(r=>a.onseeked=r);const saved=a.currentTime;await a.play();await new Promise(r=>setTimeout(r,300));a.pause();const resumed=a.currentTime;return {duration,saved,resumed,error:a.error?.message||null}},url);
  assert.ok(Math.abs(row.duration-Number(files[n].duration))<0.2);assert.ok(row.resumed>row.saved);assert.equal(row.error,null);report.push({...files[n],...row});
 }
 assert.ok(ranges.length>0);writeFileSync(resolve(repo,'work/stage1/media-browser.json'),JSON.stringify({report,rangeRequests:ranges.length},null,2));console.log('Real MP3/M4A decode, seek, switch, resume: PASS; range requests',ranges.length);
}finally{if(browser)await browser.close();await new Promise(r=>server.close(r));}
