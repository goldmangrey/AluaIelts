/** Server-side alua-ai-v1 primitives. No learner credential authenticates this protocol. */
export const VERSION='alua-ai-v1', LIMIT=8192;
export const CALLBACK_PATH='/api/v1/internal/ai/inference/redeem-context';
export type Module='reading'|'listening';
export interface Inference {
 version:typeof VERSION;ticket_id:string;module:Module;scope:'shared'|'personal';owner:string;
 attempt_id:string;question_id:string;input_hash:string;context_fingerprint:string;context_digest:string;
 source_digest:string|null;claim:{kind:'shared'|'personal';identity:string;fence:number;lease_token:string};
 generation_deadline:number;
}
export interface Redemption {inference:Inference;inference_body_sha256:string;redemption_id:string}
export class GatewayError extends Error {constructor(public status=401){super('Internal AI authorization rejected');}}
export const hex=/^[0-9a-f]{64}$/;
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const identifier=/^[-A-Za-z0-9_]{1,100}$/;
const record=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).sort().join(',')===[...keys].sort().join(',');
const matches=(v:unknown,r:RegExp)=>typeof v==='string'&&r.test(v);
export function inference(v:unknown):Inference {
 if(!record(v)||!exact(v,['version','ticket_id','module','scope','owner','attempt_id','question_id','input_hash','context_fingerprint','context_digest','source_digest','claim','generation_deadline'])||
 v.version!==VERSION||!matches(v.ticket_id,uuid)||!matches(v.attempt_id,uuid)||!['reading','listening'].includes(String(v.module))||!['shared','personal'].includes(String(v.scope))||
 !matches(v.owner,identifier)||!matches(v.question_id,identifier)||!['input_hash','context_fingerprint','context_digest'].every(k=>matches(v[k],hex))||
 !Number.isSafeInteger(v.generation_deadline)||Number(v.generation_deadline)<1||
 (v.module==='listening'&&!matches(v.question_id,/^(?:[1-9]|[1-3][0-9]|40)$/))||
 !record(v.claim)||!exact(v.claim,['kind','identity','fence','lease_token'])||v.claim.kind!==v.scope||
 !Number.isSafeInteger(v.claim.fence)||Number(v.claim.fence)<1||!matches(v.claim.lease_token,uuid)||
 !matches(v.claim.identity,v.scope==='shared'?hex:uuid)||
 (v.scope==='shared'?!matches(v.source_digest,hex):v.source_digest!==null))throw new GatewayError(400);
 return v as unknown as Inference;
}
/** JSON.parse validates grammar; a recursive token walk additionally rejects duplicate decoded keys. */
export function strictJSON(raw:Uint8Array):unknown {
 try {
  const source=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw);
  const parsed:unknown=JSON.parse(source);
  const tokens=source.match(/"(?:[^"\\]|\\[\s\S])*"|[{}\[\]:,]|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null/g)??[];
  let at=0;
  const walk=(depth:number):void=>{
   if(depth>8)throw Error();
   const token=tokens[at++];
   if(token==='{'){
    const seen=new Set<string>();if(tokens[at]==='}'){at++;return;}
    while(true){const key=JSON.parse(tokens[at++]!) as string;if(seen.has(key))throw Error();seen.add(key);
     if(tokens[at++]!==':')throw Error();walk(depth+1);const next=tokens[at++];if(next==='}')return;if(next!==',')throw Error();}
   }
   if(token==='['){if(tokens[at]===']'){at++;return;}while(true){walk(depth+1);const next=tokens[at++];if(next===']')return;if(next!==',')throw Error();}}
  };
  walk(0);if(at!==tokens.length)throw Error();return parsed;
 }catch{throw new GatewayError(400);}
}
export function parse(raw:Uint8Array,callback=false):Inference|Redemption {
 if(raw.byteLength>LIMIT)throw new GatewayError(413);
 let text:string;try{text=new TextDecoder('utf-8',{fatal:true}).decode(raw);}catch{throw new GatewayError(400);}
 // Request numeric fields are canonical integers, matching strict Python int fields.
 const numeric=text.match(/"(?:[^"\\]|\\[\s\S])*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g)??[];
 if(numeric.some(t=>!t.startsWith('"')&&(/[.eE]/.test(t)||t==='-0')))throw new GatewayError(400);
 const value=strictJSON(raw);
 if(!callback)return inference(value);
 if(!record(value)||!exact(value,['inference','inference_body_sha256','redemption_id'])||!matches(value.inference_body_sha256,hex)||!matches(value.redemption_id,uuid))throw new GatewayError(400);
 return {...value,inference:inference(value.inference)} as unknown as Redemption;
}
export type Keys=Record<string,Uint8Array>;
export function keyring(raw:string|undefined):Keys {
 try{
  const value=strictJSON(new TextEncoder().encode(raw??''));
  if(!record(value)||Object.keys(value).length<1||Object.keys(value).length>3)throw Error();
  const result:Keys=Object.create(null);for(const [kid,v]of Object.entries(value)){
   if(!/^[A-Za-z0-9_-]{1,32}$/.test(kid)||!matches(v,hex))throw Error();
   result[kid]=Uint8Array.from((v as string).match(/../g)!,v=>parseInt(v,16));
  }return result;
 }catch{throw new GatewayError(503);}
}
export function independent(a:Keys,b:Keys){
 const values=new Set(Object.values(a).map(v=>Array.from(v).join(',')));
 if(Object.values(b).some(v=>values.has(Array.from(v).join(','))))throw new GatewayError(503);
}
export async function sha(raw:Uint8Array){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw as BufferSource))).map(v=>v.toString(16).padStart(2,'0')).join('');}
export function canonical(obj:Inference,kid:string,timestamp:string,path:string,audience:string,bodyHash:string):Uint8Array {
 return new TextEncoder().encode(JSON.stringify([VERSION,kid,'POST',path,audience,timestamp,obj.ticket_id,obj.module,obj.scope,obj.input_hash,obj.context_digest,obj.claim.identity,String(obj.claim.fence),obj.claim.lease_token,bodyHash]));
}
const b64=(v:Uint8Array)=>btoa(String.fromCharCode(...v)).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
async function key(secret:Uint8Array,usage:KeyUsage[]){return crypto.subtle.importKey('raw',secret as BufferSource,{name:'HMAC',hash:'SHA-256'},false,usage);}
export async function sign(raw:Uint8Array,obj:Inference,kid:string,keys:Keys,path:string,audience:string,timestamp=Math.floor(Date.now()/1000)){
 const secret=keys[kid];if(!secret)throw new GatewayError(503);
 const bytes=canonical(obj,kid,String(timestamp),path,audience,await sha(raw));
 const signature=b64(new Uint8Array(await crypto.subtle.sign('HMAC',await key(secret,['sign']),bytes as BufferSource)));
 return {'content-type':'application/json','x-alua-ai-kid':kid,'x-alua-ai-timestamp':String(timestamp),'x-alua-ai-ticket':obj.ticket_id,'x-alua-ai-signature':signature};
}
export async function verify(raw:Uint8Array,headers:Headers,method:string,path:string,query:string,expectedPath:string,audience:string,keys:Keys,now=Math.floor(Date.now()/1000),callback=false){
 if(method!=='POST'||path!==expectedPath||query||headers.get('content-type')!=='application/json')throw new GatewayError();
 // Fetch Headers merges duplicates; strict grammars reject comma-merged metadata.
 const kid=headers.get('x-alua-ai-kid')??'',stamp=headers.get('x-alua-ai-timestamp')??'',sig=headers.get('x-alua-ai-signature')??'';
 if(!/^[A-Za-z0-9_-]{1,32}$/.test(kid)||!Object.hasOwn(keys,kid)||! /^(?:0|[1-9][0-9]{0,10})$/.test(stamp)||Number(stamp)<now-15||Number(stamp)>now+2||! /^[A-Za-z0-9_-]{43}$/.test(sig))throw new GatewayError();
 const value=parse(raw,callback),obj='inference' in value?value.inference:value;
 if(headers.get('x-alua-ai-ticket')!==obj.ticket_id)throw new GatewayError();
 const signature=Uint8Array.from(atob(sig.replace(/-/g,'+').replace(/_/g,'/')+'='),c=>c.charCodeAt(0));
 if(b64(signature)!==sig)throw new GatewayError();
 const bytes=canonical(obj,kid,stamp,path,audience,await sha(raw));
 if(!await crypto.subtle.verify('HMAC',await key(keys[kid]!,['verify']),signature,bytes as BufferSource))throw new GatewayError();
 return value;
}
export async function bounded(stream:ReadableStream<Uint8Array>|null,limit:number,signal?:AbortSignal):Promise<Uint8Array>{
 if(!stream)throw new GatewayError(400);
 const reader=stream.getReader(),chunks:Uint8Array[]=[];let size=0;
 const cancel=()=>{void reader.cancel().catch(()=>{});};signal?.addEventListener('abort',cancel,{once:true});
 try{while(true){signal?.throwIfAborted();const {done,value}=await reader.read();signal?.throwIfAborted();if(done)break;size+=value.length;if(size>limit)throw new GatewayError(413);chunks.push(value);}
  const result=new Uint8Array(size);let at=0;for(const v of chunks){result.set(v,at);at+=v.length;}return result;
 }finally{signal?.removeEventListener('abort',cancel);void reader.cancel().catch(()=>{});}
}
