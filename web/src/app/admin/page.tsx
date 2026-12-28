'use client';

import styles from '@/features/admin/admin.module.css';
import { AreaTrendChart } from '@/features/admin/charts';
import {
  formatCompact,
  formatInt,
  formatPct,
  formatRatioPct,
  formatUsd,
} from '@/features/admin/format';
import { ErrorView, KpiCard, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { OverviewResponse } from '@/features/admin/types';

function formatSnapDate(iso: string): string {
  return iso.split('-').reverse().join('.');
}

export default function AdminOverviewPage() {
  const { data, error, loading, period, from, to, setPeriod, refresh } = useAdminData<OverviewResponse>('/overview');

  return (
    <>
      <PageHeader
        title="Главная"
        subtitle="Сводка по аудитории, обучению и AI-инфраструктуре Alua Study"
        period={period}
        from={from}
        to={to}
        onPeriodChange={setPeriod}
        meta={data?.meta}
        loading={loading}
        onRefresh={refresh}
      />

      {loading && !data ? (
        <LoadingGrid count={8} />
      ) : error ? (
        <ErrorView error={error} onRetry={refresh} />
      ) : data ? (
        <>
          {data.firebase_snapshot && data.firebase_snapshot.firebase_only_users > 0 && (
            <div className={`${styles.notice} ${styles.noticeInfo}`} style={{ padding: '9px 12px', fontSize: 12 }}>
              <div>
                <strong>Firebase vs PostgreSQL ({formatSnapDate(data.firebase_snapshot.snapshot_date)}):</strong>{' '}
                Firebase <strong>{formatInt(data.firebase_snapshot.total_firebase_users)}</strong> · PostgreSQL{' '}
                <strong>{formatInt(data.firebase_snapshot.matched_backend_users)}</strong> · только Firebase{' '}
                <strong>{formatInt(data.firebase_snapshot.firebase_only_users)}</strong>
              </div>
            </div>
          )}

          <div className={styles.kpiGrid4}>
            <KpiCard
              label="Активные за день (DAU)"
              value={formatInt(data.kpis.dau)}
              sub={`WAU ${formatInt(data.kpis.wau)} · MAU ${formatInt(data.kpis.mau)}`}
              badge={
                data.meta.data_status === 'live' && data.meta.generated_at ? (
                  <span className={`${styles.badge} ${styles.badgeAccent}`}>Live</span>
                ) : null
              }
            />
            <KpiCard
              label="Новые регистрации"
              value={formatInt(data.kpis.new_registrations)}
              delta={data.kpis.new_registrations_delta}
              sub={`Всего в backend: ${formatInt(data.kpis.backend_registered_users)}`}
            />
            <KpiCard
              label="Активация (Reg → Act)"
              value={formatPct(
                data.kpis.activation_rate_pct ??
                  (data.kpis.backend_registered_users > 0
                    ? (data.kpis.activated_learners / data.kpis.backend_registered_users) * 100
                    : null),
              )}
              sub={`${formatInt(data.kpis.activated_learners)} из ${formatInt(data.kpis.backend_registered_users)}`}
            />
            <KpiCard
              label="Конверсия (Reg → Test)"
              value={formatPct(data.kpis.first_completed_test_rate_pct ?? null)}
              sub={
                data.kpis.first_completed_test_learners !== undefined
                  ? `${formatInt(data.kpis.first_completed_test_learners)} завершили тест`
                  : 'Сбор подключается'
              }
            />
          </div>

          <div className={styles.kpiGrid4}>
            <KpiCard
              label="Удержание D1 / D7 / D30"
              value={formatPct(data.kpis.retention_d1_pct)}
              sub={`D7: ${formatPct(data.kpis.retention_d7_pct)} · D30: ${formatPct(data.kpis.retention_d30_pct)}`}
            />
            <KpiCard
              label="Логические AI-запросы"
              value={formatInt(data.kpis.ai_logical_requests)}
              sub={`Токены: ${formatCompact(data.kpis.ai_input_tokens)} in / ${formatCompact(data.kpis.ai_output_tokens)} out`}
            />
            <KpiCard
              label="Cache Hit Rate"
              value={formatRatioPct(data.kpis.cache_hit_rate)}
              sub="Personal + Shared + Single-flight"
              badge={<span className={`${styles.badge} ${styles.badgeNeutral}`}>R2</span>}
            />
            <KpiCard
              label="Оценка стоимости AI"
              value={formatUsd(data.kpis.estimated_ai_cost_usd)}
              sub={`Фактически списано: ${formatUsd(data.kpis.actual_ai_cost_usd)}`}
            />
          </div>

          <div className={styles.gridMainSide}>
            <section className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Активность и регистрации по дням</h2>
                  <p className={styles.cardDesc}>Уникальные активные пользователи, регистрации и завершённые тесты</p>
                </div>
              </div>
              <AreaTrendChart
                data={data.timeseries ?? []}
                series={[
                  { key: 'active_learners', label: 'Активные', color: 'var(--ac-accent)' },
                  { key: 'completed_tests', label: 'Тесты', color: 'var(--ac-indigo)' },
                  { key: 'registrations', label: 'Регистрации', color: 'var(--ac-warn)' },
                ]}
              />
            </section>

            <section className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Снимок состояния системы</h2>
                  <p className={styles.cardDesc}>Окно {data.meta.from} — {data.meta.to}</p>
                </div>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div className={styles.funnelMeta}>
                  <span style={{ color: 'var(--ac-muted)' }}>Зарегистрировано в PostgreSQL</span>
                  <strong>{formatInt(data.kpis.backend_registered_users)}</strong>
                </div>
                <div className={styles.funnelMeta}>
                  <span style={{ color: 'var(--ac-muted)' }}>Активировано за всё время</span>
                  <strong>{formatInt(data.kpis.activated_learners)}</strong>
                </div>
                <div className={styles.funnelMeta}>
                  <span style={{ color: 'var(--ac-muted)' }}>Отношение DAU / MAU</span>
                  <strong>
                    {data.kpis.mau > 0 ? formatPct((data.kpis.dau / data.kpis.mau) * 100) : '—'}
                  </strong>
                </div>
                <div className={styles.funnelMeta}>
                  <span style={{ color: 'var(--ac-muted)' }}>Оценка Writing</span>
                  <strong>{formatInt(data.kpis.writing_evaluations)}</strong>
                </div>
                <div className={styles.funnelMeta}>
                  <span style={{ color: 'var(--ac-muted)' }}>AI-разборы (R/L)</span>
                  <strong>{formatInt(data.kpis.ai_reviews)}</strong>
                </div>
                <div className={styles.funnelMeta}>
                  <span style={{ color: 'var(--ac-muted)' }}>Сравнение с окном</span>
                  <strong className={styles.mono}>{data.meta.previous_from} — {data.meta.previous_to}</strong>
                </div>
                {!data.firebase_snapshot && (
                  <div className={styles.notice} style={{ marginTop: 4 }}>
                    Снимок Firebase ещё не сохранён. Используются данные PostgreSQL.
                  </div>
                )}
              </div>
            </section>
          </div>
        </>
      ) : null}
    </>
  );
}
