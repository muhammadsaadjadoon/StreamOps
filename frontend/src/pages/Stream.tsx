import { useCallback, useEffect, useMemo, useRef, useState, type ComponentType } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, num, type Batch, type FullStream, type Live, type Speed } from '../api'
import { DeskContext, useSession } from '../session'
import Dock from '../parts/Dock'
import { SECTIONS } from '../parts/Shell'
import { Dialog, Loading } from '../parts/ui'
import Monitor from './Monitor'
import Alarms from './Alarms'
import Columns from './Columns'
import Versions from './Versions'
import Compare from './Compare'
import Rows from './Rows'
import Break from './Break'
import Connect from './Connect'
import Settings from './Settings'

const PAGES: Record<string, ComponentType> = { '': Monitor, alarms: Alarms, columns: Columns, versions: Versions, compare: Compare, rows: Rows, break: Break, connect: Connect, settings: Settings }

/** Loads a stream and keeps it up to date while it plays. */
export function useLive(id: string) {
  const [s, setS] = useState<FullStream | null>(null), [live, setLive] = useState<Live | null>(null), [history, setHistory] = useState<Batch[]>([]), [error, setError] = useState(''), size = useRef(0), turn = useRef(0)
  const poll = useCallback(async () => {
    const mine = ++turn.current
    try {
      const x = await api.live(id, size.current)
      if (mine !== turn.current) return  // a newer request is on its way
      setHistory((old) => { const first = x.history[0]?.step ?? x.at; const next = [...old.slice(0, first), ...x.history].slice(0, x.at); size.current = next.length; return next })
      setLive(x); setError('')
    } catch (e) { if (mine === turn.current) setError((e as Error).message) }
  }, [id])
  const load = useCallback(async () => { size.current = 0; setHistory([]); try { setS(await api.stream(id)) } catch (e) { setError((e as Error).message); return } await poll() }, [id, poll])
  useEffect(() => { load() }, [load])
  const playing = live?.status === 'playing'
  useEffect(() => { if (!s) return; const t = setInterval(poll, playing ? 350 : 4000); return () => clearInterval(t) }, [poll, playing, s])
  return { s, live, history, error, poll, load }
}

export default function StreamPage() {
  const { id = '', tab = '' } = useParams(), { toast, refresh, streams } = useSession(), go = useNavigate(), { s, live, history, error, poll, load } = useLive(id)
  const [spot, setSpot] = useState<number | null>(null), [speed, setSpeed] = useState<Speed>('normal'), [ask, setAsk] = useState(false), name = streams.find((x) => x.id === id)?.name ?? s?.name
  useEffect(() => { if (name) document.title = `${SECTIONS.find(([k]) => k === tab)?.[1] ?? 'Stream'}: ${name} | StreamOps` }, [name, tab])
  useEffect(() => { if (tab && !(tab in PAGES)) go(`/streams/${id}`, { replace: true }) }, [tab, id, go])
  const act = useCallback(async (work: () => Promise<unknown>, ok = '') => { try { await work(); if (ok) toast(ok); await poll(); refresh() } catch (e) { toast((e as Error).message, true) } }, [toast, poll, refresh])
  const place = useCallback((step: number) => (!s ? '' : s.when?.[step] ?? `Row ${num(Math.min(s.setup.start + step * s.setup.batch, s.rows + step * s.setup.batch) + 1)}`), [s])
  const last = Math.max(0, history.length - 1), at = spot === null ? last : Math.min(spot, last)
  const desk = useMemo(() => (s && live ? { s: { ...s, name: name ?? s.name }, live, history, at, following: spot === null || spot >= last, look: (v: number | null) => setSpot(v !== null && v >= last ? null : v), act, reload: () => { setSpot(null); load() }, place } : null), [s, live, history, at, spot, last, act, load, place, name])
  if (error && !desk) return <p className="alert" role="alert">{error}</p>
  if (!desk) return <Loading />
  const Page = PAGES[tab] ?? Monitor
  return (
    <DeskContext.Provider value={desk}>
      {error && <p className="alert" role="alert">{error}</p>}{desk.live.status === 'failed' && <p className="alert" role="alert">{desk.live.problem}</p>}
      <Page />
      <Dock speed={speed} setSpeed={setSpeed} onRestart={() => setAsk(true)} />
      {ask && <Dialog title="Start again?" onClose={() => setAsk(false)}><p>The stream goes back to the first row. Its alarms, versions and predictions are replaced by new ones.</p><div className="row"><button type="button" className="btn main" onClick={() => { setAsk(false); act(() => api.restart(id), 'Ready at the first row.').then(desk.reload) }}>Start again</button><button type="button" className="btn" onClick={() => setAsk(false)}>Keep it</button></div></Dialog>}
    </DeskContext.Provider>
  )
}
