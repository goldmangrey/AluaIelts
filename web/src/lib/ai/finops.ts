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

export function isFinOpsTrackingEnabled(): boolean {
  return process.env.AI_FINOPS_ENABLED === 'true' && process.env.AI_USAGE_TRACKING_ENABLED === 'true';
}

export async function reportFinOpsUsage(options: FinOpsReportOptions): Promise<boolean> {
  if (!isFinOpsTrackingEnabled()) return false;
  const baseUrl = process.env.ALUA_API_BASE_URL?.replace(/\/$/, '') || process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, '');
  const bridgeSecret = process.env.WRITING_BRIDGE_SECRET;
  if (!baseUrl || !bridgeSecret) return false;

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

  // Bounded delivery: max 2 attempts (1 transient retry) with 3s timeout each.
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 3000);
      try {
        const res = await fetch(`${baseUrl}/api/v1/internal/finops/usage`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-Alua-Writing-Bridge': bridgeSecret,
          },
          body,
          signal: controller.signal,
        });
        if (res.ok) return true;
        if (res.status < 500 && res.status !== 429) return false;
      } finally {
        clearTimeout(timer);
      }
    } catch {
      if (attempt === 1) {
        console.warn('[finops] telemetry_delivery_failed', {
          task: options.taskType,
          module: options.module,
          status: options.status,
        });
      }
    }
  }
  return false;
}

/**
 * Schedule telemetry delivery with Cloudflare Workers `ctx.waitUntil` when
 * running under OpenNext/Workers, falling back safely to detached promise.
 */
export function scheduleFinOpsUsage(options: FinOpsReportOptions): void {
  if (!isFinOpsTrackingEnabled()) return;
  const task = reportFinOpsUsage(options).catch(() => false);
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
