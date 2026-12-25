import {createApiClient,ApiError} from '@/lib/api/client';
import {getIdToken} from '@/lib/firebase/client';
import type {Attempt} from './contract';
import {WritingAIError,responseFailure,rememberFailure,forgetFailure} from './failure';
export const api=(uid:string)=>{
 const request=createApiClient(force=>getIdToken(force,uid));
 return (async(path,signal,options,responseType)=>{
  try{return await request(path,signal,options,responseType);}catch(error){
   if(!(error instanceof ApiError)||error.status!==401||!options)throw error;
   const match=path.match(/^\/writing\/attempts\/([^/]+)(\/submit)?$/);
   if(!match||!(options.method==='PUT'||match[2]))throw error;
   // Refresh authentication, then reconcile immutable submit / versioned save before replay.
   await getIdToken(true,uid);
   const saved=await request(`/writing/attempts/${match[1]}`,signal) as Attempt;
   const body=options.body as {essay?:string;expected_version?:number};
   if(match[2]&&saved.status==='submitted'||!match[2]&&saved.essay===body.essay)return saved;
   if(saved.status!=='draft'||saved.version!==body.expected_version)throw error;
   return request(path,signal,options,responseType);
  }
 }) as ReturnType<typeof createApiClient>;
};
const inFlight=new Map<string,Promise<Attempt>>();
export function assess(uid:string,id:string):Promise<Attempt>{
 const key=JSON.stringify([uid,id]),existing=inFlight.get(key);if(existing)return existing;
 const promise=(async()=>{try{
  let refreshedToken:string|null|undefined;
  for(let run=0;run<2;run++){
   const token=refreshedToken??await getIdToken(false,uid);if(!token)throw new ApiError(401,'unauthorized');
   const response=await fetch('/api/writing/assess',{method:'POST',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},body:JSON.stringify({attempt_id:id}),cache:'no-store',signal:AbortSignal.timeout(110000)});
   if(response.status===401&&run===0){
    refreshedToken=await getIdToken(true,uid);
    const saved=await api(uid)(`/writing/attempts/${id}`) as Attempt;
    if(saved.assessment){forgetFailure(uid,id);return saved;}
    if(saved.ai_status==='pending')return saved;
    continue;
   }
   if(!response.ok&&(response.status>=500||response.status===409)){try{const saved=await api(uid)(`/writing/attempts/${id}`) as Attempt;if(saved.assessment){forgetFailure(uid,id);return saved;}if(saved.ai_status==='pending')return saved;}catch{}}
   if(!response.ok){let body:unknown;try{body=await response.json();}catch{}const {code,failure}=responseFailure(response.status,body,response.headers);rememberFailure(uid,id,failure);throw new WritingAIError(response.status,code,failure);}
   const result=await response.json() as Attempt;forgetFailure(uid,id);return result;
  }
  throw new ApiError(401,'unauthorized');
 }catch(error){
  // A lost POST response may already have persisted a result. GET never starts inference.
  if(!(error instanceof ApiError)||error.status===0){try{const saved=await api(uid)(`/writing/attempts/${id}`) as Attempt;if(saved.assessment||saved.ai_status==='pending')return saved;}catch{}}
  if(error instanceof ApiError)throw error;const failure={kind:'transport_error' as const,source:'transport' as const,retryable:true};rememberFailure(uid,id,failure);throw new WritingAIError(0,'writing_transport_error',failure);
 }})();
 inFlight.set(key,promise);void promise.finally(()=>{if(inFlight.get(key)===promise)inFlight.delete(key)}).catch(()=>{});return promise;
}
