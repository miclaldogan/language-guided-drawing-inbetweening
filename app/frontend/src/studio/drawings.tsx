import { useEffect, useRef, useState, type FormEvent, type PointerEvent } from "react"
import { Link } from "react-router-dom"
import { Eraser, PenLine, Pencil, Trash2, Undo2, Upload } from "lucide-react"
import Cue from "@/lib/cue"
import { api, drawingUrl, type Drawing, type Kind } from "./api"
import { Confirm, Dialog, Failed, message, Skeletons, useLoad, useTitle, useToast, when } from "./ui"

export function Pair() {
  return (
    <div className="empty__pair" aria-hidden="true">
      <div className="drawing" dangerouslySetInnerHTML={{ __html: Cue.drawFigure(Cue.START, { width: 3, label: "" }) }} /><span />
      <div className="drawing" dangerouslySetInnerHTML={{ __html: Cue.drawFigure(Cue.END, { width: 3, label: "" }) }} />
    </div>
  )
}

export function checkFile(file: File) {
  if (!["image/png", "image/jpeg"].includes(file.type)) return `${file.name} isn’t a PNG or JPEG.`
  if (file.size > 10 * 1024 * 1024) return `${file.name} is larger than 10 MB.`
  return ""
}
export const bareName = (n: string) => n.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim()

/* A 1280 × 800 page to draw on. The other keyframe can shine through, as on a light table. */
type Line = { points: [number, number, number][]; size: number; erase: boolean }
export function Pad({ title, under, onSave, onClose }: { title: string; under?: string | null; onSave: (png: Blob) => Promise<void>; onClose: () => void }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const lines = useRef<Line[]>([])
  const live = useRef<Line | null>(null)
  const [count, setCount] = useState(0)
  const [erase, setErase] = useState(false)
  const [size, setSize] = useState(5)
  const [onion, setOnion] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  function paint(line: Line, from = 1) {
    const g = canvas.current!.getContext("2d")!
    g.globalCompositeOperation = line.erase ? "destination-out" : "source-over"
    g.strokeStyle = "#15111a"; g.lineCap = g.lineJoin = "round"
    if (line.points.length === 1) { const [x, y] = line.points[0]; g.beginPath(); g.arc(x, y, line.size / 2, 0, 7); g.fillStyle = "#15111a"; g.fill() }
    for (let i = Math.max(from, 1); i < line.points.length; i++) {
      const [a, b] = [line.points[i - 1], line.points[i]]
      g.lineWidth = line.size * (line.erase ? 4 : 0.5 + b[2])
      g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke()
    }
  }
  function redraw() {
    canvas.current!.getContext("2d")!.clearRect(0, 0, 1280, 800)
    lines.current.forEach((l) => paint(l))
    setCount(lines.current.length)
  }
  function at(e: { clientX: number; clientY: number; pressure: number; pointerType: string }): [number, number, number] {
    const r = canvas.current!.getBoundingClientRect()
    return [((e.clientX - r.left) / r.width) * 1280, ((e.clientY - r.top) / r.height) * 800, e.pointerType === "pen" ? e.pressure : 0.5]
  }
  function down(e: PointerEvent) {
    if (e.button) return
    e.currentTarget.setPointerCapture(e.pointerId)
    live.current = { points: [at(e)], size, erase }
    lines.current.push(live.current)
    if (!erase) paint(live.current)
  }
  function move(e: PointerEvent) {
    if (!live.current) return
    const from = live.current.points.length
    const all = e.nativeEvent.getCoalescedEvents?.() ?? []
    ;(all.length ? all : [e.nativeEvent]).forEach((p) => live.current!.points.push(at(p)))
    paint(live.current, from)
  }
  function up() { live.current = null; setCount(lines.current.length) }
  useEffect(() => {
    const undo = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key === "z") { e.preventDefault(); lines.current.pop(); redraw() } }
    addEventListener("keydown", undo)
    return () => removeEventListener("keydown", undo)
  }, [])
  async function save() {
    setBusy(true); setError("")
    const page = document.createElement("canvas")
    page.width = 1280; page.height = 800
    const g = page.getContext("2d")!
    g.fillStyle = "#fff"; g.fillRect(0, 0, 1280, 800); g.drawImage(canvas.current!, 0, 0)
    try { await onSave(await new Promise<Blob>((ok, no) => page.toBlob((b) => (b ? ok(b) : no(new Error())), "image/png"))); onClose() } catch (e) { setError(message(e)); setBusy(false) }
  }
  return (
    <Dialog title={title} onClose={onClose} wide>
      <div className="pad">
        <div className="pad__page">
          {under && onion && <img src={under} alt="" />}
          <canvas ref={canvas} width={1280} height={800} aria-label="Drawing page" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} />
        </div>
        <div className="pad__bar">
          <div className="filter" role="group" aria-label="Tool">
            <button type="button" aria-pressed={!erase} onClick={() => setErase(false)}>Pencil</button>
            <button type="button" aria-pressed={erase} onClick={() => setErase(true)}>Eraser</button>
          </div>
          <label className="toggle">Width <input type="range" min={2} max={16} value={size} onChange={(e) => setSize(+e.target.value)} /></label>
          {under && <label className="toggle"><input type="checkbox" checked={onion} onChange={(e) => setOnion(e.target.checked)} />Show the other drawing</label>}
          <button className="btn btn--ghost" type="button" disabled={!count} onClick={() => { lines.current.pop(); redraw() }}><Undo2 />Undo</button>
          <button className="btn btn--ghost" type="button" disabled={!count} onClick={() => { lines.current = []; redraw() }}><Eraser />Clear</button>
        </div>
        {error && <p className="err" role="alert">{error}</p>}
      </div>
      <div className="dialog__acts"><button className="btn" type="button" onClick={onClose}>Cancel</button><button className="btn btn--primary" type="button" disabled={!count || busy} onClick={save}>{busy ? "Saving…" : "Save drawing"}</button></div>
    </Dialog>
  )
}

