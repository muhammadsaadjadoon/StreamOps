import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, nice, type Setup } from '../api'
import { useDesk, useSession } from '../session'
import SetupFields, { complete } from '../parts/SetupFields'
import { Card, Dialog } from '../parts/ui'

export default function Settings() {
  const { s, act, reload } = useDesk(), { refresh, toast } = useSession(), go = useNavigate(), [v, setV] = useState<Setup>(s.setup), [busy, setBusy] = useState(false), [gone, setGone] = useState(false), same = JSON.stringify(v) === JSON.stringify(s.setup)
  const run = async (work: () => Promise<unknown>) => { setBusy(true); try { await work() } catch (e) { toast((e as Error).message, true) } setBusy(false) }
  const again = () => run(async () => { await api.restart(s.id, v); toast('Ready at the first row, with the new settings.'); refresh(); reload(); go(`/streams/${s.id}`) })
  const copy = () => run(async () => { const r = await api.copy(s.id, v); toast('A second stream is ready.'); refresh(); go(`/streams/${r.id}`) })
  return (
    <div className="main-side"><div className="stack"><SetupFields v={v} set={(x) => setV({ ...v, ...x })} rows={s.rows} />
      <Card title="Inputs"><div className="chips">{s.all_columns.filter((c) => c !== v.target && c !== v.order).map((c) => { const on = !v.leave.includes(c); return <button key={c} type="button" aria-pressed={on} onClick={() => setV({ ...v, leave: on ? [...v.leave, c] : v.leave.filter((x) => x !== c) })}>{c}</button> })}</div></Card></div>
      <div className="stack"><Card title="Use these settings"><p className="muted">A stream keeps its settings from the first row to the last. So a change starts a new run.</p><button type="button" className="btn main" disabled={busy || same || !complete(v)} onClick={again}>Start again with them</button><button type="button" className="btn" disabled={busy || !complete(v)} onClick={copy}>Make a second stream</button><p className="muted">With a second stream you can compare two settings on the same rows.</p></Card>
        <Card title="This stream"><dl className="facts"><div><dt>File</dt><dd>{s.file}</dd></div><div><dt>Predicts</dt><dd>{nice(s.target)}</dd></div><div><dt>Order</dt><dd>{s.setup.order ? nice(s.setup.order) : 'As in the file'}</dd></div></dl><button type="button" className="btn" onClick={() => setGone(true)}>Delete stream</button></Card></div>
      {gone && <Dialog title={`Delete ${s.name}?`} onClose={() => setGone(false)}><p>Its models, alarms and predictions are deleted. This cannot be undone.</p><div className="row"><button type="button" className="btn danger" onClick={() => { setGone(false); go('/streams'); act(() => api.drop(s.id), 'Deleted.') }}>Delete stream</button><button type="button" className="btn" onClick={() => setGone(false)}>Keep it</button></div></Dialog>}</div>
  )
}
