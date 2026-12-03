import { useState, type FormEvent } from "react"
import { Mail, Smartphone, SquareAsterisk } from "lucide-react"
import { api, type Method } from "../api"
import { useSession } from "../session"
import { Confirm, Dialog, Failed, message, useLoad, useToast } from "../ui"
import { useGuard } from "./reauth"

const INFO = {
  totp: { icon: SquareAsterisk, name: "Authenticator app", help: "Google Authenticator, Aegis, 1Password and others. Works offline." },
  email: { icon: Mail, name: "Email code", help: "A six-digit code to your address at every sign-in." },
  sms: { icon: Smartphone, name: "Text message", help: "A six-digit code to your phone." },
} as const
type Kind = keyof typeof INFO

export function TwoStepSettings() {
  const { user } = useSession()
  const guard = useGuard()
  const toast = useToast()
  const { data, error, reload } = useLoad(api.security)
  const [totp, setTotp] = useState<{ secret: string; qr_svg: string } | null>(null)
  const [phone, setPhone] = useState(false)
  const [codes, setCodes] = useState<string[] | null>(null)
  const [off, setOff] = useState<Method | null>(null)
  async function attempt(fn: () => Promise<void>) { try { await guard(fn) } catch (e) { toast(message(e)) } }
  async function done(list: string[], text: string) { setTotp(null); setPhone(false); if (list.length) setCodes(list); toast(text); await reload() }
  const on = (k: Kind) => data?.mfa.includes(k)
  const begin = (k: Kind) => k === "totp" ? attempt(async () => setTotp(await api.beginTotp())) : k === "sms" ? setPhone(true)
    : attempt(async () => done((await api.enableEmailCodes()).codes, "Email codes are on"))
  if (error && !data) return <Failed what="Two-step verification" error={error} retry={reload} />
  return (
    <>
      {!user!.email_verified && <div className="alert alert--warn" style={{ marginBottom: 16 }}><strong>Confirm your email first.</strong>Two-step verification can be switched on after that.</div>}
      <section className="card"><h2>{data?.mfa.length ? "Two-step verification is on" : "Two-step verification is off"}</h2>
        {(Object.keys(INFO) as Kind[]).map((k) => {
          const { icon: Icon, name, help } = INFO[k]
          return (
            <div className="acc__row acc__row--line" key={k}>
              <div className="acc__who"><Icon /><div><b>{name}</b><span className="help">{k === "sms" && data?.phone ? data.phone : help}</span></div></div>
              {on(k) ? <button className="btn" type="button" onClick={() => setOff(k)}>Switch off</button> : <button className="btn" type="button" disabled={!data || !user!.email_verified} onClick={() => begin(k)}>Set up</button>}
            </div>
          )
        })}
      </section>
      {!!data?.mfa.length && (
        <section className="card"><h2>Recovery codes</h2>
          <div className="acc__row"><p>{data.recovery_codes_left} of 10 left. Each works once when you can’t get a code.</p><button className="btn" type="button" onClick={() => attempt(async () => done((await api.renewCodes()).codes, "New codes made; the old ones stopped working"))}>Make new codes</button></div>
        </section>
      )}
      {totp && <TotpDialog setup={totp} onClose={() => setTotp(null)} onDone={(c) => done(c, "Authenticator app is on")} />}
      {phone && <PhoneDialog onClose={() => setPhone(false)} onDone={(c) => done(c, "Text message codes are on")} />}
      {codes && <CodesDialog codes={codes} onClose={() => setCodes(null)} />}
      {off && <Confirm title={`Switch off ${INFO[off as Kind].name.toLowerCase()}?`} text={data!.mfa.length === 1 ? "Your account will be protected by one step only, and your recovery codes stop working." : "Your other methods stay on."} action="Switch off" onClose={() => setOff(null)} onYes={async () => { await guard(() => api.disableMfa(off)); await reload() }} />}
    </>
  )
}

function CodeField({ value, onChange, error, label }: { value: string; onChange: (v: string) => void; error: string; label: string }) {
  return <div className="field"><label htmlFor="tc">{label}</label><input className="input input--code" id="tc" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={value} onChange={(e) => onChange(e.target.value.replace(/\D/g, ""))} aria-invalid={!!error} aria-describedby={error ? "tc-e" : undefined} />{error && <p className="err" id="tc-e" role="alert">{error}</p>}</div>
}

