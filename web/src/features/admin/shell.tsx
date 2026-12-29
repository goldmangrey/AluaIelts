'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState, type ReactNode } from 'react';
import { AccessGate, OwnerProfile } from './access';
import styles from './admin.module.css';
import {
  IconActivity,
  IconCompass,
  IconDollar,
  IconHome,
  IconLayers,
  IconMenu,
  IconMic,
  IconMonitor,
  IconMoon,
  IconPen,
  IconRepeat,
  IconServer,
  IconSidebar,
  IconSpark,
  IconSun,
  IconUsers,
  IconX,
} from './icons';

type ThemePref = 'light' | 'dark' | 'system';

const NAV_GROUPS = [
  {
    label: 'ОБЗОР',
    items: [{ href: '/admin', label: 'Главная', icon: IconHome, exact: true }],
  },
  {
    label: 'АУДИТОРИЯ',
    items: [
      { href: '/admin/users', label: 'Пользователи', icon: IconUsers },
      { href: '/admin/acquisition', label: 'Привлечение', icon: IconCompass },
      { href: '/admin/retention', label: 'Удержание', icon: IconRepeat },
    ],
  },
  {
    label: 'ОБУЧЕНИЕ',
    items: [
      { href: '/admin/learning', label: 'Активность', icon: IconActivity },
      { href: '/admin/writing', label: 'Writing', icon: IconPen },
      { href: '/admin/speaking', label: 'Speaking', icon: IconMic },
    ],
  },
  {
    label: 'ИСКУССТВЕННЫЙ ИНТЕЛЛЕКТ',
    items: [
      { href: '/admin/ai', label: 'Обзор AI', icon: IconSpark, exact: true },
      { href: '/admin/ai/providers', label: 'Провайдеры', icon: IconServer },
      { href: '/admin/ai/cache', label: 'Кэширование', icon: IconLayers },
      { href: '/admin/ai/costs', label: 'Расходы', icon: IconDollar },
    ],
  },
];

const THEME_STORAGE_KEY = 'alua_console_theme';

export function AdminShell({ children }: { children: ReactNode }) {
  const [themePref, setThemePref] = useState<ThemePref>(() => {
    if (typeof window === 'undefined') return 'system';
    try {
      const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
      if (saved === 'light' || saved === 'dark' || saved === 'system') return saved;
    } catch {
      // ignore storage failure
    }
    return 'system';
  });
  const [resolvedTheme, setResolvedTheme] = useState<'light' | 'dark'>('light');

  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const compute = () => {
      if (themePref === 'system') setResolvedTheme(mq.matches ? 'dark' : 'light');
      else setResolvedTheme(themePref);
    };
    compute();
    mq.addEventListener('change', compute);
    return () => mq.removeEventListener('change', compute);
  }, [themePref]);

  const selectTheme = (next: ThemePref) => {
    setThemePref(next);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // ignore storage failure
    }
  };

  return (
    <div className={styles.root} data-theme={resolvedTheme}>
      <AccessGate>
        <OwnerShell themePref={themePref} resolvedTheme={resolvedTheme} selectTheme={selectTheme}>
          {children}
        </OwnerShell>
      </AccessGate>
    </div>
  );
}

