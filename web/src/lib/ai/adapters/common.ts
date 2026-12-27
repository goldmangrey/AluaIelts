/** Server-only contracts. Endpoints and model choices never come from public input. */
export type Provider = 'groq' | 'cloudflare' | 'gemini' | 'openrouter';
export interface AIEnv {
  GROQ_API_KEY?: string; GEMINI_API_KEY?: string; OPENROUTER_API_KEY?: string;
  AI_GEMINI_ENABLED?: string; AI_OPENROUTER_ENABLED?: string;
  /** Explicit operator approval, task names separated by commas. Empty denies external processing. */
  AI_EXTERNAL_TASKS?: string; AI_OPENROUTER_MODEL?: string;
  AI?: {run(model: string, input: Record<string, unknown>, options?: {signal?: AbortSignal}): Promise<unknown>};
}
export class ProviderError extends Error {
  constructor(public status: number, public retryable = false, public reason = 'provider_error', public retryAfterMs = 0, public requestId?: string) {
    super('AI provider request failed');
  }
}
export const safeRequestId=(v:unknown)=>typeof v==='string'&&/^[A-Za-z0-9:_-]{1,160}$/.test(v)?v:undefined;
export const transient = (s: number) => [408, 429, 500, 502, 503, 504].includes(s);
export interface AdapterInput {
  messages: {role: 'system' | 'user' | 'assistant'; content: string}[];
  temperature: number; maxTokens: number;
  /** Server-owned, Writing only. No fallback to JSON mode on rejection. */
  writingSchema?: Record<string,unknown>;
  /** Metadata only: invoked immediately before an inference network call. */
  onRequest?: () => void;
}
export type Adapter = (env: AIEnv, model: string, input: AdapterInput, signal: AbortSignal) => Promise<unknown>;
export function retryAfter(value: string | null, now = Date.now()): number {
  if (!value || value.length > 100) return 0;
  const ms = /^\d+(?:\.\d+)?$/.test(value) ? Number(value) * 1000 : Date.parse(value) - now;
  return Number.isFinite(ms) ? Math.min(300_000, Math.max(0, ms)) : 0;
}
/** Provider-facing waits are never shortened to the legacy cooldown display cap. */
export function providerRetryAfter(value:string|null, now=Date.now()):number {
 if(!value||value.length>100)return 0;
 const ms=/^\d+(?:\.\d+)?$/.test(value)?Number(value)*1000:Date.parse(value)-now;
 return Number.isFinite(ms)&&ms>0&&ms<=86400000?ms:0;
}
export async function boundedJSON(response: Response, limit = 64_000): Promise<unknown> {
  const reader = response.body?.getReader();
  if (!reader) throw new ProviderError(502, true, 'empty_output');
  const decoder = new TextDecoder(); let text = '', size = 0;
  try {
    while (true) {
      const {done, value} = await reader.read(); if (done) break;
      size += value.byteLength; if (size > limit) throw new ProviderError(502, true, 'output_too_large');
      text += decoder.decode(value, {stream: true});
    }
    return JSON.parse(text + decoder.decode());
  } catch (error) {
    if (error instanceof ProviderError) throw error;
    throw new ProviderError(502, true, 'invalid_json');
  } finally { void reader.cancel().catch(() => {}); }
}
export async function requestJSON(url: string, init: RequestInit, fetcher: typeof fetch = fetch, limit?: number) {
  let response: Response;
  try {response = await fetcher(url, {...init, redirect: 'manual'});}
  catch (error) {
    if ((error as {name?: string})?.name === 'AbortError') throw new ProviderError(504, true, 'timeout');
    throw new ProviderError(503, true, 'network_error');
  }
  if (!response.ok) {
    void response.body?.cancel().catch(() => {});
    const s = response.status;
    throw new ProviderError(s, transient(s) || [401,403,404,410].includes(s),
      [401,403].includes(s) ? 'configuration_failure' : [404,410].includes(s) ? 'model_unavailable' : `http_${s}`,
      providerRetryAfter(response.headers.get('retry-after')), safeRequestId(response.headers.get('x-request-id') ?? response.headers.get('cf-ray')));
  }
  return boundedJSON(response, limit);
}
export interface ExtractedUsage {
  input_tokens?: number;
  cached_input_tokens?: number;
  output_tokens?: number;
  reasoning_tokens?: number;
  total_tokens?: number;
  provider_reported_cost_usd?: number;
}
export function tokenUsage(data: unknown): ExtractedUsage {
  const usage = data as {
    prompt_tokens?: unknown;
    completion_tokens?: unknown;
    total_tokens?: unknown;
    prompt_tokens_details?: { cached_tokens?: unknown } | null;
    completion_tokens_details?: { reasoning_tokens?: unknown } | null;
    cost?: unknown;
    // Gemini usageMetadata shape
    promptTokenCount?: unknown;
    candidatesTokenCount?: unknown;
    cachedContentTokenCount?: unknown;
    thoughtsTokenCount?: unknown;
    totalTokenCount?: unknown;
  } | null;
  const validInt = (n: unknown): n is number => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0;
  const validCost = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n) && n >= 0;
  const input = validInt(usage?.prompt_tokens) ? usage!.prompt_tokens : validInt(usage?.promptTokenCount) ? usage!.promptTokenCount : undefined;
  const output = validInt(usage?.completion_tokens) ? usage!.completion_tokens : validInt(usage?.candidatesTokenCount) ? usage!.candidatesTokenCount : undefined;
  const cached = validInt(usage?.prompt_tokens_details?.cached_tokens) ? usage!.prompt_tokens_details!.cached_tokens : validInt(usage?.cachedContentTokenCount) ? usage!.cachedContentTokenCount : undefined;
  const reasoning = validInt(usage?.completion_tokens_details?.reasoning_tokens) ? usage!.completion_tokens_details!.reasoning_tokens : validInt(usage?.thoughtsTokenCount) ? usage!.thoughtsTokenCount : undefined;
  const total = validInt(usage?.total_tokens) ? usage!.total_tokens : validInt(usage?.totalTokenCount) ? usage!.totalTokenCount : undefined;
  const cost = validCost(usage?.cost) ? usage!.cost : undefined;
  return {
    ...(input !== undefined ? { input_tokens: input } : {}),
    ...(cached !== undefined ? { cached_input_tokens: cached } : {}),
    ...(output !== undefined ? { output_tokens: output } : {}),
    ...(reasoning !== undefined ? { reasoning_tokens: reasoning } : {}),
    ...(total !== undefined ? { total_tokens: total } : {}),
    ...(cost !== undefined ? { provider_reported_cost_usd: cost } : {}),
  };
}
export function chatOutput(data: unknown) {
  const d = data as {choices?: {finish_reason?:string;message?: {content?: unknown}}[]; response?: unknown; usage?:unknown};
  if(d?.choices?.[0]?.finish_reason==='length')throw new ProviderError(502,true,'invalid_model_json');
  const usage = tokenUsage(d?.usage);
  const metadata = Object.keys(usage).length ? {usage: d.usage} : {};
  let content = d?.choices?.[0]?.message?.content ?? d?.response;
  if (Array.isArray(content) && content.every(p => p && (p.type === 'text' || p.type === 'output_text') && typeof p.text === 'string'))
    content = content.map(p => p.text).join('');
  if (typeof content === 'string' && content.trim() && content.length <= 12_000) return {response: content, ...metadata};
  if (content && typeof content === 'object' && !Array.isArray(content) && JSON.stringify(content).length <= 12_000) return {response: content, ...metadata};
  throw new ProviderError(502, true, 'empty_output');
}
export async function timed<T>(work: (signal: AbortSignal) => Promise<T>, ms: number): Promise<T> {
  const controller = new AbortController(); let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([Promise.resolve().then(() => work(controller.signal)), new Promise<never>((_, reject) => {
      timer = setTimeout(() => { controller.abort(); reject(new ProviderError(504, true, 'timeout')); }, ms);
    })]);
  } finally { clearTimeout(timer); }
}
