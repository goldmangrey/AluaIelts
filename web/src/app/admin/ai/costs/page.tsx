'use client';

import styles from '@/features/admin/admin.module.css';
import { formatDateTimeAlmaty, formatInt, formatKzt, formatPct, formatUsd } from '@/features/admin/format';
import { ErrorView, KpiCard, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { AICostsResponse } from '@/features/admin/types';

export default function AdminAICostsPage() {
  const { data, error, loading, period, from, to, setPeriod, refresh } =
    useAdminData<AICostsResponse>('/ai/costs');

  return (
    <>
      <PageHeader
        title="Расходы AI"
        subtitle="Раздельный учёт Actual, Estimated и Full-paid эквивалента (метрики никогда не суммируются)"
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
          <div className={`${styles.notice} ${data.total_events === 0 ? styles.noticeWarn : styles.noticeInfo}`}>
            <div>
              <strong>Телеметрия AI FinOps:</strong>{' '}
              {data.latest_event_at
                ? `последнее событие ${formatDateTimeAlmaty(data.latest_event_at)} (Almaty) · всего записей в ledger: ${formatInt(data.total_events)}`
                : 'события в ai_usage_ledger ещё не поступали'}
              {' · '}покрытие стоимости: <strong>{formatPct(data.cost_coverage_pct)}</strong>
            </div>
          </div>
          {(data.unknown_cost_attempts > 0 || (data.cost_coverage_pct !== null && data.cost_coverage_pct < 100)) && (
            <div className={`${styles.notice} ${styles.noticeWarn}`}>
              <div>
                <strong>Неполное покрытие тарифов:</strong> для{' '}
                <strong>{formatInt(data.unknown_cost_attempts)}</strong> попыток стоимость не подтверждена (NULL).
                NULL не приравнивается к нулю.
              </div>
            </div>
          )}

          <div className={styles.kpiGrid4}>
            <KpiCard
              label="Actual Cost (подтверждённый)"
              value={formatUsd(data.actual_cost_usd)}
              sub="По данным провайдера"
              badge={<span className={`${styles.badge} ${styles.badgeNeutral}`}>Fact</span>}
            />
            <KpiCard
              label="Estimated Cost (расчётный)"
              value={formatUsd(data.estimated_cost_usd)}
              sub={`≈ ${formatKzt(data.estimated_cost_kzt)}`}
              badge={<span className={`${styles.badge} ${styles.badgeAccent}`}>Est</span>}
            />
            <KpiCard
              label="Full-paid эквивалент"
              value={formatUsd(data.full_paid_cost_usd)}
              sub="Если бы все API были платными"
              badge={<span className={`${styles.badge} ${styles.badgeIndigo}`}>Ref</span>}
            />
            <KpiCard
              label="Покрытие цен"
              value={formatPct(data.cost_coverage_pct)}
              sub={`Без цены: ${formatInt(data.unknown_cost_attempts)}`}
            />
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <section className={styles.card}>
              <h2 className={styles.cardTitle}>По модулям</h2>
              {data.by_module.length === 0 ? (
                <div className={styles.pageSubtitle} style={{ padding: '16px 0' }}>
                  Нет данных о расходах по модулям.
                </div>
              ) : (
                <div className={styles.tableWrap}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th>Модуль</th>
                        <th className={styles.numRight}>Попытки</th>
                        <th className={styles.numRight}>Estimated</th>
                        <th className={styles.numRight}>Full-paid</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.by_module.map((m) => (
                        <tr key={m.module}>
                          <td>
                            <span className={`${styles.badge} ${styles.badgeNeutral}`}>{m.module}</span>
                          </td>
                          <td className={styles.numRight}>{formatInt(m.attempts)}</td>
                          <td className={styles.numRight}>{formatUsd(m.estimated_cost_usd)}</td>
                          <td className={styles.numRight}>{formatUsd(m.full_paid_cost_usd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className={styles.card}>
              <h2 className={styles.cardTitle}>По провайдерам</h2>
              {data.by_provider.length === 0 ? (
                <div className={styles.pageSubtitle} style={{ padding: '16px 0' }}>
                  Нет данных о расходах по провайдерам.
                </div>
              ) : (
                <div className={styles.tableWrap}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th>Провайдер / модель</th>
                        <th className={styles.numRight}>Actual</th>
                        <th className={styles.numRight}>Estimated</th>
                        <th className={styles.numRight}>Full-paid</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.by_provider.map((p) => (
                        <tr key={`${p.provider}-${p.model}`}>
                          <td>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                              <strong>{p.provider}</strong>
                              <span className={styles.mono} style={{ color: 'var(--ac-muted)' }}>
                                {p.model}
                              </span>
                            </div>
                          </td>
                          <td className={styles.numRight}>{formatUsd(p.actual_cost_usd)}</td>
                          <td className={styles.numRight}>{formatUsd(p.estimated_cost_usd)}</td>
                          <td className={styles.numRight}>{formatUsd(p.full_paid_cost_usd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        </>
      ) : null}
    </>
  );
}
