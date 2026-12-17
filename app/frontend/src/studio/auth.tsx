import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react"
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom"
import Cue from "@/lib/cue"
import { api, ApiError, type Method, type Provider } from "./api"
import { useSession } from "./session"
import { Mark, message, Password, useTitle, useToast } from "./ui"
import { at, SHOWCASE } from "../lib/site"

const MIN = 8
export const PROVIDER: Record<Provider, string> = { google: "Google", github: "GitHub" }
export const PROBLEMS: Record<string, (p: string) => string> = {
  expired: () => "That sign-in took too long or was opened elsewhere. Try again.",
  cancelled: (p) => `You cancelled at ${p}.`,
  provider: (p) => `${p} didn’t answer as expected. Try again.`,
  unverified: (p) => `${p} hasn’t verified your email address, so it can’t be used here.`,
  exists: (p) => `An account with this email already exists. Log in, then connect ${p} under Account.`,
  taken: (p) => `This ${p} account is already connected to a Cue account.`,
}
export function ProviderIcon({ p }: { p: Provider }) {
  return p === "google" ? (
    <svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#4285F4" d="M22.6 12.2c0-.7-.1-1.4-.2-2H12v3.9h6a5.1 5.1 0 0 1-2.2 3.3v2.8h3.6c2-1.9 3.2-4.7 3.2-8z" /><path fill="#34A853" d="M12 23c3 0 5.5-1 7.4-2.7l-3.6-2.8c-1 .7-2.3 1.1-3.8 1.1-2.9 0-5.4-2-6.2-4.6H2.1v2.9A11 11 0 0 0 12 23z" /><path fill="#FBBC05" d="M5.8 14a6.6 6.6 0 0 1 0-4.2V7H2.1a11 11 0 0 0 0 9.9z" /><path fill="#EA4335" d="M12 5.3c1.6 0 3.1.6 4.2 1.7l3.2-3.2A11 11 0 0 0 2.1 7l3.7 2.9C6.6 7.300 9.100 5.300 12 5.300z" /></svg>
  ) : (
    <svg viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M8 0a8 8 0 0 0-2.500 15.600c.400.100.500-.200.500-.400v-1.400c-2.200.500-2.700-1-2.700-1-.400-.900-.900-1.200-.900-1.200-.700-.500.100-.500.100-.500.800.100 1.200.800 1.200.800.700 1.300 1.900.900 2.300.700.100-.500.300-.900.500-1.100-1.800-.200-3.600-.900-3.600-4 0-.900.300-1.600.800-2.100-.100-.200-.400-1 .100-2.100 0 0 .700-.200 2.200.800a7.500 7.500 0 0 1 4 0c1.500-1 2.200-.800 2.200-.800.400 1.100.200 1.900.100 2.100.500.600.800 1.300.800 2.100 0 3.100-1.900 3.700-3.700 3.900.300.300.600.800.600 1.500v2.200c0 .200.100.500.500.400A8 8 0 0 0 8 0z" /></svg>
  )
}

