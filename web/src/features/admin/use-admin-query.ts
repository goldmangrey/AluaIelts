'use client';

import { useContext, useCallback, useEffect, useState } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useSession } from '@/features/auth/session';
import { AdminApiError, fetchAdmin, type AdminQuery } from './api';
import { AccessContext } from './access';
import type { AdminPeriod } from './types';

const VALID_PERIODS = new Set<AdminPeriod>(['today', 'yesterday', '7d', '30d', '90d', 'custom']);

export function usePeriodParams() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const rawPeriod = searchParams.get('period') as AdminPeriod | null;
  const period: AdminPeriod = rawPeriod && VALID_PERIODS.has(rawPeriod) ? rawPeriod : '30d';
  const from = searchParams.get('from') ?? undefined;
  const to = searchParams.get('to') ?? undefined;

  const setPeriod = useCallback(
    (next: AdminPeriod, nextFrom?: string, nextTo?: string) => {
      const params = new URLSearchParams(searchParams.toString());
      params.set('period', next);
      if (next === 'custom') {
        if (nextFrom) params.set('from', nextFrom);
        if (nextTo) params.set('to', nextTo);
      } else {
        params.delete('from');
        params.delete('to');
      }
      router.replace(`${pathname}?${params.toString()}`, { scroll: false });
    },
    [pathname, router, searchParams],
  );

  return { period, from, to, setPeriod };
}

export function useAdminData<T>(path: string, extra?: Record<string, string | number | undefined>) {
  const session = useSession();
  const { deny } = useContext(AccessContext);
  const { period, from, to, setPeriod } = usePeriodParams();
  const [state, setState] = useState<{
    key: string;
    data: T | null;
    error: AdminApiError | null;
    loading: boolean;
  }>({ key: '', data: null, error: null, loading: true });
  const [refreshTick, setRefreshTick] = useState(0);

  const extraKey = JSON.stringify(extra ?? {});
  const readyUid = session.status === 'ready' ? session.user?.uid ?? '' : '';
  const requestKey = `${readyUid}|${path}|${period}|${from ?? ''}|${to ?? ''}|${extraKey}|${refreshTick}`;

  useEffect(() => {
    if (!readyUid) return;

    const controller = new AbortController();
    const parsedExtra = JSON.parse(extraKey) as Record<string, string | number | undefined>;
    const query: AdminQuery = { period, from, to, ...parsedExtra };

    fetchAdmin<T>(path, query, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setState({ key: requestKey, data: res, error: null, loading: false });
        }
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        if (err instanceof AdminApiError && (err.status === 401 || err.status === 403)) {
          deny(err);
          return;
        }
        setState({
          key: requestKey,
          data: null,
          error:
            err instanceof AdminApiError
              ? err
              : new AdminApiError(500, 'network_error', 'Не удалось загрузить данные.'),
          loading: false,
        });
      });

    return () => controller.abort();
  }, [path, period, from, to, extraKey, requestKey, readyUid, deny]);

  const refresh = useCallback(() => setRefreshTick((n) => n + 1), []);
  const isCurrent = state.key === requestKey;

  return {
    data: readyUid && isCurrent ? state.data : null,
    error: readyUid && isCurrent ? state.error : null,
    loading: session.status === 'loading' || (Boolean(readyUid) && (!isCurrent || state.loading)),
    period,
    from,
    to,
    setPeriod,
    refresh,
  };
}
