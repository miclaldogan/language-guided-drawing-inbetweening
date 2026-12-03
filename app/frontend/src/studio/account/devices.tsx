import { Monitor, Smartphone } from "lucide-react"
import { api } from "../api"
import { Failed, message, useLoad, useToast, when } from "../ui"

export function device(ua: string | null) {
  if (!ua) return "Unknown device"
  const os = /iPhone|iPad/.test(ua) ? "iOS" : /Android/.test(ua) ? "Android" : /Windows/.test(ua) ? "Windows" : /Mac OS/.test(ua) ? "macOS" : /Linux/.test(ua) ? "Linux" : ""
  const app = /Edg\//.test(ua) ? "Edge" : /Firefox/.test(ua) ? "Firefox" : /Chrome/.test(ua) ? "Chrome" : /Safari/.test(ua) ? "Safari" : ua.split(/[ /]/)[0]
  return os ? `${app} on ${os}` : app
}
export function Sessions() {
  const toast = useToast()
  const { data, error, reload } = useLoad(api.sessions)
  const end = async (id?: string) => { try { await api.endSession(id); toast(id ? "Device logged out" : "Other devices logged out"); await reload() } catch (e) { toast(message(e)) } }
  return (
    <section className="card"><h2>Where you’re logged in</h2>
      {error && !data && <Failed what="Devices" error={error} retry={reload} />}
      {data?.map((s) => (
        <div className="acc__row acc__row--line" key={s.id}>
          <div className="acc__who">{/Mobi|Android|iPhone/.test(s.user_agent ?? "") ? <Smartphone /> : <Monitor />}<div><b>{device(s.user_agent)}</b><span className="help">{s.ip ?? "Unknown address"}, active {when(s.last_seen_at)}</span></div></div>
          {s.current ? <span className="pill pill--done">This device</span> : <button className="btn" type="button" onClick={() => end(s.id)}>Log out</button>}
        </div>
      ))}
      {(data?.length ?? 0) > 1 && <button className="btn btn--danger" type="button" style={{ marginTop: 16 }} onClick={() => end()}>Log out everywhere else</button>}
    </section>
  )
}

const EVENT: Record<string, string> = {
  sign_up: "Account created", sign_in: "Logged in", new_device: "Logged in on a new device", password_changed: "Password changed", password_reset: "Password reset",
  email_changed: "Email changed", mfa_on: "Two-step method switched on", mfa_off: "Two-step method switched off", recovery_used: "Recovery code used", recovery_renewed: "New recovery codes",
  identity_linked: "Account connected", identity_unlinked: "Account disconnected", deletion_requested: "Account deletion requested", deletion_cancelled: "Account deletion cancelled",
}
export function History() {
  const { data, error, reload } = useLoad(api.events)
  return (
    <section className="card"><h2>Security history</h2>
      {error && !data && <Failed what="Security history" error={error} retry={reload} />}
      {data?.map((e, i) => (
        <div className="acc__row acc__row--line" key={i}><div><b>{EVENT[e.kind] ?? e.kind}{e.detail ? `: ${e.detail}` : ""}</b><span className="help">{device(e.user_agent)}, {e.ip}</span></div><span className="help">{when(e.created_at)}</span></div>
      ))}
    </section>
  )
}
