/* From pointer samples to evenly spaced dabs. Pure: no canvas, no DOM. */
import type { Brush } from "./brushes.ts"

export type Sample = { x: number; y: number; p: number; tilt: number; azimuth: number }
export type Dab = { x: number; y: number; size: number; alpha: number; angle: number }
export type PenSettings = { softness: number; floor: number; speed: boolean }

export const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v))

/* softness -1 (needs a firm hand) … 1 (reacts to a light touch); floor is the pressure that still counts as zero. */
export function pressureCurve(p: number, s: PenSettings) {
  const t = clamp((p - s.floor) / (1 - s.floor))
  return t ** 2 ** -s.softness
}

/* Faster mouse movement means a lighter line. `speed` is in screen pixels per millisecond. */
export const speedPressure = (speed: number) => clamp(0.95 - speed * 0.22, 0.2, 0.95)

/* Tilt in radians from upright, and the direction the pen leans to. */
export function tiltOf(tiltX: number, tiltY: number) {
  const x = Math.tan((clamp(tiltX, -85, 85) * Math.PI) / 180), y = Math.tan((clamp(tiltY, -85, 85) * Math.PI) / 180)
  return { tilt: Math.atan(Math.hypot(x, y)), azimuth: Math.atan2(y, x) }
}

export class Stroker {
  private brush: Brush
  private random: () => number
  private smooth: Sample | null = null
  private last: Sample | null = null
  private mid: Sample | null = null
  private left = 0

  constructor(brush: Brush, random: () => number = Math.random) {
    this.brush = brush
    this.random = random
  }

  dabAt(s: Sample): Dab {
    const b = this.brush
    const lean = b.tilt ? clamp((s.tilt - 0.35) / 0.8) : 0
    const size = Math.max(0.6, b.size * (1 - b.pressureSize + b.pressureSize * s.p) * (1 + lean * 2.5))
    const alpha = clamp(b.flow * (1 - b.pressureOpacity + b.pressureOpacity * s.p) * (1 - lean * 0.6))
    const spread = b.scatter * size
    const r = () => this.random() * 2 - 1
    return {
      x: s.x + (spread ? r() * spread : 0), y: s.y + (spread ? r() * spread : 0), size, alpha,
      angle: b.jitter ? this.random() * Math.PI * 2 : b.angle === "tilt" && s.tilt > 0.1 ? s.azimuth : b.nib,
    }
  }

  add(s: Sample): Dab[] {
    if (!this.smooth) {
      this.smooth = this.last = this.mid = s
      const first = this.dabAt(s)
      this.left = Math.max(0.5, first.size * this.brush.spacing)
      return [first]
    }
    const k = 1 - this.brush.smoothing * 0.92
    const q = mix(this.smooth, s, k)
    this.smooth = q
    const m = mix(this.last!, q, 0.5)
    const out = this.curve(this.mid!, this.last!, m)
    this.last = q
    this.mid = m
    return out
  }

  /* Draw the rest, so that a smoothed line still ends where the pen was lifted. */
  end(s?: Sample): Dab[] {
    if (!this.smooth) return []
    const tip = s ?? this.last!
    const out = this.curve(this.mid!, this.last!, tip)
    this.smooth = null
    return out
  }

  private curve(a: Sample, c: Sample, b: Sample): Dab[] {
    const length = dist(a, c) + dist(c, b)
    const n = Math.max(1, Math.ceil(length / 2))
    const out: Dab[] = []
    let prev = a
    for (let i = 1; i <= n; i++) {
      const t = i / n
      const p = mix(mix(a, c, t), mix(c, b, t), t)
      this.segment(prev, p, out)
      prev = p
    }
    return out
  }

  private segment(a: Sample, b: Sample, out: Dab[]) {
    const d = dist(a, b)
    if (!d) return
    let at = this.left
    while (at <= d) {
      const dab = this.dabAt(mix(a, b, at / d))
      out.push(dab)
      at += Math.max(0.5, dab.size * this.brush.spacing)
    }
    this.left = at - d
  }
}

const dist = (a: Sample, b: Sample) => Math.hypot(b.x - a.x, b.y - a.y)
function mix(a: Sample, b: Sample, t: number): Sample {
  const l = (u: number, v: number) => u + (v - u) * t
  return { x: l(a.x, b.x), y: l(a.y, b.y), p: l(a.p, b.p), tilt: l(a.tilt, b.tilt), azimuth: b.azimuth }
}

export type Symmetry = "off" | "vertical" | "horizontal" | "both" | "radial"
export function mirrored(d: Dab, mode: Symmetry, w: number, h: number): Dab[] {
  const fx = { ...d, x: w - d.x, angle: Math.PI - d.angle }, fy = { ...d, y: h - d.y, angle: -d.angle }
  if (mode === "vertical") return [d, fx]
  if (mode === "horizontal") return [d, fy]
  if (mode === "both") return [d, fx, fy, { ...d, x: w - d.x, y: h - d.y, angle: d.angle + Math.PI }]
  if (mode === "radial") {
    const x = d.x - w / 2, y = d.y - h / 2
    return Array.from({ length: 6 }, (_, i) => {
      const a = (i * Math.PI) / 3, c = Math.cos(a), s = Math.sin(a)
      return { ...d, x: w / 2 + x * c - y * s, y: h / 2 + x * s + y * c, angle: d.angle + a }
    })
  }
  return [d]
}
