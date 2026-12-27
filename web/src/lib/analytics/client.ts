'use client';

/**
 * Lightweight first-party analytics & UTM attribution helpers (Stage 6B.1 / 6B.1.1).
 *
 * Strictly gated behind NEXT_PUBLIC_* feature flags (default OFF):
 * - Zero network calls when disabled.
 * - Zero third-party trackers, cookies, or browser fingerprinting.
 * - Never captures full URLs, query secrets, emails, tokens, or essay text.
 */

export type ClientAllowedEvent =
  | 'reading_review_opened'
  | 'listening_review_opened'
  | 'listening_play_moment_used'
  | 'listening_loop_moment_used'
  | 'speaking_page_viewed';

export interface AttributionSnapshot {
  utm_source?: string;
  utm_medium?: string;
  utm_campaign?: string;
  utm_content?: string;
  referrer_domain?: string;
  landing_path?: string;
  touched_at: string;
}

const ATTR_COOKIE = 'alua_attr';
const ATTR_MAX_AGE_SECONDS = 60 * 60 * 24 * 30; // 30 days
const ANON_SESSION_KEY = 'alua_anon_sid';
const SAFE_TOKEN_RE = /^[a-z0-9][a-z0-9._:/-]{0,127}$/i;

// Track last synced (uid, touched_at) in-memory to avoid redundant POSTs on
// token refresh / GET /me while resetting cleanly on logout or UID switch.
let lastSyncedKey: string | null = null;

export function isClientEventsEnabled(): boolean {
  return process.env.NEXT_PUBLIC_ANALYTICS_CLIENT_EVENTS_ENABLED === 'true';
}

export function isAttributionEnabled(): boolean {
  return process.env.NEXT_PUBLIC_ANALYTICS_ATTRIBUTION_ENABLED === 'true';
}

function cleanToken(raw: string | null, maxLen: number): string | undefined {
  if (!raw) return undefined;
  const trimmed = raw.trim().toLowerCase().slice(0, maxLen);
  if (!trimmed || !SAFE_TOKEN_RE.test(trimmed)) return undefined;
  return trimmed;
}

function cleanReferrerDomain(referrer: string): string | undefined {
  if (!referrer) return undefined;
  try {
    const host = new URL(referrer).hostname.toLowerCase().replace(/^www\./, '');
    if (typeof window !== 'undefined' && host === window.location.hostname.toLowerCase().replace(/^www\./, '')) {
      return undefined;
    }
    return /^[a-z0-9.-]+\.[a-z]{2,24}$/.test(host) ? host.slice(0, 128) : undefined;
  } catch {
    return undefined;
  }
}

function cleanLandingPath(pathname: string): string | undefined {
  if (!pathname.startsWith('/')) return undefined;
  return pathname.split('?', 1)[0]!.split('#', 1)[0]!.slice(0, 200);
}

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null;
  const match = document.cookie
    .split(';')
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

function writeCookie(name: string, value: string, maxAgeSeconds: number): void {
  if (typeof document === 'undefined') return;
  const secure = typeof window !== 'undefined' && window.location.protocol === 'https:' ? '; Secure' : '';
  document.cookie = `${name}=${encodeURIComponent(value)}; Max-Age=${maxAgeSeconds}; Path=/; SameSite=Lax${secure}`;
}

function clearCookie(name: string): void {
  if (typeof document === 'undefined') return;
  document.cookie = `${name}=; Max-Age=0; Path=/; SameSite=Lax`;
}

export function readStoredAttribution(): AttributionSnapshot | null {
  if (!isAttributionEnabled()) return null;
  try {
    const raw = readCookie(ATTR_COOKIE);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AttributionSnapshot;
    return parsed && typeof parsed.touched_at === 'string' ? parsed : null;
  } catch {
    return null;
  }
}

/**
 * Capture UTM parameters on arrival without storing full URLs or secrets.
 * Direct visits never overwrite a previously captured campaign/organic source.
 */
