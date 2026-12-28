'use client';

import Link from 'next/link';
import type { ReactNode } from 'react';
import styles from './admin.module.css';
import { PERIOD_OPTIONS, formatTimeAlmaty } from './format';
import { IconAlert, IconArrowDown, IconArrowUp, IconLock, IconRefresh } from './icons';
import type { AdminMeta, AdminPeriod, DeltaValue } from './types';
import type { AdminApiError } from './api';

export function PageHeader({
  title,
  subtitle,
  period,
  from,
  to,
  onPeriodChange,
  meta,
  loading,
  onRefresh,
  extra,
}: {
  title: string;
  subtitle: string;
  period: AdminPeriod;
  from?: string;
  to?: string;
  onPeriodChange: (next: AdminPeriod, from?: string, to?: string) => void;
  meta?: AdminMeta;
  loading?: boolean;
  onRefresh: () => void;
  extra?: ReactNode;
}) {
  return (
    <header className={styles.pageHeader}>
      <div className={styles.pageTitleBlock}>
        <h1 className={styles.pageTitle}>{title}</h1>
        <p className={styles.pageSubtitle}>{subtitle}</p>
      </div>
      <div className={styles.headerControls}>
        {extra}
        <select
          aria-label="Период"
          className={styles.select}
          value={period}
          onChange={(e) => {
            const val = e.target.value as AdminPeriod;
            if (val === 'custom') {
              const today = new Date().toISOString().slice(0, 10);
              const d7 = new Date(Date.now() - 6 * 86400_000).toISOString().slice(0, 10);
              onPeriodChange('custom', from ?? d7, to ?? today);
            } else {
              onPeriodChange(val);
            }
          }}
        >
          {PERIOD_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        {period === 'custom' && (
          <>
            <input
              type="date"
              aria-label="Дата начала"
              className={styles.input}
              value={from ?? ''}
              onChange={(e) => onPeriodChange('custom', e.target.value, to)}
            />
            <input
              type="date"
              aria-label="Дата окончания"
              className={styles.input}
              value={to ?? ''}
              onChange={(e) => onPeriodChange('custom', from, e.target.value)}
            />
          </>
        )}
        <span className={styles.metaPill} title="Часовой пояс отчётности">
          <span className={meta?.data_status === 'live' ? styles.dotLive : styles.dotWarn} />
          {meta ? `Обновлено ${formatTimeAlmaty(meta.generated_at)} · Almaty` : 'Asia/Almaty'}
        </span>
        <button type="button" className={styles.btn} onClick={onRefresh} disabled={loading} aria-label="Обновить данные">
          <IconRefresh className={loading ? styles.spin : undefined} />
          Обновить
        </button>
      </div>
    </header>
  );
}

export function DeltaBadge({ delta }: { delta?: DeltaValue }) {
  if (!delta || delta.pct_change === null || delta.pct_change === undefined) return null;
  const positive = delta.pct_change >= 0;
  return (
    <span className={positive ? styles.deltaUp : styles.deltaDown}>
      {positive ? <IconArrowUp /> : <IconArrowDown />}
      {Math.abs(delta.pct_change).toFixed(1).replace('.', ',')}%
    </span>
  );
}

export function KpiCard({
  label,
  value,
  sub,
  delta,
  badge,
}: {
  label: string;
  value: string;
  sub?: string;
  delta?: DeltaValue;
  badge?: ReactNode;
}) {
  return (
    <div className={styles.kpiCard}>
      <div className={styles.kpiLabel}>
        <span>{label}</span>
        {badge}
      </div>
      <div className={styles.kpiValue}>{value}</div>
      {(sub || (delta && delta.pct_change !== null)) && (
        <div className={styles.kpiSub}>
          <DeltaBadge delta={delta} />
          {sub ? <span>{sub}</span> : null}
        </div>
      )}
    </div>
  );
}

export function LoadingGrid({ count = 4 }: { count?: number }) {
  return (
    <>
      <div className={styles.kpiGrid4}>
        {Array.from({ length: count }).map((_, i) => (
          <div key={i} className={styles.kpiCard}>
            <div className={styles.skeleton} style={{ height: 14, width: '55%' }} />
            <div className={styles.skeleton} style={{ height: 28, width: '40%' }} />
            <div className={styles.skeleton} style={{ height: 12, width: '70%' }} />
          </div>
        ))}
      </div>
      <div className={styles.card}>
        <div className={styles.skeleton} style={{ height: 18, width: '30%' }} />
        <div className={styles.skeleton} style={{ height: 190, width: '100%' }} />
      </div>
    </>
  );
}

export function ErrorView({ error, onRetry }: { error: AdminApiError; onRetry: () => void }) {
  let title = 'Ошибка загрузки данных';
  let desc = error.message || 'Попробуйте обновить страницу позже.';
  let isAuth = false;

  if (error.status === 401) {
    isAuth = true;
    title = 'Требуется авторизация';
    desc = 'Войдите в аккаунт владельца, чтобы открыть Alua Console.';
  } else if (error.code === 'admin_disabled') {
    isAuth = true;
    title = 'Панель администратора отключена';
    desc = 'На этом окружении флаг ADMIN_ENABLED выключен.';
  } else if (error.code === 'admin_not_configured') {
    isAuth = true;
    title = 'Список владельцев не настроен';
    desc = 'Переменная ADMIN_FIREBASE_UIDS пуста на сервере.';
  } else if (error.status === 403 || error.code === 'admin_forbidden') {
    isAuth = true;
    title = 'Доступ ограничен';
    desc = 'Текущий аккаунт не входит в список владельцев Alua Console.';
  } else if (error.status === 429) {
    title = 'Превышен лимит запросов';
    desc = 'Подождите несколько секунд и повторите обновление.';
  }

  return (
    <div className={styles.stateCard} role="alert">
      <div style={{ color: isAuth ? 'var(--ac-warn)' : 'var(--ac-danger)' }}>
        {isAuth ? <IconLock width={24} height={24} /> : <IconAlert width={24} height={24} />}
      </div>
      <h2 className={styles.stateTitle}>{title}</h2>
      <p className={styles.stateDesc}>{desc}</p>
      <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
        {!isAuth && (
          <button type="button" className={`${styles.btn} ${styles.btnPrimary}`} onClick={onRetry}>
            Повторить
          </button>
        )}
        <Link href="/" className={styles.btn}>
          На главную Alua
        </Link>
      </div>
    </div>
  );
}
