/* The drawing engine: layers, strokes, selection, transform, undo and the screen. It knows nothing
 * about React; a page gives it a canvas and listens for changes. */
import { BRUSHES, type Brush } from "./brushes.ts"
import { grain, surface, tip, type Surface } from "./canvas.ts"
import { floodFill } from "./fill.ts"
import { History } from "./history.ts"
import { clamp, mirrored, pressureCurve, speedPressure, Stroker, tiltOf, type Dab, type PenSettings, type Sample, type Symmetry } from "./stroke.ts"
import { bounds, clip, onLine, union, View, type Pt, type Rect } from "./view.ts"

export const BLENDS = ["source-over", "multiply", "screen", "overlay", "darken", "lighten", "color-dodge", "color-burn", "soft-light", "hard-light", "difference", "hue", "saturation", "color", "luminosity"] as const
export type Blend = (typeof BLENDS)[number]
export type Layer = { id: string; name: string; canvas: HTMLCanvasElement; g: CanvasRenderingContext2D; opacity: number; blend: Blend; visible: boolean; locked: boolean; alphaLock: boolean; reference: boolean }
export type LayerProps = Pick<Layer, "name" | "opacity" | "blend" | "visible" | "locked" | "alphaLock" | "reference">
export type Tool = "brush" | "erase" | "smudge" | "fill" | "pick" | "rect" | "lasso" | "move" | "line" | "box" | "oval" | "text" | "hand"
export type Floating = { canvas: HTMLCanvasElement; x: number; y: number; sx: number; sy: number; rot: number; layer: Layer; original: HTMLCanvasElement }
type Doc = { layers: Layer[]; active: number; w: number; h: number }

export const DEFAULTS = {
  tool: "brush" as Tool, colour: "#15111a", second: "#ffffff", tolerance: 0.12, fillAll: true, shapeFilled: false, snapAngle: false,
  symmetry: "off" as Symmetry, grid: 0, perspective: 0 as 0 | 1 | 2, vp: [{ x: 0.1, y: 0.4 }, { x: 0.9, y: 0.4 }] as Pt[], perspectiveSnap: false,
  onion: true, onionOpacity: 0.3, flip: false, fingerDraws: "auto" as "auto" | "always" | "never",
}
export type Options = typeof DEFAULTS

export function newLayer(w: number, h: number, name: string, props: Partial<LayerProps> = {}, id: string = crypto.randomUUID()): Layer {
  const { canvas, g } = surface(w, h)
  return { id, name, canvas, g, opacity: 1, blend: "source-over", visible: true, locked: false, alphaLock: false, reference: false, ...props }
}

export class Studio {
  layers: Layer[] = []
  active = 0
  w = 1280
  h = 800
  readonly view = new View()
  readonly history = new History()
  options: Options = { ...DEFAULTS }
  brushes: Record<"brush" | "erase" | "smudge", Brush> = { brush: BRUSHES[0], erase: BRUSHES.find((b) => b.id === "eraser")!, smudge: BRUSHES.find((b) => b.id === "smudge")! }
  pen: PenSettings = { softness: 0, floor: 0.02, speed: true }
  selection: Pt[] | null = null
  floating: Floating | null = null
  onion: HTMLImageElement | null = null
  sawPen = false
  /* Changes with every edit of the picture; the page saves when it moved. */
  revision = 0
  version = 0
  onText: ((p: Pt) => void) | null = null
  onNotice: (text: string) => void = () => {}
  onColour: (hex: string) => void = () => {}

  private listeners = new Set<() => void>()
  private screen: HTMLCanvasElement | null = null
  private sg: CanvasRenderingContext2D | null = null
  private page!: Surface
  private below!: Surface
  private above: Surface | null = null
  private buffer!: Surface
  private scratch!: Surface
  private tmp!: Surface
  private mask: HTMLCanvasElement | null = null
  private cachesStale = true
  private dirty: Rect | null = null
  private frame = 0
  private clipboard: { canvas: HTMLCanvasElement; x: number; y: number } | null = null
  private stroke: { layer: Layer; brush: Brush; stroker: Stroker; box: Rect | null; pointer: number; before?: HTMLCanvasElement; held: Dab | null; start: Pt; rule: Pt | null; last: { x: number; y: number; t: number; p: number } } | null = null
  private shape: { from: Pt; pointer: number; box: Rect | null } | null = null
  private drag: { pointer: number; move: (p: Pt, e: PointerEvent) => void; up?: () => void } | null = null
  private touches = new Map<number, Pt>()
  private lasso: Pt[] | null = null
  space = false

  subscribe = (fn: () => void) => { this.listeners.add(fn); return () => { this.listeners.delete(fn) } }
  snapshot = () => this.version
  changed() { this.version++; for (const fn of this.listeners) fn() }

  // ---------------------------------------------------------------- document
  open(doc: Doc) {
    this.layers = doc.layers; this.active = doc.active
    this.resize(doc.w, doc.h)
    this.history.clear(); this.selection = null; this.mask = null; this.floating = null
    this.view.fit(this.w, this.h)
    this.changed()
  }
  private resize(w: number, h: number) {
    this.w = w; this.h = h
    for (const k of ["page", "below", "buffer", "scratch", "tmp"] as const) this[k] = surface(w, h)
    this.above = null
    this.stale()
  }
  get layer() { return this.layers[this.active] }
  set(o: Partial<Options>) {
    if (o.tool && o.tool !== this.options.tool) this.settle()
    this.options = { ...this.options, ...o }
    if (o.tool === "move") this.lift()
    this.paint(); this.changed()
  }
  setBrush(kind: "brush" | "erase" | "smudge", b: Brush) { this.brushes = { ...this.brushes, [kind]: b }; this.changed() }
  get brushKind(): "brush" | "erase" | "smudge" { return this.options.tool === "erase" ? "erase" : this.options.tool === "smudge" ? "smudge" : "brush" }
  get brush() { return this.brushes[this.brushKind] }

