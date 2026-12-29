'use client';

import Link from 'next/link';
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { logout, prepareGoogleAuth, retrySession, useSession } from '@/features/auth/session';
import { getFirebaseAuth } from '@/lib/firebase/client';
import { AdminApiError, fetchAdmin } from './api';
import type { OverviewResponse } from './types';
import s from './admin.module.css';

type Owner = { name: string; email: string; photo: string };
type Access = {
  owner: Owner;
  deny: (error: AdminApiError) => void;
  exit: (switching: boolean) => void;
};
export const AccessContext = createContext<Access>({
  owner: { name: '', email: '', photo: '' }, deny: () => {}, exit: () => {},
});

function failureInfo(error: unknown): { title: string; message: string } {
  if (error instanceof AdminApiError) {
    if (error.status === 401) {
      return { title: 'Требуется вход', message: 'Сессия истекла. Войдите снова.' };
    }
    if (error.code === 'admin_forbidden') {
      return { title: 'Доступ ограничен', message: 'У этого аккаунта нет доступа к Alua Console.' };
    }
    if (error.code === 'admin_disabled') {
      return { title: 'Консоль отключена', message: 'Панель администратора отключена на сервере (ADMIN_ENABLED=false).' };
    }
    if (error.code === 'admin_not_configured') {
      return { title: 'Доступ не настроен', message: 'Список владельцев ADMIN_FIREBASE_UIDS пуст на сервере.' };
    }
    if (error.status === 403) {
      return { title: 'Запрос отклонён', message: 'Сервер отклонил запрос (HTTP 403). Повторите проверку.' };
    }
    if (error.status === 429) {
      return { title: 'Слишком много запросов', message: 'Превышен лимит обращений. Подождите немного и повторите попытку.' };
    }
    if (error.status >= 500) {
      return { title: 'Ошибка сервера', message: 'Сервер временно недоступен. Повторите проверку позже.' };
    }
  }
  return { title: 'Ошибка проверки', message: 'Не удалось проверить доступ. Проверьте соединение и повторите попытку.' };
}

export function AccessGate({ children }: { children: ReactNode }) {
  const session = useSession();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [check, setCheck] = useState(0);
  const [google, setGoogle] = useState<(() => Promise<void>) | null>(null);
  useEffect(() => {
    if (session.status !== 'signed_out') return;
    let active = true;
    void prepareGoogleAuth('sign-in', location.pathname + location.search)
      .then(fn => { if (active) setGoogle(() => fn); })
      .catch(() => { if (active) setNotice('Не удалось подключить Google. Обновите страницу.'); });
    return () => { active = false; };
  }, [session.status]);

  async function act(task: () => Promise<void>, message: string) {
    setNotice('');
    setBusy(true);
    try { await task(); }
    catch { setNotice(message); }
    finally { setBusy(false); }
  }
  function exit(switching: boolean) {
    void act(async () => {
      await logout();
      if (switching) setNotice('Нажмите «Войти через Google» и выберите другой аккаунт.');
    }, 'Выход не завершён. Обновите страницу и повторите попытку.');
  }

  if (busy || session.status === 'loading') return <Panel title="Подождите…" />;
  if (session.status === 'signed_out') return (
    <Panel title="Вход в Alua Console">
      <p>Доступ для владельца Alua Study</p>
      {notice && <p role="status">{notice}</p>}
      <button className={s.primaryAction} disabled={!google} onClick={() => {
        if (google) void act(google, 'Вход не завершён. Повторите попытку.');
      }}>Войти через Google</button>
      {!google && notice && <button onClick={() => location.reload()}>Обновить страницу</button>}
    </Panel>
  );

  if (session.status !== 'ready' || !session.user) return (
    <Panel title="Проверьте вход">
      <p role="alert">{notice || 'Не удалось подтвердить сессию Alua Study.'}</p>
      <p>{session.user?.email}</p>
      <button onClick={() => void act(retrySession, 'Повторная проверка не удалась.')}>Повторить</button>
      <AccountActions exit={exit} />
    </Panel>
  );

  return (
    <OwnerCheck key={session.generation + ':' + check} uid={session.user.uid}
      email={session.user.email} retry={() => setCheck(n => n + 1)} exit={exit}>
      {children}
    </OwnerCheck>
  );
}