export function Drawings() {
  useTitle("My drawings")
  const toast = useToast()
  const { data, error, reload } = useLoad(api.drawings)
  const [filter, setFilter] = useState("")
  const [query, setQuery] = useState("")
  const [edit, setEdit] = useState<Drawing | null>(null)
  const [doomed, setDoomed] = useState<Drawing | null>(null)
  const [pad, setPad] = useState(false)
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  async function add(files: File[]) {
    setBusy(true)
    let n = 0
    for (const file of files) {
      const bad = checkFile(file)
      if (bad) { toast(bad); continue }
      try { await api.upload("start_drawing", file, bareName(file.name)); n++ } catch (e) { toast(`${file.name}: ${message(e)}`) }
    }
    setBusy(false)
    if (n) { toast(n === 1 ? "Drawing added" : `${n} drawings added`); await reload() }
  }
  const shown = data?.filter((d) => (!filter || (filter === "used") === !!d.job_id) && name(d).toLowerCase().includes(query.trim().toLowerCase())) ?? []
  return (
    <>
      <div className="titlerow">
        <div><h1>My drawings</h1><p className="titlerow__sub">{data ? `${data.length} ${data.length === 1 ? "drawing" : "drawings"}. Only you can see them.` : "Loading…"}</p></div>
        <div className="titlerow__acts">
          <button className="btn" type="button" onClick={() => setPad(true)}><PenLine />Draw</button>
          <button className="btn btn--primary" type="button" disabled={busy} onClick={() => input.current?.click()}><Upload />{busy ? "Uploading…" : "Upload"}</button>
          <input ref={input} type="file" accept="image/png,image/jpeg" multiple hidden onChange={(e) => { void add([...(e.target.files ?? [])]); e.target.value = "" }} />
        </div>
      </div>
      {error && !data && <Failed what="Your drawings" error={error} retry={reload} />}
      {!data && !error && <Skeletons n={6} className="draws" />}
      {data?.length === 0 && <div className="empty"><Pair /><p>No drawings yet. Upload a PNG or JPEG, or draw one here.</p><button className="btn" type="button" onClick={() => setPad(true)}><PenLine />Draw</button></div>}
      {!!data?.length && (
        <>
          <div className="tools">
            <div className="filter" role="group" aria-label="Show">{[["", "All"], ["free", "Not used yet"], ["used", "In an animation"]].map(([id, label]) => <button key={id} type="button" aria-pressed={filter === id} onClick={() => setFilter(id)}>{label}</button>)}</div>
            <input className="input" type="search" aria-label="Search drawings" placeholder="Search drawings" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
          {shown.length === 0 && <div className="empty"><p>Nothing matches.</p></div>}
          <div className="draws">
            {shown.map((d) => (
              <article className="draw" key={d.id}>
                <div className="drawing"><img src={drawingUrl(d.id)} alt={name(d)} loading="lazy" /></div>
                <div className="draw__cap"><span className="draw__name">{name(d)}</span><span className="draw__meta">{when(d.created_at)} · {d.width} × {d.height}</span></div>
                <div className="draw__acts">
                  <button className="btn btn--ghost" type="button" onClick={() => setEdit(d)}><Pencil />Rename</button>
                  {d.job_id ? <Link className="btn btn--ghost" to={`/app/animations/${d.job_id}`}>Animation</Link> : <button className="btn btn--danger" type="button" onClick={() => setDoomed(d)} aria-label={`Delete ${name(d)}`}><Trash2 />Delete</button>}
                </div>
              </article>
            ))}
          </div>
        </>
      )}
      {pad && <Pad title="New drawing" onClose={() => setPad(false)} onSave={async (png) => { await api.upload("start_drawing", png, "Sketch"); await reload(); toast("Drawing saved") }} />}
      {edit && <Rename drawing={edit} onClose={() => setEdit(null)} onDone={reload} />}
      {doomed && <Confirm title="Delete this drawing?" text={`“${name(doomed)}” is removed. This can’t be undone.`} action="Delete" onClose={() => setDoomed(null)} onYes={async () => { await api.deleteDrawing(doomed.id); await reload(); toast("Drawing deleted") }} />}
    </>
  )
}
export const name = (d: Drawing) => d.title || "Untitled drawing"

