import { useEffect, useState } from 'react'
import { ArrowRight, Pause, Play, TriangleAlert } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { WAY, ago, api, low, num, pct, plural, type Notice, type Sample, type Stream } from '../api'
import { useSession } from '../session'
import { Spark } from '../parts/charts'
import { Card } from '../parts/ui'

const STATE: Record<Stream['status'], string> = { playing: 'Playing', paused: 'Paused', done: 'Finished', failed: 'Stopped by a problem' }

export function Lane({ s }: { s: Stream }) {
  const { toast, refresh } = useSession(), m = s.summary, run = async () => { try { await (s.status === 'playing' ? api.pause(s.id) : api.play(s.id, 'normal')); refresh() } catch (e) { toast((e as Error).message, true) } }
  return (
    <li className="lane"><button type="button" className="round" disabled={s.status === 'done' || s.status === 'failed'} aria-label={s.status === 'playing' ? `Pause ${s.name}` : `Play ${s.name}`} onClick={run}>{s.status === 'playing' ? <Pause size={18} fill="currentColor" /> : <Play size={18} fill="currentColor" />}</button>
      <Link to={`/streams/${s.id}`} className="lane-main"><span className="lane-name"><strong>{s.name}</strong><small><i className={`lamp ${s.status}`} />{STATE[s.status]}{m && s.status !== 'done' ? `, ${pct(m.at / m.steps)}` : ''}</small></span><Spark line={m?.line ?? []} flat={m?.flat} part={m ? m.at / m.steps : 1} />
        <dl><div><dt>Right lately</dt><dd>{m?.now == null ? 'No result yet' : pct(m.now, 1)}</dd></div><div><dt>Alarms</dt><dd>{m?.alarms ?? 0}</dd></div><div><dt>Versions</dt><dd>{m?.versions ?? 1}</dd></div></dl></Link></li>
  )
}

export default function Home() {
  const { streams } = useSession(), go = useNavigate(), [alarms, setAlarms] = useState<Notice[]>([]), [samples, setSamples] = useState<Sample[]>([])
  const count = streams.reduce((n, s) => n + (s.summary?.alarms ?? 0), 0)
  useEffect(() => { api.overview().then((r) => setAlarms(r.alarms), () => undefined) }, [count])
  useEffect(() => { api.samples().then(setSamples, () => undefined) }, [])
  const best = streams.filter((s) => s.status === 'done' && s.summary?.best).slice(0, 5)
  return (
    <>
      {!streams.length && <Card className="hello"><h2>Models are trained once. The world goes on.</h2><p>Play a table row by row, as if it happened now. Four copies of a model predict every batch: one is never touched, one learns a little each time, one is trained on a schedule, and one is trained when an alarm says that it got worse.</p><div className="row"><Link to="/new" className="btn main big">Use your own table<ArrowRight size={18} /></Link></div></Card>}
      {streams.length > 0 && <Card title="Your streams" aside={<Link to="/streams" className="more">All streams</Link>} className="flush"><ul className="lanes">{streams.slice(0, 5).map((s) => <Lane key={s.id} s={s} />)}</ul><p className="foot row"><span className="key m-watch"><i />Trained on an alarm</span><span className="key m-frozen"><i />Never updated</span></p></Card>}
      {streams.length > 0 && <div className="two"><Card title="Newest alarms">{alarms.length ? <ul className="feed">{alarms.map((a) => <li key={a.id}><Link to={`/streams/${a.stream_id}/alarms`}><TriangleAlert size={18} /><span><strong>{a.stream}</strong>{a.text}<small>{ago(a.created)}</small></span></Link></li>)}</ul> : <p className="muted">{count ? `${plural(count, 'alarm')} so far, all at full speed. They are listed in each stream.` : 'No alarm yet. Press play on a stream and watch.'}</p>}</Card>
        <Card title="Finished streams">{best.length ? <ul className="feed">{best.map((s) => <li key={s.id}><Link to={`/streams/${s.id}/compare`}><span><strong>{s.name}</strong>Most often right: {low(WAY[s.summary!.best!])}, {pct(s.summary!.values![s.summary!.best!], 1)}. {WAY.frozen}: {pct(s.summary!.values!.frozen, 1)}.</span></Link></li>)}</ul> : <p className="muted">When a stream is through, the winner appears here.</p>}</Card></div>}
      <section><h2 className="between">{streams.length ? 'Start another example' : 'Or start with an example'}</h2><div className="four">{samples.map((s) => <button key={s.id} type="button" className="tile starter" onClick={() => go(`/new?sample=${s.id}`)}><h3>{s.title}</h3><p>{s.about} {s.text}</p><small>{num(s.rows)} rows. {s.source}.</small><strong>Open {low(s.title)}<ArrowRight size={17} /></strong></button>)}</div></section>
    </>
  )
}
