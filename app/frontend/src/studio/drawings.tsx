import { useRef, useState, type FormEvent } from "react"
import { Link, useNavigate } from "react-router-dom"
import { PenLine, Pencil, Star, Trash2, Upload } from "lucide-react"
import Cue from "@/lib/cue"
import { api, drawingUrl, type Drawing, type Kind } from "./api"
import { useSession } from "./session"
import { Confirm, Dialog, Failed, message, Skeletons, useLoad, useTitle, useToast, when } from "./ui"
import { at } from "../lib/site"

export function Pair() {
  return (
    <div className="empty__pair" aria-hidden="true">
      <div className="drawing" dangerouslySetInnerHTML={{ __html: Cue.drawFigure(Cue.START, { width: 3, label: "" }) }} /><span />
      <div className="drawing" dangerouslySetInnerHTML={{ __html: Cue.drawFigure(Cue.END, { width: 3, label: "" }) }} />
    </div>
  )
}

export const PICTURES = "image/png,image/jpeg,image/webp,image/avif,image/gif,image/bmp,image/tiff"
export function checkFile(file: File) {
  if (/\.(hei[cf]|pdf|svg|psd|ora)$/i.test(file.name)) return `${file.name}: export it as PNG or JPEG first.`
  if (file.size > 25 * 1024 * 1024) return `${file.name} is larger than 25 MB.`
  return ""
}
export const bareName = (n: string) => n.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim()

/* Put a drawing into the animation that is being prepared. */
const KEY = "cue-draft"
export function stash(owner: string, kind: Kind, d: Drawing, more: { text?: string } = {}) {
  let draft: Record<string, unknown> = {}
  try { const old = JSON.parse(sessionStorage.getItem(KEY) ?? "{}"); if (old.owner === owner) draft = old } catch { /* none */ }
  sessionStorage.setItem(KEY, JSON.stringify({ start: null, end: null, text: "", ...draft, ...more, owner, [kind === "start_drawing" ? "start" : "end"]: d }))
}

/* Start a new drawing in the studio. */
export function useNewDrawing() {
  const { user } = useSession()
  const navigate = useNavigate()
  const toast = useToast()
  return async (title: string, query: Record<string, string> = {}, size?: { width: number; height: number }) => {
    const p = user!.preferences
    let w = size?.width ?? p.canvas_width ?? 1280, h = size?.height ?? p.canvas_height ?? 800
    const k = Math.min(1, 4096 / Math.max(w, h))
    w = Math.max(256, Math.round(w * k)); h = Math.max(256, Math.round(h * k))
    try { const d = await api.createProject(title, w, h); navigate(`/app/draw/${d.id}?${new URLSearchParams(query)}`) } catch (e) { toast(message(e)) }
  }
}

