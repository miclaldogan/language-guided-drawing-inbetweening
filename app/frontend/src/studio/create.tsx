import { useEffect, useRef, useState, type DragEvent } from "react"
import { Link, useNavigate } from "react-router-dom"
import { ArrowDown, ArrowLeftRight, ArrowRight, ArrowUp, ChevronLeft, ChevronRight, Images, PenLine, TriangleAlert, Upload, X } from "lucide-react"
import { api, drawingUrl, type Drawing, type Kind, type Plan, type StyleId, type Vocabulary } from "./api"
import { refreshCredits } from "./balance"
import { CreditBadge } from "./credits"
import { StylePicker } from "./stylize"
import { bareName, checkFile, PICTURES, name, Picker, useNewDrawing } from "./drawings"
import { message, useLoad, useTitle, useToast } from "./ui"

const KEY = "cue-draft"
type Draft = { start: Drawing | null; end: Drawing | null; text: string; style?: StyleId }
function stored(owner: string): Draft {
  try {
    const d = JSON.parse(sessionStorage.getItem(KEY) ?? "")
    if (d.owner === owner) return d
  } catch { /* no draft */ }
  return { start: null, end: null, text: "" }
}
const ORDER = ["First", "Then", "Last"]
const word = (i: number, n: number) => (i === 0 ? "First" : i === n - 1 ? "Last" : ORDER[1])
const REGION: Record<string, string> = { travel: "Travel", level: "Level", torso: "Torso", head: "Head", arms: "Arms" }
const EXAMPLES = ["Walk forward, then bow.", "Raise both arms, then hop forward.", "Step back, then the head drops."]

