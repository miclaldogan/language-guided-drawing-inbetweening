import { createContext, useCallback, useContext, useEffect, useId, useRef, useState, type ReactNode } from "react"
import { Check, CircleAlert, CircleDashed, Eye, EyeOff, LoaderCircle, X } from "lucide-react"
import { ApiError, type Job, type Status } from "./api"
import { useSession } from "./session"
import { at } from "../lib/site"

export function Mark() {
  return (
    <svg viewBox="0 0 40 28" aria-hidden="true">
      <rect x="1" y="4" width="14" height="20" rx="2" fill="none" stroke="currentColor" strokeWidth="2" />
      <rect x="25" y="4" width="14" height="20" rx="2" fill="none" stroke="currentColor" strokeWidth="2" />
      <circle cx="20" cy="14" r="3" fill="#ff488b" />
    </svg>
  )
}

const STATUS: Record<Status, { label: string; icon: ReactNode }> = {
  queued: { label: "Queued", icon: <CircleDashed /> },
  running: { label: "Running", icon: <LoaderCircle /> },
  done: { label: "Done", icon: <Check /> },
  failed: { label: "Failed", icon: <CircleAlert /> },
  cancelled: { label: "Cancelled", icon: <X /> },
}
export function Pill({ status }: { status: Status }) {
  return <span className={`pill pill--${status}`}>{STATUS[status].icon}{STATUS[status].label}</span>
}

export const message = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong.")
export const jobTitle = (j: Job) => j.command_text?.replace(/\.$/, "") || j.inference_params?.title || "Untitled animation"
export const isExample = (j: Job) => j.inference_params?.example === true
export const isActive = (s: Status) => s === "queued" || s === "running"

export function Avatar({ size = 26 }: { size?: number }) {
  const { user, avatar } = useSession()
  const name = user!.display_name || user!.email
  return <span className="avatar" aria-hidden="true" style={{ width: size, height: size, fontSize: size * 0.42 }}>{user!.has_avatar ? <img src={at(`/api/account/avatar?v=${avatar}`)} alt="" /> : name[0]?.toLocaleUpperCase("tr")}</span>
}

let zone: string | undefined
export const setTimeZone = (z?: string) => { zone = z }
export function when(iso: string) {
  const d = new Date(iso)
  const day = (x: Date) => Date.parse(new Intl.DateTimeFormat("en-CA", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit" }).format(x))
  const days = Math.round((day(new Date()) - day(d)) / 864e5)
  const t = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: zone }).format(d)
  if (days === 0) return `Today, ${t}`
  if (days === 1) return `Yesterday, ${t}`
  return `${new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: zone }).format(d)}, ${t}`
}
export function duration(s: number) {
  if (s < 10) return `${s.toFixed(1)} s`
  const m = Math.floor(s / 60)
  return `${m ? `${m} min ` : ""}${Math.round(s % 60)} s`
}

/* Loading, data and error of one request, with a reload that keeps the old data on screen. */
export function useLoad<T>(load: () => Promise<T>, key = "") {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const fn = useRef(load)
  fn.current = load
  const reload = useCallback(async () => {
    try {
      setData(await fn.current())
      setError(null)
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "unknown", "Something went wrong."))
    }
  }, [])
  useEffect(() => { setData(null); void reload() }, [key, reload])
  return { data, error, reload, setData }
}
export function usePoll(active: boolean, tick: () => void, ms = 1500) {
  const fn = useRef(tick)
  fn.current = tick
  useEffect(() => {
    if (!active) return
    const t = setInterval(() => { if (!document.hidden) fn.current() }, ms)
    return () => clearInterval(t)
  }, [active, ms])
}
export function useTitle(text: string) {
  useEffect(() => { document.title = `${text} — Cue` }, [text])
}

const ToastContext = createContext<(text: string) => void>(() => {})
export const useToast = () => useContext(ToastContext)
export function ToastHost({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<{ text: string; n: number } | null>(null)
  const show = useCallback((text: string) => setToast({ text, n: Date.now() }), [])
  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), 3400)
    return () => clearTimeout(t)
  }, [toast])
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div role="status">{toast && <div className="toast" key={toast.n}>{toast.text}</div>}</div>
    </ToastContext.Provider>
  )
}

export function Dialog({ title, onClose, wide, alert, children }: { title: string; onClose: () => void; wide?: boolean; alert?: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog ref={ref} className={`dialog${wide ? " dialog--wide" : ""}`} aria-labelledby={id} role={alert ? "alertdialog" : undefined}
      onCancel={(e) => { e.preventDefault(); onClose() }} onMouseDown={(e) => { if (e.target === ref.current) onClose() }}>
      <div className="dialog__in"><h2 id={id}>{title}</h2>{children}</div>
    </dialog>
  )
}

export function Confirm({ title, text, action, onYes, onClose }: { title: string; text: string; action: string; onYes: () => Promise<void>; onClose: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  return (
    <Dialog title={title} onClose={onClose} alert>
      <p>{text}</p>
      {error && <p className="err" role="alert">{error}</p>}
      <div className="dialog__acts">
        <button className="btn" type="button" autoFocus onClick={onClose}>Keep</button>
        <button className="btn btn--destructive" type="button" disabled={busy} onClick={async () => {
          setBusy(true)
          try { await onYes(); onClose() } catch (e) { setError(message(e)); setBusy(false) }
        }}>{action}</button>
      </div>
    </Dialog>
  )
}

export function Password({ id, label, value, onChange, autoComplete, error, describedBy, children }: { id: string; label: string; value: string; onChange: (v: string) => void; autoComplete: string; error?: string; describedBy?: string; children?: ReactNode }) {
  const [shown, setShown] = useState(false)
  return (
    <div className="field">
      <div className="auth__row"><label htmlFor={id}>{label}</label>{children}</div>
      <div className="pw">
        <input className="input" id={id} type={shown ? "text" : "password"} autoComplete={autoComplete} value={value} required
          onChange={(e) => onChange(e.target.value)} aria-invalid={!!error} aria-describedby={error ? `${id}-e` : describedBy} />
        <button type="button" onClick={() => setShown(!shown)} aria-label={shown ? "Hide password" : "Show password"} aria-pressed={shown}>{shown ? <EyeOff /> : <Eye />}</button>
      </div>
      {error && <p className="err" id={`${id}-e`} role="alert">{error}</p>}
    </div>
  )
}

export function Failed({ what, error, retry }: { what: string; error: ApiError; retry: () => void }) {
  return (
    <div className="alert alert--neg" role="alert">
      <strong>{what} couldn’t be loaded.</strong>{error.message}
      <div className="alert__actions"><button className="btn" type="button" onClick={retry}>Try again</button></div>
    </div>
  )
}
export function Skeletons({ n = 4, className = "lib" }: { n?: number; className?: string }) {
  return (
    <div className={className} aria-busy="true" aria-label="Loading">
      {Array.from({ length: n }, (_, i) => <div key={i}><div className="skel" style={{ aspectRatio: "8/5" }} /><div className="skel" style={{ height: 14, width: "70%", marginTop: 12 }} /></div>)}
    </div>
  )
}
