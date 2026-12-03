/* ZIP without compression: the contents are PNGs, which are compressed already. */
const table = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n })
export function crc32(data: Uint8Array) {
  let c = 0xffffffff
  for (let i = 0; i < data.length; i++) c = table[(c ^ data[i]) & 255] ^ (c >>> 8)
  return (c ^ 0xffffffff) >>> 0
}
export type Entry = { name: string; data: Uint8Array }
export function zip(entries: Entry[]): Uint8Array<ArrayBuffer> {
  const enc = new TextEncoder()
  const local: Uint8Array[] = [], central: Uint8Array[] = []
  let offset = 0
  for (const { name, data } of entries) {
    const n = enc.encode(name), crc = crc32(data)
    const head = new DataView(new ArrayBuffer(30 + n.length))
    const dir = new DataView(new ArrayBuffer(46 + n.length))
    head.setUint32(0, 0x04034b50, true); dir.setUint32(0, 0x02014b50, true)
    dir.setUint16(4, 20, true)
    for (const [v, at] of [[head, 4], [dir, 6]] as const) {
      v.setUint16(at, 20, true); v.setUint16(at + 8, 33, true) /* 1980-01-01 */; v.setUint32(at + 10, crc, true)
      v.setUint32(at + 14, data.length, true); v.setUint32(at + 18, data.length, true); v.setUint16(at + 22, n.length, true)
    }
    dir.setUint32(42, offset, true)
    const a = new Uint8Array(head.buffer), b = new Uint8Array(dir.buffer)
    a.set(n, 30); b.set(n, 46)
    local.push(a, data); central.push(b)
    offset += a.length + data.length
  }
  const size = central.reduce((s, c) => s + c.length, 0)
  const end = new DataView(new ArrayBuffer(22))
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, entries.length, true); end.setUint16(10, entries.length, true)
  end.setUint32(12, size, true); end.setUint32(16, offset, true)
  const out = new Uint8Array(offset + size + 22)
  let at = 0
  for (const part of [...local, ...central, new Uint8Array(end.buffer)]) { out.set(part, at); at += part.length }
  return out
}
export function unzip(file: Uint8Array): Map<string, Uint8Array<ArrayBuffer>> {
  const v = new DataView(file.buffer, file.byteOffset, file.byteLength)
  let e = file.length - 22
  while (e >= 0 && v.getUint32(e, true) !== 0x06054b50) e--
  if (e < 0) throw new Error("not a zip")
  const out = new Map<string, Uint8Array<ArrayBuffer>>()
  let at = v.getUint32(e + 16, true)
  for (let i = v.getUint16(e + 10, true); i > 0; i--) {
    if (v.getUint32(at, true) !== 0x02014b50 || v.getUint16(at + 10, true) !== 0) throw new Error("unsupported zip")
    const size = v.getUint32(at + 20, true), n = v.getUint16(at + 28, true), from = v.getUint32(at + 42, true)
    const name = new TextDecoder().decode(file.subarray(at + 46, at + 46 + n))
    const start = from + 30 + v.getUint16(from + 26, true) + v.getUint16(from + 28, true)
    const data = file.slice(start, start + size)
    if (crc32(data) !== v.getUint32(at + 16, true)) throw new Error("damaged zip")
    out.set(name, data)
    at += 46 + n + v.getUint16(at + 30, true) + v.getUint16(at + 32, true)
  }
  return out
}
