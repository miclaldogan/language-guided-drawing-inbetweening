import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react"
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom"
import Cue from "@/lib/cue"
import { api, ApiError } from "./api"
import { useSession } from "./session"
import { Mark, message, Password, useTitle, useToast } from "./ui"

const MIN = 8

function Frame({ title, children }: { title: string; children: ReactNode }) {
  useTitle(title)
  const strip = useMemo(() => Cue.framesFromPlan(Cue.parseInstruction(Cue.EXAMPLES[0])).map((p) => Cue.drawFigure(p, { width: 4, label: "" })), [])
  const [settling, setSettling] = useState(true)
  useEffect(() => { const t = requestAnimationFrame(() => setSettling(false)); return () => cancelAnimationFrame(t) }, [])
  return (
    <div className="auth">
      <section className="auth__brand">
        <Link className="brand" to="/"><Mark />Cue</Link>
        <p className="auth__line">Two drawings in, one clip out.</p>
        <div>
          <div className={`auth__strip${settling ? " is-settling" : ""}`} aria-hidden="true">
            {strip.map((svg, i) => <div key={i} style={{ "--i": i } as React.CSSProperties} dangerouslySetInnerHTML={{ __html: svg }} />)}
          </div>
          <p className="auth__cap" style={{ marginTop: 10 }}>Sixteen frames: the first and the last are the drawings you bring.</p>
        </div>
      </section>
      <main className="auth__form" id="main">{children}</main>
    </div>
  )
}

function Submit({ busy, busyText, children }: { busy: boolean; busyText: string; children: ReactNode }) {
  return <button className={`btn btn--primary btn--lg${busy ? " is-loading" : ""}`} type="submit" aria-busy={busy}>{busy ? <><span className="spinner" aria-hidden="true" />{busyText}</> : children}</button>
}

function Rules({ password, email = "" }: { password: string; email?: string }) {
  return (
    <ul className="rules" id="rules" aria-label="Password rules">
      <li className={password.length >= MIN ? "is-ok" : ""}>At least {MIN} characters</li>
      <li className={password && password.toLowerCase() !== email.trim().toLowerCase() ? "is-ok" : ""}>Not the same as your email</li>
    </ul>
  )
}
const passwordProblem = (p: string, email = "") => p.length < MIN ? `Use at least ${MIN} characters.` : email && p.toLowerCase() === email.trim().toLowerCase() ? "Choose something other than your email." : ""

export function Enter({ create }: { create: boolean }) {
  const { user, ready, setUser } = useSession()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/app"
  const [name, setName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ field: "email" | "password" | "form"; text: string } | null>(null)
  useEffect(() => setError(null), [create])
  if (ready && user) return <Navigate to={from} replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) return fail("email", "Enter an email address like name@example.com.")
    const problem = create ? passwordProblem(password, email) : password ? "" : "Enter your password."
    if (problem) return fail("password", problem)
    setBusy(true); setError(null)
    try {
      setUser(create ? await api.register(email, password, name.trim() || null) : await api.login(email, password))
      navigate(from, { replace: true })
    } catch (err) {
      const code = err instanceof ApiError ? err.code : ""
      fail(code === "email_taken" || code === "invalid_email" ? "email" : code === "invalid_password" ? "password" : "form", message(err))
      setBusy(false)
    }
  }
  function fail(field: "email" | "password" | "form", text: string) {
    setError({ field, text })
    if (field !== "form") document.getElementById(field === "email" ? "em" : "pw")?.focus()
  }
  return (
    <Frame title={create ? "Create account" : "Log in"}>
      <form className="auth__box" noValidate onSubmit={submit}>
        <h1>{create ? "Create your account" : "Log in to Cue"}</h1>
        <nav className="seg" aria-label="Account" data-tab={create ? "create" : "login"}>
          <span className="seg__thumb" aria-hidden="true" />
          <button type="button" aria-selected={!create} aria-current={!create ? "page" : undefined} onClick={() => navigate("/login", { state: { from }, replace: true })}>Log in</button>
          <button type="button" aria-selected={create} aria-current={create ? "page" : undefined} onClick={() => navigate("/register", { state: { from }, replace: true })}>Create account</button>
        </nav>
        {error?.field === "form" && <div className="alert alert--neg" role="alert"><strong>{error.text}</strong></div>}
        {create && <div className="field"><label htmlFor="nm">Name <span className="muted" style={{ fontWeight: 400 }}>(optional)</span></label><input className="input" id="nm" autoComplete="name" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} /></div>}
        <div className="field">
          <label htmlFor="em">Email</label>
          <input className="input" id="em" type="email" autoComplete="email" inputMode="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} aria-invalid={error?.field === "email"} aria-describedby={error?.field === "email" ? "em-e" : undefined} />
          {error?.field === "email" && <p className="err" id="em-e" role="alert">{error.text}</p>}
        </div>
        <Password id="pw" label="Password" value={password} onChange={setPassword} autoComplete={create ? "new-password" : "current-password"} error={error?.field === "password" ? error.text : undefined} describedBy={create ? "rules" : undefined}>
          {!create && <Link to="/forgot-password" state={{ email }}>Forgot password?</Link>}
        </Password>
        {create && <Rules password={password} email={email} />}
        <Submit busy={busy} busyText={create ? "Creating…" : "Logging in…"}>{create ? "Create account" : "Log in"}</Submit>
      </form>
    </Frame>
  )
}

