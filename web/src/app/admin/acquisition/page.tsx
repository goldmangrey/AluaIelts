'use client';

import { useState } from 'react';
import styles from '@/features/admin/admin.module.css';
import { HorizontalBarList } from '@/features/admin/charts';
import { formatInt, formatPct } from '@/features/admin/format';
import { ErrorView, KpiCard, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { AcquisitionResponse } from '@/features/admin/types';

export default function AdminAcquisitionPage() {
  const [touch, setTouch] = useState<'first' | 'last'>('first');
  const { data, error, loading, period, from, to, setPeriod, refresh } = useAdminData<AcquisitionResponse>(
    '/acquisition',
    { touch },
  );

  const coveragePct =
    data?.attribution_coverage_pct !== undefined && data.attribution_coverage_pct !== null
      ? data.attribution_coverage_pct
      : data && data.total_registrations > 0
        ? (data.attributed_registrations / data.total_registrations) * 100
        : null;

  return (
    <>
      <PageHeader
        title="Привлечение"
        subtitle="Атрибуция органических каналов и UTM-кампаний (Threads, TikTok, YouTube, Instagram, Telegram)"
        period={period}
        from={from}
        to={to}
        onPeriodChange={setPeriod}
        meta={data?.meta}
        loading={loading}
        onRefresh={refresh}
        extra={
          <div className={styles.segmented} role="group" aria-label="Модель атрибуции">
            <button
              type="button"
              className={`${styles.segBtn} ${touch === 'first' ? styles.segBtnActive : ''}`}
              onClick={() => setTouch('first')}
            >
              First-touch
            </button>
            <button
              type="button"
              className={`${styles.segBtn} ${touch === 'last' ? styles.segBtnActive : ''}`}
              onClick={() => setTouch('last')}
            >
              Last-touch
            </button>
          </div>
        }
      />

      {loading && !data ? (
        <LoadingGrid count={3} />
      ) : error ? (
        <ErrorView error={error} onRetry={refresh} />
      ) : data ? (
        <>
          <div className={styles.kpiGrid3}>
            <KpiCard label="Всего регистраций за период" value={formatInt(data.total_registrations)} />
            <KpiCard
              label="Атрибутировано по UTM"
              value={formatInt(data.attributed_registrations)}
              sub="Без unknown и direct"
            />
            <KpiCard
              label="Покрытие атрибуции"
              value={formatPct(coveragePct)}
              sub={touch === 'first' ? 'По первому касанию' : 'По последнему касанию'}
            />
          </div>

          <div className={styles.gridMainSide}>
            <section className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Каналы и кампании</h2>
                  <p className={styles.cardDesc}>Все зарегистрированные связки source / medium / campaign</p>
                </div>
              </div>
              {data.items.length === 0 ? (
                <div className={styles.pageSubtitle} style={{ padding: '18px 0' }}>
                  Нет регистраций за выбранный период.
                </div>
              ) : (
                <div className={styles.tableWrap}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th>Source / Medium</th>
                        <th>Кампания</th>
                        <th className={styles.numRight}>Регистрации</th>
                        <th className={styles.numRight}>Доля</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.items.map((item, idx) => (
                        <tr key={`${item.source_medium}-${item.campaign ?? ''}-${idx}`}>
                          <td>
                            <span
                              className={`${styles.badge} ${
                                item.source === 'unknown' ? styles.badgeNeutral : styles.badgeAccent
                              }`}
                            >
                              {item.source_medium}
                            </span>
                          </td>
                          <td className={styles.mono}>{item.campaign ?? '—'}</td>
                          <td className={styles.numRight}>
                            <strong>{formatInt(item.registrations)}</strong>
                          </td>
                          <td className={styles.numRight}>
                            {data.total_registrations > 0
                              ? formatPct((item.registrations / data.total_registrations) * 100)
                              : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className={styles.card}>
              <div className={styles.cardHeader}>
                <div>
                  <h2 className={styles.cardTitle}>Распределение по каналам</h2>
                  <p className={styles.cardDesc}>Топ источников по количеству регистраций</p>
                </div>
              </div>
              <HorizontalBarList
                items={data.items.slice(0, 12).map((item) => ({
                  label: item.source_medium,
                  sub: item.campaign ?? undefined,
                  value: item.registrations,
                  color: item.source === 'unknown' ? 'var(--ac-muted)' : 'var(--ac-accent)',
                }))}
              />
            </section>
          </div>
        </>
      ) : null}
    </>
  );
}
