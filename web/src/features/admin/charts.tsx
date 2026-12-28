'use client';

import { useState } from 'react';
import styles from './admin.module.css';
import { formatDateShort, formatInt } from './format';

export interface SeriesConfig<T> {
  key: keyof T;
  label: string;
  color: string;
}

export function AreaTrendChart<T extends { date: string }>({
  data,
  series,
  height = 220,
}: {
  data: T[];
  series: Array<SeriesConfig<T>>;
  height?: number;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  if (!data.length) {
    return <div className={styles.pageSubtitle} style={{ padding: '24px 0', textAlign: 'center' }}>Нет точек данных за выбранный период.</div>;
  }

  const width = 760;
  const padL = 42;
  const padR = 14;
  const padT = 14;
  const padB = 28;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;

  let maxVal = 0;
  for (const row of data) {
    for (const s of series) {
      const v = Number(row[s.key] ?? 0);
      if (v > maxVal) maxVal = v;
    }
  }
  maxVal = maxVal <= 0 ? 4 : Math.ceil(maxVal * 1.15);

  const xAt = (i: number) => (data.length === 1 ? padL + innerW / 2 : padL + (i / (data.length - 1)) * innerW);
  const yAt = (v: number) => padT + innerH - (v / maxVal) * innerH;

  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => Math.round(maxVal * t));
  const labelStep = Math.max(1, Math.ceil(data.length / 7));

  return (
    <div className={styles.chartBox}>
      <div className={styles.chartLegend} style={{ marginBottom: 8 }}>
        {series.map((s) => (
          <span key={String(s.key)} className={styles.legendItem}>
            <span className={styles.legendDot} style={{ background: s.color }} />
            {s.label}
          </span>
        ))}
      </div>
      <div style={{ position: 'relative', width: '100%' }}>
        <svg
          viewBox={`0 0 ${width} ${height}`}
          style={{ width: '100%', height: 'auto', display: 'block', overflow: 'visible' }}
          role="img"
          aria-label="График динамики"
          onMouseLeave={() => setHoverIdx(null)}
        >
          {ticks.map((t, i) => {
            const y = yAt(t);
            return (
              <g key={i}>
                <line x1={padL} y1={y} x2={width - padR} y2={y} stroke="var(--ac-border)" strokeDasharray={i === 0 ? undefined : '3 3'} />
                <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10.5" fill="var(--ac-muted)">
                  {formatInt(t)}
                </text>
              </g>
            );
          })}

          {series.map((s, si) => {
            const pts = data.map((d, i) => `${xAt(i)},${yAt(Number(d[s.key] ?? 0))}`);
            const linePath = `M ${pts.join(' L ')}`;
            const areaPath = `${linePath} L ${xAt(data.length - 1)},${padT + innerH} L ${xAt(0)},${padT + innerH} Z`;
            return (
              <g key={String(s.key)}>
                {si === 0 && <path d={areaPath} fill={s.color} opacity="0.12" />}
                <path d={linePath} fill="none" stroke={s.color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
              </g>
            );
          })}

          {data.map((d, i) => {
            const x = xAt(i);
            const showLabel = i === 0 || i === data.length - 1 || i % labelStep === 0;
            return (
              <g key={d.date}>
                {showLabel && (
                  <text x={x} y={height - 8} textAnchor="middle" fontSize="10.5" fill="var(--ac-muted)">
                    {formatDateShort(d.date)}
                  </text>
                )}
                {hoverIdx === i && (
                  <>
                    <line x1={x} y1={padT} x2={x} y2={padT + innerH} stroke="var(--ac-border-strong)" strokeDasharray="3 3" />
                    {series.map((s) => (
                      <circle key={String(s.key)} cx={x} cy={yAt(Number(d[s.key] ?? 0))} r="3.5" fill={s.color} stroke="var(--ac-surface)" strokeWidth="1.5" />
                    ))}
                  </>
                )}
                <rect
                  x={x - Math.max(8, innerW / Math.max(data.length, 1) / 2)}
                  y={padT}
                  width={Math.max(16, innerW / Math.max(data.length, 1))}
                  height={innerH}
                  fill="transparent"
                  onMouseEnter={() => setHoverIdx(i)}
                />
              </g>
            );
          })}
        </svg>

        {hoverIdx !== null && data[hoverIdx] && (() => {
          const hovered = data[hoverIdx];
          return (
            <div
              className={styles.tooltip}
              style={{
                top: 8,
                left: hoverIdx > data.length / 2 ? undefined : '12%',
                right: hoverIdx > data.length / 2 ? '4%' : undefined,
              }}
            >
              <div style={{ fontWeight: 600, marginBottom: 4 }}>{hovered.date}</div>
              {series.map((s) => (
                <div key={String(s.key)} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                  <span className={styles.legendItem}>
                    <span className={styles.legendDot} style={{ background: s.color }} />
                    {s.label}
                  </span>
                  <strong>{formatInt(Number(hovered[s.key] ?? 0))}</strong>
                </div>
              ))}
            </div>
          );
        })()}
      </div>
    </div>
  );
}

export function HorizontalBarList({
  items,
  emptyText = 'Нет данных за период.',
  valueFormatter = formatInt,
}: {
  items: Array<{ label: string; sub?: string; value: number; color?: string }>;
  emptyText?: string;
  valueFormatter?: (v: number) => string;
}) {
  if (!items.length) {
    return <div className={styles.pageSubtitle} style={{ padding: '16px 0' }}>{emptyText}</div>;
  }
  const max = Math.max(...items.map((x) => x.value), 1);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {items.map((item) => (
        <div key={item.label + (item.sub ?? '')} className={styles.funnelRow}>
          <div className={styles.funnelMeta}>
            <span style={{ color: 'var(--ac-text)', fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {item.label}
              {item.sub ? <span style={{ color: 'var(--ac-muted)', fontWeight: 400 }}> · {item.sub}</span> : null}
            </span>
            <strong style={{ color: 'var(--ac-text)' }}>{valueFormatter(item.value)}</strong>
          </div>
          <div className={styles.progressTrack}>
            <div
              className={styles.progressFill}
              style={{
                width: `${Math.max(item.value > 0 ? 2 : 0, (item.value / max) * 100)}%`,
                background: item.color ?? 'var(--ac-accent)',
              }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

export function DonutBreakdown({
  segments,
  centerLabel,
  centerValue,
}: {
  segments: Array<{ label: string; value: number; color: string }>;
  centerLabel: string;
  centerValue: string;
}) {
  const total = segments.reduce((sum, s) => sum + Math.max(0, s.value), 0);
  const r = 56;
  const c = 2 * Math.PI * r;
  let offset = 0;

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 20, flexWrap: 'wrap' }}>
      <svg width="144" height="144" viewBox="0 0 144 144" role="img" aria-label={centerLabel} style={{ flexShrink: 0 }}>
        <circle cx="72" cy="72" r={r} fill="none" stroke="var(--ac-surface-2)" strokeWidth="16" />
        {total > 0 &&
          segments.map((seg) => {
            const frac = Math.max(0, seg.value) / total;
            const dash = frac * c;
            const current = offset;
            offset += dash;
            return (
              <circle
                key={seg.label}
                cx="72"
                cy="72"
                r={r}
                fill="none"
                stroke={seg.color}
                strokeWidth="16"
                strokeDasharray={`${dash} ${c - dash}`}
                strokeDashoffset={-current}
                transform="rotate(-90 72 72)"
              />
            );
          })}
        <text x="72" y="68" textAnchor="middle" fontSize="18" fontWeight="700" fill="var(--ac-text)">
          {centerValue}
        </text>
        <text x="72" y="85" textAnchor="middle" fontSize="10.5" fill="var(--ac-muted)">
          {centerLabel}
        </text>
      </svg>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, flex: 1, minWidth: 160 }}>
        {segments.map((seg) => (
          <div key={seg.label} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, fontSize: 12.5 }}>
            <span className={styles.legendItem} style={{ color: 'var(--ac-text-secondary)' }}>
              <span className={styles.legendDot} style={{ background: seg.color }} />
              {seg.label}
            </span>
            <strong style={{ fontVariantNumeric: 'tabular-nums' }}>
              {formatInt(seg.value)}
              {total > 0 ? <span style={{ color: 'var(--ac-muted)', fontWeight: 400, marginLeft: 5 }}>{((seg.value / total) * 100).toFixed(0)}%</span> : null}
            </strong>
          </div>
        ))}
      </div>
    </div>
  );
}