export function Create({ owner }: { owner: string }) {
  useTitle("New animation")
  const navigate = useNavigate()
  const [draft, setDraft] = useState(() => stored(owner))
  const [step, setStep] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [plan, setPlan] = useState<Plan | null>(null)
  const [planText, setPlanText] = useState("")
  const [unread, setUnread] = useState<string[]>([])
  const [refused, setRefused] = useState("")
  const [reading, setReading] = useState(false)
  const [approved, setApproved] = useState(false)
  const key = useRef(crypto.randomUUID())
  const vocabulary = useLoad(api.vocabulary)
  const styles = useLoad(api.styles)
  const billing = useLoad(api.billing)
  useEffect(() => sessionStorage.setItem(KEY, JSON.stringify({ ...draft, owner })), [draft, owner])
  // A stored draft may point at drawings that were deleted or used meanwhile.
  useEffect(() => {
    api.drawings().then((all) => setDraft((d) => {
      const keep = (x: Drawing | null) => (x && all.some((a) => a.id === x.id && !a.job_id) ? x : null)
      return { ...d, start: keep(d.start), end: keep(d.end) }
    }), () => {})
  }, [])
  const { start, end, text } = draft
  const style: StyleId = draft.style ?? "sketch"
  const cost = billing.data?.prices.generation_cost ?? 10
  const short = billing.data !== undefined && billing.data !== null && billing.data.balance < cost
  const both = !!start && !!end
  const stale = !!plan && planText !== text.trim()
  const alone = !text.trim()
  const ready = both && (alone || (!!plan && plan.events.length > 0 && !stale && approved && !refused))

  async function read() {
    const t = text.trim()
    setReading(true); setRefused(""); setApproved(false)
    try {
      const r = await api.preview(t)
      setPlan(r.plan); setUnread(r.unread); setPlanText(t)
    } catch (e) { setPlan(null); setUnread([]); setRefused(message(e)) } finally { setReading(false) }
  }
  async function change(actions: string[]) {
    const v = vocabulary.data!
    const next: Plan = { source: "user", events: actions.map((a, i) => ({ order: i + 1, action: a, region: v.actions.find((x) => x.id === a)!.region })) }
    setPlan(next); setPlanText(text.trim()); setApproved(false); setRefused(""); setUnread([])
    if (!actions.length) return
    try { const r = await api.validate(next); setRefused(r.valid ? "" : r.issues[0].message) } catch (e) { setRefused(message(e)) }
  }
  async function generate() {
    if (!ready || busy) return
    setBusy(true); setError("")
    try {
      const { job_id } = await api.submit(key.current, start!.id, end!.id, alone ? null : text.trim(), alone ? null : plan, style)
      sessionStorage.removeItem(KEY)
      void refreshCredits()
      navigate(`/app/animations/${job_id}`)
    } catch (e) { setError(message(e)); setBusy(false) }
  }
  const why = step === 0 ? (both ? "" : "Add both pictures to continue.") : step === 2 ? (short ? `You need ${cost} credits.` : `${cost} credits`) : alone ? "Pictures only" : stale ? "The plan is out of date." : refused ? "Change the plan." : !plan ? "Preview the plan first." : approved ? "Plan approved" : "Approve the plan to continue."
  return (
    <div className="builder">
      <header className="btop">
        <Link className="btn btn--ghost btn--icon" to="/app/animations" aria-label="Back to animations"><ChevronLeft /></Link>
        <h1 className="btop__name">New animation</h1><span className="pill pill--draft">Draft</span>
        <ol className="stepper" aria-label="Steps">{["Pictures", "Motion", "Style"].map((n, i) => <li key={n} aria-current={i === step ? "step" : undefined} className={i < step ? "is-done" : ""}>{n}</li>)}</ol>
        <div className="btop__end">
          <span className="btop__why" role="status">{why}</span>
          <CreditBadge cost={cost} />
          {step === 0 ? <button className="btn btn--primary" type="button" disabled={!both} onClick={() => setStep(1)}>Continue to motion<ChevronRight /></button>
            : step === 1 ? <><button className="btn btn--ghost" type="button" onClick={() => setStep(0)}>Change pictures</button><span className="btop__sep" aria-hidden="true" /><button className="btn btn--primary" type="button" disabled={!ready} onClick={() => setStep(2)}>Continue to style<ChevronRight /></button></>
            : <><button className="btn btn--ghost" type="button" onClick={() => setStep(1)}>Change motion</button><span className="btop__sep" aria-hidden="true" />{short ? <Link className="btn btn--primary" to="/app/credits">Get credits</Link> : <button className="btn btn--primary" type="button" disabled={!ready || busy} onClick={generate}>{busy ? "Sending…" : `Generate · ${cost} credits`}</button>}</>}
        </div>
      </header>
      {step === 0 ? (
        <div className="bpanels">
          <aside className="panel">
            <div className="panel__group"><h2>Two pictures</h2><p className="help">The first and the last frame of your clip: photos or drawings. Cue draws the fourteen in between.</p></div>
            <div className="panel__group"><h2>What works</h2><ul className="req"><li><span>Format</span><span>PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF</span></li><li><span>Size</span><span>up to 25 MB</span></li><li><span>Dimensions</span><span>any, resized if needed</span></li><li><span>Output</span><span>512 × 320</span></li></ul></div>
            <div className="panel__group"><h2>Same person</h2><p className="help">Both pictures should show the same person or character, at the same scale, on a plain background.</p></div>
          </aside>
          <main className="canvas" id="main">
            <div className="slots">
              <Slot kind="start_drawing" value={start} other={end} onChange={(d) => setDraft((x) => ({ ...x, start: d }))} />
              <div className="link"><span /><Swap start={start} end={end} onDone={(a, b) => setDraft((x) => ({ ...x, start: a, end: b }))} /><span /></div>
              <Slot kind="end_drawing" value={end} other={start} onChange={(d) => setDraft((x) => ({ ...x, end: d }))} />
            </div>
          </main>
        </div>
      ) : step === 2 ? (
        <div className="bpanels">
          <aside className="panel">
            <div className="panel__group"><h2>Style</h2><p className="help">Every frame, your two pictures included, is drawn in this style.</p></div>
            <div className="panel__group"><h2>Cost</h2><p className="help">{cost} credits. If the animation fails or you cancel it, they come back.{billing.data && <> You have {billing.data.balance}.</>}</p></div>
          </aside>
          <main className="canvas" id="main">
            {error && <div className="alert alert--neg" role="alert" style={{ marginBottom: 16 }}><strong>The animation wasn’t started.</strong>{error}</div>}
            {styles.data ? <StylePicker value={style} onChange={(s) => setDraft({ ...draft, style: s })} styles={styles.data} /> : <div className="skel" style={{ height: 160 }} />}
          </main>
        </div>
      ) : (
        <div className="bpanels">
          <aside className="panel">
            <div className="panel__group field">
              <label htmlFor="ins">What happens in between?</label>
              <textarea className="textarea" id="ins" maxLength={1000} value={text} placeholder="Walk forward, then bow." onChange={(e) => setDraft({ ...draft, text: e.target.value })} onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && text.trim()) void read() }} />
              <button className="btn" type="button" disabled={alone || reading} onClick={read}>{reading ? "Reading…" : plan && !stale ? "Read again" : "Preview plan"}</button>
              <p className="help">English, up to three motions in order. Leave it empty to let the pictures decide.</p>
            </div>
            <div className="panel__group"><h2>Try</h2><div className="chips">{EXAMPLES.map((x) => <button key={x} className="chip" type="button" onClick={() => setDraft({ ...draft, text: x })}>{x}</button>)}</div></div>
            {!alone && plan && plan.events.length > 0 && !stale && !refused && (
              <label className="approve panel__group"><input type="checkbox" checked={approved} onChange={(e) => setApproved(e.target.checked)} /><span><b>This is the order I mean</b><span className="help">Saved with the animation. Today’s model doesn’t follow the order yet.</span></span></label>
            )}
          </aside>
          <main className="canvas" id="main">
            <div className="pair"><div className="drawing"><img src={drawingUrl(start!.id)} alt="First picture" /></div><span className="pair__arrow"><ArrowRight /></span><div className="drawing"><img src={drawingUrl(end!.id)} alt="Last picture" /></div><span className="pair__text">16 frames, yours first and last</span></div>
            {error && <div className="alert alert--neg" role="alert" style={{ marginBottom: 16 }}><strong>The animation wasn’t started.</strong>{error}</div>}
            {refused && <div className="alert alert--warn" role="alert" style={{ marginBottom: 16 }}><strong>That can’t be a plan yet.</strong>{refused}</div>}
            {unread.length > 0 && !stale && <div className="alert alert--neu" role="status" style={{ marginBottom: 16 }}><strong>Not read: {unread.map((u) => `“${u}”`).join(", ")}</strong>Only the motions below are in the plan.</div>}
            <section className="plancard">
              <div className="plancard__head"><h2>Motion plan</h2>{stale && <span className="muted">Out of date. Preview it again.</span>}</div>
              {alone ? <p className="muted">No instruction. Cue goes from the first drawing to the last with even timing.</p>
                : vocabulary.data ? <Editor v={vocabulary.data} plan={plan} stale={stale} onChange={change} />
                : vocabulary.error ? <p className="err">{vocabulary.error.message}</p> : <div className="skel skel-lane" />}
            </section>
          </main>
        </div>
      )}
    </div>
  )
}

