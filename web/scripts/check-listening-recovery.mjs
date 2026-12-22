/** Tests only the Listening-scoped idempotent 401 replay; no Firebase/network. */
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const web=resolve(dirname(fileURLToPath(import.meta.url)),'..'),require=createRequire(resolve(web,'package.json')),ts=require('typescript');
class ApiError extends Error{constructor(status){super('fixture');this.status=status;}}
let calls=[],refresh=0,rejectAlways=false;
const mod={exports:{}};
const dependencies={
 '@/lib/api/client':{ApiError,createApiClient:()=>async(...args)=>{calls.push(args);if(rejectAlways||calls.length===1)throw new ApiError(401);return {saved:true}}},
 '@/lib/firebase/client':{getIdToken:async force=>{if(force)refresh++;return 'synthetic-token';}},
};
const code=ts.transpileModule(readFileSync(resolve(web,'src/features/listening/api.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText;
new Function('require','module','exports',code)(id=>{assert.ok(id in dependencies);return dependencies[id]},mod,mod.exports);
const body={event_id:'fixed-test-event',answers:{q1:'answer'}},options={method:'POST',body};
assert.deepEqual(await mod.exports.api('fixture')('/listening/attempts/id/sync',undefined,options),{saved:true});
assert.equal(refresh,1);assert.equal(calls.length,2);assert.equal(calls[0][2],calls[1][2]);assert.equal(calls[1][2].body,body);
calls=[];refresh=0;rejectAlways=true;
await assert.rejects(()=>mod.exports.api('fixture')('/listening/attempts/id/submit',undefined,options));
assert.equal(calls.length,2);assert.equal(refresh,1);
calls=[];refresh=0;
await assert.rejects(()=>mod.exports.api('fixture')('/listening/authorize',undefined,options));
assert.equal(calls.length,1);assert.equal(refresh,0);
console.log('Listening idempotent token-recovery regressions: PASS');
