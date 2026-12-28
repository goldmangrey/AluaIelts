'use client';

import styles from '@/features/admin/admin.module.css';
import { formatInt, formatPct } from '@/features/admin/format';
import { ErrorView, KpiCard, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { RetentionCohortCell, RetentionResponse } from '@/features/admin/types';

function heatStyle(cell: RetentionCohortCell) {
  if (!cell.mature || cell.rate_pct === null) {
    return { background: 'var(--ac-surface-2)', color: 'var(--ac-muted)' };
  }
  const p = cell.rate_pct;
  if (p >= 25) return { background: 'rgba(22, 116, 95, 0.32)', color: 'var(--ac-text)' };
  if (p >= 12) return { background: 'rgba(22, 116, 95, 0.20)', color: 'var(--ac-text)' };
  if (p > 0) return { background: 'rgba(22, 116, 95, 0.11)', color: 'var(--ac-text)' };
  return { background: 'var(--ac-surface-2)', color: 'var(--ac-muted)' };
}

export default function AdminRetentionPage() {
  const { data, error, loading, period, from, to, setPeriod, refresh } = useAdminData<RetentionResponse>('/retention');

  const keys: Array<{ k: 'd1' | 'd7' | 'd14' | 'd30'; label: string }> = [
    { k: 'd1', label: 'D1 Retention' },
    { k: 'd7', label: 'D7 Retention' },
    { k: 'd14', label: 'D14 Retention' },
    { k: 'd30', label: 'D30 Retention' },
  ];

  return (
    <>
      <PageHeader
        title="Удержание"
        subtitle="Возврат пользователей на 1-й, 7-й, 14-й и 30-й день (учитываются только зрелые когорты)"
        period={period}
        from={from}
        to={to}
        onPeriodChange={setPeriod}
        meta={data?.meta}
        loading={loading}
        onRefresh={refresh}
      />

      {loading && !data ? (
        <LoadingGrid count={4} />
      ) : error ? (
        <ErrorView error={error} onRetry={refresh} />
      ) : data ? (
        <>
          <div className={styles.kpiGrid4}>
            {keys.map(({ k, label }) => {
              const bucket = data.summary[k];
              return (
                <KpiCard
                  key={k}
                  label={label}
                  value={bucket.matured ? formatPct(bucket.rate_pct) : '—'}
                  sub={
                    bucket.matured
                      ? `${formatInt(bucket.retained)} из ${formatInt(bucket.cohort_size)} пользователей`
                      : 'Окно наблюдения не завершено'
                  }
                  badge={
                    <span className={`${styles.badge} ${bucket.matured ? styles.badgeAccent : styles.badgeNeutral}`}>
                      {bucket.matured ? 'Mature' : 'Ожидание'}
                    </span>
                  }
                />
              );
            })}
          </div>

          <section className={styles.card}>
            <div className={styles.cardHeader}>
              <div>
                <h2 className={styles.cardTitle}>Когортная матрица по неделям регистрации</h2>
                <p className={styles.cardDesc}>Незавершённые окна помечены нейтрально, чтобы не искажать статистику</p>
              </div>
            </div>

            {!data.cohorts || data.cohorts.length === 0 ? (
              <div className={styles.pageSubtitle} style={{ padding: '20px 0' }}>
                Исторические когорты ещё не сформированы.
              </div>
            ) : (
              <div className={styles.tableWrap}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>Неделя когорты</th>
                      <th className={styles.numRight}>Размер</th>
                      <th style={{ textAlign: 'center' }}>D1</th>
                      <th style={{ textAlign: 'center' }}>D7</th>
                      <th style={{ textAlign: 'center' }}>D14</th>
                      <th style={{ textAlign: 'center' }}>D30</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.cohorts.map((row) => (
                      <tr key={row.cohort_week}>
                        <td className={styles.mono}>{row.cohort_week}</td>
                        <td className={styles.numRight}>{formatInt(row.size)}</td>
                        {(['d1', 'd7', 'd14', 'd30'] as const).map((col) => {
                          const cell = row[col];
                          return (
                            <td key={col} style={{ padding: 6 }}>
                              <div className={styles.heatCell} style={heatStyle(cell)} title={`${cell.retained} / ${cell.eligible}`}>
                                {cell.mature && cell.rate_pct !== null ? formatPct(cell.rate_pct, 1) : '—'}
                              </div>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      ) : null}
    </>
  );
}