export function Forgot() {
  const [email, setEmail] = useState((useLocation().state as { email?: string } | null)?.email ?? "")
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true); setError("")
    try { await api.forgot(email); setSent(true) } catch (err) { setError(message(err)) } finally { setBusy(false) }
  }
  return (
    <Frame title="Forgot password">
      <form className="auth__box" noValidate onSubmit={submit}>
        <h1>{sent ? "Check your inbox" : "Reset your password"}</h1>
        {sent ? (
          <>
            <div className="alert ok" role="status"><strong>If {email.trim()} has an account, a link is on its way.</strong>It works once and expires in 30 minutes.</div>
            {import.meta.env.DEV && <p className="auth__note">Local demo: no mail is sent. <a className="textlink" href="/__outbox" target="_blank" rel="noreferrer">Open the local outbox</a></p>}
            <p className="auth__note">Nothing after a minute? Look in spam, or <button className="textlink" type="button" onClick={() => setSent(false)}>try another address</button>.</p>
          </>
        ) : (
          <>
            <p className="auth__note">Enter the email you signed up with and we’ll send you a link to choose a new password.</p>
            <div className="field"><label htmlFor="em">Email</label><input className="input" id="em" type="email" autoComplete="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} aria-invalid={!!error} aria-describedby={error ? "em-e" : undefined} />{error && <p className="err" id="em-e" role="alert">{error}</p>}</div>
            <Submit busy={busy} busyText="Sending…">Send the link</Submit>
          </>
        )}
        <p className="auth__note"><Link className="textlink" to="/login">Back to log in</Link></p>
      </form>
    </Frame>
  )
}

export function Reset() {
  const navigate = useNavigate()
  const toast = useToast()
  const { setUser } = useSession()
  const { hash } = useLocation()
  // The token is taken out of the address bar as soon as it has been read.
  const [token] = useState(() => new URLSearchParams(hash.slice(1)).get("token") ?? "")
  useEffect(() => { if (hash) window.history.replaceState(window.history.state, "", "/reset-password") }, [hash])
  const [password, setPassword] = useState("")
  const [again, setAgain] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ field: "pw" | "pw2" | "token"; text: string } | null>(null)
  async function submit(e: FormEvent) {
    e.preventDefault()
    const problem = passwordProblem(password)
    if (problem) return setError({ field: "pw", text: problem })
    if (password !== again) return setError({ field: "pw2", text: "The two passwords are different." })
    setBusy(true); setError(null)
    try {
      await api.reset(token, password)
      setUser(null)
      toast("Password changed. Log in with the new one.")
      navigate("/login", { replace: true })
    } catch (err) {
      setError({ field: err instanceof ApiError && err.code === "invalid_token" ? "token" : "pw", text: message(err) })
      setBusy(false)
    }
  }
  const dead = !token || error?.field === "token"
  return (
    <Frame title="New password">
      <form className="auth__box" noValidate onSubmit={submit}>
        <h1>Choose a new password</h1>
        {dead ? (
          <>
            <div className="alert alert--neg" role="alert"><strong>This reset link is invalid or has expired.</strong>Links work once, for 30 minutes.</div>
            <Link className="btn btn--primary btn--lg" to="/forgot-password">Ask for a new link</Link>
          </>
        ) : (
          <>
            <Password id="pw" label="New password" value={password} onChange={setPassword} autoComplete="new-password" error={error?.field === "pw" ? error.text : undefined} describedBy="rules" />
            <Rules password={password} />
            <Password id="pw2" label="Repeat it" value={again} onChange={setAgain} autoComplete="new-password" error={error?.field === "pw2" ? error.text : undefined} />
            <p className="auth__note">You’ll be logged out on every device.</p>
            <Submit busy={busy} busyText="Saving…">Save password</Submit>
          </>
        )}
      </form>
    </Frame>
  )
}