type Sort = "new" | "old" | "name"
export function Drawings() {
  useTitle("My drawings")
  const toast = useToast()
  const draw = useNewDrawing()
  const { data, error, reload } = useLoad(() => api.drawings())
  const projects = useLoad(() => api.projects())
  const [filter, setFilter] = useState("")
  const [collection, setCollection] = useState("")
  const [sort, setSort] = useState<Sort>("new")
  const [query, setQuery] = useState("")
  const [edit, setEdit] = useState<Drawing | null>(null)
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
  async function act(fn: () => Promise<unknown>, done?: string) { try { await fn(); if (done) toast(done); await Promise.all([reload(), projects.reload()]) } catch (e) { toast(message(e)) } }
  const collections = [...new Set(data?.map((d) => d.collection).filter((c): c is string => !!c))].sort((a, b) => a.localeCompare(b))
  const shown = (data ?? [])
    .filter((d) => (!filter || (filter === "fav" ? d.favourite : (filter === "used") === !!d.job_id)) && (!collection || d.collection === collection) && name(d).toLowerCase().includes(query.trim().toLowerCase()))
    .sort((a, b) => (sort === "name" ? name(a).localeCompare(name(b)) : (sort === "new" ? -1 : 1) * a.created_at.localeCompare(b.created_at)))
  const works = projects.data ?? []
  const empty = data?.length === 0 && projects.data?.length === 0
  return (
    <>
      <div className="titlerow">
        <div><h1>My drawings</h1><p className="titlerow__sub">{data ? `${data.length} ${data.length === 1 ? "drawing" : "drawings"}. Only you can see them.` : "Loading…"}</p></div>
        <div className="titlerow__acts">
          <button className="btn" type="button" disabled={busy} onClick={() => input.current?.click()}><Upload />{busy ? "Uploading…" : "Upload"}</button>
          <button className="btn btn--primary" type="button" onClick={() => draw("New drawing")}><PenLine />Draw</button>
          <input ref={input} type="file" accept={PICTURES} multiple hidden aria-label="Upload drawings" onChange={(e) => { void add([...(e.target.files ?? [])]); e.target.value = "" }} />
        </div>
      </div>
      {error && !data && <Failed what="Your drawings" error={error} retry={reload} />}
      {!data && !error && <Skeletons n={6} className="draws" />}
      {empty && <div className="empty"><Pair /><p>No drawings yet. Upload a picture, or draw one here.</p><button className="btn" type="button" onClick={() => draw("New drawing")}><PenLine />Draw</button></div>}
      {works.length > 0 && (
        <section className="works"><h2>In the studio</h2>
          <div className="draws">
            {works.map((p) => (
              <article className="draw" key={p.id}>
                <Link className="drawing" to={`/app/draw/${p.id}`} aria-label={`Open ${p.title}`}>{p.version > 0 && <img src={at(`/api/projects/${p.id}/preview?version=${p.version}`)} alt="" loading="lazy" />}</Link>
                <div className="draw__cap"><span className="draw__name">{p.title}</span><span className="draw__meta">{when(p.updated_at)} · {p.width} × {p.height}</span></div>
                <div className="draw__acts"><Link className="btn btn--ghost" to={`/app/draw/${p.id}`}><PenLine />Open</Link><button className="btn btn--danger" type="button" aria-label={`Move ${p.title} to the trash`} onClick={() => act(() => api.updateProject(p.id, { trashed: true }), "Moved to the trash")}><Trash2 />Trash</button></div>
              </article>
            ))}
          </div>
          <h2>Finished drawings</h2>
        </section>
      )}
      {!!data?.length && (
        <>
          <div className="tools">
            <div className="filter" role="group" aria-label="Show">{[["", "All"], ["fav", "Favourites"], ["free", "Not used yet"], ["used", "In an animation"]].map(([id, label]) => <button key={id} type="button" aria-pressed={filter === id} onClick={() => setFilter(id)}>{label}</button>)}</div>
            {collections.length > 0 && <select className="input" aria-label="Collection" value={collection} onChange={(e) => setCollection(e.target.value)}><option value="">All collections</option>{collections.map((c) => <option key={c}>{c}</option>)}</select>}
            <select className="input" aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value as Sort)}><option value="new">Newest first</option><option value="old">Oldest first</option><option value="name">By name</option></select>
            <input className="input" type="search" aria-label="Search drawings" placeholder="Search drawings" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
          {shown.length === 0 && <div className="empty"><p>Nothing matches.</p></div>}
          <div className="draws">
            {shown.map((d) => (
              <article className="draw" key={d.id}>
                <div className="drawing"><img src={drawingUrl(d.id)} alt={name(d)} loading="lazy" /><button className="draw__fav" type="button" aria-pressed={d.favourite} aria-label={`Favourite ${name(d)}`} onClick={() => act(() => api.updateDrawing(d.id, { favourite: !d.favourite }))}><Star fill={d.favourite ? "currentColor" : "none"} /></button></div>
                <div className="draw__cap"><span className="draw__name">{name(d)}</span><span className="draw__meta">{d.collection ? `${d.collection} · ` : ""}{when(d.created_at)} · {d.width} × {d.height}</span></div>
                <div className="draw__acts">
                  <button className="btn btn--ghost" type="button" onClick={() => setEdit(d)}><Pencil />Details</button>
                  <button className="btn btn--ghost" type="button" onClick={() => draw(name(d), { from: d.id }, { width: d.width, height: d.height })}><PenLine />Edit</button>
                  {d.job_id ? <Link className="btn btn--ghost" to={`/app/animations/${d.job_id}`}>Animation</Link> : <button className="btn btn--danger" type="button" aria-label={`Move ${name(d)} to the trash`} onClick={() => act(() => api.updateDrawing(d.id, { trashed: true }), "Moved to the trash")}><Trash2 />Trash</button>}
                </div>
              </article>
            ))}
          </div>
        </>
      )}
      {edit && <Details drawing={edit} collections={collections} onClose={() => setEdit(null)} onDone={reload} />}
    </>
  )
}
export const name = (d: Drawing) => d.title || "Untitled drawing"

