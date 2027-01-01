import { useEffect, useState } from 'react'
import { Copy } from 'lucide-react'
import { Link } from 'react-router-dom'
import { WAY, api, num, plural, type Row } from '../api'
import { useDesk, useSession } from '../session'
import { Card } from '../parts/ui'

const py = (v: unknown) => (v === null || v === undefined ? 'None' : typeof v === 'string' ? JSON.stringify(v) : String(v))
export default function Connect() {
  const { s, live } = useDesk(), { user, toast } = useSession(), [row, setRow] = useState<Row | null>(null), over = live.at >= live.steps
  useEffect(() => { if (live.at) api.rows(s.id, 'all', 0).then((r) => setRow(r.rows[0] ?? null), () => undefined) }, [s.id, live.at === 0]) // oxlint-disable-line react/exhaustive-deps
  const values = s.columns.map((c) => `        ${JSON.stringify(c.name)}: ${py(row ? row.values[c.name] : c.kind === 'text' ? '...' : 0)},`).join('\n')
  const code = `import requests

URL = "${location.origin}/api/v1/streams/${s.id}"
KEY = {"Authorization": "Bearer YOUR_KEY"}

# 1. Send a new row and get a prediction back
r = requests.post(f"{URL}/rows", headers=KEY, json={"rows": [
    {
${values}
    },
]}).json()
print(r["results"][0]["prediction"], r["results"][0]["chances"])

# 2. Later, when you know what really happened, send the answer
row_id = r["results"][0]["id"]
requests.post(f"{URL}/answers", headers=KEY, json={"answers": {row_id: ${py(s.classes[0])}}})`
  return (
    <>
      <div className="toolbar"><div><p className="huge">{over ? 'Ready for live rows' : 'Predictions work at any time'}</p><p className="muted">{over ? 'The recorded rows are through. Rows with answers from your own program now continue this stream.' : 'Your program gets predictions right away. Its answers are used when the recorded rows are through.'}</p></div>{!user!.key && <Link to="/account?tab=api" className="btn main">Create an API key</Link>}</div>
      <div className="main-side"><Card title="From your own program" aside={<button type="button" className="btn slim" onClick={() => navigator.clipboard?.writeText(code).then(() => toast('Copied.'), () => toast('Copying is blocked. Select the text instead.', true))}><Copy size={15} />Copy</button>}><pre tabIndex={0}>{code}</pre></Card>
        <div className="stack"><Card title="Received so far"><dl className="facts"><div><dt>Rows sent</dt><dd>{num(live.inbox.sent)}</dd></div><div><dt>Waiting for an answer</dt><dd>{num(live.inbox.waiting)}</dd></div><div><dt>Answered, not learned yet</dt><dd>{num(live.inbox.answered)}</dd></div><div><dt>Predicted by</dt><dd>{WAY[live.serving]}</dd></div></dl><p className="muted">A batch is scored and learned as soon as {plural(s.setup.batch, 'answered row')} are there. Then the detector looks at it, like at any other batch.</p></Card>
          <Card title="Good to know"><ul className="ticks"><li>Send up to 2,000 rows at once.</li><li>If a row already has its answer, add the column “{s.target}”.</li><li>On the page <Link to={`/streams/${s.id}/compare`}>Four ways</Link> you choose which model answers.</li></ul></Card></div></div>
    </>
  )
}
