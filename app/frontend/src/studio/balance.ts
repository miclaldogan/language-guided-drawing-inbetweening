import { useEffect, useSyncExternalStore } from "react"
import { api } from "./api"

/* The signed-in person's credit balance, shared by every page that shows or spends credits. */

let balance: number | null = null
let pending: Promise<void> | null = null
const listeners = new Set<() => void>()
const emit = () => listeners.forEach((f) => f())

/** Ask the server again. Call it after anything that spends or adds credits. */
export function refreshCredits(): Promise<void> {
  pending ??= api.billing()
    .then((b) => { balance = b.balance; emit() }, () => undefined)
    .finally(() => { pending = null })
  return pending
}

/** Use a balance the server just returned, without asking again. */
export function setCredits(n: number | null) {
  balance = n
  emit()
}

export function useCredits(): number | null {
  const value = useSyncExternalStore((f) => { listeners.add(f); return () => { listeners.delete(f) } }, () => balance)
  useEffect(() => { void refreshCredits() }, [])
  return value
}
