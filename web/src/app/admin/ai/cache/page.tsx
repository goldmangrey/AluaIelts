'use client';

import styles from '@/features/admin/admin.module.css';
import { DonutBreakdown, HorizontalBarList } from '@/features/admin/charts';
import { formatInt, formatRatioPct, formatUsd } from '@/features/admin/format';
import { ErrorView, KpiCard, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { AICacheResponse } from '@/features/admin/types';

export default function AdminAICachePage() {
  const { data, error, loading, period, from, to, setPeriod, refresh } =
    useAdminData<AICacheResponse>('/ai/cache');

  return (
    <>
      <PageHeader
        title="Кэширование"
        subtitle="Эффективность Personal Cache, Shared AI Cache и Single-flight дедупликации"
        period={period}
        from={from}
        to={to}
        onPeriodChange={setPeriod}
        meta={data?.meta}
        loading={loading}
        onRefresh={refresh}
        extra={
          data ? (
            <span className={`${styles.badge} ${styles.badgeIndigo}`}>Shared Canary: {data.canary_percent}%</span>
          ) : null
        }
      />

      {loading && !data ? (
        <LoadingGrid count={4} />
      ) : error ? (
        <ErrorView error={error} onRetry={refresh} />
      ) : data ? (
        <>
          <div className={`${styles.notice} ${styles.noticeInfo}`}>
            Shared AI Cache работает в режиме <strong>{data.canary_percent}%</strong> детерминированной когорты.
            Повторные обращения из кэша не создают новых попыток провайдеров.
          </div>

          <div className={styles.kpiGrid4}>
            <KpiCard
              label="Общий Cache Hit Rate"
              value={formatRatioPct(data.overall_hit_rate)}
              sub={`Предотвращено генераций: ${formatInt(data.avoided_generations)}`}
            />
            <KpiCard
              label="Personal Cache Hits"
              value={formatInt(data.personal_hits)}
              sub={`Rate: ${formatRatioPct(data.personal_hit_rate)}`}
            />
            <KpiCard
              label="Shared Cache Hits"
              value={formatInt(data.shared_hits)}
              sub={`Rate: ${formatRatioPct(data.shared_hit_rate)}`}
            />
            <KpiCard
              label="Оценка экономии"
              value={formatUsd(data.estimated_savings_usd)}
              sub={`Single-flight: ${formatInt(data.single_flight_followers)}`}
            />
          </div>

          <div className={styles.grid2}>
            <section className={styles.card}>
              <h2 className={styles.cardTitle}>Структура попаданий в кэш</h2>
              <DonutBreakdown
                centerLabel="Avoided"
                centerValue={formatInt(data.avoided_generations)}
                segments={[
                  { label: 'Personal cache', value: data.personal_hits, color: 'var(--ac-indigo)' },
                  { label: 'Shared cache', value: data.shared_hits, color: 'var(--ac-accent)' },
                  { label: 'Single-flight', value: data.single_flight_followers, color: 'var(--ac-warn)' },
                ]}
              />
            </section>
            <section className={styles.card}>
              <h2 className={styles.cardTitle}>Сравнение уровней кэша</h2>
              <HorizontalBarList
                items={[
                  { label: 'Personal cache hits', value: data.personal_hits, color: 'var(--ac-indigo)' },
                  { label: 'Shared cache hits', value: data.shared_hits, color: 'var(--ac-accent)' },
                  { label: 'Single-flight followers', value: data.single_flight_followers, color: 'var(--ac-warn)' },
                ]}
              />
            </section>
          </div>
        </>
      ) : null}
    </>
  );
}
