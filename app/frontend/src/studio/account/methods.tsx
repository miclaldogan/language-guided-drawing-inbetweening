import { useState, type FormEvent } from "react"
import { useLocation } from "react-router-dom"
import { api, ApiError, type Provider } from "../api"
import { PROBLEMS, PROVIDER, ProviderIcon } from "../auth"
import { useSession } from "../session"
import { Failed, message, Password, useLoad, useToast, when } from "../ui"
import { useGuard } from "./reauth"

export function Methods() {
  const { user, setUser } = useSession()
  const toast = useToast()
  const guard = useGuard()
  const { data, error, reload } = useLoad(async () => { const [s, p] = await Promise.all([api.security(), api.providers()]); return { ...s, providers: p.providers } })
  const q = new URLSearchParams(useLocation().search)
  const problem = PROBLEMS[q.get("problem") ?? ""]?.(q.get("provider") === "github" ? "GitHub" : "Google")
  const [email, setEmail] = useState("")
  const [current, setCurrent] = useState("")
  const [next, setNext] = useState("")
  const [bad, setBad] = useState<{ field: string; text: string } | null>(null)
  async function run(fn: () => Promise<unknown>, done: string) {
    try { await guard(fn); toast(done); await reload() } catch (e) { toast(message(e)) }
  }
  async function savePassword(e: FormEvent) {
    e.preventDefault()
    setBad(null)
    if (next.length < 8) return setBad({ field: "next", text: "Use at least 8 characters." })
    try {
      if (user!.has_password) await api.changePassword(current, next)
      else { await guard(() => api.addPassword(next)); setUser({ ...user!, has_password: true }) }
      setCurrent(""); setNext(""); toast("Password saved. Other devices were logged out.")
    } catch (err) { setBad({ field: err instanceof ApiError && err.code === "wrong_password" ? "cur" : "next", text: message(err) }) }
  }
  return (
    <>
      {problem && <div className="alert alert--neg" role="alert" style={{ marginBottom: 16 }}><strong>{problem}</strong></div>}
      <section className="card"><h2>Email</h2>
        <div className="acc__row"><div><b>{user!.email}</b><span className={`pill ${user!.email_verified ? "pill--done" : "pill--draft"}`} style={{ marginLeft: 8 }}>{user!.email_verified ? "Confirmed" : "Not confirmed"}</span></div>{!user!.email_verified && <button className="btn" type="button" onClick={() => run(api.resendVerification, "Link sent")}>Send the link again</button>}</div>
        <form className="form" style={{ marginTop: 16 }} noValidate onSubmit={(e) => { e.preventDefault(); void run(() => api.changeEmail(email), `If the address is free, a link is on its way to it.`).then(() => setEmail("")) }}>
          <div className="field"><label htmlFor="ne">New email address</label><input className="input" id="ne" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
          <button className="btn" type="submit" disabled={!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())}>Change email</button>
        </form>
      </section>
      <section className="card"><h2>Connected accounts</h2>
        {error && <Failed what="Sign-in methods" error={error} retry={reload} />}
        {(["google", "github"] as Provider[]).map((p) => {
          const own = data?.identities.find((i) => i.provider === p)
          const offered = data?.providers.includes(p)
          return (
            <div className="acc__row acc__row--line" key={p}>
              <div className="acc__who"><ProviderIcon p={p} /><div><b>{PROVIDER[p]}</b><span className="help">{own ? `${own.email}, since ${when(own.created_at)}` : offered === false ? "Not set up on this server" : "Not connected"}</span></div></div>
              {own ? <button className="btn" type="button" onClick={() => run(() => api.unlink(p), `${PROVIDER[p]} disconnected`)}>Disconnect</button>
                : <button className="btn" type="button" disabled={!offered} onClick={async () => { try { location.assign((await guard(() => api.link(p))).url) } catch (e) { toast(message(e)) } }}>Connect</button>}
            </div>
          )
        })}
      </section>
      <section className="card"><h2>{user!.has_password ? "Change password" : "Add a password"}</h2>
        <form className="form" onSubmit={savePassword} noValidate>
          {user!.has_password && <Password id="cur" label="Current password" value={current} onChange={setCurrent} autoComplete="current-password" error={bad?.field === "cur" ? bad.text : undefined} />}
          <Password id="next" label="New password" value={next} onChange={setNext} autoComplete="new-password" error={bad?.field === "next" ? bad.text : undefined} />
          <button className="btn" type="submit" disabled={!next || (user!.has_password && !current)}>Save password</button>
        </form>
      </section>
    </>
  )
}