export function Frame({ title, children }: { title: string; children: ReactNode }) {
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

function Terms({ on, onChange, error }: { on: boolean; onChange: (on: boolean) => void; error: string }) {
  return (
    <div className="field">
      <label className="approve"><input id="terms" type="checkbox" required checked={on} onChange={(e) => onChange(e.target.checked)} aria-invalid={!!error} aria-describedby={error ? "terms-e" : undefined} />
        <span>I accept the <Link className="textlink" to="/terms" target="_blank">terms</Link> and the <Link className="textlink" to="/privacy" target="_blank">privacy notice</Link>.</span></label>
      {error && <p className="err" id="terms-e" role="alert">{error}</p>}
    </div>
  )
}
const TERMS_MISSING = "Accept the terms and the privacy notice to continue."

export function FinishSignUp() {
  const { user, setUser, ready } = useSession()
  const navigate = useNavigate()
  const [who, setWho] = useState<{ provider: Provider; email: string } | null>(null)
  const [name, setName] = useState("")
  const [accepted, setAccepted] = useState(false)
  const [missing, setMissing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [over, setOver] = useState("")
  useEffect(() => {
    api.signup().then((s) => { setWho(s); setName(s.name ?? "") }, (e) => setOver(message(e)))
  }, [])
  if (ready && user) return <Navigate to="/app" replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    if (!accepted) { setMissing(true); document.getElementById("terms")?.focus(); return }
    setBusy(true); setError("")
    try {
      setUser(await api.finishSignup(name.trim() || null))
      navigate("/app", { replace: true })
    } catch (err) {
      if (err instanceof ApiError && err.code === "signup_expired") setOver(err.message)
      else if (err instanceof ApiError && err.code === "email_taken") navigate(`/login?problem=exists&provider=${who!.provider}`, { replace: true })
      else setError(message(err))
      setBusy(false)
    }
  }
  async function cancel() {
    setError("")
    try { await api.cancelSignup(); navigate("/login", { replace: true }) } catch (err) { setError(message(err)) }
  }
  return (
    <Frame title="Finish creating your account">
      <form className="auth__box" noValidate onSubmit={submit}>
        <h1>Finish creating your account</h1>
        {over ? <><div className="alert alert--neg" role="alert"><strong>{over}</strong></div><Link className="btn btn--primary btn--lg" to="/login">Start again</Link></>
          : who && (
            <>
              <p className="auth__note">You don’t have a Cue account yet. Check your details; nothing is created until you confirm.</p>
              {error && <div className="alert alert--neg" role="alert"><strong>{error}</strong></div>}
              <div className="field"><label htmlFor="em">Email from {PROVIDER[who.provider]}</label><input className="input" id="em" value={who.email} readOnly /></div>
              <div className="field"><label htmlFor="nm">Name <span className="muted" style={{ fontWeight: 400 }}>(optional)</span></label><input className="input" id="nm" autoComplete="name" maxLength={80} autoFocus value={name} onChange={(e) => setName(e.target.value)} /></div>
              <Terms on={accepted} onChange={(on) => { setAccepted(on); setMissing(false) }} error={missing ? TERMS_MISSING : ""} />
              <Submit busy={busy} busyText="Creating…">Create account</Submit>
              <button className="btn btn--lg" type="button" disabled={busy} onClick={cancel}>Cancel</button>
            </>
          )}
      </form>
    </Frame>
  )
}

export function Enter({ create }: { create: boolean }) {
  const { user, ready, setUser } = useSession()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/app"
  const [name, setName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [accepted, setAccepted] = useState(false)
  const [missing, setMissing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ field: "email" | "password" | "form"; text: string } | null>(null)
  useEffect(() => setError(null), [create])
  const [providers, setProviders] = useState<Provider[]>([])
  useEffect(() => { api.providers().then((p) => setProviders(p.providers), () => {}) }, [])
  const back = new URLSearchParams(useLocation().search)
  const problem = PROBLEMS[back.get("problem") ?? ""]?.(back.get("provider") === "github" ? "GitHub" : "Google")
  if (ready && user) return <Navigate to={from} replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) return fail("email", "Enter an email address like name@example.com.")
    const problem = create ? passwordProblem(password, email) : password ? "" : "Enter your password."
    if (problem) return fail("password", problem)
    if (create && !accepted) { setError(null); setMissing(true); document.getElementById("terms")?.focus(); return }
    setBusy(true); setError(null)
    try {
      if (create) setUser(await api.register(email, password, name.trim() || null))
      else {
        const r = await api.login(email, password)
        if (!r.user) return navigate("/two-step", { state: { from }, replace: true })
        setUser(r.user)
      }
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
        {SHOWCASE ? <div className="alert alert--neu" role="note"><span><strong>This is a showcase of Cue.</strong> Log in with the demo account you were given to see the examples.</span></div> : (
          <nav className="seg" aria-label="Account" data-tab={create ? "create" : "login"}>
            <span className="seg__thumb" aria-hidden="true" />
            <button type="button" aria-selected={!create} aria-current={!create ? "page" : undefined} onClick={() => navigate("/login", { state: { from }, replace: true })}>Log in</button>
            <button type="button" aria-selected={create} aria-current={create ? "page" : undefined} onClick={() => navigate("/register", { state: { from }, replace: true })}>Create account</button>
          </nav>
        )}
        {problem && !error && <div className="alert alert--neg" role="alert"><strong>{problem}</strong></div>}
        {providers.length > 0 && (
          <>
            <div className="auth__providers">{providers.map((p) => <a key={p} className="btn btn--lg" href={at(`/api/auth/oauth/${p}/start`)}><ProviderIcon p={p} />Continue with {PROVIDER[p]}</a>)}</div>
            <p className="auth__or"><span>or with your email</span></p>
          </>
        )}
        {error?.field === "form" && <div className="alert alert--neg" role="alert"><strong>{error.text}</strong></div>}
        {create && <div className="field"><label htmlFor="nm">Name <span className="muted" style={{ fontWeight: 400 }}>(optional)</span></label><input className="input" id="nm" autoComplete="name" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} /></div>}
        <div className="field">
          <label htmlFor="em">Email</label>
          <input className="input" id="em" type="email" autoComplete="email" inputMode="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} aria-invalid={error?.field === "email"} aria-describedby={error?.field === "email" ? "em-e" : undefined} />
          {error?.field === "email" && <p className="err" id="em-e" role="alert">{error.text}</p>}
        </div>
        <Password id="pw" label="Password" value={password} onChange={setPassword} autoComplete={create ? "new-password" : "current-password"} error={error?.field === "password" ? error.text : undefined} describedBy={create ? "rules" : undefined}>
          {!create && !SHOWCASE && <Link to="/forgot-password" state={{ email }}>Forgot password?</Link>}
        </Password>
        {create && <><Rules password={password} email={email} /><Terms on={accepted} onChange={(on) => { setAccepted(on); setMissing(false) }} error={missing ? TERMS_MISSING : ""} /></>}
        <Submit busy={busy} busyText={create ? "Creating…" : "Logging in…"}>{create ? "Create account" : "Log in"}</Submit>
      </form>
    </Frame>
  )
}

