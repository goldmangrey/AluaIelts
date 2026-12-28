'use client';

import { getFirebaseAuth } from '@/lib/firebase/client';
import type { AdminPeriod } from './types';

export class AdminApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message?: string) {
    super(message ?? code);
    this.status = status;
    this.code = code;
  }
}

export interface AdminQuery {
  period: AdminPeriod;
  from?: string;
  to?: string;
  [key: string]: string | number | undefined;
}

export function buildAdminSearch(query: AdminQuery): string {
  const params = new URLSearchParams();
  params.set('period', query.period);
  if (query.period === 'custom') {
    if (query.from) params.set('from', query.from);
    if (query.to) params.set('to', query.to);
  }
  for (const [k, v] of Object.entries(query)) {
    if (k === 'period' || k === 'from' || k === 'to' || v === undefined || v === '') continue;
    params.set(k, String(v));
  }
  return params.toString();
}

export async function fetchAdmin<T>(path: string, query: AdminQuery, signal?: AbortSignal): Promise<T> {
  const auth = await getFirebaseAuth();
  const user = auth.currentUser;
  if (!user) {
    throw new AdminApiError(401, 'unauthenticated', 'Требуется авторизация.');
  }
  const token = await user.getIdToken();
  const qs = buildAdminSearch(query);
  const res = await fetch(`/api/alua/admin${path}?${qs}`, {
    method: 'GET',
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: 'application/json',
    },
    cache: 'no-store',
    signal,
  });

  if (!res.ok) {
    let code = `http_${res.status}`;
    let message: string | undefined;
    try {
      const data = (await res.json()) as {
        error?: { code?: string; message?: string };
        detail?: string | { code?: string; message?: string };
      };
      if (typeof data?.error?.code === 'string') {
        code = data.error.code;
        message = data.error.message;
      } else if (typeof data?.detail === 'string') {
        code = data.detail;
      } else if (data?.detail && typeof data.detail.code === 'string') {
        code = data.detail.code;
        message = data.detail.message;
      }
    } catch {
      // keep fallback code
    }
    throw new AdminApiError(res.status, code, message);
  }

  return (await res.json()) as T;
}
