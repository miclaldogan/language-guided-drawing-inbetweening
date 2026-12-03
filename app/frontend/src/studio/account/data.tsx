import { useState } from "react"
import { Link } from "react-router-dom"
import { api } from "../api"
import { useSession } from "../session"
import { Confirm, message, useToast } from "../ui"
import { useGuard } from "./reauth"

export function save(blob: Blob, name: string) {
  const a = document.createElement("a")
  a.href = URL.createObjectURL(blob); a.download = name; a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
}
export function Data() {
  const { user, setUser } = useSession()
  const guard = useGuard()
  const toast = useToast()
  const [ask, setAsk] = useState(false)
  const [busy, setBusy] = useState(false)
  return (
    <>
      <section className="card"><h2>Your data</h2>
        <div className="acc__row"><p>Profile, drawings, layered projects, plans, videos and security history as a ZIP. See the <Link className="textlink" to="/privacy">privacy notice</Link>.</p>
          <button className="btn" type="button" disabled={busy} onClick={async () => { setBusy(true); try { save(await guard(api.exportData), "cue-data.zip") } catch (e) { toast(message(e)) } setBusy(false) }}>{busy ? "Preparing…" : "Download my data"}</button></div>
      </section>
      <section className="card"><h2>Delete account</h2>
        {user!.deletion_requested_at
          ? <div className="acc__row"><p>Your account will be erased seven days after you asked.</p><button className="btn btn--primary" type="button" onClick={async () => { await api.restoreAccount(); setUser({ ...user!, deletion_requested_at: null }); toast("Your account stays") }}>Keep my account</button></div>
          : <div className="acc__row"><p>Everything is erased after seven days. Until then you can change your mind.</p><button className="btn btn--danger" type="button" onClick={() => setAsk(true)}>Delete account</button></div>}
      </section>
      {ask && <Confirm title="Delete your account?" text="Your drawings, projects and animations are erased after seven days. Other devices are logged out now." action="Delete account" onClose={() => setAsk(false)} onYes={async () => { await guard(api.deleteAccount); setUser({ ...user!, deletion_requested_at: new Date().toISOString() }) }} />}
    </>
  )
}