  private touch(r?: Rect) {
    this.revision++
    this.invalidate(r)
    this.changed()
  }
  private doc(): Doc { return { layers: this.layers, active: this.active, w: this.w, h: this.h } }
  private restore(d: Doc) {
    if (d.w !== this.w || d.h !== this.h) { this.resize(d.w, d.h); this.deselect(); this.view.fit(d.w, d.h) }
    this.layers = d.layers; this.active = clampIndex(d.active, d.layers.length)
    this.stale(); this.touch()
  }
  /* A change of the layer list or the page size. Layers themselves are replaced, never altered, here. */
  private structural(next: Partial<Doc>, bytes = 4096) {
    const before = this.doc(), after = { ...before, ...next }
    this.history.push({ undo: () => this.restore(before), redo: () => this.restore(after), bytes })
    this.restore(after)
  }
  private get layerBytes() { return this.w * this.h * 4 }

  addLayer(name = `Layer ${this.layers.length + 1}`) {
    this.settle()
    if (this.layers.length >= 60) return this.onNotice("A drawing holds up to 60 layers.")
    const l = newLayer(this.w, this.h, name)
    this.structural({ layers: insert(this.layers, this.active + 1, l), active: this.active + 1 }, this.layerBytes)
    return l
  }
  duplicateLayer() {
    this.settle()
    if (this.layers.length >= 60) return this.onNotice("A drawing holds up to 60 layers.")
    const a = this.layer, l = newLayer(this.w, this.h, `${a.name} copy`, { opacity: a.opacity, blend: a.blend })
    l.g.drawImage(a.canvas, 0, 0)
    this.structural({ layers: insert(this.layers, this.active + 1, l), active: this.active + 1 }, this.layerBytes)
  }
  removeLayer() {
    this.settle()
    if (this.layers.length === 1) return this.onNotice("A drawing needs one layer.")
    if (this.layer.locked) return this.onNotice("This layer is locked.")
    this.structural({ layers: this.layers.filter((_, i) => i !== this.active), active: Math.max(0, this.active - 1) }, this.layerBytes)
  }
  moveLayer(from: number, to: number) {
    this.settle()
    if (to < 0 || to >= this.layers.length || from === to) return
    const layers = [...this.layers], [l] = layers.splice(from, 1), current = this.layer
    layers.splice(to, 0, l)
    this.structural({ layers, active: layers.indexOf(current) })
  }
  mergeDown() {
    this.settle()
    const i = this.active
    if (i === 0) return
    const a = this.layers[i - 1], b = this.layers[i]
    if (a.locked || b.locked) return this.onNotice("A locked layer can’t be merged.")
    const l = newLayer(this.w, this.h, a.name, { blend: a.blend })
    l.g.globalAlpha = a.opacity; if (a.visible) l.g.drawImage(a.canvas, 0, 0)
    l.g.globalAlpha = b.opacity; l.g.globalCompositeOperation = b.blend; if (b.visible) l.g.drawImage(b.canvas, 0, 0)
    l.g.globalAlpha = 1; l.g.globalCompositeOperation = "source-over"
    this.structural({ layers: [...this.layers.slice(0, i - 1), l, ...this.layers.slice(i + 1)], active: i - 1 }, this.layerBytes * 2)
  }
  flatten() {
    this.settle()
    const l = newLayer(this.w, this.h, "Drawing")
    l.g.drawImage(this.flat(false), 0, 0)
    this.structural({ layers: [l], active: 0 }, this.layerBytes * this.layers.length)
  }
  select(i: number) { this.settle(); this.active = clampIndex(i, this.layers.length); this.stale(); if (this.options.tool === "move") this.lift(); this.changed() }
  setLayer(i: number, props: Partial<LayerProps>, record = true) {
    const l = this.layers[i], before: Partial<LayerProps> = {}
    for (const k of Object.keys(props) as (keyof LayerProps)[]) (before as Record<string, unknown>)[k] = l[k]
    const put = (p: Partial<LayerProps>) => { Object.assign(l, p); this.stale(); this.touch() }
    if (record) this.history.push({ undo: () => put(before), redo: () => put(props), bytes: 200 })
    put(props)
  }
  /* For sliders: one undo step for the whole drag. */
  recordLayer(i: number, before: Partial<LayerProps>, after: Partial<LayerProps>) {
    const l = this.layers[i], put = (p: Partial<LayerProps>) => { Object.assign(l, p); this.stale(); this.touch() }
    this.history.push({ undo: () => put(before), redo: () => put(after), bytes: 200 })
    this.changed()
  }
  clear() {
    if (!this.editable()) return
    const l = this.layer
    this.edit(l, this.full, () => { l.g.save(); this.clipTo(l.g); l.g.clearRect(0, 0, this.w, this.h); l.g.restore() })
  }
  private get full(): Rect { return { x: 0, y: 0, w: this.w, h: this.h } }
  private editable() {
    this.settle()
    const l = this.layer
    if (l.locked) { this.onNotice("This layer is locked."); return false }
    if (!l.visible) { this.onNotice("This layer is hidden."); return false }
    return true
  }
  /* Run a change of pixels inside `rect` and make it undoable. */
  private edit(l: Layer, rect: Rect, fn: () => void, source: HTMLCanvasElement = l.canvas) {
    const r = clip(rect, this.w, this.h)
    if (!r) { fn(); return }
    const patch = surface(r.w, r.h)
    patch.g.drawImage(source, r.x, r.y, r.w, r.h, 0, 0, r.w, r.h)
    fn()
    const swap = () => {
      const now = surface(r.w, r.h)
      now.g.drawImage(l.canvas, r.x, r.y, r.w, r.h, 0, 0, r.w, r.h)
      l.g.clearRect(r.x, r.y, r.w, r.h); l.g.drawImage(patch.canvas, r.x, r.y)
      patch.g.clearRect(0, 0, r.w, r.h); patch.g.drawImage(now.canvas, 0, 0)
      this.stale(); this.touch()
    }
    this.history.push({ undo: swap, redo: swap, bytes: r.w * r.h * 4 })
    this.touch(r)
  }
  undo() { if (this.floating) { this.cancelMove(); return } this.cancelStroke(); this.history.undo(); this.changed() }
  redo() { this.settle(); this.history.redo(); this.changed() }