function OwnerCheck({ uid, email, retry, exit, children }: {
  uid: string; email: string | null; retry: () => void; exit: Access['exit']; children: ReactNode;
}) {
  const [owner, setOwner] = useState<Owner | null>(null);
  const [error, deny] = useState<unknown>(null);
  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => {
      controller.abort();
      deny(new Error('Timeout'));
    }, 15000);
    async function verify() {
      const auth = await getFirebaseAuth();
      if (auth.currentUser?.uid !== uid || controller.signal.aborted) throw new Error('Session changed');
      const overview = await fetchAdmin<OverviewResponse>('/overview', { period: 'today' }, controller.signal);
      const user = auth.currentUser;
      if (!overview?.meta || !overview.kpis || user?.uid !== uid) throw new Error('Invalid response');
      if (!controller.signal.aborted) setOwner({
        name: user.displayName || user.email || 'Владелец',
        email: user.email || '',
        photo: user.photoURL && /^https:\/\/lh[0-9]+\.googleusercontent\.com\//i.test(user.photoURL) ? user.photoURL : '',
      });
    }
    void verify().catch(err => {
      if (!controller.signal.aborted) deny(err || new Error('Access check failed'));
    }).finally(() => clearTimeout(timeout));
    return () => { controller.abort(); clearTimeout(timeout); };
  }, [uid]);

  if (error) {
    const info = failureInfo(error);
    return (
      <Panel title={info.title}>
        {email && <p>Вы вошли как <strong>{email}</strong></p>}
        <p role="alert">{info.message}</p>
        <AccountActions exit={exit} />
        <button onClick={retry}>Повторить проверку</button>
      </Panel>
    );
  }
  if (!owner) return <Panel title="Проверяем доступ…" />;
  return <AccessContext.Provider value={{ owner, deny, exit }}>{children}</AccessContext.Provider>;
}

function Panel({ title, children }: { title: string; children?: ReactNode }) {
  return <main id="main" className={s.accessPage} lang="ru">
    <section aria-live="polite" className={s.accessCard}>
      <span className={s.brandMark} aria-hidden="true">A</span>
      <h1>{title}</h1>
      {children}
      <Link href="/">Вернуться в Alua Study</Link>
    </section>
  </main>;
}

function AccountActions({ exit }: { exit: Access['exit'] }) {
  return <>
    <button className={s.primaryAction} onClick={() => exit(true)}>Сменить аккаунт</button>
    <button onClick={() => exit(false)}>Выйти</button>
    <small>Выход завершит и сессию Alua Study в этом браузере.</small>
  </>;
}

export function OwnerProfile({ compact }: { compact: boolean }) {
  const { owner, exit } = useContext(AccessContext);
  const dialog = useRef<HTMLDialogElement>(null);
  const [broken, setBroken] = useState(false);
  const initials =
    owner.name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((word) => word[0] ?? '')
      .join('')
      .toUpperCase() || 'OW';
  return <>
    <button className={s.profileTrigger} aria-label="Мой профиль" aria-haspopup="dialog"
      title="Мой профиль" onClick={() => dialog.current?.showModal()}>
      <span className={s.avatar}>
        {owner.photo && !broken
          // eslint-disable-next-line @next/next/no-img-element
          ? <img src={owner.photo} referrerPolicy="no-referrer" alt="" onError={() => setBroken(true)} />
          : initials}
      </span>
      {!compact && <span><strong>{owner.name}</strong><small>Owner · Мой профиль</small></span>}
    </button>
    <dialog
      ref={dialog}
      className={s.profileDialog}
      aria-label="Мой профиль"
      lang="ru"
      onClick={(e) => { if (e.target === dialog.current) dialog.current?.close(); }}
    >
      <div className={s.accessCard}>
        <h2>Мой профиль</h2>
        <strong>{owner.name}</strong>
        <p>{owner.email}</p>
        <small>Owner · Alua Console</small>
        <AccountActions exit={exit} />
        <Link href="/">Вернуться в Alua Study</Link>
        <button onClick={() => dialog.current?.close()}>Закрыть</button>
      </div>
    </dialog>
  </>;
}
