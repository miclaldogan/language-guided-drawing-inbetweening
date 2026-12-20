import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom"
import { Brush as BrushIcon, ChevronLeft, Circle, Download, Eraser, FlipHorizontal2, Hand, Lasso, Maximize, Minus, Move, PaintBucket, Pipette, Redo2, RotateCw, Save, Fingerprint, Square, SquareDashed, Type, Undo2, ZoomIn, ZoomOut } from "lucide-react"
import { api, ApiError, drawingUrl, type Kind, type Project } from "../api"
import { save as download } from "../account/data"
import { checkFile, PICTURES, stash } from "../drawings"
import { useSession } from "../session"
import { Dialog, message, useTitle, useToast } from "../ui"
import { png } from "./engine/canvas"
import { dropDraft, finished, fromProject, preview, readDraft, toOra, toProject, writeDraft } from "./engine/files"
import { newLayer, Studio, type Tool } from "./engine/studio"
import type { Pt } from "./engine/view"
import { BrushPanel, ColourPanel, GuidePanel, LayerPanel, PenPanel } from "./panels"
import { loadSettings, storeSettings } from "./settings"
import "./draw.css"
import { at } from "../../lib/site"

const TOOLS: [Tool, string, string, typeof Move][] = [
  ["brush", "Brush", "B", BrushIcon], ["erase", "Eraser", "E", Eraser], ["smudge", "Smudge", "S", Fingerprint], ["fill", "Fill", "G", PaintBucket], ["pick", "Pick a colour", "I", Pipette],
  ["rect", "Select a rectangle", "M", SquareDashed], ["lasso", "Lasso", "L", Lasso], ["move", "Move and transform", "V", Move],
  ["line", "Line", "U", Minus], ["box", "Rectangle", "", Square], ["oval", "Ellipse", "", Circle], ["text", "Text", "T", Type], ["hand", "Move the page", "H", Hand],
]

export default function DrawStudio() {
  const { id = "" } = useParams()
  return <Room key={id} id={id} />
}

