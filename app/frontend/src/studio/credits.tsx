import { useEffect } from "react"
import { Link, useLocation } from "react-router-dom"
import { Coins } from "lucide-react"
import { refreshCredits, useCredits } from "./balance"
import { usePoll } from "./ui"

/** Top-bar balance: a link to the credits page, refreshed on every page change. */
export function CreditBadge({ cost }: { cost?: number }) {
  const n = useCredits()
  const { pathname } = useLocation()
  useEffect(() => { void refreshCredits() }, [pathname])
  usePoll(true, () => void refreshCredits(), 30_000)
  const low = n !== null && n < (cost ?? 10)
  return (
    <Link className={`credits${low ? " is-low" : ""}`} to="/app/credits" aria-label={n === null ? "Credits" : `${n.toLocaleString("en")} credits left. Open credits`} title="Credits left">
      <Coins aria-hidden="true" />
      <b>{n === null ? "–" : n.toLocaleString("en")}</b>{" "}
      <span>credits</span>
    </Link>
  )
}