  // ---------------------------------------------------------------- screen
  attach(canvas: HTMLCanvasElement) {
    this.screen = canvas; this.sg = canvas.getContext("2d")!
    const size = () => {
      const r = canvas.getBoundingClientRect(), k = devicePixelRatio || 1
      if (!r.width) return
      canvas.width = Math.round(r.width * k); canvas.height = Math.round(r.height * k)
      const first = this.view.width === 1
      this.view.width = r.width; this.view.height = r.height
      if (first) this.view.fit(this.w, this.h)
      this.paint(); this.changed()
    }
    const ro = new ResizeObserver(size)
    ro.observe(canvas); size()
    const on = <K extends keyof HTMLElementEventMap>(t: K, fn: (e: HTMLElementEventMap[K]) => void, o?: AddEventListenerOptions) => { canvas.addEventListener(t, fn as EventListener, o); return () => canvas.removeEventListener(t, fn as EventListener, o) }
    const off = [
      on("pointerdown", this.down), on("pointermove", this.move), on("pointerup", this.up), on("pointercancel", this.cancel),
      on("wheel", this.wheel, { passive: false }), on("contextmenu", (e) => e.preventDefault()),
    ]
    return () => { ro.disconnect(); off.forEach((f) => f()); cancelAnimationFrame(this.frame); this.frame = 0; this.screen = null }
  }
  paint() { if (!this.frame && this.screen) this.frame = requestAnimationFrame(() => { this.frame = 0; this.render() }) }
  private stale() { this.cachesStale = true; this.invalidate() }
  private invalidate(r: Rect = this.full) { this.dirty = union(this.dirty, r); this.paint() }

  private refreshCaches() {
    this.cachesStale = false
    const { g } = this.below
    g.globalCompositeOperation = "source-over"; g.globalAlpha = 1
    g.fillStyle = "#fff"; g.fillRect(0, 0, this.w, this.h)
    this.layers.slice(0, this.active).forEach((l) => put(g, l))
    const rest = this.layers.slice(this.active + 1).filter((l) => l.visible)
    if (rest.length && rest.every((l) => l.blend === "source-over")) {
      this.above ??= surface(this.w, this.h)
      this.above.g.clearRect(0, 0, this.w, this.h)
      rest.forEach((l) => put(this.above!.g, l))
      reset(this.above.g)
    } else this.above = null
    reset(g)
  }
  private compose() {
    if (this.cachesStale) this.refreshCaches()
    const r = this.dirty && clip(this.dirty, this.w, this.h)
    this.dirty = null
    if (!r) return
    const { g } = this.page, l = this.layer
    g.save(); g.beginPath(); g.rect(r.x, r.y, r.w, r.h); g.clip()
    const copy = (c: HTMLCanvasElement) => g.drawImage(c, r.x, r.y, r.w, r.h, r.x, r.y, r.w, r.h)
    copy(this.below.canvas)
    if (l.visible) {
      let source = l.canvas
      const live = (this.stroke && this.stroke.brush.kind !== "smudge") || this.shape
      if (live || this.floating) {
        const s = this.scratch.g
        s.save(); s.beginPath(); s.rect(r.x, r.y, r.w, r.h); s.clip()
        s.clearRect(r.x, r.y, r.w, r.h)
        s.drawImage(l.canvas, r.x, r.y, r.w, r.h, r.x, r.y, r.w, r.h)
        if (this.floating) this.drawFloating(s)
        else this.lay(s, r, this.stroke?.brush ?? this.shapeBrush, l)
        s.restore()
        source = this.scratch.canvas
      }
      g.globalAlpha = l.opacity; g.globalCompositeOperation = l.blend
      copy(source)
      g.globalAlpha = 1; g.globalCompositeOperation = "source-over"
    }
    if (this.above) copy(this.above.canvas)
    else for (const a of this.layers.slice(this.active + 1)) if (a.visible) { g.globalAlpha = a.opacity; g.globalCompositeOperation = a.blend; copy(a.canvas) }
    g.restore()
  }
  private render() {
    const g = this.sg, c = this.screen
    if (!g || !c || !this.page) return
    this.compose()
    const k = c.width / this.view.width, m = this.view.matrix(), o = this.options
    g.setTransform(1, 0, 0, 1, 0, 0)
    g.fillStyle = "#d9d3d8"; g.fillRect(0, 0, c.width, c.height)
    g.setTransform(m[0] * k, m[1] * k, m[2] * k, m[3] * k, m[4] * k, m[5] * k)
    g.imageSmoothingEnabled = this.view.zoom < 4
    if (o.flip && this.onion) { g.fillStyle = "#fff"; g.fillRect(0, 0, this.w, this.h); this.drawOnion(g) } else {
      g.drawImage(this.page.canvas, 0, 0)
      if (this.onion && o.onion) { g.save(); g.globalAlpha = o.onionOpacity; g.globalCompositeOperation = "multiply"; this.drawOnion(g); g.restore() }
    }
    this.guides(g)
    g.setTransform(k, 0, 0, k, 0, 0)
    this.overlay(g)
  }
  private drawOnion(g: CanvasRenderingContext2D) {
    const i = this.onion!, k = Math.min(this.w / i.naturalWidth, this.h / i.naturalHeight), w = i.naturalWidth * k, h = i.naturalHeight * k
    g.drawImage(i, (this.w - w) / 2, (this.h - h) / 2, w, h)
  }
  private guides(g: CanvasRenderingContext2D) {
    const o = this.options, px = 1 / this.view.zoom
    g.save(); g.beginPath(); g.rect(0, 0, this.w, this.h); g.clip()
    g.lineWidth = px; g.strokeStyle = "rgba(30,110,200,.35)"
    const line = (a: Pt, b: Pt) => { g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke() }
    if (o.grid) {
      for (let x = o.grid; x < this.w; x += o.grid) line({ x, y: 0 }, { x, y: this.h })
      for (let y = o.grid; y < this.h; y += o.grid) line({ x: 0, y }, { x: this.w, y })
    }
    const far = this.w + this.h
    for (const v of this.vanishing()) for (let i = 0; i < 24; i++) { const a = (i * Math.PI) / 12; line(v, { x: v.x + Math.cos(a) * far, y: v.y + Math.sin(a) * far }) }
    g.strokeStyle = "rgba(216,41,108,.6)"
    const mid = { x: this.w / 2, y: this.h / 2 }
    if (o.symmetry === "vertical" || o.symmetry === "both") line({ x: mid.x, y: 0 }, { x: mid.x, y: this.h })
    if (o.symmetry === "horizontal" || o.symmetry === "both") line({ x: 0, y: mid.y }, { x: this.w, y: mid.y })
    if (o.symmetry === "radial") for (let i = 0; i < 6; i++) { const a = (i * Math.PI) / 3; line(mid, { x: mid.x + Math.cos(a) * far, y: mid.y + Math.sin(a) * far }) }
    g.restore()
  }
  vanishing(): Pt[] { return this.options.vp.slice(0, this.options.perspective).map((p) => ({ x: p.x * this.w, y: p.y * this.h })) }
  private overlay(g: CanvasRenderingContext2D) {
    const path = (pts: Pt[], close: boolean) => { g.beginPath(); pts.forEach((p, i) => { const s = this.view.toScreen(p); if (i) g.lineTo(s.x, s.y); else g.moveTo(s.x, s.y) }); if (close) g.closePath() }
    const ants = (pts: Pt[], close: boolean) => { g.lineWidth = 1; g.setLineDash([]); g.strokeStyle = "#fff"; path(pts, close); g.stroke(); g.setLineDash([4, 4]); g.strokeStyle = "#15111a"; g.stroke(); g.setLineDash([]) }
    if (this.selection && !this.floating) ants(this.selection, true)
    if (this.lasso) ants(this.lasso, this.options.tool === "rect")
    if (this.floating) {
      ants(this.corners(), true)
      g.fillStyle = "#fff"; g.strokeStyle = "#d8296c"; g.lineWidth = 1.5
      for (const p of [...this.corners().map((c) => this.view.toScreen(c)), this.spinner()]) { g.beginPath(); g.arc(p.x, p.y, 6, 0, 7); g.fill(); g.stroke() }
    }
    for (const v of this.vanishing()) { const p = this.view.toScreen(v); g.fillStyle = "#1e6ec8"; g.beginPath(); g.arc(p.x, p.y, 6, 0, 7); g.fill() }
  }

