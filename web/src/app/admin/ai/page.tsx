'use client';

import styles from '@/features/admin/admin.module.css';
import { DonutBreakdown, HorizontalBarList } from '@/features/admin/charts';
import { formatCompact, formatInt, formatRatioPct, formatUsd } from '@/features/admin/format';
import { ErrorView, KpiCard, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { AIOverviewResponse } from '@/features/admin/types';

export default function AdminAIOverviewPage() {
  const { data, error, loading, period, from, to, setPeriod, refresh } =
    useAdminData<AIOverviewResponse>('/ai/overview');

  return (
    <>
      <PageHeader
        title="Обзор AI"
        subtitle="Логические запросы, попытки провайдеров, кэширование и потребление токенов"
        period={period}
        from={from}
        to={to}
        onPeriodChange={setPeriod}
        meta={data?.meta}
        loading={loading}
        onRefresh={refresh}
        extra={<span className={`${styles.badge} ${styles.badgeNeutral}`}>Observe-only · R2</span>}
      />

      {loading && !data ? (
        <LoadingGrid count={4} />
      ) : error ? (
        <ErrorView error={error} onRetry={refresh} />
      ) : data ? (
        <>
          <div className={styles.kpiGrid4}>
            <KpiCard
              label="Логические запросы"
              value={formatInt(data.logical_requests)}
              sub={`Успешно: ${formatInt(data.successful_generations)}`}
            />
            <KpiCard
              label="Попытки провайдеров"
              value={formatInt(data.provider_attempts)}
              sub={`Ошибки: ${formatInt(data.provider_failures)} · Fallback: ${formatInt(data.fallback_count)}`}
            />
            <KpiCard
              label="Предотвращённые генерации"
              value={formatInt(data.avoided_generations)}
              sub={`Hit rate: ${formatRatioPct(data.overall_cache_hit_rate)}`}
            />
            <KpiCard
              label="Токены (In / Out)"
              value={formatCompact(data.total_tokens)}
              sub={`${formatCompact(data.input_tokens)} in · ${formatCompact(data.output_tokens)} out`}
            />
          </div>

          <div className={styles.grid2}>
            <section className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Обработка запросов</h2>
                  <p className={styles.cardDesc}>Генерации vs попадания в кэш vs ошибки</p>
                </div>
              </div>
              <DonutBreakdown
                centerLabel="Событий"
                centerValue={formatCompact(
                  data.successful_generations + data.avoided_generations + data.provider_failures,
                )}
                segments={[
                  { label: 'Успешные генерации', value: data.successful_generations, color: 'var(--ac-accent)' },
                  { label: 'Personal cache hit', value: data.personal_cache_hits, color: 'var(--ac-indigo)' },
                  { label: 'Shared cache hit', value: data.shared_cache_hits, color: 'var(--ac-success)' },
                  { label: 'Single-flight', value: data.single_flight_followers, color: 'var(--ac-warn)' },
                  { label: 'Ошибки провайдера', value: data.provider_failures, color: 'var(--ac-danger)' },
                ]}
              />
            </section>

            <section className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Разбивка токенов и надёжности</h2>
                  <p className={styles.cardDesc}>Отдельный учёт retries, fallback и оценки стоимости</p>
                </div>
              </div>
              <HorizontalBarList
                items={[
                  { label: 'Input tokens', value: data.input_tokens, color: 'var(--ac-indigo)' },
                  { label: 'Cached input tokens', value: data.cached_input_tokens, color: 'var(--ac-success)' },
                  { label: 'Output tokens', value: data.output_tokens, color: 'var(--ac-accent)' },
                  { label: 'Reasoning tokens', value: data.reasoning_tokens, color: 'var(--ac-warn)' },
                ]}
              />
              <div className={styles.notice} style={{ marginTop: 4 }}>
                <div>
                  Оценочная стоимость: <strong>{formatUsd(data.estimated_cost_usd)}</strong> · Фактическая:{' '}
                  <strong>{formatUsd(data.actual_cost_usd)}</strong> · Full-paid эквивалент:{' '}
                  <strong>{formatUsd(data.full_paid_cost_usd)}</strong>
                </div>
              </div>
            </section>
          </div>
        </>
      ) : null}
    </>
  );
}
