import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, num, pct, type Dataset, type Sample, type Setup } from '../api'
import { useSession } from '../session'
import SetupFields, { complete } from '../parts/SetupFields'
import { Card, Drop } from '../parts/ui'

const TASKS = { binary: 'Two outcomes', classes: 'Several outcomes', number: 'A number. The model predicts if it is above the middle of the first rows' }

export default function NewStream() {
  const { refresh } = useSession(), go = useNavigate(), [query] = useSearchParams(), asked = useRef(''), [samples, setSamples] = useState<Sample[]>([]), [d, setD] = useState<Dataset | null>(null), [busy, setBusy] = useState(''), [error, setError] = useState('')
  const [name, setName] = useState(''), [v, setV] = useState<Setup | null>(null)
  const open = useCallback(async (work: () => Promise<Dataset>, what: string, title: string) => {
    setBusy(what); setError('')
    try { const x = await work(); setD(x); setName(title); setV({ ...x.setup, target: x.suggested.target ?? '', order: x.suggested.order, leave: [], family: 'trees', score: 'right', detector: 'adwin', level: 'normal', delay: 0 }) } catch (e) { setError((e as Error).message) } finally { setBusy('') }
  }, [])
  const sample = useCallback((s: Sample) => open(() => api.sample(s.id), `Opening ${s.title.toLowerCase()}`, s.title), [open])
  useEffect(() => { api.samples().then((all) => { setSamples(all); const s = all.find((x) => x.id === query.get('sample')); if (s && asked.current !== s.id) { asked.current = s.id; sample(s) } }, () => undefined) }, [query, sample])
  if (!d || !v) return (
    <>{error && <p className="alert" role="alert">{error}</p>}<div className="two"><Card title="Your table" text="One row for each thing that happened, in order of time, and one column with its outcome."><Drop busy={busy} text="CSV, Excel or Parquet, up to 100 MB" onFile={(f) => open(() => api.upload(f), `Reading ${f.name}`, f.name.replace(/\.[^.]+$/, '').replaceAll(/[_-]+/g, ' '))} /><p className="muted">At least 300 rows. The file stays on this computer.</p></Card><Card title="Examples"><ul className="examples">{samples.map((s) => <li key={s.id}><button type="button" disabled={!!busy} onClick={() => sample(s)}><span><strong>{s.about}</strong><small>{s.text} {num(s.rows)} rows. {s.source}.</small></span><ArrowRight size={18} /></button></li>)}</ul></Card></div></>
  )
  const set = (x: Partial<Setup>) => setV({ ...v, ...x }), col = d.columns.find((c) => c.name === v.target), inputs = d.columns.filter((c) => c.name !== v.target && c.name !== v.order)
  const start = async () => { setBusy('Training the first models'); setError(''); try { const r = await api.create({ ...v, dataset_id: d.id, name: name.trim() || d.name }); refresh(); go(`/streams/${r.id}`) } catch (e) { setError((e as Error).message); setBusy(''); window.scrollTo({ top: 0, behavior: 'smooth' }) } }
  return (
    <>{error && <p className="alert" role="alert">{error}</p>}<div className="toolbar"><p className="file-line"><strong>{d.name}</strong>{num(d.rows)} rows, {num(d.columns.length)} columns</p><button type="button" className="btn" onClick={() => setD(null)}><ArrowLeft size={17} />Other file</button></div>
      <div className="main-side"><div className="stack"><Card title="What happens, and when?"><div className="fields"><label className="field"><span>Predict</span><select value={v.target} onChange={(e) => set({ target: e.target.value, order: v.order === e.target.value ? null : v.order })}><option value="" disabled>Choose a column</option>{d.columns.filter((c) => c.task).map((c) => <option key={c.name}>{c.name}</option>)}</select>{col?.task && <small>{TASKS[col.task]}{col.values.length > 0 && `. ${col.values.slice(0, 4).map((x) => `${x.value} ${pct(x.share)}`).join(', ')}`}</small>}</label>
        <label className="field"><span>Order of the rows</span><select value={v.order ?? ''} onChange={(e) => set({ order: e.target.value || null })}><option value="">As they are in the file</option>{d.columns.filter((c) => c.kind !== 'text' && c.name !== v.target).map((c) => <option key={c.name}>{c.name}</option>)}</select><small>{v.order ? 'Sorted by this column. It is not used for predictions.' : 'The first row must be the oldest.'}</small></label></div></Card>
        <Card title="Inputs" text="Switch off what is not known at the moment of the prediction."><div className="chips">{inputs.slice(0, 120).map((c) => { const on = !v.leave.includes(c.name); return <button key={c.name} type="button" aria-pressed={on} onClick={() => set({ leave: on ? [...v.leave, c.name] : v.leave.filter((x) => x !== c.name) })}>{c.name}</button> })}</div>{inputs.length > 120 && <p className="muted">and {num(inputs.length - 120)} more</p>}</Card>
        <SetupFields v={v} set={set} rows={d.rows} />
        <Card title="First rows" className="flush"><div className="table-box"><table className="list tight"><thead><tr>{d.columns.slice(0, 40).map((c) => <th key={c.name} scope="col">{c.name}</th>)}</tr></thead><tbody>{d.preview.map((r, i) => <tr key={i}>{r.slice(0, 40).map((x, j) => <td key={j}>{x ?? ''}</td>)}</tr>)}</tbody></table></div></Card></div>
        <Card title="Stream" className="sticky"><label className="field"><span>Name</span><input value={name} maxLength={120} onChange={(e) => setName(e.target.value)} /></label><ol className="steps"><li>Four models learn from the first {num(v.start || 0)} rows.</li><li>Every batch is predicted first. Then the answers arrive.</li><li>When the alarm rings, a new model must beat the old one before it takes over.</li></ol><button type="button" className="btn main big" disabled={!!busy || !complete(v) || !inputs.some((c) => !v.leave.includes(c.name))} onClick={start}>{busy || 'Create the stream'}{!busy && <ArrowRight size={18} />}</button></Card></div></>
  )
}
