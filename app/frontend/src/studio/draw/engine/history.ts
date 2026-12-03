/* Undo with bounded memory. The oldest steps are dropped first. */
export type Step = { undo: () => void; redo: () => void; bytes: number }

export class History {
  private past: Step[] = []
  private future: Step[] = []
  private limit: number
  bytes = 0
  constructor(limit = 256 * 1024 * 1024) { this.limit = limit }
  push(step: Step) {
    for (const s of this.future) this.bytes -= s.bytes
    this.future = []
    this.past.push(step)
    this.bytes += step.bytes
    while (this.past.length > 1 && (this.bytes > this.limit || this.past.length > 200)) this.bytes -= this.past.shift()!.bytes
  }
  get canUndo() { return this.past.length > 0 }
  get canRedo() { return this.future.length > 0 }
  undo() { const s = this.past.pop(); if (s) { s.undo(); this.future.push(s) } return !!s }
  redo() { const s = this.future.pop(); if (s) { s.redo(); this.past.push(s) } return !!s }
  clear() { this.past = []; this.future = []; this.bytes = 0 }
}
