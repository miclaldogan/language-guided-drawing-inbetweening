import assert from "node:assert/strict"
import { test } from "node:test"
import { BRUSHES } from "../engine/brushes.ts"
import { hexToHsv, hsvToHex } from "../engine/colour.ts"
import { floodFill } from "../engine/fill.ts"
import { History } from "../engine/history.ts"
import { mirrored, pressureCurve, speedPressure, Stroker, tiltOf, type Sample } from "../engine/stroke.ts"
import { clip, onLine, View } from "../engine/view.ts"
import { unzip, zip } from "../engine/zip.ts"

const at = (x: number, y = 0, p = 1): Sample => ({ x, y, p, tilt: 0, azimuth: 0 })
const brush = { ...BRUSHES[0], size: 10, spacing: 0.2, smoothing: 0, scatter: 0, jitter: false, pressureSize: 1, pressureOpacity: 0 }

test("dabs are evenly spaced whatever the pointer rate", () => {
  for (const step of [3, 17, 80]) {
    const s = new Stroker(brush), out = s.add(at(0))
    for (let x = step; x <= 240; x += step) out.push(...s.add(at(x)))
    out.push(...s.end())
    const gaps = out.slice(1).map((d, i) => d.x - out[i].x)
    assert.ok(gaps.every((g) => Math.abs(g - 2) < 1e-6), `${step}: ${gaps.slice(0, 5)}`)
  }
})
test("a smoothed stroke ends where the pen was lifted", () => {
  const s = new Stroker({ ...brush, smoothing: 1 })
  s.add(at(0)); s.add(at(50)); s.add(at(100))
  assert.ok(Math.abs(s.end(at(100)).at(-1)!.x - 100) < 2.1)
})
test("pressure and tilt change the dab", () => {
  const s = new Stroker({ ...brush, tilt: true })
  assert.ok(s.dabAt(at(0, 0, 0.2)).size < s.dabAt(at(0, 0, 0.9)).size)
  const lean = s.dabAt({ ...at(0), tilt: 1 })
  assert.ok(lean.size > s.dabAt(at(0)).size && lean.alpha < s.dabAt(at(0)).alpha)
})
test("pressure curve", () => {
  assert.equal(pressureCurve(0.02, { softness: 0, floor: 0.05, speed: true }), 0)
  assert.equal(pressureCurve(1, { softness: 1, floor: 0.05, speed: true }), 1)
  const soft = pressureCurve(0.3, { softness: 1, floor: 0, speed: true }), hard = pressureCurve(0.3, { softness: -1, floor: 0, speed: true })
  assert.ok(soft > 0.3 && hard < 0.3)
  assert.ok(speedPressure(0) > speedPressure(3))
  assert.ok(Math.abs(tiltOf(0, 45).tilt - Math.PI / 4) < 1e-9)
})
test("symmetry", () => {
  const d = { x: 10, y: 20, size: 4, alpha: 1, angle: 0 }
  assert.deepEqual(mirrored(d, "both", 100, 100).map((q) => [q.x, q.y]), [[10, 20], [90, 20], [10, 80], [90, 80]])
  assert.equal(mirrored(d, "radial", 100, 100).length, 6)
})
test("history is bounded and drops redo after a new step", () => {
  const h = new History(100)
  let v = 0
  const step = (n: number, bytes = 10) => { const old = v; v = n; h.push({ undo: () => { v = old }, redo: () => { v = n }, bytes }) }
  step(1); step(2); h.undo()
  assert.equal(v, 1); h.redo(); assert.equal(v, 2); h.undo(); step(5)
  assert.equal(h.canRedo, false)
  for (let i = 0; i < 50; i++) step(i, 30)
  assert.ok(h.bytes <= 100)
})
test("fill stays inside a closed line and leaks through a gap", () => {
  const w = 20, data = new Uint8ClampedArray(w * w * 4).fill(255)
  const ink = (x: number, y: number) => data.fill(0, (y * w + x) * 4, (y * w + x) * 4 + 3)
  for (let i = 5; i <= 14; i++) { ink(i, 5); ink(i, 14); ink(5, i); ink(14, i) }
  const count = (m: Uint8Array) => m.reduce((n, v) => n + (v ? 1 : 0), 0)
  assert.equal(count(floodFill(data, w, w, 9, 9, 0.1, false)), 64)
  assert.equal(count(floodFill(data, w, w, 9, 9, 0.1)), 64 + 32)
  data.fill(255, (9 * w + 5) * 4, (9 * w + 5) * 4 + 4)
  assert.equal(count(floodFill(data, w, w, 9, 9, 0.1, false)), 400 - 35)
})
test("zip round trip, and damage is noticed", () => {
  const data = Uint8Array.from({ length: 1000 }, (_, i) => i % 251)
  const z = zip([{ name: "mimetype", data: new TextEncoder().encode("image/openraster") }, { name: "layers/ç.png", data }])
  assert.deepEqual(unzip(z).get("layers/ç.png"), data)
  z[200] ^= 1
  assert.throws(() => unzip(z))
})
test("view keeps the point under the cursor and is invertible", () => {
  const v = new View()
  v.width = 800; v.height = 600; v.fit(1280, 800)
  v.mirror = true; v.rot = 0.7
  const p = v.toPage({ x: 123, y: 45 })
  v.around({ x: 123, y: 45 }, () => { v.zoom *= 2.5; v.rot += 1 })
  const s = v.toScreen(p)
  assert.ok(Math.hypot(s.x - 123, s.y - 45) < 1e-6)
})
test("geometry helpers", () => {
  assert.equal(clip({ x: 300, y: 0, w: 10, h: 10 }, 256, 256), null)
  assert.deepEqual(onLine({ x: 5, y: 9 }, { x: 0, y: 0 }, { x: 10, y: 0 }), { x: 5, y: 0 })
  for (const c of ["#000000", "#d8296c", "#1e6ec8", "#808080", "#ffffff"]) assert.equal(hsvToHex(hexToHsv(c)), c)
})
