'use client';

import { useState } from 'react';
import styles from '@/features/admin/admin.module.css';
import { formatDateTimeAlmaty, formatInt, shortLearnerId } from '@/features/admin/format';
import { ErrorView, LoadingGrid, PageHeader } from '@/features/admin/ui';
import { useAdminData } from '@/features/admin/use-admin-query';
import type { UsersResponse } from '@/features/admin/types';

export default function AdminUsersPage() {
  const [page, setPage] = useState(1);
  const pageSize = 25;
  const { data, error, loading, period, from, to, setPeriod, refresh } = useAdminData<UsersResponse>('/users', {
    page,
    page_size: pageSize,
  });

  const totalPages = data ? Math.max(1, Math.ceil(data.pagination.total / data.pagination.page_size)) : 1;

  return (
    <>
      <PageHeader
        title="Пользователи"
        subtitle="Реестр учебных профилей без email и персональных данных (только internal learner_id)"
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
        <section className={styles.card}>
          <div className={styles.cardHeader}>
            <div>
              <h2 className={styles.cardTitle}>Зарегистрированные аккаунты</h2>
              <p className={styles.cardDesc}>Всего профилей в PostgreSQL: {formatInt(data.pagination.total)}</p>
            </div>
            <span className={`${styles.badge} ${styles.badgeNeutral}`}>Без PII / UID</span>
          </div>

          {data.items.length === 0 ? (
            <div className={styles.pageSubtitle} style={{ padding: '24px 0', textAlign: 'center' }}>
              Пользователи не найдены.
            </div>
          ) : (
            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Learner ID</th>
                    <th>Регистрация</th>
                    <th>Последняя активность</th>
                    <th>Источник</th>
                    <th className={styles.numRight}>Тесты</th>
                    <th className={styles.numRight}>AI-разборы</th>
                    <th className={styles.numRight}>Writing</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((u) => (
                    <tr key={u.learner_id}>
                      <td className={styles.mono} title={u.learner_id}>
                        {shortLearnerId(u.learner_id)}
                      </td>
                      <td>{formatDateTimeAlmaty(u.registered_at)}</td>
                      <td>{formatDateTimeAlmaty(u.last_activity_at)}</td>
                      <td>
                        <span
                          className={`${styles.badge} ${
                            u.acquisition_source === 'unknown' ? styles.badgeNeutral : styles.badgeAccent
                          }`}
                        >
                          {u.acquisition_source}
                        </span>
                      </td>
                      <td className={styles.numRight}>{formatInt(u.completed_tests)}</td>
                      <td className={styles.numRight}>{formatInt(u.ai_reviews_count)}</td>
                      <td className={styles.numRight}>{formatInt(u.writing_count)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className={styles.pagination}>
            <span>
              Страница {page} из {totalPages} · показано {data.items.length} из {formatInt(data.pagination.total)}
            </span>
            <div style={{ display: 'flex', gap: 8 }}>
              <button type="button" className={styles.btn} disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Назад
              </button>
              <button
                type="button"
                className={styles.btn}
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                Далее
              </button>
            </div>
          </div>
        </section>
      ) : null}
    </>
  );
}