  // ---------------------------------------------------------------- strokes
  private stamp(g: CanvasRenderingContext2D, d: Dab, b: Brush, colour: string) {
    const c = tip(d.size, b.hardness, b.speckle, colour)
    g.globalAlpha = d.alpha
    if (b.aspect === 1 && !d.angle) g.drawImage(c, d.x - d.size / 2, d.y - d.size / 2, d.size, d.size)
    else {
      g.save(); g.translate(d.x, d.y); g.rotate(d.angle); g.scale(1, b.aspect)
      g.drawImage(c, -d.size / 2, -d.size / 2, d.size, d.size); g.restore()
    }
  }
  /* The stroke so far, put on `g` (which holds a copy of the layer, or the layer) inside `r`. */
  private lay(g: CanvasRenderingContext2D, r: Rect, b: Brush, l: Layer) {
    const t = this.tmp.g
    t.save(); t.beginPath(); t.rect(r.x, r.y, r.w, r.h); t.clip(); t.clearRect(r.x, r.y, r.w, r.h)
    const copy = (c: HTMLCanvasElement) => t.drawImage(c, r.x, r.y, r.w, r.h, r.x, r.y, r.w, r.h)
    copy(this.buffer.canvas)
    if (b.wet) { // pigment gathers at the edge of a wash
      t.globalCompositeOperation = "destination-out"; t.globalAlpha = 0.55
      t.filter = `blur(${Math.max(2, b.size / 8)}px)`; t.drawImage(this.buffer.canvas, 0, 0); t.filter = "none"
      t.globalAlpha = 0.6; t.globalCompositeOperation = "source-over"; copy(this.buffer.canvas)
      t.globalAlpha = 1
    }
    if (b.grain) {
      t.globalCompositeOperation = "destination-out"; t.globalAlpha = b.grain
      t.fillStyle = t.createPattern(grain(), "repeat")!; t.fillRect(r.x, r.y, r.w, r.h); t.globalAlpha = 1
    }
    if (this.mask) { t.globalCompositeOperation = "destination-in"; copyWhole(t, this.mask) }
    t.restore()
    g.save()
    g.globalAlpha = b.opacity
    g.globalCompositeOperation = b.kind === "erase" ? "destination-out" : l.alphaLock ? "source-atop" : "source-over"
    g.drawImage(this.tmp.canvas, r.x, r.y, r.w, r.h, r.x, r.y, r.w, r.h)
    g.restore()
  }
  private put(dabs: Dab[]) {
    const s = this.stroke!, colour = s.brush.kind === "erase" ? "#000000" : this.options.colour
    let box: Rect | null = null
    for (const base of dabs) for (const d of mirrored(base, this.options.symmetry, this.w, this.h)) {
      const pad = d.size / 2 + (s.brush.wet ? s.brush.size / 2 : 2)
      box = union(box, { x: d.x - pad, y: d.y - pad, w: pad * 2, h: pad * 2 })
      if (s.brush.kind === "smudge") continue
      this.stamp(this.buffer.g, d, s.brush, colour)
    }
    if (s.brush.kind === "smudge") for (const d of dabs) this.smudge(d)
    if (!box) return
    s.box = union(s.box, box)
    this.invalidate(box)
  }
  /* Drag the colour under the brush along: lay the previous spot over the next one, masked by the tip. */
  private smudge(d: Dab) {
    const s = this.stroke!, from = s.held
    s.held = d
    if (!from) return
    const n = Math.max(2, Math.ceil(d.size)), t = surface(n, n)
    t.g.drawImage(s.layer.canvas, from.x - n / 2, from.y - n / 2, n, n, 0, 0, n, n)
    t.g.globalCompositeOperation = "destination-in"
    t.g.drawImage(tip(n, s.brush.hardness, 0, "#000000"), 0, 0, n, n)
    const g = s.layer.g
    g.save(); this.clipTo(g)
    g.globalAlpha = d.alpha
    if (s.layer.alphaLock) g.globalCompositeOperation = "source-atop"
    g.drawImage(t.canvas, d.x - n / 2, d.y - n / 2)
    g.restore()
  }
  private clipTo(g: CanvasRenderingContext2D) {
    if (!this.selection) return
    g.beginPath(); this.selection.forEach((p, i) => (i ? g.lineTo(p.x, p.y) : g.moveTo(p.x, p.y))); g.closePath(); g.clip()
  }
  private beginStroke(e: PointerEvent, p: Pt, eraser: boolean) {
    if (!this.editable()) return
    const brush = eraser ? this.brushes.erase : this.brush, layer = this.layer
    this.buffer.g.clearRect(0, 0, this.w, this.h)
    this.stroke = { layer, brush, stroker: new Stroker(brush), box: null, pointer: e.pointerId, held: null, start: p, rule: null, last: { x: e.clientX, y: e.clientY, t: e.timeStamp, p: 0.4 } }
    if (brush.kind === "smudge") { const c = surface(this.w, this.h); c.g.drawImage(layer.canvas, 0, 0); this.stroke.before = c.canvas }
    this.put(this.stroke.stroker.add(this.sample(e)))
  }
  private sample(e: PointerEvent): Sample {
    const s = this.stroke!, p = this.at(e)
    let pressure: number
    if (e.pointerType === "pen") pressure = pressureCurve(e.pressure, this.pen)
    else if (this.pen.speed) {
      const dt = Math.max(1, e.timeStamp - s.last.t), v = Math.hypot(e.clientX - s.last.x, e.clientY - s.last.y) / dt
      pressure = s.last.p + (speedPressure(v) - s.last.p) * 0.25
    } else pressure = 0.7
    s.last = { x: e.clientX, y: e.clientY, t: e.timeStamp, p: pressure }
    let q = p
    const vps = this.vanishing()
    if (this.options.perspectiveSnap && vps.length) {
      if (!s.rule && Math.hypot(p.x - s.start.x, p.y - s.start.y) > 8 / this.view.zoom) {
        // The vanishing point whose line is closest to the way the stroke sets off.
        const off = (v: Pt) => { const n = onLine(p, s.start, v); return Math.hypot(n.x - p.x, n.y - p.y) }
        s.rule = vps.reduce((a, b) => (off(b) < off(a) ? b : a))
      }
      q = s.rule ? onLine(p, s.start, s.rule) : s.start
    }
    const t = e.pointerType === "pen" ? tiltOf(e.tiltX, e.tiltY) : { tilt: 0, azimuth: 0 }
    return { ...q, p: clamp(pressure), tilt: t.tilt, azimuth: t.azimuth - this.view.rot }
  }
  private endStroke() {
    const s = this.stroke!
    this.put(s.stroker.end())
    const r = s.box && clip(s.box, this.w, this.h)
    if (r) {
      if (s.brush.kind === "smudge") this.edit(s.layer, r, () => {}, s.before)
      else this.edit(s.layer, r, () => this.lay(s.layer.g, r, s.brush, s.layer))
    }
    this.stroke = null
    this.invalidate(r ?? undefined)
  }
  private cancelStroke() {
    const s = this.stroke
    if (!s) return
    if (s.before) { s.layer.g.clearRect(0, 0, this.w, this.h); s.layer.g.drawImage(s.before, 0, 0) }
    this.stroke = null
    this.invalidate()
  }

