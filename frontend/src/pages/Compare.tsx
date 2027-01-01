import { useEffect, useState } from 'react'
import { GitCompareArrows } from 'lucide-react'
import { WAY, WAYS, WAY_TEXT, api, clearly, gap, list, low, num, pct, type Compared, type Live, type Way } from '../api'
import { useDesk } from '../session'
import { Bars, Key } from '../parts/charts'
import { Card, Empty } from '../parts/ui'

/** The winner, and the cheapest way that is not clearly worse. */
export function verdict(c: Compared, live: Live) {
  const order = [...WAYS].sort((a, b) => c.ways[b].value - c.ways[a].value), best = order[0], tied = order.filter((w) => w === best || clearly(c.versus[`${best}-${w}`]) === 0), cheap = tied.filter((w) => live.cost[w].seconds < 0.8 * live.cost[best].seconds).sort((a, b) => live.cost[a].seconds - live.cost[b].seconds)[0] ?? best
  return { order, best, tied, cheap }
}
export const headline = (c: Compared, live: Live) => { const v = verdict(c, live); return v.tied.length === 1 ? `${WAY[v.best]} ${v.best === 'grow' ? 'win' : 'wins'}` : v.tied.length === 4 ? 'No way is clearly better' : `${list(v.tied.map((w, i) => (i ? low(WAY[w]) : WAY[w])))} are about equally good` }

export default function Compare() {
  const { s, live, history, act } = useDesk(), [c, setC] = useState<Compared | null>(null), part = live.status === 'playing' ? Math.floor(live.at / 8) : live.at
  useEffect(() => { let on = true; api.compare(s.id).then((r) => { if (on) setC('ways' in r ? (r as Compared) : null) }, () => undefined); return () => { on = false } }, [s.id, part])
  if (!c || history.length < 2) return <Card><Empty icon={<GitCompareArrows size={28} />} title="Not enough answers yet" text="Four ways run on the same rows. After a few batches they can be compared." /></Card>
  const v = verdict(c, live), care = c.versus[`${v.best}-frozen`], few = history.length < live.steps
  return (
    <>
      <div className="toolbar"><div><p className="huge">{headline(c, live)}</p><p className="muted">{few ? `After ${num(c.rows)} rows. ` : `All ${num(c.rows)} rows. `}{v.best === 'frozen' ? 'So far, the first model needs no care.' : clearly(care) > 0 ? `${WAY[v.best]}: ${num(care.value * 100, 1)} points more right answers than a model that nobody touches.` : `The gain over a model that nobody touches could be luck.${c.ways[v.best].late - c.ways.frozen.late > 0.03 ? ` But look at the last quarter: ${pct(c.ways[v.best].late, 1)} against ${pct(c.ways.frozen.late, 1)}.` : ''}`}{v.cheap !== v.best ? ` ${WAY[v.cheap]} could be just as good, with less computing: ${num(live.cost[v.cheap].seconds, 1)} s against ${num(live.cost[v.best].seconds, 1)} s.` : ''}</p></div></div>
      <div className="main-side"><div className="stack"><Card title={s.setup.score === 'fair' ? 'Right answers, every class counts the same' : 'Right answers in the whole stream'} text="The thin line is the 95% range."><Bars rows={v.order.map((w) => ({ key: w, name: WAY[w], ...c.ways[w] }))} /><p className="muted">Always {s.setup.score === 'fair' ? 'guessing blindly' : 'saying the most common answer'}: {pct(c.simple, 1)}.</p></Card></div>
        <Card title="Differences" text="In points, with a 95% range. Blocks of batches are redrawn, because neighbouring batches are alike."><ul className="versus">{([['watch', 'frozen'], ['watch', 'plan'], ['watch', 'grow'], ['grow', 'frozen'], ['plan', 'frozen'], ['grow', 'plan']] as [Way, Way][]).map(([a, b]) => { const x = c.versus[`${a}-${b}`], k = clearly(x); return <li key={a + b}><span>{WAY[a]} against {low(WAY[b])}</span><b>{gap(x.value)}</b><small>{gap(x.low)} to {gap(x.high)}. {k > 0 ? 'Clearly better' : k < 0 ? 'Clearly worse' : 'Could be luck'}</small></li> })}</ul></Card></div>
      <Card title="Quality and effort" className="flush"><div className="table-box"><table className="list"><thead><tr><th scope="col">Way</th><th scope="col" className="r">Right</th><th scope="col" className="r">Last quarter</th><th scope="col" className="r">Trainings</th><th scope="col" className="r">Time to learn</th>{s.classes.length <= 4 && s.classes.map((k) => <th key={k} scope="col" className="r">Finds “{k}”</th>)}<th /></tr></thead><tbody>{WAYS.map((w) => <tr key={w}><th scope="row"><Key way={w} /><small>{WAY_TEXT[w]}</small></th><td className="r strong">{pct(c.ways[w].value, 1)}</td><td className="r">{pct(c.ways[w].late, 1)}</td><td className="r">{num(live.cost[w].trained)}</td><td className="r">{num(live.cost[w].seconds, 1)} s</td>{s.classes.length <= 4 && s.classes.map((k, i) => <td key={k} className="r">{pct(c.ways[w].classes[i])}</td>)}<td className="r">{live.serving === w ? <span className="tag good">Answers the API</span> : <button type="button" className="btn slim" onClick={() => act(() => api.serve(s.id, w), `${WAY[w]} answers the API now.`)}>Use for the API</button>}</td></tr>)}</tbody></table></div><p className="foot">Trainings of “On an alarm” include tries that were not better and were thrown away. Most common answer in the last quarter: {pct(c.simple_late, 1)}.</p></Card>
    </>
  )
}