function Room({ id }: { id: string }) {
  const { user } = useSession()
  const [query] = useSearchParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [s] = useState(() => new Studio())
  useSyncExternalStore(s.subscribe, s.snapshot)
  const [project, setProject] = useState<Project | null>(null)
  const [problem, setProblem] = useState("")
  const [saved, setSaved] = useState(0)
  const [busy, setBusy] = useState("")
  const [conflict, setConflict] = useState(false)
  const [menu, setMenu] = useState<"" | "export" | "use" | "versions" | "size">("")
  const [tab, setTab] = useState("brush")
  const [panels, setPanels] = useState(() => innerWidth > 720)
  const [textAt, setTextAt] = useState<Pt | null>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const importing = useRef<HTMLInputElement>(null)
  const draftKey = `${user!.id}/${id}`
  const slot = query.get("for") as Kind | null
  const other = query.get("other")
  useTitle(project?.title ?? "Drawing studio")
  const unsaved = s.revision !== saved

  // ------------------------------------------------------------- open
  useEffect(() => {
    let alive = true
    loadSettings(s, user!.id)
    s.onNotice = toast
    s.onText = setTextAt
    ;(async () => {
      try {
        const p = await api.project(id)
        const draft = await readDraft(draftKey)
        let doc, restored = false
        if (draft && draft.base === p.version) { doc = await fromProject(draft.blob); restored = true }
        else if (p.version) doc = await fromProject(await api.projectFile(id))
        else {
          doc = { layers: [newLayer(p.width, p.height, "Drawing")], active: 0, w: p.width, h: p.height }
          const from = query.get("from")
          if (from) {
            const img = await load(drawingUrl(from)), l = doc.layers[0], k = Math.min(p.width / img.naturalWidth, p.height / img.naturalHeight)
            l.g.drawImage(img, (p.width - img.naturalWidth * k) / 2, (p.height - img.naturalHeight * k) / 2, img.naturalWidth * k, img.naturalHeight * k)
          }
        }
        if (!alive) return
        s.open(doc)
        setProject(p); setSaved(restored || (!p.version && !!query.get("from")) ? -1 : s.revision)
        if (restored) toast("Your unsaved changes are back")
        else if (draft) { // made from an older version: keep it, as its own drawing
          const copy = await api.createProject(`${p.title} (unsaved changes)`.slice(0, 120), doc.w, doc.h)
          await writeDraft(`${user!.id}/${copy.id}`, { ...draft, base: 0 }); await dropDraft(draftKey)
          toast("Unsaved changes from an older version were kept as a separate drawing")
        }
      } catch (e) { if (alive) setProblem(e instanceof ApiError ? e.message : "This drawing couldn’t be opened.") }
    })()
    if (other) load(drawingUrl(other)).then((i) => { if (alive) { s.onion = i; s.paint(); s.changed() } }, () => toast("The other drawing couldn’t be loaded."))
    return () => { alive = false }
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => (project && canvas.current ? s.attach(canvas.current) : undefined), [s, project === null]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { const t = setTimeout(() => storeSettings(s, user!.id), 400); return () => clearTimeout(t) }, [s.options, s.brushes, s.pen]) // eslint-disable-line react-hooks/exhaustive-deps

  // ------------------------------------------------------------- keep
  const projectRef = useRef(project); projectRef.current = project
  const savedRef = useRef(saved); savedRef.current = saved
  useEffect(() => {
    if (!project || !unsaved || s.floating) return
    const t = setTimeout(async () => {
      try { await writeDraft(draftKey, { base: projectRef.current!.version, at: Date.now(), blob: await toProject(s) }) } catch { /* private mode: no device storage */ }
    }, 1500)
    return () => clearTimeout(t)
  }, [s.revision, s.floating, project]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (s.revision !== savedRef.current) e.preventDefault() }
    addEventListener("beforeunload", warn)
    return () => removeEventListener("beforeunload", warn)
  }, [s])
  const saving = useRef<Promise<boolean> | null>(null)
  const save = useCallback(async (base?: number) => {
    if (saving.current) return saving.current
    const run = async () => {
      setBusy("Saving…")
      s.settle()
      const revision = s.revision
      try {
        const p = await api.saveProject(id, base ?? projectRef.current!.version, s.w, s.h, ...await Promise.all([toProject(s), preview(s)]))
        setProject(p); projectRef.current = p; setSaved(revision)
        if (s.revision === revision) await dropDraft(draftKey)
        return true
      } catch (e) {
        if (e instanceof ApiError && e.code === "version_conflict") setConflict(true)
        else toast(message(e))
        return false
      } finally { setBusy("") }
    }
    saving.current = run().finally(() => { saving.current = null })
    return saving.current
  }, [id, s, draftKey, toast])
  async function leave(to: string) { if (s.revision !== savedRef.current && !(await save())) return; navigate(to) }
  async function use(kind: Kind) {
    setMenu("")
    if (!(await save())) return
    setBusy("Preparing…")
    try {
      stash(user!.id, kind, await api.upload(kind, await finished(s), project!.title))
      navigate("/app/new")
    } catch (e) { toast(message(e)) } finally { setBusy("") }
  }
  async function exportAs(type: "png" | "clear" | "jpeg" | "ora") {
    setMenu("")
    s.settle()
    const blob = type === "ora" ? await toOra(s) : type === "jpeg" ? await png(s.flat(true), "image/jpeg", 0.92) : await png(s.flat(type === "png"))
    download(blob, `${project!.title}.${type === "clear" ? "png" : type === "jpeg" ? "jpg" : type}`)
  }
  async function addPicture(file: File) {
    const bad = checkFile(file)
    if (bad) return toast(bad)
    try { s.place(await createImageBitmap(file), file.name.replace(/\.[^.]+$/, "")) } catch { toast("This picture couldn’t be read.") }
  }

  // ------------------------------------------------------------- keyboard
  useEffect(() => {
    if (!project) return
    const typing = (e: Event) => (e.target as Element).matches?.("input:not([type=range]):not([type=checkbox]), textarea, select") || !!document.querySelector("dialog[open]")
    const down = (e: KeyboardEvent) => {
      if (typing(e)) return
      const k = e.key.toLowerCase(), mod = e.ctrlKey || e.metaKey
      const go = (fn: () => void) => { e.preventDefault(); fn() }
      if (mod) {
        if (k === "z") go(() => (e.shiftKey ? s.redo() : s.undo()))
        else if (k === "y") go(() => s.redo())
        else if (k === "s") go(() => void save())
        else if (k === "a") go(() => s.selectAll())
        else if (k === "d") go(() => s.deselect())
        else if (k === "c" || k === "x") go(() => s.copy(k === "x"))
        return
      }
      const onControl = (e.target as Element).closest("button, a, [role=slider], input")
      if (k === " ") { if (!onControl) go(() => { s.space = true }) }
      else if (k === "tab") { if (e.target === canvas.current && !e.shiftKey) go(() => setPanels((p) => !p)) }
      else if (k === "enter") { if (s.floating && !onControl) go(() => s.settle()) }
      else if (k === "escape") { if (s.floating) s.cancelMove(); else if (s.selection) s.deselect(); setMenu("") }
      else if (k === "delete" || k === "backspace") go(() => s.clear())
      else if (k === "[" || k === "]") go(() => s.setBrush(s.brushKind, { ...s.brush, size: Math.min(400, Math.max(1, Math.round(s.brush.size * (k === "]" ? 1.15 : 0.87) + (k === "]" ? 0.5 : -0.5)))) }))
      else if (k === "x") s.set({ colour: s.options.second, second: s.options.colour })
      else if (k === "+" || k === "=") s.zoomBy(1.25)
      else if (k === "-") s.zoomBy(0.8)
      else if (k === "0") s.fitView()
      else if (k === "r") s.turn(e.shiftKey ? -Math.PI / 12 : Math.PI / 12)
      else if (k === "f") s.mirrorView()
      else if (k === "o") s.set({ onion: !s.options.onion })
      else if (s.floating && k.startsWith("arrow") && !onControl) go(() => { const d = e.shiftKey ? 10 : 1; s.transform({ x: s.floating!.x + (k === "arrowright" ? d : k === "arrowleft" ? -d : 0), y: s.floating!.y + (k === "arrowdown" ? d : k === "arrowup" ? -d : 0) }) })
      else { const t = TOOLS.find((x) => x[2].toLowerCase() === k); if (t) s.set({ tool: t[0] }) }
    }
    const up = (e: KeyboardEvent) => { if (e.key === " ") s.space = false }
    const paste = (e: ClipboardEvent) => {
      if (typing(e)) return
      const file = [...(e.clipboardData?.files ?? [])].find((f) => f.type.startsWith("image/"))
      if (file) void addPicture(file); else s.paste()
    }
    addEventListener("keydown", down); addEventListener("keyup", up); addEventListener("paste", paste)
    return () => { removeEventListener("keydown", down); removeEventListener("keyup", up); removeEventListener("paste", paste) }
  }, [s, project === null, save]) // eslint-disable-line react-hooks/exhaustive-deps

  if (problem) return <div className="boot"><p>{problem}</p><Link className="btn" to="/app/drawings">Back to my drawings</Link></div>
  if (!project) return <div className="boot">Opening the drawing…</div>
  const o = s.options
  return (
    <div className="ds" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); [...e.dataTransfer.files].forEach((f) => void addPicture(f)) }}>
      <header className="ds__top">
        <h1 className="sr-only">Drawing studio</h1>
        <button className="btn btn--ghost btn--icon" type="button" aria-label="Save and leave" onClick={() => leave(slot ? "/app/new" : "/app/drawings")}><ChevronLeft /></button>
        <input className="ds__title" aria-label="Title" key={project.title} defaultValue={project.title} maxLength={120} onBlur={async (e) => {
          const title = e.target.value.trim()
          if (title && title !== project.title) try { setProject(await api.updateProject(id, { title })) } catch (err) { toast(message(err)) }
        }} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur() }} />
        <span className="ds__state" role="status">{busy || (unsaved ? "Not saved yet" : project.version ? `Saved, version ${project.version}` : "")}</span>
        <div className="ds__acts">
          <button className="btn btn--ghost btn--icon" type="button" aria-label="Undo" title="Undo (Ctrl Z)" disabled={!s.history.canUndo && !s.floating} onClick={() => s.undo()}><Undo2 /></button>
          <button className="btn btn--ghost btn--icon" type="button" aria-label="Redo" title="Redo (Ctrl Shift Z)" disabled={!s.history.canRedo} onClick={() => s.redo()}><Redo2 /></button>
          <button className="btn btn--ghost" type="button" aria-label="File" onClick={() => setMenu("export")}><Download /><span>File</span></button>
          <button className="btn" type="button" aria-label="Save" disabled={!!busy} onClick={() => save()}><Save /><span>Save</span></button>
          <button className="btn btn--primary" type="button" disabled={!!busy} onClick={() => (slot ? use(slot) : setMenu("use"))}>{slot === "end_drawing" ? "Use as end" : slot ? "Use as start" : <>Use<span>in animation</span></>}</button>
        </div>
      </header>
      <aside className="ds__tools" aria-label="Drawing tools"><div role="toolbar" aria-label="Tools" aria-orientation="vertical">
        {TOOLS.map(([t, label, key, Icon]) => <button key={t} type="button" aria-pressed={o.tool === t} aria-label={label} title={key ? `${label} (${key})` : label} onClick={() => s.set({ tool: t })}><Icon /></button>)}
        <button type="button" className="ds__swatch" aria-label={`Colour ${o.colour}`} title="Colour" style={{ background: o.colour }} onClick={() => { setTab("colour"); setPanels(true) }} />
      </div></aside>
      <main className="ds__stage" id="main">
        <canvas ref={canvas} tabIndex={0} aria-label="Drawing page" style={{ cursor: o.tool === "hand" ? "grab" : o.tool === "move" ? "move" : "crosshair" }} />
        <ToolBar s={s} />
        <div className="ds__view" role="group" aria-label="View">
          <button type="button" aria-label="Zoom out" onClick={() => s.zoomBy(0.8)}><ZoomOut /></button>
          <span>{Math.round(s.view.zoom * 100)} %</span>
          <button type="button" aria-label="Zoom in" onClick={() => s.zoomBy(1.25)}><ZoomIn /></button>
          <button type="button" aria-label="Rotate the page" onClick={() => s.turn(Math.PI / 12)}><RotateCw /></button>
          <button type="button" aria-label="Mirror the page" aria-pressed={s.view.mirror} onClick={() => s.mirrorView()}><FlipHorizontal2 /></button>
          <button type="button" aria-label="Fit" onClick={() => s.fitView()}><Maximize /></button>
        </div>
        {s.onion && (
          <div className="ds__onion" role="group" aria-label="The other drawing">
            <label className="toggle"><input type="checkbox" checked={o.onion} onChange={(e) => s.set({ onion: e.target.checked })} />Onion skin</label>
            <input type="range" aria-label="Onion skin opacity" min={0.05} max={1} step={0.05} value={o.onionOpacity} onChange={(e) => s.set({ onionOpacity: +e.target.value })} />
            <button className="btn" type="button" aria-pressed={o.flip} onClick={() => s.set({ flip: !o.flip })}>Flip</button>
          </div>
        )}
      </main>
      <aside className={`ds__side${panels ? "" : " is-closed"}`}>
        <div className="ds__tabs" role="group" aria-label="Panel">{[["brush", "Brush"], ["colour", "Colour"], ["layers", "Layers"], ["guides", "Guides"], ["pen", "Pen"]].map(([k, label]) => <button key={k} type="button" aria-pressed={panels && tab === k} onClick={() => { setPanels(!(panels && tab === k)); setTab(k) }}>{label}</button>)}</div>
        {panels && <div className="ds__panel">{tab === "brush" ? <BrushPanel s={s} /> : tab === "colour" ? <ColourPanel s={s} /> : tab === "layers" ? <LayerPanel s={s} /> : tab === "guides" ? <GuidePanel s={s} /> : <PenPanel s={s} />}</div>}
      </aside>
      <input ref={importing} type="file" hidden accept={PICTURES} aria-label="Import picture" onChange={(e) => { const f = e.target.files?.[0]; if (f) void addPicture(f); e.target.value = "" }} />
      {menu === "export" && (
        <Dialog title="File" onClose={() => setMenu("")}>
          <div className="ds__menu">
            <button className="btn" type="button" onClick={() => { setMenu(""); importing.current?.click() }}>Import PNG or JPEG as a layer</button>
            <button className="btn" type="button" onClick={() => exportAs("png")}>Export PNG</button>
            <button className="btn" type="button" onClick={() => exportAs("clear")}>Export PNG without the paper</button>
            <button className="btn" type="button" onClick={() => exportAs("jpeg")}>Export JPEG</button>
            <button className="btn" type="button" onClick={() => exportAs("ora")}>Export layers (OpenRaster, for Krita or GIMP)</button>
            <button className="btn" type="button" onClick={() => setMenu("size")}>Page size</button>
            <button className="btn" type="button" onClick={() => setMenu("versions")}>Earlier versions</button>
          </div>
          <div className="dialog__acts"><button className="btn" type="button" onClick={() => setMenu("")}>Close</button></div>
        </Dialog>
      )}
      {menu === "use" && <Dialog title="Use this drawing" onClose={() => setMenu("")}><p>It is added to your drawings and to a new animation.</p><div className="dialog__acts"><button className="btn" type="button" onClick={() => use("start_drawing")}>As the start</button><button className="btn btn--primary" type="button" onClick={() => use("end_drawing")}>As the end</button></div></Dialog>}
      {menu === "versions" && <Versions id={id} current={project.version} onClose={() => setMenu("")} onOpen={async (n) => {
        const doc = await fromProject(await api.projectFile(id, n))
        s.open(doc); setSaved(-1); setMenu(""); toast(`Version ${n} is open. Save to make it the newest.`)
      }} />}
      {menu === "size" && <PageSize s={s} onClose={() => setMenu("")} />}
      {textAt && <TextDialog onClose={() => setTextAt(null)} onDone={(t, size, font, bold) => { s.text(textAt, t, size, font, bold); setTextAt(null) }} />}
      {conflict && (
        <Dialog title="This drawing was saved somewhere else" onClose={() => setConflict(false)}>
          <p>A newer version exists. Nothing is lost: earlier versions stay available.</p>
          <div className="ds__menu">
            <button className="btn" type="button" onClick={async () => { try { const p = await api.createProject(`${project.title} (copy)`.slice(0, 120), s.w, s.h); await api.saveProject(p.id, 0, s.w, s.h, ...await Promise.all([toProject(s), preview(s)])); await dropDraft(draftKey); setSaved(s.revision); savedRef.current = s.revision; navigate(`/app/draw/${p.id}`) } catch (e) { toast(message(e)) } }}>Save mine as a copy</button>
            <button className="btn" type="button" onClick={async () => { try { setConflict(false); await save((await api.project(id)).version) } catch (e) { toast(message(e)) } }}>Save mine as the newest version</button>
            <button className="btn btn--danger" type="button" onClick={async () => { try { const p = await api.project(id); s.open(await fromProject(await api.projectFile(id))); await dropDraft(draftKey); setProject(p); setSaved(s.revision); setConflict(false) } catch (e) { toast(message(e)) } }}>Drop mine and open the other</button>
          </div>
        </Dialog>
      )}
    </div>
  )
}

