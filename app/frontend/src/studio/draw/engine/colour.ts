export type Hsv = { h: number; s: number; v: number }
export function hsvToHex({ h, s, v }: Hsv) {
  const f = (n: number) => { const k = (n + h / 60) % 6; return Math.round(255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1)))) }
  return "#" + [f(5), f(3), f(1)].map((x) => x.toString(16).padStart(2, "0")).join("")
}
export function hexToHsv(hex: string): Hsv {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
  const v = Math.max(r, g, b), c = v - Math.min(r, g, b)
  const h = c ? 60 * (v === r ? ((g - b) / c + 6) % 6 : v === g ? (b - r) / c + 2 : (r - g) / c + 4) : 0
  return { h, s: v ? c / v : 0, v }
}
