export type Way = 'frozen' | 'grow' | 'plan' | 'watch'
export type Family = 'trees' | 'line'
export type Detector = 'adwin' | 'ddm' | 'ph' | 'limit' | 'inputs'
export type Level = 'calm' | 'normal' | 'eager'
export type Speed = 'slow' | 'normal' | 'fast' | 'max'
export type Status = 'playing' | 'paused' | 'done' | 'failed'
export interface User { id: number; name: string; email: string | null; role: string; avatar: string | null; guest: boolean; key: string | null; since: string }
export interface Sizes { start: number; batch: number; window: number; every: number }
export interface Setup extends Sizes { target: string; order: string | null; leave: string[]; family: Family; score: 'right' | 'fair'; detector: Detector; level: Level; delay: number }
export interface Summary { at: number; steps: number; rows: number; classes: string[]; values: Record<Way, number> | null; best: Way | null; line: number[]; flat: number[]; alarms: number; versions: number; now: number | null }
export interface Stream { id: string; name: string; file: string; status: Status; problem: string; summary: Summary | null; target: string; created: string }
export interface FullStream extends Stream { setup: Setup; columns: { name: string; kind: 'text' | 'number' }[]; all_columns: string[]; classes: string[]; rows: number; steps: number; when: string[] | null; notes: string[]; span: number }
export interface Batch { step: number; rows: [number, number]; gaps: Record<string, number>; ms: number; version: number; share: number[]; score: Record<Way, number[]> | null; roll: Record<Way, number> | null; heat: number | null; broken: boolean; known?: number }
export interface Test { rows: number; old: number; new: number }
export interface Event { id: number; step: number; row: number; kind: 'alarm' | 'new' | 'kept' | 'back' | 'fault' | 'mended'; text: string; by?: 'you' | 'app'; since?: number | null; before?: number | null; after?: number | null; inputs?: { name: string; gap: number }[]; moved?: string[]; result?: 'open' | 'replaced' | 'kept'; fixed?: number; version?: number; until?: number; test?: Test | null }
export interface Version { version: number; why: 'start' | 'alarm' | 'more' | 'again' | 'hand' | 'back'; text: string; from: number; to: number; step: number; until: number | null; test: Test | null; looks_at: { name: string; share: number }[]; kept: boolean }
export interface Fault { kind: 'shift' | 'empty' | 'turn'; column: string | null; by: number | null; from: number; until: number }
export interface Live { status: Status; problem: string; speed: Speed; at: number; steps: number; arrived: number; history: Batch[]; events: Event[]; versions: Version[]; faults: Fault[]; cost: Record<Way, { seconds: number; trained: number; rows: number }>; serving: Way; touched: boolean; open: boolean; inbox: { waiting: number; answered: number; sent: number } }
export interface Span { value: number; low: number; high: number }
export interface Compared { ways: Record<Way, Span & { late: number; classes: number[]; counts: number[] }>; versus: Record<string, Span>; simple: number; simple_late: number; rows: number }
export interface Row { row: number; when: string | null; guess: Record<Way, string>; truth: string | null; values: Record<string, string | number | null> }
export interface Column { name: string; kind: 'date' | 'text' | 'number'; unique: number; missing: number; values: { value: string; count: number; share: number }[]; task: 'binary' | 'classes' | 'number' | null }
export interface Dataset { id: string; name: string; rows: number; columns: Column[]; preview: (string | null)[][]; suggested: { target: string | null; order: string | null }; setup: Sizes }
export interface Sample { id: string; title: string; about: string; text: string; rows: number; source: string }
export interface Notice { id: number; stream_id: string | null; stream: string | null; kind: 'alarm' | 'done' | 'failed'; text: string; seen: boolean; created: string }
export interface BenchResult { detectors: Record<string, { name: string; found: number; false: number; early: number; delay: { low: number; middle: number; high: number } | null }>; runs: number; warm: number; room: number; example: { x: number[]; error: number[] } }

