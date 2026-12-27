/**
 * Server-to-server AI FinOps telemetry helper (Stage R2 / R2.1).
 *
 * Strictly gated by AI_FINOPS_ENABLED=true and existing internal bridge secret.
 * Uses Cloudflare Workers execution context `waitUntil` when available so
 * background delivery finishes cleanly after the user response without blocking.
 */

import { getCloudflareContext } from '@opennextjs/cloudflare';
import type { Telemetry } from './orchestrator';

export interface FinOpsReportOptions {
  logicalRequestId: string;
  providerAttemptId: string;
  module: string;
  taskType: string;
  learnerId?: string;
  ticketId?: string;
  attemptNumber?: number;
  isRetry?: boolean;
  cacheStatus?: 'miss' | 'personal_hit' | 'shared_hit' | 'single_flight_follower' | 'ineligible';
  telemetry?: Partial<Telemetry>;
  status?: 'success' | 'failure' | 'cache_hit' | 'skipped';
  errorCode?: string;
}

export type FinOpsDeliveryOutcome =
  | 'persisted'
  | 'duplicate'
  | 'disabled'
  | 'rejected'
  | 'invalid_response'
  | 'network_failure'
  | 'server_failure'
  | 'unconfigured';

export interface FinOpsDeliveryResult {
  ok: boolean;
  outcome: FinOpsDeliveryOutcome;
  reason?: string;
}

export function isFinOpsTrackingEnabled(): boolean {
  return process.env.AI_FINOPS_ENABLED === 'true' && process.env.AI_USAGE_TRACKING_ENABLED === 'true';
}

function classifyHttp2xx(payload: unknown): FinOpsDeliveryResult {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    return { ok: false, outcome: 'invalid_response', reason: 'malformed_json' };
  }
  const data = payload as { accepted?: unknown; outcome?: unknown; reason?: unknown };
  const reason = typeof data.reason === 'string' && data.reason.length <= 64 ? data.reason : undefined;
  if (data.outcome === 'persisted') {
    return { ok: true, outcome: 'persisted' };
  }
  if (data.outcome === 'duplicate') {
    return { ok: true, outcome: 'duplicate', reason: reason ?? 'duplicate' };
  }
  if (data.outcome === 'disabled' || (data.accepted === false && reason === 'disabled')) {
    return { ok: false, outcome: 'disabled', reason: 'disabled' };
  }
  if (data.outcome === 'rejected' || data.accepted === false) {
    return { ok: false, outcome: 'rejected', reason: reason ?? 'rejected' };
  }
  if (data.accepted === true) {
    return { ok: true, outcome: 'persisted' };
  }
  return { ok: false, outcome: 'invalid_response', reason: 'missing_outcome' };
}

const FINOPS_USAGE_PATH = '/api/v1/internal/finops/usage';

async function signBridgeHeaders(secret: string, path: string, body: string): Promise<Record<string, string>> {
  const stamp = String(Math.floor(Date.now() / 1000));
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey(
    'raw',
    enc.encode(secret),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign'],
  );
  const sigBuf = await crypto.subtle.sign('HMAC', key, enc.encode(`${stamp}\n${path}\n${body}`));
  const signature = Array.from(new Uint8Array(sigBuf))
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');
  return {
    'Content-Type': 'application/json',
    'X-Writing-Time': stamp,
    'X-Writing-Signature': signature,
  };
}