function ToolBar({ s }: { s: Studio }) {
  const o = s.options
  const shape = ["line", "box", "oval"].includes(o.tool)
  if (s.floating) return (
    <div className="ds__bar" role="group" aria-label="Transform">
      <button className="btn" type="button" onClick={() => s.flipContent("x")}>Flip across</button><button className="btn" type="button" onClick={() => s.flipContent("y")}>Flip down</button>
      <button className="btn" type="button" onClick={() => s.transform({ rot: s.floating!.rot + Math.PI / 2 })}>Turn 90°</button>
      <label className="toggle">Scale <input className="input" type="number" aria-label="Scale in percent" min={2} max={1000} value={Math.round(Math.abs(s.floating.sx) * 100)} onChange={(e) => { const k = Math.max(0.02, +e.target.value / 100), f = s.floating!; s.transform({ sx: Math.sign(f.sx) * k, sy: Math.sign(f.sy) * k }) }} /></label>
      <label className="toggle">Angle <input className="input" type="number" aria-label="Angle in degrees" value={Math.round((s.floating.rot * 180) / Math.PI)} onChange={(e) => s.transform({ rot: (+e.target.value * Math.PI) / 180 })} /></label>
      <button className="btn btn--primary" type="button" onClick={() => s.settle()}>Apply</button><button className="btn" type="button" onClick={() => s.cancelMove()}>Cancel</button>
    </div>
  )
  if (s.selection) return (
    <div className="ds__bar" role="group" aria-label="Selection">
      <button className="btn" type="button" onClick={() => s.set({ tool: "move" })}>Transform</button><button className="btn" type="button" onClick={() => s.copy()}>Copy</button><button className="btn" type="button" onClick={() => s.copy(true)}>Cut</button><button className="btn" type="button" onClick={() => s.paste()}>Paste</button>
      <button className="btn" type="button" onClick={() => s.clear()}>Clear</button><button className="btn" type="button" onClick={() => s.crop()}>Crop page</button><button className="btn" type="button" onClick={() => s.deselect()}>Deselect</button>
    </div>
  )
  if (o.tool === "fill") return <div className="ds__bar"><label className="toggle">Tolerance <input type="range" min={0} max={0.8} step={0.02} value={o.tolerance} onChange={(e) => s.set({ tolerance: +e.target.value })} /></label><label className="toggle"><input type="checkbox" checked={o.fillAll} onChange={(e) => s.set({ fillAll: e.target.checked })} />Look at all layers</label></div>
  if (shape) return <div className="ds__bar">{o.tool !== "line" && <label className="toggle"><input type="checkbox" checked={o.shapeFilled} onChange={(e) => s.set({ shapeFilled: e.target.checked })} />Filled</label>}<span className="muted">Hold Shift for {o.tool === "line" ? "fixed angles" : "equal sides"}</span></div>
  return null
}

