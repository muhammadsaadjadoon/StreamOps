import { readFileSync } from 'node:fs'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, test, vi } from 'vitest'
import App from '../App'
import { gap, pct, type Compared, type Live, type User } from '../api'
import { headline, verdict } from '../pages/Compare'

const data = JSON.parse(readFileSync('src/test/stream.json', 'utf8')) as { stream: Record<string, unknown> & { setup: Record<string, unknown>; summary: unknown }; live: Live; compare: Compared; rows: unknown }
const user: User = { id: 1, name: 'Saad Jadoon', email: 's@example.com', role: '', avatar: null, guest: false, key: null, since: '2027-01-01T10:00:00Z' }
const stream = { ...data.stream, id: 's1', name: 'Machines' }
let me: User | null, sent: [string, string, unknown][], live: Live

beforeEach(() => {
  me = user; sent = []; live = data.live
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} unobserve() {} }); window.scrollTo = () => undefined; window.matchMedia = (() => ({ matches: true })) as never
  vi.stubGlobal('fetch', async (url: string, o: RequestInit = {}) => {
    const method = o.method ?? 'GET', body = typeof o.body === 'string' ? JSON.parse(o.body) : undefined, reply = (x: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(x), { status })
    if (method !== 'GET') { sent.push([method, url, body]); expect((o.headers as Record<string, string>)['X-StreamOps']).toBe('1') }
    if (url === '/api/me') return reply({ user: me })
    if (url === '/api/auth/login') return reply({ detail: 'Email or password is not correct.' }, 401)
    if (url === '/api/auth/guest') { me = { ...user, guest: true }; return reply({ user: me }) }
    if (url.startsWith('/api/notices')) return method === 'POST' ? reply(null, 204) : reply([])
    if (url === '/api/samples') return reply([{ id: 'machines', title: 'Machines', about: 'Will the machine fail?', text: 'Three changes.', rows: 24000, source: 'Invented' }])
    if (url === '/api/datasets/sample/machines') return reply({ id: 'd1', name: 'machines.parquet', rows: 24000, columns: ['fails', 'load', 'heat'].map((name, i) => ({ name, kind: i ? 'number' : 'text', unique: 9, missing: 0, values: [], task: i ? 'number' : 'binary' })), preview: [['yes', '1', '2']], suggested: { target: 'fails', order: null }, setup: { start: 1500, batch: 150, window: 2250, every: 10 } }, 201)
    if (url === '/api/streams') return method === 'POST' ? reply(stream, 201) : reply([stream])
    if (url === '/api/streams/s1') return reply(stream)
    if (url.startsWith('/api/streams/s1/live')) { const a = Math.max(0, Math.min(Number(url.split('=')[1]), live.at) - 1); return reply({ ...live, history: live.history.slice(a) }) }
    if (url === '/api/streams/s1/compare') return reply(data.compare)
    if (url.startsWith('/api/streams/s1/rows')) return reply(data.rows)
    if (url === '/api/streams/s1/retrain') return reply({ replaced: false, version: 3 })
    if (url.startsWith('/api/streams/s1/')) return reply(null, 204)
    if (url === '/api/overview') return reply({ streams: [stream], alarms: [] })
    if (url === '/api/bench') return reply({ detectors: { adwin: { name: 'ADWIN', found: 1, false: 0, early: 0, delay: { low: 300, middle: 496, high: 800 } }, ddm: { name: 'DDM', found: 0.8, false: 1.2, early: 0.1, delay: { low: 200, middle: 490, high: 900 } } }, runs: 100, warm: 2000, room: 4000, example: { x: [200, 250, 300], error: [0.2, 0.2, 0.3] } })
    return reply({ detail: 'Not found' }, 404)
  })
})
const open = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)

