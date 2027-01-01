import { useEffect, useState, type FormEvent } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, type User } from '../api'
import { useSession } from '../session'

/** A drawing of the idea: the grey model falls after a change, the orange one comes back. It is a picture, not a result. */
const wave = (i: number, seed: number) => Math.sin(i * 0.9 + seed) * 2.2 + Math.sin(i * 0.37 + seed * 2) * 3
const grey = Array.from({ length: 121 }, (_, i) => 90 + wave(i, 1) + 150 / (1 + Math.exp(-(i - 52) / 2.4))), red = Array.from({ length: 121 }, (_, i) => (i <= 60 ? grey[i] : 90 + wave(i, 1) + (grey[60] - 92) * Math.exp(-(i - 60) / 7)))
const draw = (v: number[], n: number) => v.slice(0, n).map((y, i) => `${i ? 'L' : 'M'}${20 + i * 5} ${y.toFixed(1)}`).join('')

export default function SignIn({ mode }: { mode: 'login' | 'register' }) {
  const { user, setUser } = useSession(), go = useNavigate(), state = useLocation().state as { from?: string } | null, [n, setN] = useState(() => (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 121 : 30))
  const [f, setF] = useState({ name: '', email: '', password: '' }), [error, setError] = useState(''), [busy, setBusy] = useState(false), [see, setSee] = useState(false), up = mode === 'register', keep = up && user?.guest
  useEffect(() => { if (n >= 121) return; const t = setTimeout(() => setN(n + 1), 45); return () => clearTimeout(t) }, [n])
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })
  const run = async (work: () => Promise<{ user: User }>) => { setBusy(true); setError(''); try { const r = await work(); setUser(r.user); go(state?.from ?? '/', { replace: true }) } catch (e) { setError((e as Error).message); setBusy(false) } }
  const send = (e: FormEvent) => { e.preventDefault(); run(() => (up ? api.register(f) : api.login(f))) }
  return (
    <main className="signin"><section className="signin-art" aria-hidden="true"><span className="brand"><img src="/logo.svg" width={44} height={44} alt="" /><span>StreamOps</span></span>
      <svg viewBox="0 0 640 300"><path className="floor" d="M20 270H620" /><path className="line m-frozen" d={draw(grey, n)} /><path className="line m-watch" d={draw(red, n)} />{n > 60 && <g><path className="alarm-line" d="M320 40V270" /><path className="flag" d="M320 40h40l-10 12 10 12h-40z" /></g>}{n < 121 && <circle className="dot m-watch" cx={20 + (n - 1) * 5} cy={red[n - 1]} r={7} />}</svg>
      <h2>The world changes. Your model should notice.</h2></section>
      <form onSubmit={send}><h1>{keep ? 'Keep your work' : up ? 'Create your account' : 'Sign in'}</h1><p className="muted">{keep ? 'Your streams move into the new account.' : up ? 'It stays on this computer. No email is sent.' : 'Play data like a live stream, catch a model that gets worse, and train it again.'}</p>
        {up && <label className="field"><span>Name</span><input value={f.name} onChange={set('name')} autoComplete="name" required maxLength={80} /></label>}
        <label className="field"><span>Email</span><input type="email" value={f.email} onChange={set('email')} autoComplete="email" required /></label>
        <div className="field"><label htmlFor="pw">Password</label><span className="with-icon"><input id="pw" type={see ? 'text' : 'password'} value={f.password} onChange={set('password')} autoComplete={up ? 'new-password' : 'current-password'} required minLength={up ? 8 : 1} /><button type="button" className="icon" aria-label={see ? 'Hide password' : 'Show password'} onClick={() => setSee(!see)}>{see ? <EyeOff size={18} /> : <Eye size={18} />}</button></span>{up && <small>At least 8 characters</small>}</div>
        {error && <p className="alert" role="alert">{error}</p>}
        <div className="row"><button className="btn main big" disabled={busy}>{up ? 'Create account' : 'Sign in'}</button>{!user && <button type="button" className="btn big" disabled={busy} onClick={() => run(api.guest)}>Continue as a guest</button>}</div>
        <p className="muted">{up ? <>You have an account? <Link to="/login" state={state}>Sign in</Link></> : <>New here? <Link to="/register" state={state}>Create an account</Link></>}</p><small className="muted">© 2027 Muhammad Saad Jadoon. All rights reserved.</small></form></main>
  )
}
