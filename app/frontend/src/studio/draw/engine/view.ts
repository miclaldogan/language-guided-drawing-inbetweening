export type Pt = { x: number; y: number }
export type Rect = { x: number; y: number; w: number; h: number }
export type Matrix = [number, number, number, number, number, number]

/* The page point (cx, cy) is in the middle of the viewport. */
export class View {
  cx = 0; cy = 0; zoom = 1; rot = 0; mirror = false
  width = 1; height = 1
  matrix(): Matrix {
    const c = Math.cos(this.rot) * this.zoom, s = Math.sin(this.rot) * this.zoom, m = this.mirror ? -1 : 1
    const a = m * c, b = m * s, cc = -s, d = c
    return [a, b, cc, d, this.width / 2 - a * this.cx - cc * this.cy, this.height / 2 - b * this.cx - d * this.cy]
  }
  toScreen(p: Pt): Pt { const [a, b, c, d, e, f] = this.matrix(); return { x: a * p.x + c * p.y + e, y: b * p.x + d * p.y + f } }
  toPage(p: Pt): Pt {
    const [a, b, c, d, e, f] = this.matrix(), k = a * d - b * c, x = p.x - e, y = p.y - f
    return { x: (d * x - c * y) / k, y: (a * y - b * x) / k }
  }
  fit(w: number, h: number, margin = 32) {
    this.rot = 0; this.cx = w / 2; this.cy = h / 2
    this.zoom = Math.max(0.02, Math.min((this.width - margin) / w, (this.height - margin) / h))
  }
  /* Change the view so that the page point under `at` stays there. */
  around(at: Pt, change: () => void) {
    const before = this.toPage(at)
    change()
    this.zoom = Math.min(32, Math.max(0.05, this.zoom))
    const after = this.toPage(at)
    this.cx += before.x - after.x; this.cy += before.y - after.y
  }
  pan(dx: number, dy: number) {
    const a = this.toPage({ x: 0, y: 0 }), b = this.toPage({ x: dx, y: dy })
    this.cx -= b.x - a.x; this.cy -= b.y - a.y
  }
}

export function bounds(pts: Pt[], pad = 0): Rect {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const p of pts) { x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y); x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y) }
  return { x: x0 - pad, y: y0 - pad, w: x1 - x0 + pad * 2, h: y1 - y0 + pad * 2 }
}
export function union(a: Rect | null, b: Rect): Rect {
  if (!a) return b
  const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y)
  return { x, y, w: Math.max(a.x + a.w, b.x + b.w) - x, h: Math.max(a.y + a.h, b.y + b.h) - y }
}
/* Whole pixels inside the page; null when nothing is left. */
export function clip(r: Rect, w: number, h: number): Rect | null {
  const x = Math.max(0, Math.floor(r.x)), y = Math.max(0, Math.floor(r.y))
  const x1 = Math.min(w, Math.ceil(r.x + r.w)), y1 = Math.min(h, Math.ceil(r.y + r.h))
  return x1 > x && y1 > y ? { x, y, w: x1 - x, h: y1 - y } : null
}
/* Nearest point on the line from a through b: keeps a stroke on a perspective line. */
export function onLine(p: Pt, a: Pt, b: Pt): Pt {
  const dx = b.x - a.x, dy = b.y - a.y, k = dx * dx + dy * dy
  if (!k) return p
  const t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / k
  return { x: a.x + dx * t, y: a.y + dy * t }
}