export async function reportFinOpsUsage(options: FinOpsReportOptions): Promise<FinOpsDeliveryResult> {
  if (!isFinOpsTrackingEnabled()) return { ok: false, outcome: 'disabled', reason: 'worker_flag_off' };
  const baseUrl = process.env.ALUA_API_BASE_URL?.replace(/\/$/, '') || process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, '');
  const bridgeSecret = process.env.WRITING_BRIDGE_SECRET;
  if (!baseUrl || !bridgeSecret || bridgeSecret.length < 32) {
    return { ok: false, outcome: 'unconfigured', reason: 'missing_endpoint_or_secret' };
  }

  const t = options.telemetry;
  const body = JSON.stringify({
    logical_request_id: options.logicalRequestId,
    provider_attempt_id: options.providerAttemptId,
    learner_id: options.learnerId,
    ticket_id: options.ticketId,
    module: options.module,
    task_type: options.taskType,
    provider: t?.provider,
    model: t?.model,
    attempt_number: options.attemptNumber ?? 1,
    input_tokens: t?.input_tokens,
    cached_input_tokens: t?.cached_input_tokens,
    output_tokens: t?.output_tokens,
    reasoning_tokens: t?.reasoning_tokens,
    total_tokens: t?.total_tokens,
    provider_reported_cost_usd: t?.provider_reported_cost_usd,
    latency_ms: t?.latency_ms,
    status: options.status ?? (t?.outcome === 'success' ? 'success' : 'failure'),
    error_code: options.errorCode ?? t?.fallback_reason ?? undefined,
    cache_status: options.cacheStatus ?? 'miss',
    is_retry: options.isRetry ?? false,
    is_fallback: Boolean(t?.fallback),
  });

  let lastResult: FinOpsDeliveryResult = { ok: false, outcome: 'network_failure', reason: 'unknown' };
  // Bounded delivery: max 2 attempts (1 transient retry) with 3s timeout each.
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 3000);
      try {
        const headers = await signBridgeHeaders(bridgeSecret, FINOPS_USAGE_PATH, body);
        const res = await fetch(`${baseUrl}${FINOPS_USAGE_PATH}`, {
          method: 'POST',
          headers,
          body,
          signal: controller.signal,
        });
        if (res.ok) {
          let parsed: unknown = null;
          try {
            parsed = await res.json();
          } catch {
            lastResult = { ok: false, outcome: 'invalid_response', reason: 'non_json_2xx' };
            break;
          }
          lastResult = classifyHttp2xx(parsed);
          if (!lastResult.ok && lastResult.outcome !== 'disabled') {
            console.warn('[finops] telemetry_not_persisted', {
              task: options.taskType,
              module: options.module,
              outcome: lastResult.outcome,
              reason: lastResult.reason,
            });
          }
          return lastResult;
        }
        if (res.status >= 500 || res.status === 429) {
          lastResult = { ok: false, outcome: 'server_failure', reason: `http_${res.status}` };
          if (attempt === 0) continue;
          break;
        }
        lastResult = { ok: false, outcome: 'rejected', reason: `http_${res.status}` };
        break;
      } finally {
        clearTimeout(timer);
      }
    } catch {
      lastResult = { ok: false, outcome: 'network_failure', reason: 'fetch_error' };
      if (attempt === 1) {
        console.warn('[finops] telemetry_delivery_failed', {
          task: options.taskType,
          module: options.module,
          outcome: lastResult.outcome,
          status: options.status,
        });
      }
    }
  }
  return lastResult;
}

/**
 * Schedule telemetry delivery with Cloudflare Workers `ctx.waitUntil` when
 * running under OpenNext/Workers, falling back safely to detached promise.
 */
export function scheduleFinOpsUsage(options: FinOpsReportOptions): void {
  if (!isFinOpsTrackingEnabled()) return;
  const task = reportFinOpsUsage(options).catch(() => ({
    ok: false,
    outcome: 'network_failure' as const,
    reason: 'unhandled',
  }));
  try {
    const cf = getCloudflareContext();
    const ctx = (cf as { ctx?: { waitUntil?: (p: Promise<unknown>) => void } } | undefined)?.ctx;
    if (ctx && typeof ctx.waitUntil === 'function') {
      ctx.waitUntil(task);
      return;
    }
  } catch {
    // Outside Cloudflare runtime (e.g., local Node tests).
  }
  void task;
}
