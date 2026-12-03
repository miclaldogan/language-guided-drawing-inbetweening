import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react"
import { ArrowDown, ArrowUp, Copy, Eye, EyeOff, Lock, LockOpen, Plus, Trash2, X } from "lucide-react"
import { BRUSHES, type Brush } from "./engine/brushes"
import { surface, tip } from "./engine/canvas"
import { hexToHsv, hsvToHex, type Hsv } from "./engine/colour"
import { clamp, pressureCurve, Stroker, tiltOf } from "./engine/stroke"
import { BLENDS, type Blend, type Layer, type Studio } from "./engine/studio"
import { addPreset, dropPreset, noteColour, palette, presets, recent, setPalette } from "./settings"

function Slide({ label, value, min = 0, max = 1, step = 0.01, show, onChange }: { label: string; value: number; min?: number; max?: number; step?: number; show?: (v: number) => string; onChange: (v: number) => void }) {
  return <label className="slide"><span>{label}</span><output>{show ? show(value) : `${Math.round(value * 100)} %`}</output><input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(+e.target.value)} /></label>
}
function Check({ label, on, onChange }: { label: string; on: boolean; onChange: (v: boolean) => void }) {
  return <label className="toggle"><input type="checkbox" checked={on} onChange={(e) => onChange(e.target.checked)} />{label}</label>
}

/* What a brush looks like, with the pressure rising and falling. */
function Sample({ brush }: { brush: Brush }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const g = ref.current!.getContext("2d")!, b = { ...brush, size: Math.min(brush.size, 26), smoothing: 0 }
    g.clearRect(0, 0, 300, 60); g.globalAlpha = 1
    const t = surface(300, 60), s = new Stroker(b, () => 0.5), dabs = []
    for (let i = 0; i <= 40; i++) { const k = i / 40; dabs.push(...s.add({ x: 24 + k * 252, y: 30 + Math.sin(k * 6.3) * 13, p: Math.sin(k * 3.14) * 0.95 + 0.05, tilt: 0, azimuth: 0 })) }
    for (const d of [...dabs, ...s.end()]) { t.g.save(); t.g.globalAlpha = d.alpha; t.g.translate(d.x, d.y); t.g.rotate(d.angle); t.g.scale(1, b.aspect); t.g.drawImage(tip(d.size, b.hardness, b.speckle, "#15111a"), -d.size / 2, -d.size / 2, d.size, d.size); t.g.restore() }
    g.globalAlpha = b.opacity; g.drawImage(t.canvas, 0, 0)
  }, [brush])
  return <canvas ref={ref} width={300} height={60} aria-hidden="true" />
}