function Details({ drawing, collections, onClose, onDone }: { drawing: Drawing; collections: string[]; onClose: () => void; onDone: () => Promise<void> }) {
  const [title, setTitle] = useState(drawing.title ?? "")
  const [collection, setCollection] = useState(drawing.collection ?? "")
  const [error, setError] = useState("")
  async function save(e: FormEvent) {
    e.preventDefault()
    if (!title.trim()) return setError("Give the drawing a name.")
    try { await api.updateDrawing(drawing.id, { title: title.trim(), collection: collection.trim() || null }); await onDone(); onClose() } catch (err) { setError(message(err)) }
  }
  return (
    <Dialog title="Drawing details" onClose={onClose}>
      <form onSubmit={save} className="form">
        <div className="field"><label htmlFor="dn">Name</label><input className="input" id="dn" autoFocus maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} aria-invalid={!!error} />{error && <p className="err" role="alert">{error}</p>}</div>
        <div className="field"><label htmlFor="dc">Collection</label><input className="input" id="dc" list="dcl" maxLength={60} value={collection} onChange={(e) => setCollection(e.target.value)} /><datalist id="dcl">{collections.map((c) => <option key={c} value={c} />)}</datalist></div>
        <div className="dialog__acts"><button className="btn" type="button" onClick={onClose}>Cancel</button><button className="btn btn--primary" type="submit">Save</button></div>
      </form>
    </Dialog>
  )
}

export function Trash() {
  useTitle("Trash")
  const toast = useToast()
  const { data, error, reload } = useLoad(async () => { const [d, p] = await Promise.all([api.drawings(true), api.projects(true)]); return { d, p } })
  const [doomed, setDoomed] = useState<{ id: string; title: string; project: boolean } | null>(null)
  const rows = data ? [...data.p.map((p) => ({ id: p.id, title: p.title, project: true, src: p.version ? at(`/api/projects/${p.id}/preview?version=${p.version}`) : "", at: p.trashed_at! })), ...data.d.map((d) => ({ id: d.id, title: name(d), project: false, src: drawingUrl(d.id), at: d.trashed_at! }))].sort((a, b) => b.at.localeCompare(a.at)) : []
  return (
    <>
      <div className="titlerow"><div><h1>Trash</h1><p className="titlerow__sub">Drawings here are erased after 30 days.</p></div></div>
      {error && !data && <Failed what="The trash" error={error} retry={reload} />}
      {data && rows.length === 0 && <div className="empty"><p>The trash is empty.</p></div>}
      <div className="draws">
        {rows.map((r) => (
          <article className="draw" key={r.id}>
            <div className="drawing">{r.src && <img src={r.src} alt={r.title} loading="lazy" />}</div>
            <div className="draw__cap"><span className="draw__name">{r.title}</span><span className="draw__meta">{r.project ? "Studio drawing" : "Drawing"} · {when(r.at)}</span></div>
            <div className="draw__acts"><button className="btn btn--ghost" type="button" onClick={async () => { try { await (r.project ? api.updateProject(r.id, { trashed: false }) : api.updateDrawing(r.id, { trashed: false })); toast("Restored"); await reload() } catch (e) { toast(message(e)) } }}>Restore</button><button className="btn btn--danger" type="button" aria-label={`Erase ${r.title}`} onClick={() => setDoomed(r)}><Trash2 />Erase</button></div>
          </article>
        ))}
      </div>
      {doomed && <Confirm title="Erase this drawing?" text={`“${doomed.title}” is erased now. This can’t be undone.`} action="Erase" onClose={() => setDoomed(null)} onYes={async () => { await (doomed.project ? api.deleteProject(doomed.id) : api.deleteDrawing(doomed.id)); await reload() }} />}
    </>
  )
}

/* Choose one of the existing drawings for a slot. A drawing already used by an animation, or
 * uploaded for the other end, is copied: an animation owns its two drawings. */
export function Picker({ kind, exclude, onPick, onClose }: { kind: Kind; exclude: string[]; onPick: (d: Drawing) => void; onClose: () => void }) {
  const { data, error, reload } = useLoad(() => api.drawings())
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