const WAYS: Record<Method, string> = { totp: "Authenticator app", email: "Email code", sms: "Text message", recovery: "Recovery code" }
export function TwoStep() {
  const { setUser } = useSession()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/app"
  const [ways, setWays] = useState<Method[] | null>(null)
  const [way, setWay] = useState<Method>("totp")
  const [sent, setSent] = useState<Method | null>(null)
  const [code, setCode] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [over, setOver] = useState(false)
  useEffect(() => { api.secondStep().then((r) => { setWays(r.mfa); setWay(r.mfa[0]) }, () => setOver(true)) }, [])
  useEffect(() => { setCode(""); setError("") }, [way])
  const asks = way === "email" || way === "sms"
  async function send() {
    setError("")
    try { await api.sendSecondStep(way as "email" | "sms"); setSent(way) } catch (e) { setError(message(e)) }
  }
  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true); setError("")
    try {
      const r = await api.finishSecondStep(way, code.trim())
      setUser(r.user)
      navigate(from, { replace: true })
    } catch (err) {
      if (err instanceof ApiError && err.code === "challenge_expired") setOver(true)
      setError(message(err)); setBusy(false)
    }
  }
  return (
    <Frame title="Two-step verification">
      <form className="auth__box" onSubmit={submit} noValidate>
        <h1>Two-step verification</h1>
        {over ? <><div className="alert alert--neg" role="alert"><strong>{error || "The sign-in took too long."}</strong></div><Link className="btn btn--primary btn--lg" to="/login">Start again</Link></>
          : ways && (
            <>
              {ways.length > 1 && <div className="filter" role="group" aria-label="Method">{ways.map((w) => <button key={w} type="button" aria-pressed={way === w} onClick={() => setWay(w)}>{WAYS[w]}</button>)}</div>}
              {asks && sent !== way ? <button className="btn btn--primary btn--lg" type="button" onClick={send}>{way === "email" ? "Email me a code" : "Text me a code"}</button> : (
                <>
                  <div className="field"><label htmlFor="code">{way === "totp" ? "Code from your app" : way === "recovery" ? "One of your recovery codes" : way === "email" ? "Code from the email" : "Code from the message"}</label>
                    <input className="input input--code" id="code" autoFocus key={way} autoComplete="one-time-code" inputMode={way === "recovery" ? "text" : "numeric"} maxLength={24} value={code} onChange={(e) => setCode(e.target.value)} aria-invalid={!!error} aria-describedby={error ? "code-e" : undefined} /></div>
                  <Submit busy={busy} busyText="Checking…">Continue</Submit>
                </>
              )}
              {error && <p className="err" id="code-e" role="alert">{error}</p>}
              {asks && sent === way && <p className="auth__note">{import.meta.env.DEV && <>No mail or SMS service set up? <a className="textlink" href={at("/__outbox")} target="_blank" rel="noreferrer">Open the local outbox</a>. </>}<button className="textlink" type="button" onClick={send}>Send another code</button></p>}
            </>
          )}
      </form>
    </Frame>
  )
}

export function VerifyEmail() {
  const { user, retry } = useSession()
  const { hash } = useLocation()
  const [token] = useState(() => new URLSearchParams(hash.slice(1)).get("token") ?? "")
  const [state, setState] = useState<"" | "done" | string>("")
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (hash) window.history.replaceState(window.history.state, "", "/verify-email") }, [hash])
  return (
    <Frame title="Confirm your email">
      <div className="auth__box">
        <h1>{state === "done" ? "Your email is confirmed" : "Confirm your email"}</h1>
        {state === "done" ? <Link className="btn btn--primary btn--lg" to={user ? "/app" : "/login"}>{user ? "Open the studio" : "Log in"}</Link>
          : state || !token ? <><div className="alert alert--neg" role="alert"><strong>{state || "This link is invalid or has expired."}</strong></div><Link className="btn btn--primary btn--lg" to="/app/account">Send a new link</Link></>
          : <button className="btn btn--primary btn--lg" type="button" disabled={busy} onClick={async () => {
              setBusy(true)
              try { await api.verifyEmail(token); setState("done"); retry() } catch (e) { setState(message(e)) }
            }}>Confirm this address</button>}
      </div>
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
            {import.meta.env.DEV && <p className="auth__note">Local demo: no mail is sent. <a className="textlink" href={at("/__outbox")} target="_blank" rel="noreferrer">Open the local outbox</a></p>}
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