export function BrushPanel({ s }: { s: Studio }) {
  const kind = s.brushKind, b = s.brush, want = kind === "brush" ? "paint" : kind
  const put = (more: Partial<Brush>) => s.setBrush(kind, { ...b, ...more })
  const [name, setName] = useState("")
  const px = (v: number) => `${Math.round(v)} px`
  return (
    <>
      <div className="ds__brushes">
        {[...BRUSHES, ...presets].filter((x) => x.kind === want).map((x) => (
          <div key={x.id} className="ds__brush"><button type="button" aria-pressed={b.id === x.id} onClick={() => s.setBrush(kind, x)}><Sample brush={x} /><span>{x.name}</span></button>
            {presets.includes(x) && <button className="btn btn--ghost btn--icon" type="button" aria-label={`Delete ${x.name}`} onClick={() => dropPreset(s, x.id)}><X /></button>}</div>
        ))}
      </div>
      <Slide label="Size" value={b.size} min={1} max={400} step={1} show={px} onChange={(size) => put({ size })} />
      <Slide label="Opacity" value={b.opacity} min={0.01} onChange={(opacity) => put({ opacity })} />
      <Slide label="Flow" value={b.flow} min={0.01} onChange={(flow) => put({ flow })} />
      <Slide label="Hardness" value={b.hardness} onChange={(hardness) => put({ hardness })} />
      <Slide label="Smoothing" value={b.smoothing} onChange={(smoothing) => put({ smoothing })} />
      <details className="ds__more"><summary>More settings</summary>
        <Slide label="Pressure changes size" value={b.pressureSize} onChange={(pressureSize) => put({ pressureSize })} />
        <Slide label="Pressure changes opacity" value={b.pressureOpacity} onChange={(pressureOpacity) => put({ pressureOpacity })} />
        <Slide label="Spacing" value={b.spacing} min={0.02} onChange={(spacing) => put({ spacing })} />
        <Slide label="Scatter" value={b.scatter} max={2} onChange={(scatter) => put({ scatter })} />
        <Slide label="Paper texture" value={b.grain} onChange={(grain) => put({ grain })} />
        <Slide label="Tip texture" value={b.speckle} onChange={(speckle) => put({ speckle })} />
        <Slide label="Tip roundness" value={b.aspect} min={0.1} onChange={(aspect) => put({ aspect })} />
        <Slide label="Tip angle" value={b.nib} min={-1.57} max={1.57} show={(v) => `${Math.round((v * 180) / Math.PI)}°`} onChange={(nib) => put({ nib })} />
        <Check label="Tilt shades" on={b.tilt} onChange={(tilt) => put({ tilt })} />
        <Check label="Wet edges" on={b.wet} onChange={(wet) => put({ wet })} />
        <Check label="Turn the tip at random" on={b.jitter} onChange={(jitter) => put({ jitter })} />
      </details>
      <form className="ds__line" onSubmit={(e) => { e.preventDefault(); const n = name.trim(); if (!n) return; const own = { ...b, id: crypto.randomUUID(), name: n }; addPreset(s, own); s.setBrush(kind, own); setName("") }}>
        <input className="input" aria-label="Name of the new brush" placeholder="Save as your brush" maxLength={30} value={name} onChange={(e) => setName(e.target.value)} /><button className="btn" type="submit" disabled={!name.trim()}>Save</button>
      </form>
    </>
  )
}

