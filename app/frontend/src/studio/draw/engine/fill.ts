/* Scanline flood fill. Returns a mask (255 inside) grown by one pixel, so no light rim stays along a line. */
export function floodFill(data: Uint8ClampedArray, w: number, h: number, x0: number, y0: number, tolerance: number, grow = true): Uint8Array {
  const mask = new Uint8Array(w * h)
  x0 |= 0; y0 |= 0
  if (x0 < 0 || y0 < 0 || x0 >= w || y0 >= h) return mask
  const o = (y0 * w + x0) * 4
  const c = [data[o], data[o + 1], data[o + 2], data[o + 3]]
  const limit = tolerance * 255
  const same = (i: number) => {
    const j = i * 4
    return Math.max(Math.abs(data[j] - c[0]), Math.abs(data[j + 1] - c[1]), Math.abs(data[j + 2] - c[2]), Math.abs(data[j + 3] - c[3])) <= limit
  }
  const stack = [x0, y0]
  while (stack.length) {
    const y = stack.pop()!, x = stack.pop()!
    let i = y * w + x
    if (mask[i] || !same(i)) continue
    let a = x
    while (a > 0 && !mask[i - 1] && same(i - 1)) { a--; i-- }
    let up = false, down = false
    for (let k = a; k < w && !mask[i] && same(i); k++, i++) {
      mask[i] = 255
      if (y > 0) { const n = !mask[i - w] && same(i - w); if (n && !up) stack.push(k, y - 1); up = n }
      if (y < h - 1) { const n = !mask[i + w] && same(i + w); if (n && !down) stack.push(k, y + 1); down = n }
    }
  }
  if (!grow) return mask
  const out = mask.slice()
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const i = y * w + x
    if (!mask[i] && ((x > 0 && mask[i - 1]) || (x < w - 1 && mask[i + 1]) || (y > 0 && mask[i - w]) || (y < h - 1 && mask[i + w]))) out[i] = 255
  }
  return out
}
