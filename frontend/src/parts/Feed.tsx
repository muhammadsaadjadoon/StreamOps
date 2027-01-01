import { BadgeCheck, CircleSlash, History, TriangleAlert, Wrench, Zap } from 'lucide-react'
import type { Event } from '../api'
import { useDesk } from '../session'

const ICON = { alarm: TriangleAlert, new: BadgeCheck, kept: CircleSlash, back: History, fault: Zap, mended: Wrench }
const NAME = { alarm: 'Alarm', new: 'New version', kept: 'Old version stays', back: 'Brought back', fault: 'Broken by you', mended: 'Repaired by you' }
export default function Feed({ events }: { events: Event[] }) {
  const { look, place } = useDesk()
  return <ul className="feed">{events.map((e) => { const I = ICON[e.kind]; return <li key={e.id} className={e.kind}><button type="button" onClick={() => look(e.step)}><I size={18} /><span><strong>{NAME[e.kind]}</strong>{e.text}<small>{place(e.step)}</small></span></button></li> })}</ul>
}
