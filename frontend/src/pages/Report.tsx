import { useEffect, useState } from 'react'
import { ArrowLeft, Printer } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { DETECTORS, FAMILY, LEVEL, WAY, WAYS, api, clearly, day, gap, low, num, pct, type Compared, type Way } from '../api'
import { Bars, Key, Lines } from '../parts/charts'
import { Loading } from '../parts/ui'
import { headline } from './Compare'
import { useLive } from './Stream'

export default function Report() {
  const { id = '' } = useParams(), { s, live, history, error } = useLive(id), [c, setC] = useState<Compared | null>(null)
  useEffect(() => { api.compare(id).then((r) => setC('ways' in r ? (r as Compared) : null), () => undefined) }, [id, live?.at])
  useEffect(() => { if (s) document.title = `Report: ${s.name} | StreamOps` }, [s])
  if (error) return <main className="report"><p className="alert" role="alert">{error}</p></main>
  if (!s || !live) return <main className="report"><Loading /></main>
  const place = (i: number) => s.when?.[i] ?? `Row ${num(s.setup.start + i * s.setup.batch + 1)}`, alarms = live.events.filter((e) => e.kind === 'alarm')
  return (
    <main className="report"><div className="report-bar"><Link className="btn" to={`/streams/${id}`}><ArrowLeft size={17} />Back</Link><button type="button" className="btn main" onClick={() => window.print()}><Printer size={17} />Print or save as PDF</button></div>
      <article><header><span className="brand"><img src="/logo.svg" width={30} height={30} alt="" /><span>StreamOps</span></span><span>{day(new Date().toISOString())}</span></header><h1>{s.name}</h1><p className="lead">{c ? `${headline(c, live)}.` : 'This stream has no results yet.'}{live.at < live.steps ? ` The stream is not through: ${num(live.at)} of ${num(live.steps)} batches.` : ''}{live.touched ? ' This run was changed by hand.' : ''}</p>
        <section><h2>Setup</h2><p>{num(s.rows)} rows from {s.file}, predicting “{s.target}”. {FAMILY[s.setup.family]}, trained on the first {num(s.setup.start)} rows, then batches of {num(s.setup.batch)}. Alarm: {DETECTORS[s.setup.detector][0]}, {low(LEVEL[s.setup.level])}. {s.setup.delay ? `Answers arrive ${s.setup.delay} batches late.` : 'Answers arrive before the next batch.'} Planned training every {num(s.setup.every)} batches, memory {num(s.setup.window)} rows. Every row is predicted before its answer is used.</p></section>
        {history.length > 1 && <section><h2>Right answers over time</h2><Lines name="Right answers over time" series={WAYS.map((w) => ({ key: w, name: WAY[w], values: history.map((h) => h.roll?.[w] ?? null) }))} steps={live.steps} place={place} events={live.events} faults={live.faults} height={270} /><p className="row">{WAYS.map((w) => <Key key={w} way={w} />)}</p></section>}
        {c && <section><h2>{s.setup.score === 'fair' ? 'Result, every class counts the same' : 'Result'}</h2><Bars rows={WAYS.map((w) => ({ key: w, name: WAY[w], ...c.ways[w] }))} /><table className="list"><thead><tr><th scope="col">Way</th><th scope="col" className="r">Right, 95% range</th><th scope="col" className="r">Last quarter</th><th scope="col" className="r">Trainings</th><th scope="col" className="r">Seconds</th></tr></thead><tbody>{WAYS.map((w) => <tr key={w}><th scope="row">{WAY[w]}</th><td className="r">{pct(c.ways[w].value, 1)} ({pct(c.ways[w].low, 1)} to {pct(c.ways[w].high, 1)})</td><td className="r">{pct(c.ways[w].late, 1)}</td><td className="r">{num(live.cost[w].trained)}</td><td className="r">{num(live.cost[w].seconds, 1)}</td></tr>)}</tbody></table><p>Most common answer alone: {pct(c.simple, 1)}. {(['frozen', 'plan', 'grow'] as Way[]).map((w) => { const x = c.versus[`watch-${w}`], k = clearly(x); return `${WAY.watch} against ${low(WAY[w])}: ${gap(x.value)} points (${k > 0 ? 'clearly better' : k < 0 ? 'clearly worse' : 'could be luck'}).` }).join(' ')}</p></section>}
        <section><h2>Alarms</h2>{alarms.length ? <table className="list"><thead><tr><th scope="col">When</th><th scope="col" className="r">Wrong before</th><th scope="col" className="r">Wrong after</th><th scope="col">Moved most</th><th scope="col">Result</th></tr></thead><tbody>{alarms.slice(-25).map((e) => <tr key={e.id}><td>{place(e.step)}</td><td className="r">{e.before != null ? pct(e.before) : ''}</td><td className="r">{e.after != null ? pct(e.after) : ''}</td><td>{e.inputs?.[0] ? `${e.inputs[0].name} (${num(e.inputs[0].gap * 100)})` : ''}</td><td>{e.result === 'replaced' ? 'New version' : e.result === 'kept' ? 'Old one stayed' : 'Open'}</td></tr>)}</tbody></table> : <p>There was no alarm.</p>}{alarms.length > 25 && <p>The newest 25 of {num(alarms.length)}.</p>}</section>
        {s.notes.length > 0 && <section><h2>Notes</h2><ul className="ticks">{s.notes.map((n) => <li key={n}>{n}</li>)}</ul></section>}</article></main>
  )
}