export function ColourPanel({ s }: { s: Studio }) {
  const hex = s.options.colour
  const [hsv, setHsv] = useState<Hsv>(() => hexToHsv(hex))
  const own = useRef(hex)
  useEffect(() => { if (own.current !== hex) { own.current = hex; setHsv(hexToHsv(hex)) } }, [hex])
  const put = (n: Hsv) => { setHsv(n); own.current = hsvToHex(n); s.set({ colour: own.current }) }
  const [text, setText] = useState(hex)
  useEffect(() => setText(hex), [hex])
  const done = () => noteColour(s, s.options.colour)
  const wheel = (e: PointerEvent<HTMLDivElement>) => { if (!e.buttons) return; const r = e.currentTarget.getBoundingClientRect(); put({ ...hsv, h: ((Math.atan2(e.clientY - r.top - r.height / 2, e.clientX - r.left - r.width / 2) * 180) / Math.PI + 450) % 360 }) }
  const square = (e: PointerEvent<HTMLDivElement>) => { e.stopPropagation(); if (!e.buttons) return; const r = e.currentTarget.getBoundingClientRect(); put({ ...hsv, s: clamp((e.clientX - r.left) / r.width), v: 1 - clamp((e.clientY - r.top) / r.height) }) }
  const grab = (fn: (e: PointerEvent<HTMLDivElement>) => void) => ({ onPointerDown: (e: PointerEvent<HTMLDivElement>) => { e.currentTarget.setPointerCapture(e.pointerId); fn(e) }, onPointerMove: fn, onPointerUp: done })
  const keys = (fn: (dx: number, dy: number) => void) => (e: KeyboardEvent) => { const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key]; if (d) { e.preventDefault(); e.stopPropagation(); fn(d[0], d[1]) } }
  const a = ((hsv.h - 90) * Math.PI) / 180
  return (
    <>
      <div className="wheel">
        <div className="wheel__ring" {...grab(wheel)} role="slider" tabIndex={0} aria-label="Hue" aria-valuemin={0} aria-valuemax={360} aria-valuenow={Math.round(hsv.h)} onKeyDown={keys((x, y) => put({ ...hsv, h: (hsv.h + (x + y) * 3 + 360) % 360 }))}><i style={{ left: `${50 + Math.cos(a) * 44.5}%`, top: `${50 + Math.sin(a) * 44.5}%` }} /></div>
        <div className="wheel__square" style={{ backgroundColor: hsvToHex({ h: hsv.h, s: 1, v: 1 }) }} {...grab(square)} role="slider" tabIndex={0} aria-label="Saturation and brightness" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(hsv.s * 100)} aria-valuetext={`Saturation ${Math.round(hsv.s * 100)} %, brightness ${Math.round(hsv.v * 100)} %`} onKeyDown={keys((x, y) => put({ ...hsv, s: clamp(hsv.s + x * 0.03), v: clamp(hsv.v + y * 0.03) }))}><i style={{ left: `${hsv.s * 100}%`, top: `${(1 - hsv.v) * 100}%` }} /></div>
      </div>
      <div className="ds__line">
        <span className="ds__pair"><button type="button" aria-label="Current colour" style={{ background: hex }} /><button type="button" aria-label={`Swap with ${s.options.second}`} title="Swap (X)" style={{ background: s.options.second }} onClick={() => s.set({ colour: s.options.second, second: hex })} /></span>
        <input className="input mono" aria-label="Colour code" value={text} maxLength={7} onChange={(e) => { setText(e.target.value); if (/^#[0-9a-f]{6}$/i.test(e.target.value)) s.set({ colour: e.target.value.toLowerCase() }) }} onBlur={() => { setText(hex); done() }} />
      </div>
      {recent.length > 0 && <><h3>Recent</h3><Chips list={recent} on={(c) => s.set({ colour: c })} /></>}
      <h3>Palette</h3>
      <Chips list={palette.length ? palette : BASIC} on={(c) => s.set({ colour: c })} />
      <div className="ds__line"><button className="btn" type="button" onClick={() => setPalette(s, [...new Set([...palette, hex])].slice(-48))}><Plus />Add colour</button>{palette.includes(hex) && <button className="btn btn--ghost" type="button" onClick={() => setPalette(s, palette.filter((c) => c !== hex))}>Remove it</button>}</div>
    </>
  )
}
const BASIC = ["#15111a", "#4a4550", "#8d8794", "#cfcad3", "#ffffff", "#7a2230", "#d8296c", "#e8693f", "#f2b33d", "#f3dfb4", "#4f7f3c", "#2f9c8f", "#2a6fbf", "#4b3f9c", "#8a5a3a", "#d9a27a"]
function Chips({ list, on }: { list: string[]; on: (c: string) => void }) {
  return <div className="ds__chips">{list.map((c) => <button key={c} type="button" aria-label={`Colour ${c}`} style={{ background: c }} onClick={() => on(c)} />)}</div>
}

function Thumb({ layer, revision }: { layer: Layer; revision: number }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const t = setTimeout(() => { const c = ref.current; if (!c) return; const g = c.getContext("2d")!; g.clearRect(0, 0, 64, 40); const k = Math.min(64 / layer.canvas.width, 40 / layer.canvas.height); g.drawImage(layer.canvas, (64 - layer.canvas.width * k) / 2, (40 - layer.canvas.height * k) / 2, layer.canvas.width * k, layer.canvas.height * k) }, 120)
    return () => clearTimeout(t)
  }, [layer, revision])
  return <canvas ref={ref} width={64} height={40} aria-hidden="true" />
}
export function LayerPanel({ s }: { s: Studio }) {
  const l = s.layer, i = s.active
  const before = useRef<number | null>(null)
  const blend = (b: string) => (b === "source-over" ? "Normal" : b[0].toUpperCase() + b.slice(1).replace("-", " "))
  return (
    <>
      <div className="ds__line">
        <select className="input" aria-label="Blend mode" value={l.blend} onChange={(e) => s.setLayer(i, { blend: e.target.value as Blend })}>{BLENDS.map((b) => <option key={b} value={b}>{blend(b)}</option>)}</select>
      </div>
      <label className="slide"><span>Opacity</span><output>{Math.round(l.opacity * 100)} %</output><input type="range" min={0} max={1} step={0.01} value={l.opacity}
        onChange={(e) => { before.current ??= l.opacity; s.setLayer(i, { opacity: +e.target.value }, false) }}
        onPointerUp={() => endOpacity()} onKeyUp={() => endOpacity()} onBlur={() => endOpacity()} /></label>
      <div className="ds__checks">
        <Check label="Lock transparency" on={l.alphaLock} onChange={(alphaLock) => s.setLayer(i, { alphaLock })} />
        <Check label="Fill follows this layer" on={l.reference} onChange={(reference) => s.setLayer(i, { reference })} />
      </div>
      <ol className="ds__layers" reversed>
        {s.layers.map((x, n) => (
          <li key={x.id} className={n === i ? "is-on" : ""}>
            <button className="btn btn--ghost btn--icon" type="button" aria-label={`${x.visible ? "Hide" : "Show"} ${x.name}`} onClick={() => s.setLayer(n, { visible: !x.visible })}>{x.visible ? <Eye /> : <EyeOff />}</button>
            <button className="ds__pick" type="button" aria-label={`Use ${x.name}`} aria-pressed={n === i} onClick={() => s.select(n)}><Thumb layer={x} revision={s.revision} /></button>
            <input key={x.name} aria-label={`Name of ${x.name}`} defaultValue={x.name} maxLength={60} onFocus={() => { if (n !== s.active) s.select(n) }} onBlur={(e) => { const v = e.target.value.trim(); if (v && v !== x.name) s.setLayer(s.layers.indexOf(x), { name: v }) }} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur() }} />
            <button className="btn btn--ghost btn--icon" type="button" aria-label={`${x.locked ? "Unlock" : "Lock"} ${x.name}`} onClick={() => s.setLayer(n, { locked: !x.locked })}>{x.locked ? <Lock /> : <LockOpen />}</button>
          </li>
        )).reverse()}
      </ol>
      <div className="ds__row">
        <button className="btn btn--icon" type="button" aria-label="New layer" title="New layer" onClick={() => s.addLayer()}><Plus /></button>
        <button className="btn btn--icon" type="button" aria-label="Duplicate layer" title="Duplicate layer" onClick={() => s.duplicateLayer()}><Copy /></button>
        <button className="btn btn--icon" type="button" aria-label="Move layer up" title="Move up" disabled={i === s.layers.length - 1} onClick={() => s.moveLayer(i, i + 1)}><ArrowUp /></button>
        <button className="btn btn--icon" type="button" aria-label="Move layer down" title="Move down" disabled={i === 0} onClick={() => s.moveLayer(i, i - 1)}><ArrowDown /></button>
        <button className="btn btn--icon" type="button" aria-label="Delete layer" title="Delete layer" disabled={s.layers.length === 1} onClick={() => s.removeLayer()}><Trash2 /></button>
      </div>
      <div className="ds__row"><button className="btn" type="button" disabled={i === 0} onClick={() => s.mergeDown()}>Merge down</button><button className="btn" type="button" disabled={s.layers.length === 1} onClick={() => s.flatten()}>Flatten</button></div>
    </>
  )
  function endOpacity() {
    if (before.current === null) return
    if (before.current !== l.opacity) s.recordLayer(i, { opacity: before.current }, { opacity: l.opacity })
    before.current = null
  }
}