function Editor({ v, plan, stale, onChange }: { v: Vocabulary; plan: Plan | null; stale: boolean; onChange: (a: string[]) => void }) {
  const actions = plan?.events.map((e) => e.action) ?? []
  const info = (id: string) => v.actions.find((a) => a.id === id)!
  const taken = new Set(actions.map((a) => info(a).region))
  const move = (i: number, by: number) => { const a = [...actions]; [a[i], a[i + by]] = [a[i + by], a[i]]; onChange(a) }
  const n = actions.length
  return (
    <>
      {n > 0 && (
        <div className={`lanes${stale ? " is-stale" : ""}`} aria-hidden="true" style={{ marginBottom: 16 }}>
          <div className="lane lane--head" style={{ "--cols": n } as React.CSSProperties}><div />{actions.map((_, i) => <div key={i}>{word(i, n)}</div>)}</div>
          {v.regions.map((r) => (
            <div className="lane" key={r} style={{ "--cols": n } as React.CSSProperties}>
              <div className="lane__name">{REGION[r] ?? r}</div>
              {taken.has(r) ? actions.map((a, i) => <div className="lane__cell" key={i}>{info(a).region === r && <div className="cue"><span className="cue__n">{i + 1}</span><span className="cue__a">{info(a).label}</span></div>}</div>) : <div className="lane__cell lane__cell--follow" style={{ gridColumn: "2/-1" }}><span>Follows the drawings</span></div>}
            </div>
          ))}
        </div>
      )}
      {n === 0 && <p className="muted">Preview the sentence, or pick the motions yourself.</p>}
      <ol className="steps" style={{ marginTop: n ? 0 : 12 }}>
        {actions.map((a, i) => (
          <li key={a}><span className="cue__n">{i + 1}</span><span><b style={{ fontWeight: 600 }}>{word(i, n)}: {info(a).label}</b><small>{info(a).end_state}</small></span>
            <button className="btn btn--ghost btn--icon" type="button" aria-label={`Move ${info(a).label} earlier`} disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp /></button>
            <button className="btn btn--ghost btn--icon" type="button" aria-label={`Move ${info(a).label} later`} disabled={i === n - 1} onClick={() => move(i, 1)}><ArrowDown /></button>
            <button className="btn btn--ghost btn--icon" type="button" aria-label={`Remove ${info(a).label}`} onClick={() => onChange(actions.filter((x) => x !== a))}><X /></button>
          </li>
        ))}
      </ol>
      <div className="acts" role="group" aria-label="Add a motion">
        {v.regions.map((r) => (
          <div className="acts__row" key={r}><span>{REGION[r] ?? r}</span><div className="chips">{v.actions.filter((a) => a.region === r).map((a) => <button key={a.id} className="chip" type="button" disabled={taken.has(r) || n >= v.max_events || a.conflicts_with.some((c) => actions.includes(c))} onClick={() => onChange([...actions, a.id])}>{a.label}</button>)}</div></div>
        ))}
      </div>
    </>
  )
}

