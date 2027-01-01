import { DETECTORS, FAMILY, LEVEL, num, type Detector, type Family, type Level, type Setup } from '../api'
import { Card, Seg } from './ui'

const DET = Object.keys(DETECTORS) as Detector[]
/** The settings of a stream. The same form is used for a new stream and for starting one again. */
export default function SetupFields({ v, set, rows }: { v: Setup; set: (x: Partial<Setup>) => void; rows: number }) {
  const count = (k: 'start' | 'batch' | 'window' | 'every' | 'delay', name: string, hint: string, min: number) => <label className="field"><span>{name}</span><input type="number" min={min} value={Number.isFinite(v[k]) ? v[k] : ''} onChange={(e) => set({ [k]: e.target.valueAsNumber })} /><small>{hint}</small></label>
  const steps = Math.ceil((rows - v.start) / v.batch)
  return (
    <>
      <Card title="How do you notice that the model got worse?"><div className="options">{DET.map((d) => <label key={d}><input type="radio" name="detector" checked={v.detector === d} onChange={() => set({ detector: d })} /><span><strong>{DETECTORS[d][0]}</strong><small>{DETECTORS[d][1]}</small></span></label>)}</div>
        <div className="row"><span className="strong">Sensitivity</span><Seg<Level> name="Sensitivity" value={v.level} options={(Object.keys(LEVEL) as Level[]).map((l) => [l, LEVEL[l]])} onPick={(level) => set({ level })} /><span className="muted">{v.level === 'calm' ? 'Few false alarms, but later.' : v.level === 'eager' ? 'Early, but more false alarms.' : 'A balance of both.'}</span></div></Card>
      <Card title="Model and time"><div className="fields three-fields"><label className="field"><span>Model</span><select value={v.family} onChange={(e) => set({ family: e.target.value as Family })}>{(Object.keys(FAMILY) as Family[]).map((f) => <option key={f} value={f}>{FAMILY[f]}</option>)}</select><small>{v.family === 'trees' ? 'Finds bent and combined rules.' : 'Very fast, for straight rules.'}</small></label>
        <label className="field"><span>What counts as good?</span><select value={v.score} onChange={(e) => set({ score: e.target.value as Setup['score'] })}><option value="right">All rows alike</option><option value="fair">All classes alike</option></select><small>{v.score === 'fair' ? 'For rare classes that matter.' : 'The share of right answers.'}</small></label>
        {count('delay', 'Answers arrive later by', 'Batches. 0: the truth is known before the next batch.', 0)}
        {count('start', 'Rows to start with', 'All four models learn from these.', 50)}{count('batch', 'Rows in one batch', Number.isFinite(steps) && steps > 0 ? `${num(steps)} batches in the whole stream.` : 'Choose fewer rows.', 5)}{count('every', 'Schedule', 'Batches between two planned trainings.', 1)}{count('window', 'Memory', 'Newest rows used for a new training.', 50)}</div></Card>
    </>
  )
}
export const complete = (v: Setup) => [v.start, v.batch, v.window, v.every, v.delay].every((x) => Number.isInteger(x) && x >= 0) && !!v.target
