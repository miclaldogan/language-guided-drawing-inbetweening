import { BRUSHES, type Brush } from "./engine/brushes"
import { DEFAULTS, type Studio } from "./engine/studio"

const key = (user: string) => `cue-draw-${user}`
type Stored = { options: typeof DEFAULTS; brushes: Studio["brushes"]; pen: Studio["pen"]; presets: Brush[]; recent: string[]; palette: string[] }
export let presets: Brush[] = []
export let recent: string[] = []
export let palette: string[] = []
let owner = ""
export function loadSettings(s: Studio, user: string) {
  owner = user; presets = []; recent = []; palette = []
  try {
    const d: Partial<Stored> = JSON.parse(localStorage.getItem(key(user)) ?? "{}")
    if (d.options) s.options = { ...DEFAULTS, ...d.options, tool: "brush", flip: false }
    if (d.brushes) for (const k of ["brush", "erase", "smudge"] as const) s.brushes[k] = { ...BRUSHES[0], ...d.brushes[k] }
    if (d.pen) s.pen = { ...s.pen, ...d.pen }
    presets = d.presets ?? []; recent = d.recent ?? []; palette = d.palette ?? []
  } catch { /* first visit, or storage is off */ }
}
export function storeSettings(s: Studio, user = owner) {
  try { localStorage.setItem(key(user), JSON.stringify({ options: s.options, brushes: s.brushes, pen: s.pen, presets, recent, palette })) } catch { /* storage is off */ }
}
export function addPreset(s: Studio, b: Brush) { presets = [...presets, b]; storeSettings(s); s.changed() }
export function dropPreset(s: Studio, id: string) { presets = presets.filter((b) => b.id !== id); storeSettings(s); s.changed() }
export function setPalette(s: Studio, p: string[]) { palette = p; storeSettings(s); s.changed() }
export function noteColour(s: Studio, hex: string) { recent = [hex, ...recent.filter((c) => c !== hex)].slice(0, 12); storeSettings(s); s.changed() }