export function captureAttributionFromLocation(): void {
  if (!isAttributionEnabled() || typeof window === 'undefined') return;
  try {
    const params = new URLSearchParams(window.location.search);
    const utmSource = cleanToken(params.get('utm_source'), 64);
    const utmMedium = cleanToken(params.get('utm_medium'), 64);
    const utmCampaign = cleanToken(params.get('utm_campaign'), 128);
    const utmContent = cleanToken(params.get('utm_content'), 128);
    const referrerDomain = cleanReferrerDomain(document.referrer);
    const landingPath = cleanLandingPath(window.location.pathname);

    const existing = readStoredAttribution();
    const hasNewUtm = Boolean(utmSource || utmMedium || utmCampaign || utmContent);
    if (existing && !hasNewUtm) return;

    const snapshot: AttributionSnapshot = {
      ...(utmSource ? { utm_source: utmSource } : {}),
      ...(utmMedium ? { utm_medium: utmMedium } : {}),
      ...(utmCampaign ? { utm_campaign: utmCampaign } : {}),
      ...(utmContent ? { utm_content: utmContent } : {}),
      ...(referrerDomain ? { referrer_domain: referrerDomain } : {}),
      ...(landingPath ? { landing_path: landingPath } : {}),
      touched_at: new Date().toISOString(),
    };
    writeCookie(ATTR_COOKIE, JSON.stringify(snapshot), ATTR_MAX_AGE_SECONDS);
  } catch {
    // Attribution capture must never throw into UI flows.
  }
}

function anonymousSessionId(): string | undefined {
  if (typeof window === 'undefined') return undefined;
  try {
    const existing = window.sessionStorage.getItem(ANON_SESSION_KEY);
    if (existing) return existing;
    const next = typeof crypto !== 'undefined' && crypto.randomUUID
      ? crypto.randomUUID()
      : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
    window.sessionStorage.setItem(ANON_SESSION_KEY, next);
    return next;
  } catch {
    return undefined;
  }
}

/**
 * Send one whitelisted client event.
 * Per-mount / per-action deduplication is owned by the caller (e.g., useRef)
 * so repeated genuine navigations/actions are counted while Strict Mode
 * double-effects are not.
 */
export function trackClientEvent(
  eventName: ClientAllowedEvent,
  options: {
    module?: string;
    properties?: Record<string, string | number | boolean | null>;
    authToken?: string | null;
  } = {},
): void {
  if (!isClientEventsEnabled() || typeof window === 'undefined') return;
  try {
    const eventId = typeof crypto !== 'undefined' && crypto.randomUUID
      ? crypto.randomUUID()
      : undefined;
    if (!eventId) return;

    const payload = JSON.stringify({
      event_id: eventId,
      event_name: eventName,
      anonymous_session_id: anonymousSessionId(),
      module: options.module,
      occurred_at: new Date().toISOString(),
      properties: options.properties ?? {},
    });

    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    if (options.authToken) headers.Authorization = `Bearer ${options.authToken}`;

    void fetch('/api/alua/analytics/events', {
      method: 'POST',
      headers,
      body: payload,
      keepalive: true,
    }).catch(() => {
      // Best-effort beacon: ignore failures silently.
    });
  } catch {
    // Never interrupt user interactions.
  }
}

/**
 * Sync stored first-party attribution once per (uid, touched_at) after
 * successful backend authentication. Non-blocking and safe on refresh.
 */
export async function syncAttribution(authToken: string, uid: string): Promise<void> {
  if (!isAttributionEnabled() || !authToken || !uid) return;
  const snapshot = readStoredAttribution();
  if (!snapshot) return;
  const syncKey = `${uid}:${snapshot.touched_at}`;
  if (lastSyncedKey === syncKey) return;
  lastSyncedKey = syncKey;
  try {
    const res = await fetch('/api/alua/analytics/attribution', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${authToken}`,
      },
      body: JSON.stringify(snapshot),
      keepalive: true,
    });
    if (!res.ok) lastSyncedKey = null;
  } catch {
    // Allow retry on a subsequent explicit auth transition if network failed.
    lastSyncedKey = null;
  }
}

/**
 * Reset in-memory sync state and clear pending attribution cookie on logout
 * or UID switch so attribution never leaks across accounts in one browser.
 */
export function resetAttributionOnAuthChange(clearStored = false): void {
  lastSyncedKey = null;
  if (clearStored && isAttributionEnabled()) {
    clearCookie(ATTR_COOKIE);
  }
}