  // ---------------------------------------------------------------- shapes, fill, text
  private drawShape(to: Pt, even: boolean) {
    const s = this.shape!, o = this.options, b = { ...this.brushes.brush, smoothing: 0, scatter: 0 }
    let { x, y } = to
    const a = s.from
    if (even) {
      if (o.tool === "line") { const d = Math.hypot(x - a.x, y - a.y), k = Math.round(Math.atan2(y - a.y, x - a.x) / (Math.PI / 12)) * (Math.PI / 12); x = a.x + Math.cos(k) * d; y = a.y + Math.sin(k) * d }
      else { const d = Math.max(Math.abs(x - a.x), Math.abs(y - a.y)); x = a.x + Math.sign(x - a.x) * d; y = a.y + Math.sign(y - a.y) * d }
    }
    const pts: Pt[] = o.tool === "line" ? [a, { x, y }]
      : o.tool === "box" ? [a, { x, y: a.y }, { x, y }, { x: a.x, y }, a]
      : Array.from({ length: 73 }, (_, i) => ({ x: (a.x + x) / 2 + (Math.abs(x - a.x) / 2) * Math.cos((i * Math.PI) / 36), y: (a.y + y) / 2 + (Math.abs(y - a.y) / 2) * Math.sin((i * Math.PI) / 36) }))
    const g = this.buffer.g
    g.clearRect(0, 0, this.w, this.h)
    const filled = o.shapeFilled && o.tool !== "line"
    if (filled) { g.globalAlpha = 1; g.fillStyle = o.colour; g.beginPath(); pts.forEach((p) => g.lineTo(p.x, p.y)); g.fill() }
    else {
      const stroker = new Stroker(b), one = (p: Pt) => ({ ...p, p: 0.75, tilt: 0, azimuth: 0 })
      for (let i = 1; i < pts.length; i++) { // each side by itself keeps the corners sharp
        for (const base of [...stroker.add(one(pts[i - 1])), ...stroker.add(one(pts[i])), ...stroker.end(one(pts[i]))]) for (const d of mirrored(base, o.symmetry, this.w, this.h)) this.stamp(g, d, b, o.colour)
      }
    }
    g.globalAlpha = 1
    const old = s.box
    s.box = o.symmetry === "off" ? bounds(pts, b.size * 2 + 4) : this.full
    this.invalidate(union(old, s.box))
  }
  private get shapeBrush(): Brush { const b = this.brushes.brush; return this.options.shapeFilled && this.options.tool !== "line" ? { ...b, opacity: 1, grain: 0, wet: false } : b }
  private endShape() {
    const s = this.shape!, r = s.box && clip(s.box, this.w, this.h)
    if (r) this.edit(this.layer, r, () => this.lay(this.layer.g, r, this.shapeBrush, this.layer))
    this.shape = null
    this.invalidate()
  }
  fill(p: Pt) {
    if (!this.editable()) return
    const reference = this.layers.filter((l) => l.reference && l.visible)
    let source: HTMLCanvasElement
    if (reference.length) { const s = surface(this.w, this.h); reference.forEach((l) => put(s.g, l)); source = s.canvas }
    else source = this.options.fillAll ? this.flat(true) : this.layer.canvas
    const copy = surface(this.w, this.h)
    copy.g.drawImage(source, 0, 0)
    const { data } = copy.g.getImageData(0, 0, this.w, this.h)
    const area = floodFill(data, this.w, this.h, p.x, p.y, this.options.tolerance)
    const c = [1, 3, 5].map((i) => parseInt(this.options.colour.slice(i, i + 2), 16)), img = copy.g.createImageData(this.w, this.h)
    for (let i = 0; i < area.length; i++) if (area[i]) { img.data[i * 4] = c[0]; img.data[i * 4 + 1] = c[1]; img.data[i * 4 + 2] = c[2]; img.data[i * 4 + 3] = 255 }
    copy.g.putImageData(img, 0, 0)
    const l = this.layer
    this.edit(l, this.full, () => { l.g.save(); this.clipTo(l.g); if (l.alphaLock) l.g.globalCompositeOperation = "source-atop"; l.g.drawImage(copy.canvas, 0, 0); l.g.restore() })
  }
  pick(p: Pt) {
    if (p.x < 0 || p.y < 0 || p.x >= this.w || p.y >= this.h) return
    const s = surface(1, 1)
    s.g.drawImage(this.flat(true), -Math.floor(p.x), -Math.floor(p.y))
    const [r, g, b] = s.g.getImageData(0, 0, 1, 1).data
    const hex = "#" + [r, g, b].map((v) => v.toString(16).padStart(2, "0")).join("")
    this.set({ colour: hex }); this.onColour(hex)
  }
  text(at: Pt, text: string, size: number, font: string, bold: boolean) {
    const l = this.addLayer(text.split("\n")[0].slice(0, 40))
    if (!l) return
    l.g.font = `${bold ? 700 : 400} ${size}px ${font}`; l.g.fillStyle = this.options.colour; l.g.textBaseline = "top"
    text.split("\n").forEach((t, i) => l.g.fillText(t, at.x, at.y + i * size * 1.25))
    this.stale(); this.touch()
  }
  /* A picture as a new layer, scaled down to fit. */
  place(source: CanvasImageSource & { width: number; height: number }, name: string) {
    this.settle()
    const l = newLayer(this.w, this.h, name), k = Math.min(1, this.w / source.width, this.h / source.height)
    l.g.imageSmoothingQuality = "high"
    l.g.drawImage(source, (this.w - source.width * k) / 2, (this.h - source.height * k) / 2, source.width * k, source.height * k)
    this.structural({ layers: insert(this.layers, this.active + 1, l), active: this.active + 1 }, this.layerBytes)
  }

