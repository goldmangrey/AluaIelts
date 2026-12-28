'use client';

import styles from '@/features/admin/admin.module.css';
import { HorizontalBarList } from '@/features/admin/charts';
import { formatCompact, formatInt, formatMs, formatRatioPct, formatUsd } from '@/features/admin/format';
import { ErrorView, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { AIProvidersResponse } from '@/features/admin/types';

export default function AdminAIProvidersPage() {
  const { data, error, loading, period, from, to, setPeriod, refresh } =
    useAdminData<AIProvidersResponse>('/ai/providers');

  return (
    <>
      <PageHeader
        title="Провайдеры"
        subtitle="Сравнение Groq, Cloudflare Workers AI, Gemini и OpenRouter по попыткам, задержкам и отказам"
        period={period}
        from={from}
        to={to}
        onPeriodChange={setPeriod}
        meta={data?.meta}
        loading={loading}
        onRefresh={refresh}
      />

      {loading && !data ? (
        <LoadingGrid count={3} />
      ) : error ? (
        <ErrorView error={error} onRetry={refresh} />
      ) : data ? (
        <>
          <section className={styles.card}>
            <div className={styles.cardHeader}>
              <div>
                <h2 className={styles.cardTitle}>Сводная таблица провайдеров и моделей</h2>
                <p className={styles.cardDesc}>Порядок роутинга: Groq → Cloudflare → Gemini → OpenRouter</p>
              </div>
            </div>

            {data.items.length === 0 ? (
              <div className={styles.pageSubtitle} style={{ padding: '20px 0', textAlign: 'center' }}>
                Попытки провайдеров за выбранный период не зафиксированы.
              </div>
            ) : (
              <div className={styles.tableWrap}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>Провайдер</th>
                      <th>Модель</th>
                      <th className={styles.numRight}>Попытки</th>
                      <th className={styles.numRight}>Успех</th>
                      <th className={styles.numRight}>Ошибки</th>
                      <th className={styles.numRight}>Fallback</th>
                      <th className={styles.numRight}>Токены</th>
                      <th className={styles.numRight}>Avg latency</th>
                      <th className={styles.numRight}>P95</th>
                      <th className={styles.numRight}>Оценка USD</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((p) => (
                      <tr key={`${p.provider}-${p.model}`}>
                        <td>
                          <span className={`${styles.badge} ${styles.badgeAccent}`}>{p.provider}</span>
                        </td>
                        <td className={styles.mono}>{p.model}</td>
                        <td className={styles.numRight}>{formatInt(p.attempts)}</td>
                        <td className={styles.numRight}>{formatRatioPct(p.success_rate)}</td>
                        <td className={styles.numRight}>{formatInt(p.failures)}</td>
                        <td className={styles.numRight}>{formatInt(p.fallback_count)}</td>
                        <td className={styles.numRight}>{formatCompact(p.total_tokens)}</td>
                        <td className={styles.numRight}>{formatMs(p.avg_latency_ms)}</td>
                        <td className={styles.numRight}>{formatMs(p.p95_latency_ms)}</td>
                        <td className={styles.numRight}>{formatUsd(p.estimated_cost_usd)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {data.items.length > 0 && (
            <div className={styles.grid2}>
              <section className={styles.card}>
                <h2 className={styles.cardTitle}>Распределение попыток</h2>
                <HorizontalBarList
                  items={data.items.map((p) => ({
                    label: p.provider,
                    sub: p.model,
                    value: p.attempts,
                    color: 'var(--ac-accent)',
                  }))}
                />
              </section>
              <section className={styles.card}>
                <h2 className={styles.cardTitle}>Средняя задержка (мс)</h2>
                <HorizontalBarList
                  valueFormatter={(v) => formatMs(v)}
                  items={data.items
                    .filter((p) => p.avg_latency_ms !== null)
                    .map((p) => ({
                      label: p.provider,
                      sub: p.model,
                      value: p.avg_latency_ms ?? 0,
                      color: 'var(--ac-indigo)',
                    }))}
                />
              </section>
            </div>
          )}
        </>
      ) : null}
    </>
  );
}
