'use client';

import styles from '@/features/admin/admin.module.css';
import { HorizontalBarList } from '@/features/admin/charts';
import { formatInt, formatRatioPct } from '@/features/admin/format';
import { ErrorView, KpiCard, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { WritingResponse } from '@/features/admin/types';

export default function AdminWritingPage() {
  const { data, error, loading, period, from, to, setPeriod, refresh } = useAdminData<WritingResponse>('/writing');

  return (
    <>
      <PageHeader
        title="Writing"
        subtitle="Воронка оценки эссе и классификация ошибок провайдеров (без текстов пользователей)"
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
            <KpiCard label="Создано попыток" value={formatInt(data.attempts)} />
            <KpiCard label="Отправлено на проверку" value={formatInt(data.submitted)} />
            <KpiCard
              label="Успешно оценено"
              value={formatInt(data.assessed)}
              sub={`Успешность: ${formatRatioPct(data.success_rate)}`}
            />
            <KpiCard
              label="Ср. вызовов на оценку"
              value={data.avg_calls_per_assessed !== null ? data.avg_calls_per_assessed.toFixed(2).replace('.', ',') : '—'}
              sub={`В ожидании: ${formatInt(data.pending)}`}
            />
          </div>

          <div className={styles.grid2}>
            <section className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Воронка обработки</h2>
                  <p className={styles.cardDesc}>Created → Submitted → Assessed</p>
                </div>
              </div>
              <HorizontalBarList
                items={[
                  { label: 'Создано попыток', value: data.attempts, color: 'var(--ac-indigo)' },
                  { label: 'Отправлено (Submitted)', value: data.submitted, color: 'var(--ac-warn)' },
                  { label: 'Оценено AI (Assessed)', value: data.assessed, color: 'var(--ac-accent)' },
                ]}
              />
            </section>

            <section className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Разбор ошибок оценки</h2>
                  <p className={styles.cardDesc}>Статусы незавершённых и отклонённых проверок</p>
                </div>
              </div>
              <HorizontalBarList
                items={[
                  { label: 'Invalid response', value: data.invalid_response, color: 'var(--ac-danger)' },
                  { label: 'Provider unavailable', value: data.provider_unavailable, color: 'var(--ac-warn)' },
                  { label: 'Rate limited', value: data.rate_limited, color: 'var(--ac-indigo)' },
                  { label: 'Pending', value: data.pending, color: 'var(--ac-muted)' },
                ]}
              />
            </section>
          </div>
        </>
      ) : null}
    </>
  );
}
