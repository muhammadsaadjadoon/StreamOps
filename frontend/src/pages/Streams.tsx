import { useState } from 'react'
import { Pencil, Search, Trash2, Waves } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { WAYS, WAY, ago, api, pct, type Stream } from '../api'
import { useSession } from '../session'
import { Key } from '../parts/charts'
import { Card, Dialog, Empty } from '../parts/ui'

export default function Streams() {
  const { streams, refresh, toast } = useSession(), go = useNavigate(), [q, setQ] = useState(''), [name, setName] = useState<Stream | null>(null), [text, setText] = useState(''), [gone, setGone] = useState<Stream | null>(null)
  const found = streams.filter((s) => `${s.name} ${s.file} ${s.target}`.toLowerCase().includes(q.toLowerCase()))
  const run = async (work: () => Promise<unknown>, ok: string) => { try { await work(); toast(ok); refresh() } catch (e) { toast((e as Error).message, true) } }
  if (!streams.length) return <Card><Empty icon={<Waves size={28} />} title="No streams yet" text="A stream plays a table as if it happened now."><Link to="/new" className="btn main">New stream</Link></Empty></Card>
  return (
    <>
      <div className="toolbar"><label className="find-in"><Search size={18} /><input value={q} placeholder="Find a stream" aria-label="Find a stream" onChange={(e) => setQ(e.target.value)} /></label></div>
      <Card className="flush"><div className="table-box"><table className="list"><thead><tr><th scope="col">Stream</th><th scope="col">Progress</th>{WAYS.map((w) => <th key={w} scope="col" className="r"><Key way={w}>{WAY[w]}</Key></th>)}<th scope="col" className="r">Alarms</th><th scope="col">Created</th><th /></tr></thead>
        <tbody>{found.map((s) => { const v = s.summary?.values, top = v ? Math.max(...WAYS.map((w) => v[w])) : 0; return <tr key={s.id} className="go" onClick={() => go(`/streams/${s.id}`)}><th scope="row"><Link to={`/streams/${s.id}`} onClick={(e) => e.stopPropagation()}>{s.name}</Link><small>predicts {s.target}</small></th><td><span className="nowrap"><i className={`lamp ${s.status}`} />{s.status === 'done' ? 'Finished' : s.status === 'failed' ? 'Problem' : pct((s.summary?.at ?? 0) / (s.summary?.steps ?? 1))}</span></td>{WAYS.map((w) => <td key={w} className={`r ${v && v[w] === top ? 'strong' : ''}`}>{v ? pct(v[w], 1) : ''}</td>)}<td className="r">{s.summary?.alarms ?? 0}</td><td className="nowrap">{ago(s.created)}</td>
          <td className="r" onClick={(e) => e.stopPropagation()}><button type="button" className="icon" aria-label={`Rename ${s.name}`} onClick={() => { setName(s); setText(s.name) }}><Pencil size={17} /></button><button type="button" className="icon" aria-label={`Delete ${s.name}`} onClick={() => setGone(s)}><Trash2 size={17} /></button></td></tr> })}{!found.length && <tr><td colSpan={9}>Nothing matches “{q}”.</td></tr>}</tbody></table></div><p className="foot">Share of right answers so far. The best of each stream is bold.</p></Card>
      {name && <Dialog title="Rename stream" onClose={() => setName(null)}><form onSubmit={(e) => { e.preventDefault(); run(() => api.rename(name.id, text), 'Renamed.'); setName(null) }}><label className="field"><span>Name</span><input value={text} required maxLength={120} onChange={(e) => setText(e.target.value)} /></label><div><button className="btn main">Save name</button></div></form></Dialog>}
      {gone && <Dialog title={`Delete ${gone.name}?`} onClose={() => setGone(null)}><p>Its models, alarms and predictions are deleted. This cannot be undone.</p><div className="row"><button type="button" className="btn danger" onClick={() => { run(() => api.drop(gone.id), 'Deleted.'); setGone(null) }}>Delete stream</button><button type="button" className="btn" onClick={() => setGone(null)}>Keep it</button></div></Dialog>}
    </>
  )
}