export function GuidePanel({ s }: { s: Studio }) {
  const o = s.options
  return (
    <>
      <div className="field"><label htmlFor="gs">Symmetry</label><select className="input" id="gs" value={o.symmetry} onChange={(e) => s.set({ symmetry: e.target.value as typeof o.symmetry })}><option value="off">Off</option><option value="vertical">Left and right</option><option value="horizontal">Top and bottom</option><option value="both">Four quarters</option><option value="radial">Six rays</option></select></div>
      <Slide label="Grid" value={o.grid} max={200} step={10} show={(v) => (v ? `${v} px` : "off")} onChange={(grid) => s.set({ grid })} />
      <div className="field"><label htmlFor="gp">Perspective</label><select className="input" id="gp" value={o.perspective} onChange={(e) => s.set({ perspective: +e.target.value as 0 | 1 | 2 })}><option value={0}>Off</option><option value={1}>One vanishing point</option><option value={2}>Two vanishing points</option></select></div>
      {o.perspective > 0 && <><Check label="Strokes follow the lines" on={o.perspectiveSnap} onChange={(perspectiveSnap) => s.set({ perspectiveSnap })} /><p className="help">Drag the blue points on the page to place them.</p></>}
    </>
  )
}

export function PenPanel({ s }: { s: Studio }) {
  const pen = s.pen
  const put = (p: Partial<typeof pen>) => { s.pen = { ...pen, ...p }; s.changed() }
  const ref = useRef<HTMLCanvasElement>(null)
  const stroker = useRef<Stroker | null>(null)
  const [seen, setSeen] = useState<{ type: string; raw: number; p: number; tilt: number } | null>(null)
  const draw = (e: PointerEvent<HTMLCanvasElement>) => {
    if (!e.buttons || !stroker.current) return
    const r = e.currentTarget.getBoundingClientRect(), g = ref.current!.getContext("2d")!
    for (const c of e.nativeEvent.getCoalescedEvents?.() ?? [e.nativeEvent]) {
      const p = c.pointerType === "pen" ? pressureCurve(c.pressure, pen) : 0.6, t = tiltOf(c.tiltX, c.tiltY)
      for (const d of stroker.current.add({ x: ((c.clientX - r.left) / r.width) * 260, y: ((c.clientY - r.top) / r.height) * 130, p, ...t })) { g.globalAlpha = d.alpha; g.drawImage(tip(d.size, 0.9, 0, "#15111a"), d.x - d.size / 2, d.y - d.size / 2, d.size, d.size) }
      setSeen({ type: c.pointerType, raw: c.pressure, p, tilt: (t.tilt * 180) / Math.PI })
    }
  }
  const pts = Array.from({ length: 31 }, (_, i) => `${i * 2},${60 - pressureCurve(i / 30, pen) * 60}`).join(" ")
  return (
    <>
      <div className="ds__curve"><svg viewBox="0 0 60 60" role="img" aria-label="Pressure curve"><polyline points={pts} /></svg><div>
        <Slide label="Feel" value={pen.softness} min={-1} max={1} show={(v) => (Math.abs(v) < 0.05 ? "linear" : v > 0 ? "light hand" : "firm hand")} onChange={(softness) => put({ softness })} />
        <Slide label="Ignore below" value={pen.floor} max={0.3} onChange={(floor) => put({ floor })} /></div></div>
      <Check label="Mouse: slower is darker" on={pen.speed} onChange={(speed) => put({ speed })} />
      <div className="field" style={{ marginTop: 12 }}><label htmlFor="fd">Finger</label><select className="input" id="fd" value={s.options.fingerDraws} onChange={(e) => s.set({ fingerDraws: e.target.value as "auto" | "always" | "never" })}><option value="auto">Draws until a pen is used</option><option value="always">Always draws</option><option value="never">Only moves the page</option></select></div>
      <h3>Test area</h3>
      <canvas ref={ref} className="ds__test" width={260} height={130} aria-label="Pen test area" onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); stroker.current = new Stroker({ ...BRUSHES.find((b) => b.id === "ink")!, size: 16, smoothing: 0.2 }); draw(e) }} onPointerMove={draw} onPointerUp={() => { stroker.current = null }} />
      <p className="help" role="status">{seen ? `${seen.type}: pressure ${Math.round(seen.raw * 100)} %, becomes ${Math.round(seen.p * 100)} %, tilt ${Math.round(seen.tilt)}°` : "Draw here to see what your pen sends."}</p>
      <button className="btn" type="button" onClick={() => { ref.current!.getContext("2d")!.clearRect(0, 0, 260, 130); setSeen(null) }}>Clear</button>
    </>
  )
}
