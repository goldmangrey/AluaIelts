'use client';

import styles from '@/features/admin/admin.module.css';
import { formatInt, formatPct } from '@/features/admin/format';
import { ErrorView, KpiCard, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { SpeakingInterestResponse } from '@/features/admin/types';

export default function AdminSpeakingPage() {
  const { data, error, loading, period, from, to, setPeriod, refresh } =
    useAdminData<SpeakingInterestResponse>('/speaking/interest');

  return (
    <>
      <PageHeader
        title="Speaking"
        subtitle="Интерес пользователей к разделу Lua AI Speaking (Coming Soon)"
        period={period}
        from={from}
        to={to}
        onPeriodChange={setPeriod}
        meta={data?.meta}
        loading={loading}
        onRefresh={refresh}
        extra={
          <span className={`${styles.badge} ${styles.badgeWarn}`}>
            {data?.speaking_sessions_enabled ? 'Активен' : 'Coming Soon · Голос выключен'}
          </span>
        }
      />

      {loading && !data ? (
        <LoadingGrid count={3} />
      ) : error ? (
        <ErrorView error={error} onRetry={refresh} />
      ) : data ? (
        <>
          <div className={`${styles.notice} ${styles.noticeInfo}`}>
            Голосовые сессии Speaking и WebRTC/WebSocket-подключения отключены. Собираются только события просмотра страницы
            и регистрации интереса.
          </div>

          <div className={styles.kpiGrid3}>
            <KpiCard label="Просмотры /speaking" value={formatInt(data.page_views)} sub="Событие speaking_page_viewed" />
            <KpiCard label="Уникальные посетители" value={formatInt(data.unique_visitors)} sub="COUNT DISTINCT по learner/session" />
            <KpiCard
              label="Регистрации интереса"
              value={formatInt(data.interest_events)}
              sub={
                data.unique_visitors > 0
                  ? `Конверсия: ${formatPct((data.interest_events / data.unique_visitors) * 100)}`
                  : 'Кнопка неактивна без бэкенда интереса'
              }
            />
          </div>
        </>
      ) : null}
    </>
  );
}