export class ApiError extends Error {
  readonly status: number
  constructor(message: string, status: number) { super(message); this.status = status }
}

async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let r: Response
  const form = body instanceof FormData
  try {
    r = await fetch(path, { method, credentials: 'same-origin', headers: { 'X-StreamOps': '1', ...(body && !form ? { 'Content-Type': 'application/json' } : {}) }, body: form ? body : body ? JSON.stringify(body) : undefined })
  } catch { throw new ApiError('StreamOps is not answering. Check that the program is still running.', 0) }
  if (r.status === 204) return undefined as T
  const data = await r.json().catch(() => null)
  if (!r.ok) {
    if (r.status === 401 && !path.startsWith('/api/auth')) window.dispatchEvent(new Event('streamops-signed-out'))
    const d = data?.detail
    throw new ApiError(typeof d === 'string' ? d : Array.isArray(d) ? String(d[0]?.msg ?? '').replace(/^Value error, /, '') || 'Check your entries.' : 'Something went wrong. Try again.', r.status)
  }
  return data as T
}
const file = (f: File) => { const d = new FormData(); d.append('file', f); return d }

export const api = {
  me: () => call<{ user: User | null }>('/api/me'),
  register: (b: { name: string; email: string; password: string }) => call<{ user: User }>('/api/auth/register', 'POST', b),
  login: (b: { email: string; password: string }) => call<{ user: User }>('/api/auth/login', 'POST', b),
  guest: () => call<{ user: User }>('/api/auth/guest', 'POST'),
  logout: () => call<void>('/api/auth/logout', 'POST'),
  profile: (b: { name?: string; role?: string; avatar?: string }) => call<{ user: User }>('/api/me', 'PATCH', b),
  password: (b: { current: string; new: string }) => call<void>('/api/me/password', 'POST', b),
  remove: (password: string) => call<void>('/api/me/delete', 'POST', { password }),
  key: () => call<{ key: string; user: User }>('/api/me/key', 'POST'),
  dropKey: () => call<{ user: User }>('/api/me/key', 'DELETE'),
  samples: () => call<Sample[]>('/api/samples'),
  sample: (id: string) => call<Dataset>(`/api/datasets/sample/${id}`, 'POST'),
  upload: (f: File) => call<Dataset>('/api/datasets', 'POST', file(f)),
  streams: () => call<Stream[]>('/api/streams'),
  stream: (id: string) => call<FullStream>(`/api/streams/${id}`),
  create: (b: Setup & { dataset_id: string; name: string }) => call<Stream>('/api/streams', 'POST', b),
  rename: (id: string, name: string) => call<Stream>(`/api/streams/${id}`, 'PATCH', { name }),
  drop: (id: string) => call<void>(`/api/streams/${id}`, 'DELETE'),
  copy: (id: string, b: Setup) => call<Stream>(`/api/streams/${id}/copy`, 'POST', b),
  live: (id: string, after: number) => call<Live>(`/api/streams/${id}/live?after=${after}`),
  play: (id: string, speed: Speed) => call<void>(`/api/streams/${id}/play`, 'POST', { speed }),
  pause: (id: string) => call<void>(`/api/streams/${id}/pause`, 'POST'),
  step: (id: string) => call<void>(`/api/streams/${id}/step`, 'POST'),
  restart: (id: string, b?: Setup) => call<Stream>(`/api/streams/${id}/restart`, 'POST', b),
  fault: (id: string, b: { kind: Fault['kind']; column: string | null; size: number; length: number }) => call<void>(`/api/streams/${id}/fault`, 'POST', b),
  mend: (id: string) => call<void>(`/api/streams/${id}/fault`, 'DELETE'),
  retrain: (id: string) => call<{ replaced: boolean; version: number }>(`/api/streams/${id}/retrain`, 'POST'),
  back: (id: string, version: number) => call<void>(`/api/streams/${id}/back`, 'POST', { version }),
  serve: (id: string, way: Way) => call<void>(`/api/streams/${id}/serve`, 'POST', { way }),
  compare: (id: string) => call<Compared | Record<string, never>>(`/api/streams/${id}/compare`),
  rows: (id: string, show: 'all' | 'wrong', skip: number) => call<{ total: number; serving: Way; rows: Row[] }>(`/api/streams/${id}/rows?show_=${show}&skip=${skip}&take=15`),
  overview: () => call<{ streams: Stream[]; alarms: Notice[] }>('/api/overview'),
  notices: () => call<Notice[]>('/api/notices'),
  seen: () => call<void>('/api/notices/seen', 'POST'),
  bench: (b: { before: number; after: number; slow: number; level: Level }) => call<BenchResult>('/api/bench', 'POST', b),
}