function Versions({ id, current, onOpen, onClose }: { id: string; current: number; onOpen: (n: number) => Promise<void>; onClose: () => void }) {
  const [rows, setRows] = useState<{ number: number; created_at: string }[] | null>(null)
  const [error, setError] = useState("")
  useEffect(() => { api.projectVersions(id).then(setRows, (e) => setError(message(e))) }, [id])
  return (
    <Dialog title="Earlier versions" onClose={onClose} wide>
      {error && <p className="err" role="alert">{error}</p>}
      {rows?.length === 0 && <p>Nothing has been saved yet.</p>}
      <div className="picker">{rows?.map((r) => <div key={r.number}><button className="drawing" type="button" aria-label={`Open version ${r.number}`} onClick={() => onOpen(r.number).catch(() => setError("This version couldn’t be opened."))}><img src={at(`/api/projects/${id}/preview?version=${r.number}`)} alt="" loading="lazy" /></button><span className="draw__name">Version {r.number}{r.number === current ? ", newest" : ""}</span></div>)}</div>
      <div className="dialog__acts"><button className="btn" type="button" onClick={onClose}>Close</button></div>
    </Dialog>
  )
}
function PageSize({ s, onClose }: { s: Studio; onClose: () => void }) {
  const [w, setW] = useState(s.w)
  const [h, setH] = useState(s.h)
  const ok = [w, h].every((v) => v >= 256 && v <= 4096)
  return (
    <Dialog title="Page size" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); if (!ok) return; s.resizePage({ x: (s.w - w) / 2, y: (s.h - h) / 2, w, h }); s.fitView(); onClose() }}>
        <div className="ds__two"><div className="field"><label htmlFor="pw">Width</label><input className="input" id="pw" type="number" value={w} onChange={(e) => setW(+e.target.value)} /></div><div className="field"><label htmlFor="ph2">Height</label><input className="input" id="ph2" type="number" value={h} onChange={(e) => setH(+e.target.value)} /></div></div>
        <p className="help">256 to 4096 pixels. The drawing stays in the middle.</p>
        <div className="dialog__acts"><button className="btn" type="button" onClick={onClose}>Cancel</button><button className="btn btn--primary" type="submit" disabled={!ok}>Change</button></div>
      </form>
    </Dialog>
  )
}
function TextDialog({ onDone, onClose }: { onDone: (t: string, size: number, font: string, bold: boolean) => void; onClose: () => void }) {
  const [text, setText] = useState("")
  const [size, setSize] = useState(48)
  const [font, setFont] = useState("Switzer, sans-serif")
  const [bold, setBold] = useState(false)
  return (
    <Dialog title="Text" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) onDone(text, size, font, bold) }}>
        <div className="field"><label htmlFor="tx">Text</label><textarea className="textarea" id="tx" autoFocus maxLength={500} value={text} onChange={(e) => setText(e.target.value)} /></div>
        <div className="ds__two" style={{ marginTop: 12 }}>
          <div className="field"><label htmlFor="tf">Typeface</label><select className="input" id="tf" value={font} onChange={(e) => setFont(e.target.value)}><option value="Switzer, sans-serif">Switzer</option><option value="Georgia, serif">Georgia</option><option value="monospace">Monospace</option><option value="cursive">Handwriting</option></select></div>
          <div className="field"><label htmlFor="ts">Size</label><input className="input" id="ts" type="number" min={6} max={600} value={size} onChange={(e) => setSize(Math.min(600, Math.max(6, +e.target.value)))} /></div>
        </div>
        <label className="toggle" style={{ marginTop: 12 }}><input type="checkbox" checked={bold} onChange={(e) => setBold(e.target.checked)} />Bold</label>
        <div className="dialog__acts"><button className="btn" type="button" onClick={onClose}>Cancel</button><button className="btn btn--primary" type="submit" disabled={!text.trim()}>Add</button></div>
      </form>
    </Dialog>
  )
}
function load(url: string) {
  return new Promise<HTMLImageElement>((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error("image")); i.src = url })
}
