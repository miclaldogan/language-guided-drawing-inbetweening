import { createContext, useCallback, useContext, useRef, useState, type FormEvent, type ReactNode } from "react"
import { api, ApiError } from "../api"
import { useSession } from "../session"
import { Dialog, message, Password } from "../ui"

/* Runs a sensitive call; when the server wants confirmation, asks for it and runs the call again. */
type Guard = <T>(fn: () => Promise<T>) => Promise<T>
const Context = createContext<Guard>((fn) => fn())
export const useGuard = () => useContext(Context)
export class Declined extends ApiError { constructor() { super(0, "declined", "Not confirmed.") } }

export function ReauthHost({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const settle = useRef<((ok: boolean) => void) | null>(null)
  const guard = useCallback<Guard>(async (fn) => {
    try { return await fn() } catch (e) {
      if (!(e instanceof ApiError) || e.code !== "reauth_required") throw e
      const ok = await new Promise<boolean>((resolve) => { settle.current = resolve; setOpen(true) })
      setOpen(false)
      if (!ok) throw new Declined()
      return fn()
    }
  }, [])
  return <Context.Provider value={guard}>{children}{open && <Ask done={(ok) => settle.current?.(ok)} />}</Context.Provider>
}

function Ask({ done }: { done: (ok: boolean) => void }) {
  const { user } = useSession()
  const [value, setValue] = useState("")
  const [sent, setSent] = useState(false)
  const [app, setApp] = useState(false)
  const [error, setError] = useState("")
  const byPassword = user!.has_password && !app
  async function submit(e: FormEvent) {
    e.preventDefault()
    try { await api.reauth(byPassword ? { password: value } : { code: value.trim() }); done(true) } catch (err) { setError(message(err)) }
  }
  return (
    <Dialog title="Confirm that it’s you" onClose={() => done(false)}>
      <form onSubmit={submit} noValidate>
        {byPassword ? <Password id="re" label="Password" value={value} onChange={setValue} autoComplete="current-password" error={error} /> : (
          <div className="field"><label htmlFor="re">{user!.has_password ? "Code from your app" : "Code from your email or app"}</label><input className="input input--code" id="re" autoFocus inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={value} onChange={(e) => setValue(e.target.value)} aria-invalid={!!error} aria-describedby={error ? "re-e" : undefined} />{error && <p className="err" id="re-e" role="alert">{error}</p>}</div>
        )}
        <p style={{ marginTop: 10 }}>{user!.has_password
          ? <button className="textlink" type="button" onClick={() => { setApp(!app); setValue(""); setError("") }}>{app ? "Use your password" : "Use your authenticator app"}</button>
          : <button className="textlink" type="button" onClick={async () => { try { await api.sendReauth(); setSent(true); setError("") } catch (e) { setError(message(e)) } }}>{sent ? "Sent. Send again" : "Email me a code"}</button>}</p>
        <div className="dialog__acts"><button className="btn" type="button" onClick={() => done(false)}>Cancel</button><button className="btn btn--primary" type="submit" disabled={!value}>Confirm</button></div>
      </form>
    </Dialog>
  )
}