  // ---------------------------------------------------------------- selection and transform
  setSelection(pts: Pt[] | null) {
    this.selection = pts
    this.mask = null
    if (pts) { const m = surface(this.w, this.h); this.clipTo(m.g); m.g.fillRect(0, 0, this.w, this.h); this.mask = m.canvas }
    this.paint(); this.changed()
  }
  selectAll() { this.settle(); this.setSelection(rectPts({ x: 0, y: 0 }, { x: this.w, y: this.h })) }
  deselect() { this.settle(); this.setSelection(null) }
  private content(l: Layer): Rect | null {
    const s = surface(this.w, this.h)
    s.g.save(); if (this.selection) { s.g.beginPath(); this.selection.forEach((p) => s.g.lineTo(p.x, p.y)); s.g.clip() }
    s.g.drawImage(l.canvas, 0, 0); s.g.restore()
    const { data } = s.g.getImageData(0, 0, this.w, this.h)
    let x0 = this.w, y0 = this.h, x1 = -1, y1 = -1
    for (let y = 0, i = 3; y < this.h; y++) for (let x = 0; x < this.w; x++, i += 4) if (data[i]) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; y1 = y }
    return x1 < 0 ? null : { x: x0, y: y0, w: x1 - x0 + 1, h: y1 - y0 + 1 }
  }
  private cut(l: Layer, r: Rect) {
    const s = surface(r.w, r.h)
    s.g.translate(-r.x, -r.y); this.clipTo(s.g); s.g.drawImage(l.canvas, 0, 0)
    return s.canvas
  }
  lift() {
    const l = this.layer
    if (this.floating || !l || l.locked || !l.visible) return
    const r = this.content(l)
    if (!r) return
    const original = surface(this.w, this.h)
    original.g.drawImage(l.canvas, 0, 0)
    this.floating = { canvas: this.cut(l, r), x: r.x + r.w / 2, y: r.y + r.h / 2, sx: 1, sy: 1, rot: 0, layer: l, original: original.canvas }
    l.g.save(); this.clipTo(l.g); l.g.clearRect(0, 0, this.w, this.h); l.g.restore()
    this.invalidate(); this.changed()
  }
  private drawFloating(g: CanvasRenderingContext2D) {
    const f = this.floating!
    g.save(); g.translate(f.x, f.y); g.rotate(f.rot); g.scale(f.sx, f.sy)
    g.imageSmoothingQuality = "high"
    g.drawImage(f.canvas, -f.canvas.width / 2, -f.canvas.height / 2); g.restore()
  }
  private corners(): Pt[] {
    const f = this.floating!, c = Math.cos(f.rot), s = Math.sin(f.rot), w = (f.canvas.width / 2) * f.sx, h = (f.canvas.height / 2) * f.sy
    return [[-w, -h], [w, -h], [w, h], [-w, h]].map(([x, y]) => ({ x: f.x + x * c - y * s, y: f.y + x * s + y * c }))
  }
  private spinner(): Pt {
    const q = this.corners().map((c) => this.view.toScreen(c)), m = { x: (q[0].x + q[1].x) / 2, y: (q[0].y + q[1].y) / 2 }
    const o = this.view.toScreen(this.floating!), d = Math.hypot(m.x - o.x, m.y - o.y) || 1
    return { x: m.x + ((m.x - o.x) / d) * 28, y: m.y + ((m.y - o.y) / d) * 28 }
  }
  transform(change: Partial<Pick<Floating, "x" | "y" | "sx" | "sy" | "rot">>) {
    if (!this.floating) this.lift()
    if (!this.floating) return
    Object.assign(this.floating, change)
    this.invalidate(); this.changed()
  }
  flipContent(axis: "x" | "y") {
    if (!this.floating) this.lift()
    const f = this.floating
    if (f) this.transform(axis === "x" ? { sx: -f.sx } : { sy: -f.sy })
  }
  /* Put the moved pixels down. */
  settle() {
    const f = this.floating
    if (!f) return
    const moved = f.canvas && bounds(this.corners(), 2)
    const start = f.original
    this.edit(f.layer, this.full, () => {
      this.drawFloating(f.layer.g)
      this.floating = null
    }, start)
    if (this.selection && moved) { // the selection goes along
      const c = clip(moved, this.w, this.h)
      this.setSelection(c ? rectPts({ x: c.x, y: c.y }, { x: c.x + c.w, y: c.y + c.h }) : null)
    }
  }
  cancelMove() {
    const f = this.floating
    if (!f) return
    f.layer.g.clearRect(0, 0, this.w, this.h); f.layer.g.drawImage(f.original, 0, 0)
    this.floating = null
    this.invalidate(); this.changed()
  }
  copy(cut = false) {
    this.settle()
    const r = this.content(this.layer)
    if (!r) { this.onNotice("There is nothing to copy on this layer."); return false }
    this.clipboard = { canvas: this.cut(this.layer, r), x: r.x, y: r.y }
    if (cut) this.clear()
    return true
  }
  paste() {
    const c = this.clipboard
    if (!c) return false
    this.setSelection(null)
    const l = this.addLayer("Pasted")
    if (!l) return false
    l.g.drawImage(c.canvas, c.x, c.y)
    this.stale(); this.touch()
    this.set({ tool: "move" })
    return true
  }
  resizePage(r: Rect) {
    this.settle()
    const x = Math.round(r.x), y = Math.round(r.y), w = Math.round(r.w), h = Math.round(r.h)
    if (w < 256 || h < 256 || w > 4096 || h > 4096) return this.onNotice("A page is 256 to 4096 pixels on each side.")
    const layers = this.layers.map((l) => { const n = newLayer(w, h, l.name, props(l), l.id); n.g.drawImage(l.canvas, -x, -y); return n })
    this.structural({ layers, w, h }, this.layerBytes * layers.length)
  }
  crop() {
    if (!this.selection) return this.onNotice("Select an area first.")
    const r = clip(bounds(this.selection), this.w, this.h)
    if (r) this.resizePage(r)
  }

  flat(paper: boolean): HTMLCanvasElement {
    const s = surface(this.w, this.h)
    if (paper) { s.g.fillStyle = "#fff"; s.g.fillRect(0, 0, this.w, this.h) }
    this.layers.forEach((l) => {
      put(s.g, l)
      if (this.floating?.layer === l) { s.g.globalAlpha = l.opacity; this.drawFloating(s.g) }
    })
    return s.canvas
  }

  // ---------------------------------------------------------------- input
  private local(e: { clientX: number; clientY: number }): Pt { const r = this.screen!.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top } }
  private at(e: { clientX: number; clientY: number }) { return this.view.toPage(this.local(e)) }
  private down = (e: PointerEvent) => {
    if (!this.screen) return
    this.screen.focus({ preventScroll: true })
    if (e.pointerType === "pen" && !this.sawPen) { this.sawPen = true; this.changed() }
    if (e.pointerType === "touch") {
      this.touches.set(e.pointerId, this.local(e))
      if (this.touches.size === 2) {
        if (this.stroke || this.shape) { this.cancelStroke(); this.shape = null; this.invalidate() }
        this.drag = null; this.lasso = null
        return
      }
      if (this.touches.size > 2) return
      const f = this.options.fingerDraws
      if (this.stroke || f === "never" || (f === "auto" && this.sawPen)) return this.startPan(e) // a palm, or a finger next to a pen
    }
    if (this.stroke || this.shape || this.drag) return
    try { this.screen.setPointerCapture(e.pointerId) } catch { /* a synthetic pointer */ }
    const p = this.at(e), o = this.options
    if (e.button === 1 || this.space || o.tool === "hand") return this.startPan(e)
    const vp = this.vanishing().findIndex((v) => { const s = this.view.toScreen(v), l = this.local(e); return Math.hypot(s.x - l.x, s.y - l.y) < 12 })
    if (vp >= 0) { this.drag = { pointer: e.pointerId, move: (q) => this.set({ vp: this.options.vp.map((v, i) => (i === vp ? { x: q.x / this.w, y: q.y / this.h } : v)) }) }; return }
    const eraser = e.pointerType === "pen" && (e.buttons & 32) !== 0
    if (e.altKey && ["brush", "fill", "line", "box", "oval"].includes(o.tool)) return this.pick(p)
    if (e.button !== 0 && !eraser) return
    if (eraser) return this.beginStroke(e, p, true)
    switch (o.tool) {
      case "brush": case "erase": case "smudge": return this.beginStroke(e, p, false)
      case "fill": return this.fill(p)
      case "pick": this.pick(p); this.drag = { pointer: e.pointerId, move: (q) => this.pick(q) }; return
      case "text": this.onText?.(p); return
      case "line": case "box": case "oval":
        if (this.editable()) { this.buffer.g.clearRect(0, 0, this.w, this.h); this.shape = { from: p, pointer: e.pointerId, box: null } }
        return
      case "rect": case "lasso":
        this.deselect(); this.lasso = [p]
        this.drag = {
          pointer: e.pointerId,
          move: (q) => { this.lasso = o.tool === "rect" ? rectPts(p, q) : [...this.lasso!, q]; this.paint() },
          up: () => {
            const pts = (this.lasso ?? []).map((q) => ({ x: clamp(q.x, 0, this.w), y: clamp(q.y, 0, this.h) }))
            this.lasso = null
            const b = pts.length > 2 ? bounds(pts) : null
            this.setSelection(b && b.w > 2 && b.h > 2 ? pts : null)
          },
        }
        return
      case "move": return this.startMove(e, p)
    }
  }
  private startPan(e: PointerEvent) {
    let last = this.local(e)
    this.drag = { pointer: e.pointerId, move: (_, ev) => { const n = this.local(ev); this.view.pan(n.x - last.x, n.y - last.y); last = n; this.paint() } }
  }
  private startMove(e: PointerEvent, p: Pt) {
    if (!this.floating) { if (!this.editable()) return; this.lift() }
    const f = this.floating
    if (!f) return this.onNotice("There is nothing to move on this layer.")
    const l = this.local(e), near = (q: Pt) => Math.hypot(q.x - l.x, q.y - l.y) < (e.pointerType === "touch" ? 22 : 12)
    const start = { ...f }
    if (near(this.spinner())) {
      const a0 = Math.atan2(p.y - f.y, p.x - f.x)
      this.drag = { pointer: e.pointerId, move: (q, ev) => { let a = start.rot + Math.atan2(q.y - f.y, q.x - f.x) - a0; if (ev.shiftKey) a = Math.round(a / (Math.PI / 12)) * (Math.PI / 12); this.transform({ rot: a }) } }
      return
    }
    const i = this.corners().findIndex((c) => near(this.view.toScreen(c)))
    if (i >= 0) {
      const cos = Math.cos(-f.rot), sin = Math.sin(-f.rot), rel = (q: Pt) => ({ x: (q.x - f.x) * cos - (q.y - f.y) * sin, y: (q.x - f.x) * sin + (q.y - f.y) * cos })
      const r0 = rel(this.corners()[i])
      const floor = (k: number) => (Math.abs(k) < 0.02 ? 0.02 * (Math.sign(k) || 1) : k)
      this.drag = { pointer: e.pointerId, move: (q, ev) => { const r = rel(q), kx = floor(r.x / r0.x), ky = floor(r.y / r0.y); if (ev.shiftKey) this.transform({ sx: start.sx * kx, sy: start.sy * ky }); else { const k = Math.max(0.02, (Math.abs(kx) + Math.abs(ky)) / 2); this.transform({ sx: start.sx * k, sy: start.sy * k }) } } }
      return
    }
    this.drag = { pointer: e.pointerId, move: (q) => this.transform({ x: start.x + q.x - p.x, y: start.y + q.y - p.y }) }
  }
  private move = (e: PointerEvent) => {
    if (e.pointerType === "touch" && this.touches.has(e.pointerId)) {
      if (this.touches.size >= 2) {
        const ids = [...this.touches.keys()].slice(0, 2)
        if (!ids.includes(e.pointerId)) return
        const [a0, b0] = ids.map((i) => this.touches.get(i)!)
        this.touches.set(e.pointerId, this.local(e))
        const [a, b] = ids.map((i) => this.touches.get(i)!)
        const m0 = { x: (a0.x + b0.x) / 2, y: (a0.y + b0.y) / 2 }, m = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
        this.view.pan(m.x - m0.x, m.y - m0.y)
        const k = Math.hypot(b.x - a.x, b.y - a.y) / Math.max(1, Math.hypot(b0.x - a0.x, b0.y - a0.y))
        const turn = Math.atan2(b.y - a.y, b.x - a.x) - Math.atan2(b0.y - a0.y, b0.x - a0.x)
        this.view.around(m, () => { this.view.zoom *= k; this.view.rot += Math.atan2(Math.sin(turn), Math.cos(turn)) })
        this.paint()
        return
      }
      this.touches.set(e.pointerId, this.local(e))
    }
    if (this.stroke?.pointer === e.pointerId) {
      const events = e.getCoalescedEvents?.() ?? []
      for (const c of events.length ? events : [e]) this.put(this.stroke.stroker.add(this.sample(c)))
    } else if (this.shape?.pointer === e.pointerId) this.drawShape(this.at(e), e.shiftKey)
    else if (this.drag?.pointer === e.pointerId) this.drag.move(this.at(e), e)
  }
  private up = (e: PointerEvent) => {
    this.touches.delete(e.pointerId)
    if (this.stroke?.pointer === e.pointerId) this.endStroke()
    else if (this.shape?.pointer === e.pointerId) this.endShape()
    else if (this.drag?.pointer === e.pointerId) { const d = this.drag; this.drag = null; d.up?.(); this.paint(); this.changed() }
    else if (e.pointerType === "touch") this.changed()
  }
  private cancel = (e: PointerEvent) => {
    this.touches.delete(e.pointerId)
    if (this.stroke?.pointer === e.pointerId) this.cancelStroke()
    if (this.shape?.pointer === e.pointerId) { this.shape = null; this.invalidate() }
    if (this.drag?.pointer === e.pointerId) { this.drag = null; this.lasso = null; this.paint() }
  }
  private wheel = (e: WheelEvent) => {
    e.preventDefault()
    if (e.ctrlKey || e.metaKey || e.deltaMode || Math.abs(e.deltaY) >= 100) this.zoomBy(Math.exp(-e.deltaY * (e.ctrlKey && Math.abs(e.deltaY) < 50 ? 0.01 : 0.0015) * (e.deltaMode ? 33 : 1)), this.local(e))
    else { this.view.pan(-e.deltaX, -e.deltaY); this.paint() }
  }
  zoomBy(k: number, at: Pt = { x: this.view.width / 2, y: this.view.height / 2 }) { this.view.around(at, () => { this.view.zoom *= k }); this.paint(); this.changed() }
  turn(a: number) { this.view.rot += a; this.paint(); this.changed() }
  mirrorView() { this.view.mirror = !this.view.mirror; this.paint(); this.changed() }
  fitView() { this.view.mirror = false; this.view.fit(this.w, this.h); this.paint(); this.changed() }
}

export const props = (l: Layer): LayerProps => ({ name: l.name, opacity: l.opacity, blend: l.blend, visible: l.visible, locked: l.locked, alphaLock: l.alphaLock, reference: l.reference })
const clampIndex = (i: number, n: number) => Math.min(Math.max(i, 0), n - 1)
const insert = <T,>(a: T[], i: number, v: T) => [...a.slice(0, i), v, ...a.slice(i)]
const rectPts = (a: Pt, b: Pt): Pt[] => [a, { x: b.x, y: a.y }, b, { x: a.x, y: b.y }]
const copyWhole = (g: CanvasRenderingContext2D, c: HTMLCanvasElement) => g.drawImage(c, 0, 0)
function put(g: CanvasRenderingContext2D, l: Layer) {
  if (!l.visible) return
  g.globalAlpha = l.opacity; g.globalCompositeOperation = l.blend
  g.drawImage(l.canvas, 0, 0)
  reset(g)
}
function reset(g: CanvasRenderingContext2D) { g.globalAlpha = 1; g.globalCompositeOperation = "source-over" }