function Swap({ start, end, onDone }: { start: Drawing | null; end: Drawing | null; onDone: (a: Drawing, b: Drawing) => void }) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  return (
    <button className="btn" type="button" aria-label="Swap start and end" disabled={!start || !end || busy} onClick={async () => {
      setBusy(true)
      try {
        const [a, b] = await Promise.all([api.copyDrawing(end!.id, "start_drawing"), api.copyDrawing(start!.id, "end_drawing")])
        onDone(a, b)
        await Promise.allSettled([api.deleteDrawing(start!.id), api.deleteDrawing(end!.id)])
      } catch (e) { toast(message(e)) } finally { setBusy(false) }
    }}><ArrowLeftRight /></button>
  )
}

function Slot({ kind, value, other, onChange }: { kind: Kind; value: Drawing | null; other: Drawing | null; onChange: (d: Drawing | null) => void }) {
  const label = kind === "start_drawing" ? "First picture" : "Last picture"
  const [busy, setBusy] = useState("")
  const [error, setError] = useState("")
  const [over, setOver] = useState(false)
  const [open, setOpen] = useState<"" | "pick">("")
  const draw = useNewDrawing()
  const input = useRef<HTMLInputElement>(null)
  async function take(file?: File | null) {
    if (!file) return
    const bad = checkFile(file)
    if (bad) return setError(bad)
    setBusy(file.name); setError("")
    try { onChange(await api.upload(kind, file, bareName(file.name))) } catch (e) { setError(message(e)) } finally { setBusy("") }
  }
  const drop = {
    onDragOver: (e: DragEvent) => { e.preventDefault(); setOver(true) },
    onDragLeave: () => setOver(false),
    onDrop: (e: DragEvent) => { e.preventDefault(); setOver(false); void take(e.dataTransfer.files[0]) },
  }
  return (
    <section className="slot" aria-label={label} {...drop}>
      <div className="slot__head"><h2>{label}</h2>{value && <span className="pill pill--done">Ready</span>}</div>
      {busy ? <div className="slot__prog" role="status"><b style={{ fontWeight: 500 }}>{busy}</b><div className="skel" style={{ height: 6 }} /><span className="muted">Uploading…</span></div>
        : value ? <><div className="drawing"><img src={drawingUrl(value.id)} alt={name(value)} /></div><div className="slot__file"><span>{name(value)} · {value.width} × {value.height}</span><span className="slot__btns"><button className="btn btn--ghost" type="button" onClick={() => onChange(null)}>Remove</button></span></div></>
        : error ? <div className="slot__drop is-err" role="alert"><TriangleAlert /><b style={{ color: "inherit" }}>{error}</b><button className="textlink" type="button" onClick={() => input.current?.click()}>Choose another file</button></div>
        : <div className={`slot__drop${over ? " is-over" : ""}`}><Upload /><span><b>Drop an image or </b><button className="textlink" style={{ fontSize: 14 }} type="button" onClick={() => input.current?.click()}>browse</button></span><span>Any common image, shown at 8:5</span></div>}
      {!value && !busy && <div className="slot__alt"><button className="btn" type="button" onClick={() => draw(label, { for: kind, ...(other && { other: other.id }) }, other ? { width: other.width, height: other.height } : undefined)}><PenLine />Draw it here</button><button className="btn" type="button" onClick={() => setOpen("pick")}><Images />My drawings</button></div>}
      <input ref={input} type="file" accept={PICTURES} hidden aria-label={`${label} file`} onChange={(e) => { void take(e.target.files?.[0]); e.target.value = "" }} />
      {open === "pick" && <Picker kind={kind} exclude={other ? [other.id] : []} onPick={(d) => { setError(""); onChange(d) }} onClose={() => setOpen("")} />}
    </section>
  )
}
