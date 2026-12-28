'use client';

import styles from '@/features/admin/admin.module.css';
import { AreaTrendChart } from '@/features/admin/charts';
import { formatInt, formatRatioPct } from '@/features/admin/format';
import { ErrorView, KpiCard, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { LearningResponse } from '@/features/admin/types';

export default function AdminLearningPage() {
  const { data, error, loading, period, from, to, setPeriod, refresh } = useAdminData<LearningResponse>('/learning');

  return (
    <>
      <PageHeader
        title="Активность"
        subtitle="Прохождение Reading, Listening, Writing и использование аудио-моментов"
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
            <KpiCard label="Уникальные ученики" value={formatInt(data.unique_learners)} sub="За выбранный период" />
            <KpiCard
              label="Reading завершённость"
              value={formatRatioPct(data.reading.completion_rate)}
              sub={`${formatInt(data.reading.completed)} / ${formatInt(data.reading.started)}`}
            />
            <KpiCard
              label="Listening завершённость"
              value={formatRatioPct(data.listening.completion_rate)}
              sub={`${formatInt(data.listening.completed)} / ${formatInt(data.listening.started)}`}
            />
            <KpiCard
              label="Play / Loop Moment"
              value={`${formatInt(data.listening.play_moment_used)} / ${formatInt(data.listening.loop_moment_used)}`}
              sub="Взаимодействия с аудиоплеером"
            />
          </div>

          <div className={styles.gridMainSide}>
            <section className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Завершённые активности по дням</h2>
                  <p className={styles.cardDesc}>Reading, Listening и отправленные эссе Writing</p>
                </div>
              </div>
              <AreaTrendChart
                data={data.timeseries ?? []}
                series={[
                  { key: 'reading_completed', label: 'Reading', color: 'var(--ac-accent)' },
                  { key: 'listening_completed', label: 'Listening', color: 'var(--ac-indigo)' },
                  { key: 'writing_submitted', label: 'Writing', color: 'var(--ac-warn)' },
                ]}
              />
            </section>

            <section className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Воронки разделов</h2>
                  <p className={styles.cardDesc}>Соотношение начатых и завершённых попыток</p>
                </div>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <div className={styles.funnelRow}>
                  <div className={styles.funnelMeta}>
                    <span>Reading</span>
                    <strong>{formatInt(data.reading.completed)} / {formatInt(data.reading.started)}</strong>
                  </div>
                  <div className={styles.progressTrack}>
                    <div
                      className={styles.progressFill}
                      style={{ width: `${(data.reading.completion_rate ?? 0) * 100}%` }}
                    />
                  </div>
                </div>
                <div className={styles.funnelRow}>
                  <div className={styles.funnelMeta}>
                    <span>Listening</span>
                    <strong>{formatInt(data.listening.completed)} / {formatInt(data.listening.started)}</strong>
                  </div>
                  <div className={styles.progressTrack}>
                    <div
                      className={styles.progressFill}
                      style={{
                        width: `${(data.listening.completion_rate ?? 0) * 100}%`,
                        background: 'var(--ac-indigo)',
                      }}
                    />
                  </div>
                </div>
                <div className={styles.funnelRow}>
                  <div className={styles.funnelMeta}>
                    <span>Writing (оценено / отправлено)</span>
                    <strong>{formatInt(data.writing.assessed)} / {formatInt(data.writing.submitted)}</strong>
                  </div>
                  <div className={styles.progressTrack}>
                    <div
                      className={styles.progressFill}
                      style={{
                        width: `${data.writing.submitted > 0 ? Math.min(100, (data.writing.assessed / data.writing.submitted) * 100) : 0}%`,
                        background: 'var(--ac-warn)',
                      }}
                    />
                  </div>
                </div>
              </div>
            </section>
          </div>
        </>
      ) : null}
    </>
  );
}
