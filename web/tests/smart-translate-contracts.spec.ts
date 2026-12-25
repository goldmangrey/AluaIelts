import {denyExplain} from '../src/lib/ai/release-policy';
import {listeningPrompt} from '../src/lib/ai/listening-prompt';
import {AI_REVIEW_PROXY_TIMEOUT_MS} from '../src/lib/api/deadlines';
import {createHash} from 'node:crypto';
import {models} from '../src/lib/ai/tasks';
import {validateReview} from '../src/lib/ai/review';
import {readingInference,listeningInference,groq,cloudflare,fallback,ProviderError,modelJSON,reviewJSON,type AIEnv} from "../src/lib/ai/providers";
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import ts from "typescript";
import { selectionContext, validInput, validateTranslation, canTranslateAttempt, parseTranslationOutput } from "../src/features/reading/translate/context";

const examples = [
  ["She is looking forward to studying abroad.", "forward", "looking forward to", "с нетерпением ждать"],
  ["I used to walk to school.", "used", "used to", "раньше ходил"],
  ["I am used to walking to school.", "used", "am used to", "привык ходить"],
  ["We take into account every detail.", "account", "take into account", "учитывать"],
  ["As a result of rain, we stayed home.", "result", "As a result of", "в результате"],
  ["The evidence is compelling.", "evidence", "evidence", "доказательства"],
];
for (const [sentence, selected, expression, translation] of examples as [string,string,string,string][]) {
  test(`validates exact contextual expression: ${expression}`, () => {
    const start = sentence.indexOf(selected);
    const input = selectionContext(sentence, start, start + selected.length)!;
    expect(validInput(input)).toBe(true);
    expect(validateTranslation({ expression, translation }, input)).toEqual({ expression, translation });
    expect(validateTranslation({ expression: "invented " + expression, translation }, input)).toBeNull();
  });
}
test("bounds context, rejects partial words, wrong occurrence and malformed output", () => {
  const text = "word ".repeat(500) + "evidence " + "word ".repeat(500);
  const start = text.indexOf("evidence");
  expect(selectionContext(text, start, start + 8)!.sentence.length).toBeLessThanOrEqual(600);
  expect(selectionContext("evidence", 1, 5)).toBeNull();
  const sentence = "We used to travel; now we are used to staying.";
  const selectedStart = sentence.lastIndexOf("used");
  const input = selectionContext(sentence, selectedStart, selectedStart + 4)!;
  expect(validateTranslation({ expression: "used to travel", translation: "раньше ездили" }, input)).toBeNull();
  expect(validateTranslation({ expression: "used to", translation: "x".repeat(300) }, input)).toBeNull();
});

