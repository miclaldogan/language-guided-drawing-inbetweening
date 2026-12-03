export type Brush = {
  id: string; name: string; kind: "paint" | "erase" | "smudge"
  size: number; opacity: number; flow: number; hardness: number; spacing: number; scatter: number; grain: number; smoothing: number
  pressureSize: number; pressureOpacity: number; tilt: boolean; jitter: boolean; nib: number; aspect: number; angle: "nib" | "tilt"; speckle: number; wet: boolean
}
const base: Brush = {
  id: "", name: "", kind: "paint", size: 6, opacity: 1, flow: 1, hardness: 0.9, spacing: 0.12, scatter: 0, grain: 0, smoothing: 0.35,
  pressureSize: 0.6, pressureOpacity: 0, tilt: false, jitter: false, nib: 0, aspect: 1, angle: "nib", speckle: 0, wet: false,
}
const b = (id: string, name: string, more: Partial<Brush>): Brush => ({ ...base, id, name, ...more })
export const BRUSHES: Brush[] = [
  b("pencil-hb", "Pencil HB", { size: 4, opacity: 0.85, flow: 0.55, hardness: 0.7, grain: 0.45, pressureSize: 0.35, pressureOpacity: 0.8, tilt: true, angle: "tilt", spacing: 0.16 }),
  b("pencil-2b", "Pencil 2B", { size: 6, opacity: 0.9, flow: 0.65, hardness: 0.6, grain: 0.5, pressureSize: 0.4, pressureOpacity: 0.75, tilt: true, angle: "tilt", spacing: 0.16 }),
  b("pencil-6b", "Pencil 6B", { size: 10, opacity: 0.95, flow: 0.7, hardness: 0.45, grain: 0.6, pressureSize: 0.5, pressureOpacity: 0.65, tilt: true, angle: "tilt", speckle: 0.3, jitter: true }),
  b("ink", "Ink pen", { size: 7, hardness: 0.96, smoothing: 0.55, pressureSize: 0.85, spacing: 0.06 }),
  b("fountain", "Fountain pen", { size: 10, hardness: 0.96, smoothing: 0.45, pressureSize: 0.3, aspect: 0.28, nib: -0.7, spacing: 0.04 }),
  b("marker", "Marker", { size: 26, opacity: 0.6, hardness: 0.9, pressureSize: 0.15, aspect: 0.6, nib: -0.6, spacing: 0.05 }),
  b("charcoal", "Charcoal", { size: 24, opacity: 0.9, flow: 0.4, hardness: 0.5, grain: 0.75, speckle: 0.6, jitter: true, pressureSize: 0.3, pressureOpacity: 0.7, tilt: true, scatter: 0.06 }),
  b("watercolour", "Watercolour", { size: 46, opacity: 0.5, flow: 0.22, hardness: 0.35, grain: 0.2, pressureSize: 0.5, pressureOpacity: 0.5, spacing: 0.1, wet: true }),
  b("dry", "Dry paint", { size: 34, opacity: 0.95, flow: 0.8, hardness: 0.8, grain: 0.5, speckle: 0.85, aspect: 0.45, pressureSize: 0.35, pressureOpacity: 0.4, spacing: 0.05 }),
  b("airbrush", "Airbrush", { size: 70, flow: 0.08, hardness: 0, pressureSize: 0.1, pressureOpacity: 0.9, spacing: 0.08 }),
  b("eraser", "Eraser", { kind: "erase", size: 20, hardness: 0.85, pressureSize: 0.4 }),
  b("eraser-soft", "Soft eraser", { kind: "erase", size: 60, flow: 0.25, hardness: 0.1, pressureOpacity: 0.7 }),
  b("smudge", "Smudge", { kind: "smudge", size: 34, flow: 0.7, hardness: 0.4, pressureSize: 0.3, pressureOpacity: 0.4, spacing: 0.1, smoothing: 0.2 }),
]
