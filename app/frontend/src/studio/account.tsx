import { useState, type FormEvent } from "react"
import { api, ApiError } from "./api"
import { useSession } from "./session"
import { message, Password, useTitle, useToast } from "./ui"

export function Account() {
  useTitle("Account")
  const { user, setUser } = useSession()
  const toast = useToast()
  const [name, setName] = useState(user!.display_name ?? "")
  const [current, setCurrent] = useState("")
  const [next, setNext] = useState("")
  const [error, setError] = useState<{ field: string; text: string } | null>(null)
  async function saveName(e: FormEvent) {
    e.preventDefault()
    try { setUser(await api.rename(name.trim() || null)); toast("Name saved") } catch (err) { toast(message(err)) }
  }
  async function savePassword(e: FormEvent) {
    e.preventDefault()
    setError(null)
    if (next.length < 8) return setError({ field: "next", text: "Use at least 8 characters." })
    try {
      await api.changePassword(current, next)
      setCurrent(""); setNext("")
      toast("Password changed. Other devices were logged out.")
    } catch (err) {
      setError({ field: err instanceof ApiError && err.code === "wrong_password" ? "current" : "next", text: message(err) })
    }
  }
  return (
    <>
      <div className="titlerow"><div><h1>Account</h1><p className="titlerow__sub">{user!.email}</p></div></div>
      <div className="twocol">
        <section className="card"><h2>Profile</h2>
          <form className="form" onSubmit={saveName}>
            <div className="field"><label htmlFor="nm">Name</label><input className="input" id="nm" autoComplete="name" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} /></div>
            <button className="btn" type="submit" style={{ justifySelf: "start" }} disabled={(user!.display_name ?? "") === name.trim()}>Save name</button>
          </form>
        </section>
        <section className="card"><h2>Password</h2>
          <form className="form" onSubmit={savePassword} noValidate>
            <input type="hidden" autoComplete="username" value={user!.email} readOnly />
            <Password id="cur" label="Current password" value={current} onChange={setCurrent} autoComplete="current-password" error={error?.field === "current" ? error.text : undefined} />
            <Password id="next" label="New password" value={next} onChange={setNext} autoComplete="new-password" error={error?.field === "next" ? error.text : undefined} />
            <button className="btn" type="submit" style={{ justifySelf: "start" }} disabled={!current || !next}>Change password</button>
          </form>
        </section>
      </div>
    </>
  )
}