function routeHarness(useGroq = false) {
  let calls = 0, mode = "passage_practice", authenticated = true, providerStatus = 200, uid = "verified-learner", passageText = examples[0]![0]!;
  let response = { expression: "looking forward to", translation: "с нетерпением ждать" };
  const input = selectionContext(examples[0]![0]!, 15, 22)!;
  const code = ts.transpileModule(readFileSync(process.env.ALUA_STAGE3_TRANSLATE_ROUTE ?? "src/app/api/translate/route.ts", "utf8"), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
  const exports: { POST?: (r: Request) => Promise<Response> } = {};
  const proxy = async (_r: Request, segments: string[]) => {
    if (!authenticated) return Response.json({}, { status: 401 });
    return Response.json(segments[0] === "me" ? { uid } : segments[1] === "books" ? { items: [{ exams: [{ exam_id: "cambridge-04-test-01", practice_policy_version: "private-practice-v1", enabled_for_private_practice: true, content_status: "needs_review" }] }] } : { mode, exam_id: "cambridge-04-test-01", exam: { passages: [{ id: "p1", content: [{ text: passageText }] }] } });
  };
  const run = async (_model: string, args: Record<string, unknown>) => {
    calls++; if (providerStatus !== 200) throw {status:providerStatus}; expect(args.chat_template_kwargs).toEqual({ enable_thinking: false });
    expect(args.max_completion_tokens).toBe(160);
    return { choices: [{ message: { content: JSON.stringify(response) } }] };
  };
  new Function("require", "exports", code)((name: string) => name.includes("providers") ? {readingInference,ProviderError} : name.includes("cloudflare") ? { getCloudflareContext: () => ({ env: { GROQ_API_KEY: useGroq ? "test-only" : undefined, AI: { run } } }) } : name.includes("proxy") ? { proxyAlua: proxy } : { validInput, validateTranslation, canTranslateAttempt, parseTranslationOutput }, exports);
  const request = (patch = {}, token = "Bearer valid.firebase.signature") => exports.POST!(new Request("https://alua.test/api/translate", {
    method: "POST", headers: { Authorization: token }, body: JSON.stringify({ ...input, attemptId: "11111111-2222-4333-8444-555555555555", passageId: "p1", block: 0, ...patch }),
  }));
  return { request, text: (v:string) => passageText=v, user: (v: string) => uid = v, providerStatus: (v: number) => providerStatus = v, calls: () => calls, mode: (v: string) => mode = v, auth: (v: boolean) => authenticated = v, output: (v: typeof response) => response = v };
}
test("server requires verified Firebase identity, practice ownership/context and validates AI", async () => {
  const h = routeHarness();
  expect((await h.request({}, "Bearer alua_dev_fake")).status).toBe(401);
  h.auth(false); expect((await h.request()).status).toBe(401); expect(h.calls()).toBe(0);
  h.auth(true); h.mode("official_exam"); expect((await h.request({ mode: "full_exam", translationAllowed: true })).status).toBe(403); expect(h.calls()).toBe(0);
  h.mode("full_exam"); expect((await h.request()).status).toBe(200);
  h.mode("passage_practice"); expect((await h.request({ sentence: "fabricated", selected: "fabricated", start: 0, end: 10 })).status).toBe(400);
  const invalid=routeHarness();invalid.output({ expression: "look forward to", translation: "ждать" }); expect((await invalid.request()).status).toBe(502);
  h.output({ expression: "looking forward to", translation: "с нетерпением ждать" });
  const result = await h.request(); expect(result.status).toBe(200); expect(result.headers.get("cache-control")).toContain("no-store");
  expect(await result.json()).toEqual({ expression: "looking forward to", translation: "с нетерпением ждать" });
});
test("Translation route uses Groq primary without requiring the AI binding for success", async () => {
  const h=routeHarness(true), original=globalThis.fetch; let groqCalls=0;
  globalThis.fetch=async()=>{groqCalls++; return Response.json({choices:[{message:{content:'{"expression":"looking forward to","translation":"ждать"}'}}]});};
  try {expect((await h.request()).status).toBe(200);expect(groqCalls).toBe(1);expect(h.calls()).toBe(0);} finally {globalThis.fetch=original;}
});
test("Translation route retries semantically invalid Groq HTTP 200 at Cloudflare", async () => {
  const h=routeHarness(true), original=globalThis.fetch;let groqCalls=0;
  globalThis.fetch=async()=>{groqCalls++;return Response.json({choices:[{message:{content:'{"expression":"invented","translation":"ждать"}'}}]});};
  try {expect((await h.request()).status).toBe(200);expect(groqCalls).toBe(1);expect(h.calls()).toBe(1);} finally {globalThis.fetch=original;}
});
test("Provider auth failure stays a controlled 503, independent of user auth", async () => {
  const h=routeHarness(true), original=globalThis.fetch;
  globalThis.fetch=async()=>Response.json({}, {status:401}); h.providerStatus(403);
  try {const response=await h.request();expect(response.status).toBe(503);expect(await response.json()).toEqual({error:{code:'translate_unavailable'}});} finally {globalThis.fetch=original;}
});
test("server limits requests and body size before AI", async () => {
  const h = routeHarness();
  expect((await h.request({ sentence: "x".repeat(5000) })).status).toBe(413);
  for (let i = 0; i < 12; i++) expect((await h.request()).status).toBe(200);
  expect((await h.request()).status).toBe(429); expect(h.calls()).toBe(1);
});

test("translation allows existing Start test mode only under the known private server policy", () => {
  const attempt = { mode: "full_exam", exam_id: "cambridge-04-test-01" };
  const entry = { exam_id: attempt.exam_id, practice_policy_version: "private-practice-v1", enabled_for_private_practice: true, content_status: "needs_review" };
  const catalog = (e: unknown) => ({ items: [{ exams: [e] }] });
  expect(canTranslateAttempt(attempt, catalog(entry))).toBe(true);
  expect(canTranslateAttempt({ ...attempt, mode: "passage_practice" }, catalog(entry))).toBe(true);
  for (const mode of ["official_exam", "restricted", "future", null]) expect(canTranslateAttempt({ ...attempt, mode }, catalog(entry))).toBe(false);
  for (const patch of [{ practice_policy_version: "official-v1" }, { practice_policy_version: undefined }, { enabled_for_private_practice: false }, { content_status: "blocked" }, { exam_id: "other" }]) expect(canTranslateAttempt(attempt, catalog({ ...entry, ...patch }))).toBe(false);
  expect(canTranslateAttempt(attempt, null)).toBe(false);
});

test("binding output formats retain strict verbatim quote and offset validation", () => {
  const sentence = "She is looking forward to studying abroad.";
  const input = { sentence, selected: "forward", start: 15, end: 22 };
  const result = { expression: "looking forward to", translation: "с нетерпением ждать" };
  const json = JSON.stringify(result);
  for (const output of [{ choices: [{ message: { content: json } }] }, { response: "```json\n" + json + "\n```" }, { response: result }, { choices: [{ message: { content: [{ type: "text", text: json }] } }] }]) expect(validateTranslation(parseTranslationOutput(output), input)).toEqual(result);
  expect(parseTranslationOutput({ response: "Explanation " + json })).toBeNull();
  expect(validateTranslation(parseTranslationOutput({ response: JSON.stringify({ ...result, expression: "look forward to" }) }), input)).toBeNull();
  expect(validInput({ ...input, end: 999 })).toBe(false);
  const multiline = "She is looking\nforward to studying abroad.";
  const start = multiline.indexOf("forward");
  expect(selectionContext(multiline, start, start + 7)?.sentence).toBe(multiline);
});


test("Groq uses Workers-compatible manual redirects and rejects redirect responses",async()=>{
 let fallbackCalls=0;
 const fetcher:typeof fetch=async(_url,options)=>{
  expect(options?.redirect).toBe('manual');
  return new Response(null,{status:302,headers:{Location:'https://example.invalid/redirect'}});
 };
 await expect(fallback(()=>groq({GROQ_API_KEY:'test-only'},{},100,fetcher),async()=>{fallbackCalls++;return {response:'{}'};})).rejects.toMatchObject({status:302,retryable:false});
 expect(fallbackCalls).toBe(0);
});

test("Provider deadlines are bounded and malformed data allows failover",async()=>{
 const env:AIEnv={GROQ_API_KEY:'test-only',AI:{run:async()=>({response:'{}'})}};
 let fallbackCalls=0;
 const stalled:typeof fetch=async(_url,options)=>new Promise((_,reject)=>{options!.signal!.addEventListener('abort',()=>reject(new DOMException('Aborted','AbortError')));});
 await fallback(()=>groq(env,{},5,stalled),async()=>{fallbackCalls++;return {response:'{}'};});expect(fallbackCalls).toBe(1);
 await expect(cloudflare({AI:{run:()=>new Promise(()=>{})}},'test',{},5)).rejects.toMatchObject({status:504,retryable:true});
 await fallback(()=>groq(env,{},10,async()=>Response.json({choices:[]})),async()=>{fallbackCalls++;return {response:'{}'};});
 expect(fallbackCalls).toBe(2);
 expect(()=>modelJSON({response:'<think>private reasoning</think>{}'})).toThrow();
});


test("Listening Worker accepts only owned completed server context and ignores client-supplied answers",async()=>{
 const code=ts.transpileModule(readFileSync('src/app/api/listening/explain/route.ts','utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
 const exports:{POST?:(r:Request)=>Promise<Response>}={};let owned=true,calls=0,status=200,prompt='',invalid=false;
 const ai={what_happened:'В аудио названа другая сумма.',why:'Ответ не совпадает с ключом.',next_time:'Слушайте число внимательно.',segment_ids:['seg-0001'],quote:'Forty pounds.'};
 const original=globalThis.fetch;
 globalThis.fetch=async(_url,options)=>{calls++;
  const payload=JSON.parse(String(options?.body)) as {model:string;messages:{role:string;content:string}[]};
  expect(payload.messages.at(-1)!.content).toContain(JSON.stringify({user_answer:context.user_answer}).slice(1,-1));
  expect(payload.model).toBe(models.groq);prompt=payload.messages.find(m=>m.role==='system')!.content;
  return status===200?Response.json({choices:[{message:{content:JSON.stringify(invalid?{...ai,quote:'invented evidence'}:ai),reasoning:'secret internal'}}]}):Response.json({}, {status});
 };
 const context={learner_id:'real-owner',fingerprint:'server-hash',duration:12,part:1,book:4,test:1,unavailable_reason:null,user_answer:'wrong',correct_answer:'forty',segments:[{id:'seg-0001',start:1,end:2,text:'Forty pounds.'}]};
 new Function('require','exports',code)((name:string)=>name.includes('release-policy')?{denyExplain}:name.includes('listening-prompt')?{listeningPrompt}:name.includes('cloudflare')?{getCloudflareContext:()=>({env:{AI_REVIEW_PROFILE:'LEGACY_COMPAT',GROQ_API_KEY:'test-only',AI:{run:async()=>{calls++;return {response:JSON.stringify(invalid?{...ai,quote:'invented evidence'}:ai)};}}}})}:name.includes('proxy')?{proxyAlua:async(_r:Request,segments:string[])=>{expect(segments.slice(-3)).toEqual(['ai-review','2','context']);return Response.json(context,{status:owned?200:403});}}:name.includes('/review')?{validateReview}:{listeningInference,reviewJSON,ProviderError},exports);
 // The backend persists these provenance fields with a validated review.
 // Keep exact DTO equality and check the hash against the actual outbound system prompt.
 const assertReview=async(response:Response,provider:'groq'|'cloudflare')=>{
  expect(response.status).toBe(200);expect(response.headers.get('cache-control')).toContain('no-store');expect(prompt).not.toBe('');
  expect(await response.json()).toEqual({review:ai,fingerprint:'server-hash',generation:{provider,model:models[provider],prompt_hash:createHash('sha256').update(prompt).digest('hex')}});
 };
 const request=(patch={},auth='Bearer trusted.jwt.token')=>exports.POST!(new Request('https://alua.test/api/listening/explain',{method:'POST',headers:{Authorization:auth},body:JSON.stringify({attempt_id:'11111111-2222-4333-8444-555555555555',question_number:2,...patch})}));
 try{
  expect((await request({},'')).status).toBe(401);
  expect((await request({correct_answer:'fabricated'})).status).toBe(400);
  owned=false;expect((await request()).status).toBe(403);expect(calls).toBe(0);
  owned=true;await assertReview(await request(),'groq');expect(calls).toBe(1);
  expect(prompt).toContain('Если user_answer пустой');expect(prompt).toContain('не выдумывай выбранный вариант');
  context.user_answer='';await assertReview(await request(),'groq');expect(calls).toBe(2);
  status=429;await assertReview(await request(),'cloudflare');expect(calls).toBe(4);
  status=401;await assertReview(await request(),'cloudflare');expect(calls).toBe(5);
  invalid=true;const rejected=await request();expect(rejected.status).toBe(503);
  expect(await rejected.json()).toEqual({error:{code:'ai_review_unavailable'}});expect(calls).toBe(6);
 }finally{globalThis.fetch=original;}
});


test("Cloudflare documented quota/timeouts/configuration errors allow failover",async()=>{
 for(const code of [3036,3040,3007,3008])await expect(cloudflare({AI:{run:async()=>{throw Error(`AI_ERROR: ${code}: provider error`);}}},'test',{})).rejects.toMatchObject({retryable:true});
 for(const code of [5007,5004,3003])await expect(cloudflare({AI:{run:async()=>{throw Error(`AI_ERROR: ${code}: provider error`);}}},'test',{})).rejects.toMatchObject({retryable:false});
});


test("Listening public review entry bounds input and forwards only IDs to protected backend",async()=>{
 const code=ts.transpileModule(readFileSync('src/app/api/listening/review/route.ts','utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
 const exports:{POST?:(r:Request)=>Promise<Response>}={};let calls=0;
 new Function('require','exports',code)((name:string)=>name.includes('deadlines')?{AI_REVIEW_PROXY_TIMEOUT_MS}:({proxyAlua:async(request:Request,segments:string[],_configured:unknown,timeout:number)=>{calls++;expect(request.method).toBe('POST');expect(segments.slice(-2)).toEqual(['ai-review','2']);expect(timeout).toBe(AI_REVIEW_PROXY_TIMEOUT_MS);return Response.json({ok:true});}}),exports);
 const request=(patch={},token='Bearer fixture.jwt.signature',origin='https://alua.test')=>exports.POST!(new Request('https://alua.test/api/listening/review',{method:'POST',headers:{Authorization:token,Origin:origin},body:JSON.stringify({attempt_id:'11111111-2222-4333-8444-555555555555',question_number:2,...patch})}));
 expect((await request({},'')).status).toBe(401);expect((await request({},undefined,'https://untrusted.test')).status).toBe(403);expect((await request({transcript:'injected'})).status).toBe(400);expect(calls).toBe(0);
 expect((await request()).status).toBe(200);expect(calls).toBe(1);
});

test('unique generation allowance remains bounded while identical requests deduplicate',async()=>{
 const h=routeHarness(),sentence=examples[0]![0]!;h.output({expression:sentence,translation:'контекст'});
 const tokens=[...sentence.matchAll(/[A-Za-z]+/g)],selections=[];
 for(let i=0;i<tokens.length;i++)for(let j=i;j<Math.min(tokens.length,i+3);j++){const start=tokens[i]!.index!,end=tokens[j]!.index!+tokens[j]![0].length;selections.push({sentence,selected:sentence.slice(start,end),start,end});}
 for(const input of selections.slice(0,12))expect((await h.request(input)).status).toBe(200);
 expect((await h.request(selections[12])).status).toBe(429);expect(h.calls()).toBe(12);
});
test('identical in-flight translations share a validated provider result',async()=>{const h=routeHarness();const results=await Promise.all([h.request(),h.request(),h.request()]);expect(results.map(r=>r.status)).toEqual([200,200,200]);expect(h.calls()).toBe(1)});

// Every hit must still recheck ownership and policy.
test("translation reuses public context across users and attempts, never bypasses auth", async () => {
  const h = routeHarness();
  expect((await h.request()).status).toBe(200);
  h.user("another-learner");
  expect((await h.request({attemptId:"22222222-2222-4333-8444-555555555555"})).status).toBe(200);
  const expected = process.env.ALUA_STAGE3_TRANSLATE_ROUTE ? 2 : 1;
  expect(h.calls()).toBe(expected);
  console.info("STAGE3_TRANSLATE_PROVIDER_CALLS", h.calls());
  h.auth(false);
  expect((await h.request()).status).toBe(401);
  expect(h.calls()).toBe(expected);
});

test("translation keeps different meanings separate and rejects arbitrary private text",async()=>{
 const h=routeHarness();
 for(const [sentence,translation] of [["The bank opens early.","банк"],["The bank borders the river.","берег"]]){
  h.text(sentence!);h.output({expression:"bank",translation:translation!});
  const response=await h.request({sentence,selected:"bank",start:4,end:8});
  expect(response.status).toBe(200);expect((await response.json()).translation).toBe(translation);
 }
 expect(h.calls()).toBe(2);
 expect((await h.request({sentence:"My private text",selected:"private",start:3,end:10})).status).toBe(400);
 expect(h.calls()).toBe(2);
});
