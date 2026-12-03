import { png, surface } from "./canvas.ts"
import { BLENDS, newLayer, props, type Layer, type Studio } from "./studio.ts"
import { unzip, zip, type Entry } from "./zip.ts"

const bytes = async (b: Blob) => new Uint8Array(await b.arrayBuffer())
const text = (s: string) => new TextEncoder().encode(s)

export async function toProject(s: Studio): Promise<Blob> {
  s.settle()
  const layers = s.layers.map((l) => ({ id: l.id, ...props(l) }))
  const entries: Entry[] = [{ name: "project.json", data: text(JSON.stringify({ format: 1, w: s.w, h: s.h, active: s.active, layers })) }]
  for (const l of s.layers) entries.push({ name: `layers/${l.id}.png`, data: await bytes(await png(l.canvas)) })
  return new Blob([zip(entries)], { type: "application/zip" })
}
export async function fromProject(blob: Blob) {
  const files = unzip(await bytes(blob))
  const doc = JSON.parse(new TextDecoder().decode(files.get("project.json")))
  const layers: Layer[] = []
  for (const l of doc.layers) {
    const { id, name, opacity, visible, locked, alphaLock, reference } = l
    const layer = newLayer(doc.w, doc.h, String(name), { opacity: +opacity, blend: BLENDS.includes(l.blend) ? l.blend : "source-over", visible: !!visible, locked: !!locked, alphaLock: !!alphaLock, reference: !!reference }, id)
    layer.g.drawImage(await createImageBitmap(new Blob([files.get(`layers/${id}.png`)!], { type: "image/png" })), 0, 0)
    layers.push(layer)
  }
  if (!layers.length) throw new Error("empty project")
  return { layers, active: Math.min(doc.active, layers.length - 1), w: doc.w as number, h: doc.h as number }
}
/* The picture on white paper; the server takes 256 to 4096 pixels a side. */
export async function preview(s: Studio): Promise<Blob> {
  const k = Math.min(1, Math.max(1024 / Math.max(s.w, s.h), 256 / Math.min(s.w, s.h)))
  const out = surface(s.w * k, s.h * k)
  out.g.imageSmoothingQuality = "high"
  out.g.drawImage(s.flat(true), 0, 0, out.canvas.width, out.canvas.height)
  return png(out.canvas)
}
export async function finished(s: Studio): Promise<Blob> {
  s.settle()
  const c = s.flat(true), b = await png(c)
  return b.size <= 10 * 1024 * 1024 ? b : png(c, "image/jpeg", 0.92)
}
export async function toOra(s: Studio): Promise<Blob> {
  s.settle()
  const esc = (t: string) => t.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`)
  const op = (b: string) => (b === "source-over" ? "svg:src-over" : `svg:${b}`)
  const rows = s.layers.map((l, i) => `<layer name="${esc(l.name)}" src="data/layer${i}.png" x="0" y="0" opacity="${l.opacity}" visibility="${l.visible ? "visible" : "hidden"}" composite-op="${op(l.blend)}"/>`).reverse()
  const merged = s.flat(true), k = Math.min(1, 256 / Math.max(s.w, s.h)), small = surface(s.w * k, s.h * k)
  small.g.drawImage(merged, 0, 0, small.canvas.width, small.canvas.height)
  const entries: Entry[] = [
    { name: "mimetype", data: text("image/openraster") },
    { name: "stack.xml", data: text(`<?xml version="1.0" encoding="UTF-8"?><image version="0.0.3" w="${s.w}" h="${s.h}"><stack>${rows.join("")}</stack></image>`) },
  ]
  for (let i = 0; i < s.layers.length; i++) entries.push({ name: `data/layer${i}.png`, data: await bytes(await png(s.layers[i].canvas)) })
  entries.push({ name: "mergedimage.png", data: await bytes(await png(merged)) }, { name: "Thumbnails/thumbnail.png", data: await bytes(await png(small.canvas)) })
  return new Blob([zip(entries)], { type: "image/openraster" })
}

/* The draft on this device, kept until the server has the drawing. */
export type Draft = { base: number; at: number; blob: Blob }
function store<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return new Promise((ok, no) => {
    const open = indexedDB.open("cue-drafts", 1)
    open.onupgradeneeded = () => open.result.createObjectStore("drafts")
    open.onerror = () => no(open.error)
    open.onsuccess = () => {
      const db = open.result, t = db.transaction("drafts", mode), r = fn(t.objectStore("drafts"))
      t.oncomplete = () => { db.close(); ok(r.result) }
      t.onerror = t.onabort = () => { db.close(); no(t.error) }
    }
  })
}
export const readDraft = (key: string) => store<Draft | undefined>("readonly", (s) => s.get(key)).catch(() => undefined)
export const writeDraft = (key: string, d: Draft) => store("readwrite", (s) => s.put(d, key))
export const dropDraft = (key: string) => store("readwrite", (s) => s.delete(key)).catch(() => {})