export const WAYS: Way[] = ['watch', 'plan', 'grow', 'frozen']
export const WAY: Record<Way, string> = { watch: 'On an alarm', plan: 'On a schedule', grow: 'Small updates', frozen: 'Never updated' }
export const WAY_TEXT: Record<Way, string> = { watch: 'Trained again when the detector says that the model got worse.', plan: 'Trained again after a fixed number of batches.', grow: 'Learns a little from every batch, without starting again.', frozen: 'Trained once at the start. Shows what happens if nobody does anything.' }
export const DETECTORS: Record<Detector, [string, string]> = {
  adwin: ['ADWIN', 'Keeps a window of mistakes and tests every way to cut it into old and new. Few false alarms.'], ph: ['Page-Hinkley', 'Adds up how far the mistakes are above their mean. Fast on small changes.'],
  ddm: ['DDM', 'Compares the mistakes with their lowest level so far. Well known, but often alarmed for nothing.'], limit: ['Fixed limit', 'The last 500 rows against the first 500. Simple to explain.'],
  inputs: ['Watch the inputs', 'Needs no answers. Notices when columns change, but not when the rule behind them changes.'],
}
export const LEVEL: Record<Level, string> = { calm: 'Calm', normal: 'Normal', eager: 'Eager' }
export const FAMILY: Record<Family, string> = { trees: 'Forest of trees', line: 'Logistic regression' }
export const SPEED: Record<Speed, string> = { slow: '1×', normal: '4×', fast: '15×', max: 'Max' }
export const num = (v: number, d = 0) => v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })
export const pct = (v: number, d = 0) => `${num(Math.abs(v) < 1e-9 ? 0 : v * 100, d)}%`
/** A difference of two shares, in points. */
export const gap = (v: number, d = 1) => { const t = num(Math.abs(v * 100), d); return Number(t) === 0 ? t : `${v > 0 ? '+' : '−'}${t}` }
export const show = (v: number | string | null | undefined) => (v === null || v === undefined || v === '' ? '' : typeof v === 'string' ? v : v.toLocaleString('en-US', { maximumFractionDigits: 4, useGrouping: Math.abs(v) >= 10000 }))
export const day = (s: string) => new Date(s).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
export function ago(s: string) {
  const m = (Date.now() - new Date(s).getTime()) / 60000
  return m < 1 ? 'just now' : m < 60 ? `${Math.floor(m)} min ago` : m < 1440 ? `${Math.floor(m / 60)} h ago` : day(s)
}
export const low = (s: string) => s[0].toLowerCase() + s.slice(1)
export const plural = (n: number, one: string, many = `${one}s`) => `${num(n)} ${n === 1 ? one : many}`
export const nice = (s: string) => s.replaceAll('_', ' ')
export const list = (v: string[]) => (v.length < 2 ? v.join('') : `${v.slice(0, -1).join(', ')} and ${v[v.length - 1]}`)
export const clearly = (s: Span) => (s.low > 0 ? 1 : s.high < 0 ? -1 : 0)
