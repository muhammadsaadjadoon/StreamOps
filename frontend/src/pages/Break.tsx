import { useState } from 'react'
import { Wrench, Zap } from 'lucide-react'
import { api, nice, num, plural, type Fault } from '../api'
import { useDesk } from '../session'
import { WAY } from '../api'
import { Lines } from '../parts/charts'
import { Card } from '../parts/ui'

const KINDS: [Fault['kind'], string, string][] = [['shift', 'A sensor is wrong', 'One number is too high or too low in every new row.'], ['empty', 'A column is missing', 'Another team changed a file, and the column arrives empty.'], ['turn', 'The rule turns round', 'The answers swap places. The inputs look the same as before.']]
export default function Break() {
  const { s, live, history, at, look, act, place } = useDesk(), numbers = s.columns.filter((c) => c.kind === 'number'), [kind, setKind] = useState<Fault['kind']>('turn'), top = live.versions[live.versions.length - 1].looks_at.map((x) => x.name)
  const fit = (k: Fault['kind']) => top.find((n) => k === 'empty' || numbers.some((c) => c.name === n)) ?? s.columns[0].name, [column, setColumn] = useState(() => fit('shift')), [size, setSize] = useState(3), [length, setLength] = useState(30), over = live.at >= live.steps, now = live.faults.filter((f) => f.from <= live.at && live.at < f.until)
  const text = (f: Fault) => (f.kind === 'turn' ? 'The rule is turned round' : f.kind === 'empty' ? `${nice(f.column!)} is empty` : `${nice(f.column!)} is ${f.by! > 0 ? 'too high' : 'too low'}`)
  return (
    <>
      <div className="toolbar"><div><p className="huge">{now.length ? 'The stream is broken' : 'Would anybody notice?'}</p><p className="muted">{now.length ? `${now.map(text).join(', ')}. Press play and watch the alarm level.` : over ? 'The stream is through. Start it again to break it.' : 'Break the coming rows on purpose. Only this run changes, your file stays as it is.'}</p></div>{now.length > 0 && <button type="button" className="btn main" onClick={() => act(() => api.mend(s.id), 'Repaired.')}><Wrench size={17} />Repair it</button>}</div>
      <div className="main-side"><Card title="What goes wrong?"><div className="options three">{KINDS.map(([k, t, d]) => <label key={k}><input type="radio" name="kind" checked={kind === k} onChange={() => { setKind(k); if (k !== 'turn') setColumn(fit(k)) }} /><span><strong>{t}</strong><small>{d}</small></span></label>)}</div>
        <div className="fields">{kind !== 'turn' && <label className="field"><span>Column</span><select value={column} onChange={(e) => setColumn(e.target.value)}>{(kind === 'shift' ? numbers : s.columns).map((c) => <option key={c.name} value={c.name}>{nice(c.name)}{top[0] === c.name ? ' (most important)' : ''}</option>)}</select></label>}
          {kind === 'shift' && <label className="slider"><span>Error<b>{size > 0 ? '+' : '−'}{num(Math.abs(size), 1)} usual spreads</b></span><input type="range" min={-5} max={5} step={0.5} value={size} style={{ ['--v' as string]: `${(size + 5) * 10}%` }} onChange={(e) => setSize(Number(e.target.value) || 0.5)} /></label>}
          <label className="slider"><span>How long?<b>{plural(length, 'batch', 'batches')}</b></span><input type="range" min={5} max={100} step={5} value={length} style={{ ['--v' as string]: `${((length - 5) / 95) * 100}%` }} onChange={(e) => setLength(Number(e.target.value))} /></label></div>
        <button type="button" className="btn main big" disabled={over || (kind === 'shift' && !numbers.length)} onClick={() => act(() => api.fault(s.id, { kind, column: kind === 'turn' ? null : column, size, length }), 'Broken. Press play.')}><Zap size={18} />Break the next batches</button></Card>
        <Card title="What you can learn"><dl className="how"><dt>The rule turns round</dt><dd>Only a detector that reads mistakes can find it. Watching the inputs is blind here.</dd><dt>A column is missing</dt><dd>It shows at once on the page Columns. The harm depends on how much the model needs it.</dd><dt>After the repair</dt><dd>A model that was trained on broken rows must be replaced again. Or bring back an older version.</dd></dl></Card></div>
      {history.length > 0 && <Card title="Right answers" aside={<div className="row"><span className="key m-watch"><i />{WAY.watch}</span><span className="key m-frozen"><i />{WAY.frozen}</span>{live.faults.length > 0 && <span className="key patch-key"><i />Broken by you</span>}</div>}><Lines name="Right answers over time" series={(['watch', 'frozen'] as const).map((w) => ({ key: w, name: WAY[w], values: history.map((h) => h.roll?.[w] ?? null) }))} steps={live.steps} at={at} onLook={look} place={place} events={live.events} faults={live.faults} height={250} /></Card>}
    </>
  )
}