function Rename({ drawing, onClose, onDone }: { drawing: Drawing; onClose: () => void; onDone: () => Promise<void> }) {
  const [title, setTitle] = useState(drawing.title ?? "")
  const [error, setError] = useState("")
  async function save(e: FormEvent) {
    e.preventDefault()
    if (!title.trim()) return setError("Give the drawing a name.")
    try { await api.renameDrawing(drawing.id, title.trim()); await onDone(); onClose() } catch (err) { setError(message(err)) }
  }
  return (
    <Dialog title="Rename drawing" onClose={onClose}>
      <form onSubmit={save}>
        <div className="field"><label htmlFor="dn">Name</label><input className="input" id="dn" autoFocus maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} aria-invalid={!!error} />{error && <p className="err" role="alert">{error}</p>}</div>
        <div className="dialog__acts"><button className="btn" type="button" onClick={onClose}>Cancel</button><button className="btn btn--primary" type="submit">Save</button></div>
      </form>
    </Dialog>
  )
}

/* Choose one of the existing drawings for a slot. A drawing already used by an animation, or
 * uploaded for the other end, is copied: an animation owns its two drawings. */
export function Picker({ kind, exclude, onPick, onClose }: { kind: Kind; exclude: string[]; onPick: (d: Drawing) => void; onClose: () => void }) {
  const { data, error, reload } = useLoad(api.drawings)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState("")
  const rows = data?.filter((d) => !exclude.includes(d.id)) ?? []
  return (
    <Dialog title="Choose from my drawings" onClose={onClose} wide>
      {error && <Failed what="Your drawings" error={error} retry={reload} />}
      {problem && <p className="err" role="alert">{problem}</p>}
      {data && rows.length === 0 && <p>You have no other drawings yet.</p>}
      <div className="picker">
        {rows.map((d) => (
          <div key={d.id}>
            <button className="drawing" type="button" disabled={busy} aria-label={`Use ${name(d)}`} onClick={async () => {
              setBusy(true)
              try { onPick(d.kind === kind && !d.job_id ? d : await api.copyDrawing(d.id, kind)); onClose() } catch (e) { setProblem(message(e)); setBusy(false) }
            }}><img src={drawingUrl(d.id)} alt="" loading="lazy" /></button>
            <span className="draw__name" style={{ marginTop: 6, fontSize: 13 }}>{name(d)}</span>
          </div>
        ))}
      </div>
      <div className="dialog__acts"><button className="btn" type="button" onClick={onClose}>Close</button></div>
    </Dialog>
  )
}