test('a wrong password shows the message, and a guest can enter', async () => {
  me = null; open('/')
  await userEvent.type(await screen.findByLabelText('Email'), 'a@b.com'); await userEvent.type(screen.getByLabelText('Password'), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  expect((await screen.findByRole('alert')).textContent).toBe('Email or password is not correct.')
  await userEvent.click(screen.getByRole('button', { name: 'Continue as a guest' }))
  expect(await screen.findByText('Your streams')).toBeTruthy()
})

test('the monitor shows the end of the stream, and a click on the past changes all numbers', async () => {
  open('/streams/s1')
  const last = live.history[live.history.length - 1].roll!
  await waitFor(() => expect(document.querySelector('.gauges .m-watch')?.textContent).toBe(pct(last.watch, 1)))
  const side = within(screen.getByRole('complementary'))
  for (const t of ['Monitor', 'Alarms', 'Columns', 'Model versions', 'Four ways', 'Predictions', 'Break it', 'Connect', 'Settings']) expect(side.getByRole('link', { name: new RegExp(`^${t}`) })).toBeTruthy()
  const slider = screen.getByRole('slider', { name: 'Look at a batch' }) as HTMLInputElement
  const { fireEvent } = await import('@testing-library/react'); fireEvent.change(slider, { target: { value: '10' } })
  expect(document.querySelector('.gauges .m-watch')?.textContent).toBe(pct(live.history[10].roll!.watch, 1))
  await userEvent.click(screen.getByRole('button', { name: 'Go to now' }))
  expect(document.querySelector('.gauges .m-watch')?.textContent).toBe(pct(last.watch, 1))
})

test('play, speed and pause are sent', async () => {
  live = { ...data.live, at: 20, status: 'paused', history: data.live.history.slice(0, 20) }; open('/streams/s1')
  await userEvent.click(await screen.findByRole('button', { name: 'Max' })); expect(sent).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: 'Play' }))
  expect(sent).toContainEqual(['POST', '/api/streams/s1/play', { speed: 'max' }])
  await userEvent.click(screen.getByRole('button', { name: 'Next batch' })); expect(sent).toContainEqual(['POST', '/api/streams/s1/step', undefined])
})

test('alarms explain before and after', async () => {
  open('/streams/s1/alarms')
  const a = live.events.filter((e) => e.kind === 'alarm'), e = a[a.length - 1]
  expect(await screen.findByText(`From ${pct(e.before!)} to ${pct(e.after!)} wrong answers`)).toBeTruthy()
  expect(document.querySelectorAll('.picks button').length).toBe(a.length)
})

test('the four ways are ordered, and the headline fits the ranges', async () => {
  open('/streams/s1/compare')
  expect(await screen.findByText(headline(data.compare, live))).toBeTruthy()
  const v = verdict(data.compare, live); expect(data.compare.ways[v.best].value).toBe(Math.max(...Object.values(data.compare.ways).map((w) => w.value))); expect(v.tied).toContain(v.best); expect(v.tied).not.toContain('frozen')
  await userEvent.click(screen.getAllByRole('button', { name: 'Use for the API' })[0]); expect(sent[0][1]).toBe('/api/streams/s1/serve')
})

test('versions can be brought back, and a new training may fail', async () => {
  open('/streams/s1/versions')
  await userEvent.click((await screen.findAllByRole('button', { name: /^Bring back version/ }))[0]); expect(sent[0][1]).toBe('/api/streams/s1/back')
  await userEvent.click(screen.getByRole('button', { name: 'Train now' })); expect(await screen.findByText('The new model was not better, so the old one stays.')).toBeTruthy()
})

test('breaking the stream sends what was chosen', async () => {
  live = { ...data.live, at: 20, status: 'paused', history: data.live.history.slice(0, 20) }; open('/streams/s1/break')
  await userEvent.click(await screen.findByLabelText(/^A column is missing/)); await userEvent.click(screen.getByRole('button', { name: 'Break the next batches' }))
  expect(sent[0]).toMatchObject(['POST', '/api/streams/s1/fault', { kind: 'empty', length: 30 }])
})

test('a new stream is created with the suggested settings', async () => {
  open('/new?sample=machines')
  await userEvent.click(await screen.findByLabelText(/^Page-Hinkley/)); await userEvent.click(screen.getByRole('button', { name: 'load' })); await userEvent.click(screen.getByRole('button', { name: 'Create the stream' }))
  await waitFor(() => expect(sent.find((x) => x[1] === '/api/streams')?.[2]).toMatchObject({ target: 'fails', order: null, detector: 'ph', leave: ['load'], batch: 150, start: 1500, delay: 0 }))
})

test('columns, predictions, connect, settings, test, guide and report open', async () => {
  for (const [path, text] of [['/streams/s1/columns', 'Every column over time'], ['/streams/s1/rows', 'Only mistakes'], ['/streams/s1/connect', 'From your own program'], ['/streams/s1/settings', 'Use these settings'], ['/detectors', 'Rows until the alarm'], ['/guide', 'Your first stream'], ['/streams/s1/report', 'Setup'], ['/streams', 'Progress']] as const) { const r = open(path); expect((await screen.findAllByText(new RegExp(text))).length).toBeGreaterThan(0); r.unmount() }
})

test('the detector test names the best detector only if it is calm', async () => { open('/detectors'); expect(await screen.findByText('ADWIN is the fastest that you can trust here')).toBeTruthy() })
test('numbers', () => { expect(pct(-0)).toBe('0%'); expect(gap(-0.0001)).toBe('0.0'); expect(gap(0.05)).toBe('+5.0'); expect(gap(-0.05)).toBe('−5.0') })
