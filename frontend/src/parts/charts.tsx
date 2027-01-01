import { useState, type ReactNode } from 'react'
import { WAY, pct, type Event, type Fault, type Way } from '../api'
import { useWidth } from './ui'

export interface Series { key: string; name: string; values: (number | null)[] }
const nice = (a: number, b: number) => { const raw = (b - a) / 4, p = 10 ** Math.floor(Math.log10(raw)), s = [1, 2, 2.5, 5, 10].map((m) => m * p).find((x) => x >= raw)!; return s }

/** Lines over the whole stream. The chart fills from left to right while the stream plays. */
export function Lines({ series, steps, at, onLook, events = [], faults = [], height = 300, low, high, format = (v) => pct(v), limit, name, place, since }: {
  series: Series[]; steps: number; at?: number; onLook?: (step: number) => void; events?: Event[]; faults?: Fault[]; height?: number; low?: number; high?: number; format?: (v: number) => string; limit?: { value: number; text: string }; name: string; place: (step: number) => string; since?: number
}) {
  const [ref, w] = useWidth<HTMLDivElement>(800), [hover, setHover] = useState<number | null>(null)
  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null)), most = Math.max(steps, ...series.map((s) => s.values.length))
  let lo = low ?? Math.min(...(all.length ? all : [0])), hi = high ?? Math.max(...(all.length ? all : [1]))
  if (limit) hi = Math.max(hi, limit.value * 1.1)
  if (hi - lo < 0.04) { const m = (hi + lo) / 2; lo = m - 0.02; hi = m + 0.02 }
  const tick = nice(lo, hi); if (low === undefined) lo = Math.max(0, Math.floor(lo / tick) * tick); if (high === undefined) hi = Math.ceil(hi / tick - 1e-9) * tick
  const L = 46, R = 10, T = 12, B = 26, x = (i: number) => L + (i / Math.max(1, most - 1)) * (w - L - R), y = (v: number) => T + (1 - (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * (height - T - B)
  const ticks: number[] = []; for (let v = Math.ceil(lo / tick - 1e-9) * tick; v <= hi + 1e-9; v += tick) ticks.push(v)
  const path = (v: (number | null)[]) => { let d = '', up = true; v.forEach((q, i) => { if (q === null) up = true; else { d += `${up ? 'M' : 'L'}${x(i).toFixed(1)} ${y(q).toFixed(1)}`; up = false } }); return d }
  const find = (e: { clientX: number; currentTarget: Element }) => { const b = e.currentTarget.getBoundingClientRect(); return Math.max(0, Math.min(most - 1, Math.round(((e.clientX - b.left - L) / (w - L - R)) * (most - 1)))) }
  const spot = hover ?? at ?? null, seen = hover !== null ? series.map((s) => ({ s, v: s.values[hover] ?? null })).filter((q) => q.v !== null) : []
  return (
    <div ref={ref} className="plot" onPointerLeave={() => setHover(null)}>
      <svg width={w} height={height} role="img" aria-label={name} onPointerMove={(e) => setHover(find(e))} onClick={(e) => onLook?.(find(e))} className={`${onLook ? 'press' : ''} ${events.filter((e) => e.kind === 'alarm').length > 12 ? 'busy' : ''}`}>
        {faults.map((f) => <rect key={`${f.from}-${f.column}`} className="broken" x={x(f.from)} width={Math.max(2, x(Math.min(f.until, most) - 1) - x(f.from))} y={T} height={height - T - B} />)}
        {ticks.map((v) => <g key={v}><line className="rule" x1={L} x2={w - R} y1={y(v)} y2={y(v)} /><text x={L - 8} y={y(v) + 4} textAnchor="end">{format(v)}</text></g>)}
        {[0, 0.25, 0.5, 0.75, 1].filter((_, i) => w > 560 || i % 2 === 0).map((q) => <text key={q} x={x(q * (most - 1))} y={height - 6} textAnchor={q === 0 ? 'start' : q === 1 ? 'end' : 'middle'}>{place(Math.round(q * (most - 1)))}</text>)}
        {limit && <g><line className="limit" x1={L} x2={w - R} y1={y(limit.value)} y2={y(limit.value)} /><text className="limit-text" x={w - R} y={y(limit.value) - 6} textAnchor="end">{limit.text}</text></g>}
        {since !== undefined && <line className="since" x1={x(since)} x2={x(since)} y1={T} y2={height - B} />}
        {events.filter((e) => e.kind === 'alarm').map((e) => <line key={e.id} className="alarm-line" x1={x(e.step)} x2={x(e.step)} y1={T} y2={height - B} />)}
        {[...series].reverse().map((s) => <path key={s.key} className={`line m-${s.key}`} d={path(s.values)} />)}
        {events.filter((e) => e.kind === 'alarm').map((e) => <path key={e.id} className="flag" d={`M${x(e.step)} ${T}h9l-3 4 3 4h-9z`}><title>{`Alarm: ${e.text}`}</title></path>)}
        {spot !== null && <g><line className="cursor" x1={x(spot)} x2={x(spot)} y1={T} y2={height - B} />{series.map((s) => s.values[spot] !== null && s.values[spot] !== undefined && <circle key={s.key} className={`dot m-${s.key}`} cx={x(spot)} cy={y(s.values[spot]!)} r={4.5} />)}</g>}
      </svg>
      {hover !== null && seen.length > 0 && <div className={`tip ${x(hover) > w * 0.6 ? 'left' : ''}`} style={{ left: x(hover), top: T + 12 }}><strong>{place(hover)}</strong>{seen.sort((a, b) => b.v! - a.v!).map(({ s, v }) => <span key={s.key}><Key way={s.key}>{s.name}</Key><em>{format(v!)}</em></span>)}</div>}
    </div>
  )
}

export const Key = ({ way, children }: { way: string; children?: ReactNode }) => <span className={`key m-${way}`}><i />{children ?? WAY[way as Way]}</span>

/** A small line without axes, for lists. */
export function Spark({ line, flat, part = 1 }: { line: number[]; flat?: number[]; part?: number }) {
  if (line.length < 2) return <span className="spark none" />
  const all = [...line, ...(flat ?? [])], lo = Math.min(...all), hi = Math.max(...all, lo + 0.02), p = (v: number[]) => v.map((q, i) => `${i ? 'L' : 'M'}${((i / (v.length - 1)) * 200 * part).toFixed(1)} ${(38 - ((q - lo) / (hi - lo)) * 34).toFixed(1)}`).join('')
  return <svg className="spark" viewBox="0 0 200 42" preserveAspectRatio="none" aria-hidden="true">{flat && <path className="line m-frozen" d={p(flat)} />}<path className="line m-watch" d={p(line)} /></svg>
}

/** Every column over time. The darker a cell, the further the values are from those the model learned from. */
export function Heat({ columns, cells, steps, at, pick, onPick, onLook, place }: { columns: string[]; cells: Record<string, number>[]; steps: number; at: number; pick: string; onPick: (c: string) => void; onLook: (s: number) => void; place: (s: number) => string }) {
  const most = Math.max(steps, cells.length), group = Math.max(1, Math.ceil(most / 90)), n = Math.ceil(most / group)
  const [spot, setSpot] = useState<{ c: string; i: number } | null>(null)
  const value = (c: string, i: number) => { const part = cells.slice(i * group, (i + 1) * group); return part.length ? Math.max(...part.map((g) => g[c] ?? 0)) : null }
  return (
    <div className="heat" onPointerLeave={() => setSpot(null)}>
      {columns.map((c) => <div key={c} className={`heat-row ${pick === c ? 'on' : ''}`}><button type="button" aria-pressed={pick === c} title={c} onClick={() => onPick(c)}>{c.replaceAll('_', ' ')}</button>
        <div className="heat-cells" style={{ gridTemplateColumns: `repeat(${n}, 1fr)` }}>{Array.from({ length: n }, (_, i) => { const v = value(c, i); return <i key={i} className={v === null ? 'later' : Math.floor(at / group) === i ? 'here' : ''} style={v === null ? undefined : { ['--h' as string]: Math.min(1, v) }} onPointerEnter={() => setSpot({ c, i })} onClick={() => { if (v !== null) { onPick(c); onLook(Math.min(cells.length - 1, i * group)) } }} /> })}</div></div>)}
      <p className="heat-note" aria-live="off">{spot && value(spot.c, spot.i) !== null ? <><b>{spot.c.replaceAll('_', ' ')}</b>, {place(spot.i * group)}: gap {value(spot.c, spot.i)!.toFixed(2)}</> : <span className="heat-key">Same as learned<i />No overlap</span>}</p>
    </div>
  )
}

export function Bars({ rows, most = 1, format = (v: number) => pct(v, 1) }: { rows: { key: string; name: ReactNode; value: number; low?: number; high?: number; note?: string }[]; most?: number; format?: (v: number) => string }) {
  return <ul className="bars">{rows.map((r) => <li key={r.key}><span>{r.name}</span><div><i className={`m-${r.key}`} style={{ width: `${Math.min(100, (r.value / most) * 100)}%` }} />{r.low !== undefined && <s style={{ left: `${(r.low / most) * 100}%`, width: `${((r.high! - r.low) / most) * 100}%` }} />}</div><b>{format(r.value)}</b>{r.note && <small>{r.note}</small>}</li>)}</ul>
}
