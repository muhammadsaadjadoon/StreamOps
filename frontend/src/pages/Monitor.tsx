import { useState } from 'react'
import { FileText } from 'lucide-react'
import { Link } from 'react-router-dom'
import { DETECTORS, WAY, WAYS, gap, num, pct, type Way } from '../api'
import { useDesk } from '../session'
import { Key, Lines } from '../parts/charts'
import Feed from '../parts/Feed'
import { Card } from '../parts/ui'

/** The newest batch up to ``at`` whose answers are known. */
export const known = <T extends { roll: unknown }>(h: T[], at: number) => { for (let i = at; i >= 0; i--) if (h[i]?.roll) return i; return -1 }

export default function Monitor() {
  const { s, live, history, at, look, place } = useDesk(), [off, setOff] = useState<Way[]>([]), i = known(history, at), now = history[at], roll = i >= 0 ? history[i].roll! : null
  const version = live.versions.find((v) => v.version === now?.version) ?? live.versions[0], before = live.events.filter((e) => e.step <= at), heat = i >= 0 ? history[i].heat : null
  const head = !live.at ? 'Press play. The rows start to arrive.' : !roll ? 'Waiting for the first answers' : roll.watch - roll.frozen > 0.02 ? `${num((roll.watch - roll.frozen) * 100)} more of 100 are right than without any care` : roll.watch - roll.frozen < -0.02 ? 'Right now, the old model would be better' : 'The first model is still good enough'
  return (
    <>
      <div className="toolbar"><div><p className="huge">{head}</p><p className="muted">{live.at ? `Predicting “${s.target}”. The lines show the last ${num(s.span * s.setup.batch)} rows or so.${live.touched ? ' You changed this run by hand.' : ''}` : `${num(s.setup.start)} rows are learned. ${num(s.rows - s.setup.start)} more are waiting. Choose a speed below.`}</p></div><Link className="btn" to={`/streams/${s.id}/report`}><FileText size={17} />Report</Link></div>
      <div className="gauges"><div className="tile"><small>{s.setup.score === 'fair' ? 'Right, each class the same' : 'Right lately'}</small><strong className="m-watch">{roll ? pct(roll.watch, 1) : 'None yet'}</strong><p>{roll ? `${WAY.frozen}: ${pct(roll.frozen, 1)}` : 'Comes with the first answers'}</p></div>
        <div className="tile"><small>Alarm level</small><strong>{heat === null ? 'Quiet' : heat >= 1 ? 'Alarm' : pct(Math.max(0, heat))}</strong><div className="meter" role="img" aria-label={`Alarm level ${pct(Math.max(0, heat ?? 0))}`}><i className={(heat ?? 0) > 0.75 ? 'hot' : ''} style={{ width: pct(Math.min(1, Math.max(0, heat ?? 0))) }} /></div></div>
        <div className="tile"><small>Model in use</small><strong>Version {version.version}</strong><p>{version.version === 1 ? `Trained on the first ${num(version.to)} rows` : `Trained on ${num(version.to - version.from)} rows`}</p></div>
        <div className="tile"><small>Alarms</small><strong>{before.filter((e) => e.kind === 'alarm').length}</strong><p>{live.open && at === history.length - 1 ? 'One is still open' : `${num(before.filter((e) => e.kind === 'alarm' && e.result === 'replaced').length)} led to a new model`}</p></div></div>
      <div className="main-side"><div className="stack"><Card title="Right answers" aside={<div className="toggles" role="group" aria-label="Lines">{WAYS.map((w) => <button key={w} type="button" aria-pressed={!off.includes(w)} onClick={() => setOff(off.includes(w) ? off.filter((x) => x !== w) : [...off, w])}><Key way={w} />{roll && <b>{pct(roll[w])}</b>}</button>)}</div>}><Lines name="Share of right answers over time, for four ways to keep a model alive" series={WAYS.filter((w) => !off.includes(w)).map((w) => ({ key: w, name: WAY[w], values: history.map((h) => h.roll?.[w] ?? null) }))} steps={live.steps} at={history.length ? at : undefined} onLook={look} events={live.events} faults={live.faults} place={place} height={340} /></Card>
        <Card title="Alarm level" text={`${DETECTORS[s.setup.detector][0]}. At 100% the alarm rings and a new model is trained.`}><Lines name="Level of the detector over time" series={[{ key: 'heat', name: 'Alarm level', values: history.map((h) => (h.heat === null ? null : Math.max(0, h.heat))) }]} steps={live.steps} at={history.length ? at : undefined} onLook={look} place={place} height={170} low={0} high={1.2} limit={{ value: 1, text: 'Alarm' }} /></Card></div>
        <div className="stack"><Card title={at === history.length - 1 || !history.length ? 'What happened' : `Up to ${place(at)}`} className="tall">{before.length ? <Feed events={[...before].reverse().slice(0, 30)} /> : <p className="muted">Alarms and new versions appear here.</p>}</Card>
          {roll && <Card title="This batch"><dl className="facts"><div><dt>Rows</dt><dd>{num(now.rows[0] + 1)} to {num(now.rows[1])}</dd></div><div><dt>Right, {WAY.watch.toLowerCase()}</dt><dd>{now.score ? pct(s.classes.reduce((n, _, k) => n + now.score!.watch[k * (s.classes.length + 1)], 0) / (now.rows[1] - now.rows[0]), 1) : 'Answers are on the way'}</dd></div><div><dt>Against never updated</dt><dd>{gap(roll.watch - roll.frozen)} points</dd></div><div><dt>Time for one prediction</dt><dd>{num(now.ms / 1000, 2)} ms</dd></div>{s.classes.map((c, k) => <div key={c}><dt>Truth: {c}</dt><dd>{pct(now.share[k])}</dd></div>).slice(0, 4)}</dl></Card>}</div></div>
      {s.notes.length > 0 && <ul className="ticks muted">{s.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
    </>
  )
}