function TotpDialog({ setup, onClose, onDone }: { setup: { secret: string; qr_svg: string }; onClose: () => void; onDone: (c: string[]) => void }) {
  const [code, setCode] = useState("")
  const [error, setError] = useState("")
  async function submit(e: FormEvent) {
    e.preventDefault()
    try { onDone((await api.confirmTotp(code)).codes) } catch (err) { setError(message(err)) }
  }
  return (
    <Dialog title="Set up your authenticator app" onClose={onClose}>
      <form onSubmit={submit} noValidate>
        <p>Scan this with the app, then enter the code it shows.</p>
        <div className="qr" role="img" aria-label="QR code for the authenticator app" dangerouslySetInnerHTML={{ __html: setup.qr_svg }} />
        <details><summary>Can’t scan it?</summary><p className="mono" style={{ wordBreak: "break-all" }}>{setup.secret.match(/.{1,4}/g)!.join(" ")}</p></details>
        <CodeField label="Six-digit code" value={code} onChange={setCode} error={error} />
        <div className="dialog__acts"><button className="btn" type="button" onClick={onClose}>Cancel</button><button className="btn btn--primary" type="submit" disabled={code.length < 6}>Switch on</button></div>
      </form>
    </Dialog>
  )
}

function PhoneDialog({ onClose, onDone }: { onClose: () => void; onDone: (c: string[]) => void }) {
  const guard = useGuard()
  const [phone, setPhone] = useState("+90")
  const [sent, setSent] = useState(false)
  const [code, setCode] = useState("")
  const [error, setError] = useState("")
  async function submit(e: FormEvent) {
    e.preventDefault()
    setError("")
    const number = phone.replace(/[\s()-]/g, "")
    if (!sent && !/^\+[1-9]\d{7,14}$/.test(number)) return setError("Start with the country code, for example +90 532 000 00 00.")
    try { if (sent) onDone((await api.confirmPhone(code)).codes); else { await guard(() => api.sendPhone(number)); setSent(true) } } catch (err) { setError(message(err)) }
  }
  return (
    <Dialog title="Set up text messages" onClose={onClose}>
      <form onSubmit={submit} noValidate>
        {sent ? <><p>We sent a code to {phone}.</p>{import.meta.env.DEV && <p className="help">No SMS service set up? <a className="textlink" href="/__outbox" target="_blank" rel="noreferrer">Open the local outbox</a></p>}<CodeField label="Code from the message" value={code} onChange={setCode} error={error} /></>
          : <div className="field"><label htmlFor="ph">Phone number</label><input className="input" id="ph" type="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} aria-invalid={!!error} aria-describedby={error ? "ph-e" : undefined} />{error && <p className="err" id="ph-e" role="alert">{error}</p>}</div>}
        <div className="dialog__acts"><button className="btn" type="button" onClick={onClose}>Cancel</button><button className="btn btn--primary" type="submit">{sent ? "Switch on" : "Send code"}</button></div>
      </form>
    </Dialog>
  )
}

function CodesDialog({ codes, onClose }: { codes: string[]; onClose: () => void }) {
  const [kept, setKept] = useState(false)
  const text = codes.join("\n")
  return (
    <Dialog title="Keep your recovery codes" onClose={() => kept && onClose()}>
      <p>Each code works once if you lose your other methods. They are not shown again.</p>
      <ul className="codes mono">{codes.map((c) => <li key={c}>{c}</li>)}</ul>
      <div className="acc__btns"><button className="btn" type="button" onClick={() => navigator.clipboard.writeText(text)}>Copy</button><a className="btn" download="cue-recovery-codes.txt" href={`data:text/plain,${encodeURIComponent(text)}`}>Download</a></div>
      <label className="approve" style={{ marginTop: 16 }}><input type="checkbox" checked={kept} onChange={(e) => setKept(e.target.checked)} /><span><b>I’ve kept them somewhere safe</b></span></label>
      <div className="dialog__acts"><button className="btn btn--primary" type="button" disabled={!kept} onClick={onClose}>Done</button></div>
    </Dialog>
  )
}
