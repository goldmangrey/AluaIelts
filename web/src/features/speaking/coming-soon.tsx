'use client';

import Link from 'next/link';
import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { SiteHeader } from '@/components/site-header';
import { trackClientEvent } from '@/lib/analytics/client';
import s from './coming-soon.module.css';

const FEATURES = [
  {
    title: 'Real-time Conversations',
    description:
      'Practice natural back-and-forth spoken English with Lua in an interactive voice flow designed to build confidence.',
    tone: 'rose',
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 3v18M7 8v8M17 8v8M3 11v2M21 11v2" />
      </svg>
    ),
  },
  {
    title: 'IELTS Speaking Part 1, 2, 3',
    description:
      'Follow the full three-part exam structure: everyday interview questions, cue card long turns, and follow-up discussions.',
    tone: 'emerald',
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <rect x="4" y="4" width="16" height="16" rx="3" />
        <path d="M8 9h8M8 13h8M8 17h4" />
      </svg>
    ),
  },
  {
    title: 'Estimated Band Score',
    description:
      'Receive an indicative band estimate aligned with IELTS Speaking assessment criteria to guide your preparation.',
    tone: 'emerald',
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M4 19h16M7 16v-4M12 16V8M17 16v-6" />
      </svg>
    ),
  },
  {
    title: 'Personalized Feedback',
    description:
      'Review clear, focused suggestions on fluency, vocabulary, grammar, and coherence tailored to what you actually said.',
    tone: 'rose',
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 3l1.9 4.7L18.5 9.5l-4.6 1.8L12 16l-1.9-4.7L5.5 9.5l4.6-1.8L12 3Z" />
        <path d="M18.5 16l.8 2 .8.8-2 .8-.8 2-.8-2-2-.8 2-.8.8-2Z" />
      </svg>
    ),
  },
] as const;

const LIVE_SECTIONS = [
  { href: '/listening', label: 'Listening' },
  { href: '/reading', label: 'Reading' },
  { href: '/writing', label: 'Writing' },
] as const;

export function SpeakingComingSoon() {
  const [pulseActive, setPulseActive] = useState(false);
  const trackedView = useRef(false);

  useEffect(() => {
    // Per-mount guard: deduplicates React Strict Mode double-mount while still
    // counting genuine return navigations to /speaking.
    if (trackedView.current) return;
    trackedView.current = true;
    trackClientEvent('speaking_page_viewed', {
      module: 'speaking',
      properties: { page_path: '/speaking' },
    });
  }, []);

  return (
    <>
      <SiteHeader />
      <div className={s.page}>
        <div className={s.ambient} aria-hidden="true" />
        <main id="main" className={s.shell}>
          <Link className={s.back} href="/">
            <span aria-hidden="true">←</span> All sections
          </Link>

          <section className={s.hero} aria-labelledby="speaking-title">
            <div className={s.heroCopy}>
              <span className={s.badge}>
                <span className={s.badgeDot} aria-hidden="true" />
                Coming Soon
              </span>

              <h1 id="speaking-title" className={s.title}>
                Meet Lua<span className={s.titleDot}>.</span>
              </h1>
              <p className={s.partnerLine}>Your AI Speaking Partner</p>

              <p className={s.description}>
                We&apos;re building a calm, natural voice experience to help you
                prepare for the IELTS Speaking test. This feature is currently in
                development and will arrive in a future update.
              </p>

              <p className={s.heroMeta}>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                  <path d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v3M3 3l18 18" />
                </svg>
                <span>Preview only — microphone access is not requested on this page.</span>
              </p>
            </div>

            <div className={s.orbStage}>
              <button
                type="button"
                className={s.orbButton}
                data-pulse={pulseActive ? 'true' : 'false'}
                onClick={() => setPulseActive((prev) => !prev)}
                aria-label="Lua visual preview animation"
                aria-pressed={pulseActive}
              >
                <span className={s.orbHalo} aria-hidden="true" />
                <span className={`${s.orbit} ${s.orbitOuter}`} aria-hidden="true" />
                <span className={`${s.orbit} ${s.orbitInner}`} aria-hidden="true" />
                <span className={s.ripple} aria-hidden="true" />
                <span className={`${s.ripple} ${s.rippleDelay}`} aria-hidden="true" />
                <span className={s.orbCore} aria-hidden="true">
                  <span className={s.orbSheen} />
                  <span className={s.wave}>
                    <span className={`${s.bar} ${s.b1}`} />
                    <span className={`${s.bar} ${s.b2}`} />
                    <span className={`${s.bar} ${s.b3}`} />
                    <span className={`${s.bar} ${s.b4}`} />
                    <span className={`${s.bar} ${s.b5}`} />
                    <span className={`${s.bar} ${s.b6}`} />
                    <span className={`${s.bar} ${s.b7}`} />
                  </span>
                </span>
              </button>
              <span className={s.orbCaption} aria-hidden="true">
                {pulseActive ? 'Active cadence · visual preview' : 'Tap to preview wave rhythm'}
              </span>
            </div>
          </section>

          <section className={s.featuresSection} aria-labelledby="speaking-features-heading">
            <h2 id="speaking-features-heading" className={s.sectionEyebrow}>
              What&apos;s coming
            </h2>
            <div className={s.grid}>
              {FEATURES.map((feature, index) => (
                <article
                  key={feature.title}
                  className={s.card}
                  style={{ '--i': index } as CSSProperties}
                >
                  <span
                    className={`${s.cardIcon} ${feature.tone === 'rose' ? s.cardIconRose : ''}`}
                  >
                    {feature.icon}
                  </span>
                  <h3>{feature.title}</h3>
                  <p>{feature.description}</p>
                </article>
              ))}
            </div>
          </section>

          <aside className={s.statusStrip} aria-label="Development status">
            <div className={s.statusCopy}>
              <h3>In active development</h3>
              <p>
                Speaking with Lua will be released in a future update once voice
                quality and feedback accuracy meet our standards. In the meantime,
                you can keep practicing the other sections of Alua Study.
              </p>
            </div>
            <nav className={s.quickLinks} aria-label="Available IELTS sections">
              {LIVE_SECTIONS.map((section) => (
                <Link key={section.href} href={section.href} className={s.quickLink}>
                  {section.label}
                </Link>
              ))}
            </nav>
          </aside>
        </main>
      </div>
    </>
  );
}
