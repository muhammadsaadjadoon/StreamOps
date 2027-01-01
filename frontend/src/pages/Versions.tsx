import { useState } from 'react'
import { RefreshCw, RotateCcw } from 'lucide-react'
import { api, gap, nice, num, pct, plural } from '../api'
import { useDesk, useSession } from '../session'
import { Card } from '../parts/ui'

const WHY = { start: 'Start', alarm: 'Alarm', more: 'More rows', again: 'Not recovered', hand: 'By you', back: 'Brought back' }
export default function Versions() {
  const { s, live, act, place } = useDesk(), { toast } = useSession(), all = live.versions, [pick, setPick] = useState<number | null>(null), v = all.find((x) => x.version === pick) ?? all[all.length - 1], old = all.find((x) => x.version === v.version - 1), now = all[all.length - 1].version
  const most = Math.max(...v.looks_at.map((x) => x.share), ...(old?.looks_at ?? []).map((x) => x.share), 0.01)
  const train = () => act(async () => { const r = await api.retrain(s.id); toast(r.replaced ? `Version ${r.version} took over.` : 'The new model was not better, so the old one stays.') })
  return (
    <>
      <div className="toolbar"><div><p className="huge">Version {now} is in use</p><p className="muted">A new model takes over only if it beats the old one on the newest rows, which neither has learned from.</p></div><button type="button" className="btn main" onClick={train}><RefreshCw size={17} />Train now</button></div>
      <div className="main-side"><Card className="flush"><div className="table-box"><table className="list"><thead><tr><th scope="col">Version</th><th scope="col">Reason</th><th scope="col">Learned from</th><th scope="col" className="r">Old model</th><th scope="col" className="r">New model</th><th scope="col">In use since</th><th scope="col" className="r">Batches</th><th /></tr></thead>
        <tbody>{[...all].reverse().map((x) => <tr key={x.version} className={`go ${x.version === v.version ? 'on' : ''}`} onClick={() => setPick(x.version)}><th scope="row"><button type="button" className="plain" aria-pressed={x.version === v.version}>{x.version}</button></th><td className="nowrap">{WHY[x.why]}</td><td className="nowrap">{num(x.from + 1)} to {num(x.to)}</td><td className="r">{x.test ? pct(x.test.old, 1) : ''}</td><td className="r">{x.test ? <b>{pct(x.test.new, 1)}</b> : ''}</td><td className="nowrap">{x.version === 1 ? 'The start' : place(x.step)}</td><td className="r">{num((x.until ?? live.at) - x.step)}</td><td className="r">{x.version !== now && x.kept && <button type="button" className="icon" title="Bring back" aria-label={`Bring back version ${x.version}`} onClick={(e) => { e.stopPropagation(); setPick(null); act(() => api.back(s.id, x.version), `Version ${x.version} is back as version ${now + 1}.`) }}><RotateCcw size={17} /></button>}</td></tr>)}</tbody></table></div><p className="foot">Both models are tested on the same newest rows. After an alarm, training is repeated when twice as many rows are there, and from time to time until the old level is back. The arrow brings an old version back.</p></Card>
        <Card title={`What version ${v.version} looks at`} text={old ? `Grey marks: version ${old.version}` : 'Share of each column in the decision'} className="sticky"><ul className="looks">{v.looks_at.map((x) => { const b = old?.looks_at.find((y) => y.name === x.name)?.share; return <li key={x.name}><span>{nice(x.name)}</span><b>{pct(x.share)}</b><div><i style={{ width: `${(x.share / most) * 100}%` }} />{b !== undefined && <s style={{ left: `${(b / most) * 100}%` }} />}</div>{b !== undefined && Math.abs(x.share - b) > 0.08 && <small>{gap(x.share - b, 0)} points</small>}</li> })}</ul><p className="muted">{s.setup.family === 'trees' ? 'How much each column helps the trees to divide the rows.' : 'Size of the weights, all numbers on one scale.'} {all.length === 1 ? 'More versions appear after alarms.' : `${plural(all.length, 'version')} so far.`}</p></Card></div>
    </>
  )
}
