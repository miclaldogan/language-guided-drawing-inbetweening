export type Surface = { canvas: HTMLCanvasElement; g: CanvasRenderingContext2D }
export function surface(w: number, h: number): Surface {
  const canvas = document.createElement("canvas")
  canvas.width = Math.max(1, Math.round(w)); canvas.height = Math.max(1, Math.round(h))
  return { canvas, g: canvas.getContext("2d")! }
}
export const png = (c: HTMLCanvasElement, type = "image/png", quality?: number) =>
  new Promise<Blob>((ok, no) => c.toBlob((b) => (b ? ok(b) : no(new Error("no image"))), type, quality))

/* Repeatable noise, so that grain looks the same on every device. */
function noise(seed: number) { return () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 2 ** 32 } }

let grainTile: HTMLCanvasElement | null = null
export function grain(): HTMLCanvasElement {
  if (grainTile) return grainTile
  const n = 256, r = noise(7), s = surface(n, n), a = Float32Array.from({ length: n * n }, r), img = s.g.createImageData(n, n)
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    let v = 0
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) v += a[((y + dy + n) % n) * n + ((x + dx + n) % n)]
    img.data[(y * n + x) * 4 + 3] = Math.max(0, Math.min(255, ((v / 9 - 0.5) * 3.4 + 0.5) * 255))
  }
  s.g.putImageData(img, 0, 0)
  return (grainTile = s.canvas)
}

const tips = new Map<string, HTMLCanvasElement>()
/* A coloured brush tip at the next power of two, so scaling down stays clean. */
export function tip(size: number, hardness: number, speckle: number, colour: string): HTMLCanvasElement {
  let n = 8
  while (n < size && n < 512) n *= 2
  const key = `${n}|${hardness}|${speckle}|${colour}`
  const have = tips.get(key)
  if (have) return have
  const s = surface(n, n), r = n / 2, g = s.g.createRadialGradient(r, r, 0, r, r, r)
  const edge = Math.min(0.98 - 1.2 / n, hardness)
  g.addColorStop(0, colour); g.addColorStop(Math.max(0, edge), colour)
  for (let i = 1; i < 8; i++) { const t = i / 8; g.addColorStop(edge + (1 - edge) * t, colour + Math.round(255 * (1 - t * t * (3 - 2 * t))).toString(16).padStart(2, "0")) }
  g.addColorStop(1, colour + "00")
  s.g.fillStyle = g; s.g.fillRect(0, 0, n, n)
  if (speckle) {
    const rnd = noise(11)
    s.g.globalCompositeOperation = "destination-out"
    const dot = Math.max(1, n / 24)
    for (let i = 0; i < speckle * 520; i++) { s.g.globalAlpha = 0.35 + rnd() * 0.65; s.g.fillRect(rnd() * n, rnd() * n, dot, dot) }
  }
  if (tips.size > 80) tips.clear()
  tips.set(key, s.canvas)
  return s.canvas
}
