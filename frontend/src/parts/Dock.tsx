import { Pause, Play, RotateCcw, SkipForward } from 'lucide-react'
import { SPEED, api, num, type Speed } from '../api'
import { useDesk } from '../session'
import { Seg } from './ui'

/** The control bar of a stream: play, pause, speed, and a time line with everything that happened. */
export default function Dock({ onRestart, speed, setSpeed }: { onRestart: () => void; speed: Speed; setSpeed: (s: Speed) => void }) {
  const { s, live, at, following, look, act, place } = useDesk(), most = Math.max(live.steps, live.at), left = (v: number) => `${(v / Math.max(1, most - 1)) * 100}%`, on = live.status === 'playing', over = live.at >= live.steps
  const pick = (v: Speed) => { setSpeed(v); if (on) act(() => api.play(s.id, v)) }
  return (
    <div className="dock" role="region" aria-label="Stream control">
      <div className="dock-keys">{over ? <button type="button" className="round big" aria-label="Start again" title="Start again" onClick={onRestart}><RotateCcw size={21} /></button> : <button type="button" className="round big" aria-label={on ? 'Pause' : 'Play'} onClick={() => act(() => (on ? api.pause(s.id) : api.play(s.id, speed)))}>{on ? <Pause size={22} fill="currentColor" /> : <Play size={22} fill="currentColor" />}</button>}
        <button type="button" className="icon" aria-label="Next batch" title="Next batch" disabled={on || over} onClick={() => act(() => api.step(s.id))}><SkipForward size={19} /></button></div>
      <div className="dock-line"><div className="track"><i className="done" style={{ width: left(Math.max(0, live.at - 1)) }} />{live.faults.map((f) => <i key={`${f.from}${f.column}`} className="patch" style={{ left: left(f.from), width: `${((f.until - f.from) / most) * 100}%` }} />)}{live.events.filter((e) => e.kind === 'new' || e.kind === 'back').map((e) => <i key={e.id} className="tick" style={{ left: left(e.step) }} />)}{live.events.filter((e) => e.kind === 'alarm').map((e) => <i key={e.id} className="bell-mark" style={{ left: left(e.step) }} />)}{live.at > 0 && <i className="head" style={{ left: left(at) }} />}
        <input type="range" aria-label="Look at a batch" min={0} max={most - 1} value={at} disabled={!live.at} onChange={(e) => look(Math.min(live.at - 1, Number(e.target.value)))} /></div>
        <p><span>{live.at ? place(at) : 'Ready'}</span><span className="dock-legend"><i className="bell-mark" />Alarm<i className="tick" />New version</span><span>{live.at ? `Batch ${num(at + 1)} of ${num(most)}` : `${num(live.steps)} batches`}{!following && <button type="button" onClick={() => look(null)}>Go to now</button>}</span></p></div>
      <Seg<Speed> name="Speed" value={speed} options={(Object.keys(SPEED) as Speed[]).map((k) => [k, SPEED[k]])} onPick={pick} />
    </div>
  )
}
