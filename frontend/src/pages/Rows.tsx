import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, Download, Table2 } from 'lucide-react'
import { WAY, api, nice, num, show, type Row, type Way } from '../api'
import { useDesk } from '../session'
import { Card, Empty, Seg } from '../parts/ui'

export default function Rows() {
  const { s, live } = useDesk(), [f, setF] = useState<'all' | 'wrong'>('all'), [skip, setSkip] = useState(0), [r, setR] = useState<{ total: number; serving: Way; rows: Row[] } | null>(null), [open, setOpen] = useState<number | null>(null), pace = live.status === 'playing' ? Math.floor(live.at / 4) : live.at
  useEffect(() => { let on = true; api.rows(s.id, f, skip).then((x) => { if (on) setR(x) }, () => undefined); return () => { on = false } }, [s.id, f, skip, pace, live.serving])
  if (!live.at) return <Card><Empty icon={<Table2 size={28} />} title="No predictions yet" text="Press play. The newest predictions appear here." /></Card>
  const cols = s.columns.slice(0, 5)
  return (
    <>
      <div className="toolbar"><div className="row"><Seg name="Rows" value={f} options={[['all', 'All rows'], ['wrong', 'Only mistakes']]} onPick={(v) => { setF(v); setSkip(0) }} /><span className="muted">{r ? `${num(r.total)} rows, newest first. Predicted by: ${WAY[r.serving].toLowerCase()}` : 'Loading'}</span></div><div className="row"><a className="btn" href={`/api/streams/${s.id}/predictions.csv`}><Download size={17} />All predictions</a><a className="btn" href={`/api/streams/${s.id}/log.csv`}><Download size={17} />Log</a></div></div>
      <Card className="flush"><div className="table-box"><table className="list tight"><thead><tr><th scope="col" className="r">Row</th>{s.when && <th scope="col">Time</th>}<th scope="col">Prediction</th><th scope="col">Truth</th>{cols.map((c) => <th key={c.name} scope="col" className={c.kind === 'number' ? 'r' : ''}>{nice(c.name)}</th>)}</tr></thead>
        <tbody>{r?.rows.map((q) => { const g = q.guess[r.serving], bad = q.truth !== null && q.truth !== g; return [<tr key={q.row} className={`go ${open === q.row ? 'on' : ''}`} onClick={() => setOpen(open === q.row ? null : q.row)}><td className="r"><button type="button" className="plain" aria-expanded={open === q.row}>{num(q.row)}</button></td>{s.when && <td>{q.when ?? 'From the API'}</td>}<td className="strong">{g}</td><td>{q.truth === null ? <span className="muted">On the way</span> : <span className={bad ? 'tag' : 'tag good'}>{q.truth}</span>}</td>{cols.map((c) => <td key={c.name} className={c.kind === 'number' ? 'r' : ''}>{show(q.values[c.name])}</td>)}</tr>,
          open === q.row && <tr key={`${q.row}more`} className="on"><td colSpan={9}><div className="all-values"><dl className="facts">{(Object.keys(WAY) as Way[]).map((w) => <div key={w}><dt>{WAY[w]}</dt><dd>{q.guess[w]}</dd></div>)}</dl><dl className="facts cols">{s.columns.map((c) => <div key={c.name}><dt>{nice(c.name)}</dt><dd>{show(q.values[c.name]) || 'empty'}</dd></div>)}</dl></div></td></tr>] })}{r && !r.rows.length && <tr><td colSpan={9}>No mistakes so far.</td></tr>}</tbody></table></div>
        <div className="pager"><button type="button" className="btn" disabled={!skip} onClick={() => setSkip(Math.max(0, skip - 15))}><ChevronLeft size={17} />Newer</button><span>{r && r.total > 0 ? `${num(skip + 1)} to ${num(Math.min(r.total, skip + 15))} of ${num(r.total)}` : ''}</span><button type="button" className="btn" disabled={!r || skip + 15 >= r.total} onClick={() => setSkip(skip + 15)}>Older<ChevronRight size={17} /></button></div></Card>
      {live.faults.length > 0 && <p className="muted">While the stream is broken by hand, the models see changed values. This table shows the values from the file.</p>}
    </>
  )
}
