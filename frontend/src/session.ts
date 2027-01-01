import { createContext, useContext } from 'react'
import type { Batch, FullStream, Live, Stream, User } from './api'

export interface Session {
  user: User | null
  setUser: (u: User | null) => void
  toast: (text: string, bad?: boolean) => void
  dark: boolean
  setDark: (on: boolean) => void
  streams: Stream[]
  refresh: () => void
}
export const SessionContext = createContext<Session | null>(null)
export function useSession(): Session {
  const s = useContext(SessionContext)
  if (!s) throw new Error('useSession must be used inside the app')
  return s
}

/** What every page of an open stream needs. ``at`` is the batch that the person looks at, which can be in the past. */
export interface Desk {
  s: FullStream
  live: Live
  history: Batch[]
  at: number
  following: boolean
  look: (step: number | null) => void
  act: (work: () => Promise<unknown>, ok?: string) => Promise<void>
  reload: () => void
  place: (step: number) => string
}
export const DeskContext = createContext<Desk | null>(null)
export function useDesk(): Desk {
  const d = useContext(DeskContext)
  if (!d) throw new Error('useDesk must be used inside a stream')
  return d
}
