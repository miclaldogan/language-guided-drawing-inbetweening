import { useRef, useState, type FormEvent } from "react"
import { api, ApiError, type Prefs } from "../api"
import { useSession } from "../session"
import { Avatar, message, useToast } from "../ui"

export function Profile() {
  const { user, setUser, bumpAvatar } = useSession()
  const toast = useToast()
  const [name, setName] = useState(user!.display_name ?? "")
  const [handle, setHandle] = useState(user!.username ?? "")
  const [bio, setBio] = useState(user!.bio ?? "")
  const [error, setError] = useState("")
  const input = useRef<HTMLInputElement>(null)
  async function save(e: FormEvent) {
    e.preventDefault()
    setError("")
    if (handle && !/^[a-z0-9_]{3,30}$/.test(handle)) return setError("3 to 30 small letters, digits or _.")
    try { setUser(await api.updateMe({ display_name: name.trim() || null, username: handle || null, bio: bio.trim() || null })); toast("Profile saved") }
    catch (err) { if (err instanceof ApiError && err.code === "username_taken") setError(err.message); else toast(message(err)) }
  }
  async function picture(file?: File) {
    try {
      if (file) await api.setAvatar(file); else await api.removeAvatar()
      setUser({ ...user!, has_avatar: !!file }); bumpAvatar()
    } catch (err) { toast(message(err)) }
  }
  return (
    <>
      <section className="card"><h2>Picture</h2>
        <div className="acc__row"><Avatar size={72} /><div className="acc__btns"><button className="btn" type="button" onClick={() => input.current?.click()}>{user!.has_avatar ? "Change" : "Upload"}</button>{user!.has_avatar && <button className="btn btn--ghost" type="button" onClick={() => picture()}>Remove</button>}</div></div>
        <input ref={input} type="file" hidden accept="image/png,image/jpeg,image/webp" aria-label="Profile picture" onChange={(e) => { const f = e.target.files?.[0]; if (f) void picture(f); e.target.value = "" }} />
      </section>
      <section className="card"><h2>Profile</h2>
        <form className="form" onSubmit={save} noValidate>
          <div className="field"><label htmlFor="nm">Name</label><input className="input" id="nm" autoComplete="name" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} /></div>
          <div className="field"><label htmlFor="un">Username</label><input className="input" id="un" autoComplete="username" maxLength={30} value={handle} onChange={(e) => setHandle(e.target.value.toLowerCase())} aria-invalid={!!error} aria-describedby={error ? "un-e" : undefined} />{error && <p className="err" id="un-e" role="alert">{error}</p>}</div>
          <div className="field"><label htmlFor="bio">About you</label><textarea className="textarea" id="bio" maxLength={280} value={bio} onChange={(e) => setBio(e.target.value)} /><p className="help">{280 - bio.length} characters left</p></div>
          <button className="btn btn--primary" type="submit">Save profile</button>
        </form>
      </section>
    </>
  )
}

function usePrefs() {
  const { user, setUser } = useSession()
  const toast = useToast()
  const set = async (preferences: Prefs) => {
    const before = user!
    setUser({ ...before, preferences: { ...before.preferences, ...preferences } })
    try { setUser(await api.updateMe({ preferences })); toast("Saved") } catch (e) { setUser(before); toast(message(e)) }
  }
  return [user!.preferences, set] as const
}
function Check({ label, help, on, onChange }: { label: string; help?: string; on?: boolean; onChange: (v: boolean) => void }) {
  return <label className="approve"><input type="checkbox" checked={!!on} onChange={(e) => onChange(e.target.checked)} /><span><b>{label}</b>{help && <span className="help">{help}</span>}</span></label>
}
export function Notifications() {
  const [p, set] = usePrefs()
  return (
    <section className="card"><h2>Email me when</h2>
      <div className="form">
        <Check label="An animation is ready" on={p.mail_job_done} onChange={(v) => set({ mail_job_done: v })} />
        <Check label="An animation failed" on={p.mail_job_failed} onChange={(v) => set({ mail_job_failed: v })} />
      </div>
      <p className="help" style={{ marginTop: 12 }}>Security alerts are always sent. Notices also appear under the bell.</p>
    </section>
  )
}
export function Preferences() {
  const [p, set] = usePrefs()
  const zone = p.time_zone ?? Intl.DateTimeFormat().resolvedOptions().timeZone
  const zones = Intl.supportedValuesOf("timeZone")
  return (
    <>
      <section className="card"><h2>Display</h2>
        <div className="form">
          <div className="field"><label htmlFor="tz">Time zone</label><select className="input" id="tz" value={zone} onChange={(e) => set({ time_zone: e.target.value })}>{[...new Set([zone, ...zones])].map((z) => <option key={z}>{z}</option>)}</select></div>
          <Check label="Reduce motion" help="Fewer transitions, and results don’t play by themselves." on={p.reduced_motion} onChange={(v) => set({ reduced_motion: v })} />
        </div>
      </section>
      <section className="card"><h2>New drawings</h2>
        <div className="form">
          <div className="field"><label htmlFor="cs">Page size</label><select className="input" id="cs" value={`${p.canvas_width ?? 1280}x${p.canvas_height ?? 800}`} onChange={(e) => { const [w, h] = e.target.value.split("x").map(Number); void set({ canvas_width: w, canvas_height: h }) }}>{["1024x640", "1280x800", "1920x1200", "2048x1280"].map((s) => <option key={s} value={s}>{s.replace("x", " × ")}</option>)}</select></div>
        </div>
      </section>
    </>
  )
}