function OwnerShell({ children, themePref, resolvedTheme, selectTheme }: {
  children: ReactNode;
  themePref: ThemePref;
  resolvedTheme: 'light' | 'dark';
  selectTheme: (next: ThemePref) => void;
}) {
  const pathname = usePathname();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpenPath, setMobileOpenPath] = useState<string | null>(null);
  const mobileOpen = mobileOpenPath === pathname;
  const setMobileOpen = (open: boolean) => setMobileOpenPath(open ? pathname : null);

  const isActive = (href: string, exact?: boolean) =>
    exact ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);

  const sidebarClasses = [
    styles.sidebar,
    collapsed ? styles.sidebarCollapsed : '',
    mobileOpen ? styles.sidebarOpenMobile : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <>
      {mobileOpen && (
        <div className={styles.drawerBackdrop} onClick={() => setMobileOpen(false)} aria-hidden="true" />
      )}

      <aside className={sidebarClasses} aria-label="Навигация Alua Console">
        <div className={styles.brand}>
          <Link href="/admin" className={styles.brandLeft}>
            <span className={styles.brandMark}>A</span>
            {!collapsed && (
              <span className={styles.brandText}>
                <span className={styles.brandName}>Alua Console</span>
                <span className={styles.brandSub}>Founder Analytics</span>
              </span>
            )}
          </Link>
          <button
            type="button"
            className={styles.iconBtn}
            onClick={() => (mobileOpen ? setMobileOpen(false) : setCollapsed((c) => !c))}
            aria-label={mobileOpen ? 'Закрыть меню' : collapsed ? 'Развернуть боковую панель' : 'Свернуть боковую панель'}
          >
            {mobileOpen ? <IconX /> : <IconSidebar />}
          </button>
        </div>

        <nav className={styles.navScroll}>
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className={styles.navGroup}>
              {!collapsed && <div className={styles.navGroupLabel}>{group.label}</div>}
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = isActive(item.href, item.exact);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    title={collapsed ? item.label : undefined}
                    className={`${styles.navItem} ${active ? styles.navItemActive : ''}`}
                    aria-current={active ? 'page' : undefined}
                  >
                    <Icon style={{ flexShrink: 0 }} />
                    {!collapsed && <span>{item.label}</span>}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>

        <div className={styles.sidebarFooter}>
          <OwnerProfile compact={collapsed && !mobileOpen} />
          {!collapsed ? (
            <>
              <div className={styles.themeSwitch} role="group" aria-label="Тема оформления">
                <button
                  type="button"
                  className={`${styles.themeBtn} ${themePref === 'light' ? styles.themeBtnActive : ''}`}
                  onClick={() => selectTheme('light')}
                  aria-label="Светлая тема"
                  title="Светлая"
                >
                  <IconSun />
                </button>
                <button
                  type="button"
                  className={`${styles.themeBtn} ${themePref === 'dark' ? styles.themeBtnActive : ''}`}
                  onClick={() => selectTheme('dark')}
                  aria-label="Тёмная тема"
                  title="Тёмная"
                >
                  <IconMoon />
                </button>
                <button
                  type="button"
                  className={`${styles.themeBtn} ${themePref === 'system' ? styles.themeBtnActive : ''}`}
                  onClick={() => selectTheme('system')}
                  aria-label="Системная тема"
                  title="Системная"
                >
                  <IconMonitor />
                </button>
              </div>
              <Link href="/" className={styles.backLink}>
                ← Вернуться в Alua Study
              </Link>
            </>
          ) : (
            <button
              type="button"
              className={styles.iconBtn}
              style={{ width: '100%' }}
              onClick={() => selectTheme(resolvedTheme === 'dark' ? 'light' : 'dark')}
              aria-label="Переключить тему"
            >
              {resolvedTheme === 'dark' ? <IconSun /> : <IconMoon />}
            </button>
          )}
        </div>
      </aside>

      <div className={styles.main}>
        <div className={styles.mobileTopBar}>
          <button
            type="button"
            className={styles.iconBtn}
            onClick={() => setMobileOpen(true)}
            aria-label="Открыть меню"
          >
            <IconMenu />
          </button>
          <span style={{ fontWeight: 650, fontSize: 14 }}>Alua Console</span>
          <button
            type="button"
            className={styles.iconBtn}
            onClick={() => selectTheme(resolvedTheme === 'dark' ? 'light' : 'dark')}
            aria-label="Переключить тему"
          >
            {resolvedTheme === 'dark' ? <IconSun /> : <IconMoon />}
          </button>
        </div>

        <main id="main" className={styles.content}>
          {children}
        </main>
      </div>
    </>
  );
}
