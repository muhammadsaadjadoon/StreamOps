import { useMemo, useState } from 'react'
import { nice, num, plural } from '../api'
import { useDesk } from '../session'
import { Heat, Lines } from '../parts/charts'
import { Card, Empty } from '../parts/ui'
import { TableProperties } from 'lucide-react'

export default function Columns() {
  const { live, history, at, look, place, s } = useDesk(), [pick, setPick] = useState('')
  const names = useMemo(() => { const top: Record<string, number> = {}; for (const h of history) for (const [c, v] of Object.entries(h.gaps)) top[c] = (top[c] ?? 0) + v; return Object.keys(top).sort((a, b) => top[b] - top[a]) }, [history])
  if (!history.length) return <Card><Empty icon={<TableProperties size={28} />} title="Nothing to compare yet" text="Press play. Every batch is compared with the rows that the model learned from." /></Card>
  const now = history[at], moved = names.filter((c) => now.gaps[c] > 0.3).sort((a, b) => now.gaps[b] - now.gaps[a]), open = pick || moved[0] || names[0]
  return (
    <>
      <div className="toolbar"><div><p className="huge">{moved.length ? `${plural(moved.length, 'column')} moved clearly` : 'All columns look familiar'}</p><p className="muted">{place(at)}, compared with the rows that version {now.version} learned from. This needs no answers, so it also works while you wait for the truth.</p></div></div>
      <Card title="Every column over time" text="Strong colour: the values are far from what the model knows. After a new training, the comparison starts again."><Heat columns={names.slice(0, 40)} cells={history.map((h) => h.gaps)} steps={live.steps} at={at} pick={open} onPick={setPick} onLook={look} place={place} />{names.length > 40 && <p className="muted">The 40 columns that moved most, of {num(names.length)}.</p>}</Card>
      <Card title={nice(open)} text={`Now ${num(now.gaps[open] * 100)} of 100. ${now.gaps[open] > 0.3 ? 'The model sees values that are new to it.' : 'Close to what the model knows.'}`}><Lines name={`Gap of ${open} over time`} series={[{ key: 'heat', name: 'Gap', values: history.map((h) => h.gaps[open]) }]} steps={live.steps} at={at} onLook={look} place={place} height={210} low={0} high={1} limit={{ value: 0.3, text: 'Moved clearly' }} events={live.events} /><p className="muted">{s.columns.find((c) => c.name === open)?.kind === 'text' ? 'For texts: the share of rows that would have to change to look like before.' : 'For numbers: the largest gap between the two distribution curves (Kolmogorov-Smirnov distance).'} A column that moves is a hint, not a proof. It does harm only if the model needs it.</p></Card>
    </>
  )
}
