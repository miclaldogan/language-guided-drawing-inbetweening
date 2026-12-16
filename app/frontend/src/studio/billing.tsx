import { useState } from "react"
import { Link } from "react-router-dom"
import { Coins, Sparkles } from "lucide-react"
import { api, type Billing, type CreditEntry } from "./api"
import { setCredits } from "./balance"
import { message, useLoad, useTitle, useToast, when } from "./ui"

const REASON: Record<string, string> = {
  welcome: "Welcome credits",
  subscription: "Cue Monthly",
  top_up: "Credit pack",
  picture: "Styled picture",
  generation: "Animation",
  refund: "Refund, animation not finished",
  adjustment: "Adjustment",
}

export function Credits() {
  useTitle("Credits")
  const { data, error, reload, setData } = useLoad(api.billing)
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  async function act(fn: () => Promise<Billing>, done: string) {
    setBusy(true)
    try { const b = await fn(); setData(b); setCredits(b.balance); toast(done) } catch (e) { toast(message(e)) } finally { setBusy(false) }
  }
  const sub = data?.subscription
  const active = sub?.status === "active"
  const p = data?.prices
  return (
    <>
      <div className="titlerow">
        <div><h1>Credits</h1><p className="titlerow__sub">Styled pictures and animations are paid for with credits. Unfinished animations are refunded.</p></div>
      </div>
      {error && !data && <div className="alert alert--neg" role="alert"><strong>Your credits could not be loaded.</strong>{error.message} <button className="textlink" type="button" onClick={reload}>Try again</button></div>}
      {data && p && (
        <>
          <nav className="figures" aria-label="Balance">
            <div><b>{data.balance}</b><span>Credits left</span></div>
            <div><b>{Math.floor(data.balance / Math.max(p.generation_cost, 1))}</b><span>Animations ({p.generation_cost} each)</span></div>
            <div><b>{Math.floor(data.balance / Math.max(p.picture_cost, 1))}</b><span>Pictures ({p.picture_cost} each)</span></div>
          </nav>
          <section className="block">
            <div className="sec"><h2>Plan</h2></div>
            <div className="plan-card">
              <div>
                <b className="plan-card__name"><Sparkles aria-hidden="true" />Cue Monthly · ${p.plan_price_usd} a month</b>
                <p className="help">{p.plan_credits} credits every month, commercial use of what you make, cancel any time.</p>
                {sub && <p className="help">{active ? `Renews ${when(sub.current_period_end)}.` : `Cancelled. Credits stay; the plan ends ${when(sub.current_period_end)}.`}</p>}
              </div>
              {active
                ? <button className="btn" type="button" disabled={busy} onClick={() => act(api.cancelPlan, "Plan cancelled")}>Cancel plan</button>
                : <button className="btn btn--primary" type="button" disabled={busy} onClick={() => act(api.subscribe, `${sub ? "Plan resumed" : `${p.plan_credits} credits added`}`)}>{sub ? "Resume plan" : "Start the plan"}</button>}
            </div>
            {p.test_mode && <p className="help" style={{ marginTop: 8 }}>Payments are in test mode: starting the plan adds the credits without charging a card.</p>}
          </section>
          <section className="block">
            <div className="sec"><h2>History</h2><Link to="/app/style">Style a picture</Link></div>
            {data.entries.length ? <History entries={data.entries} /> : <p className="muted">No credit movements yet.</p>}
          </section>
        </>
      )}
    </>
  )
}

function History({ entries }: { entries: CreditEntry[] }) {
  return (
    <ul className="ledger">
      {entries.map((e) => (
        <li key={e.id}>
          <Coins aria-hidden="true" />
          <span>{e.job_id ? <Link to={`/app/animations/${e.job_id}`}>{REASON[e.reason] ?? e.reason}</Link> : REASON[e.reason] ?? e.reason}<small>{when(e.created_at)}</small></span>
          <b className={e.delta > 0 ? "is-plus" : ""}>{e.delta > 0 ? `+${e.delta}` : e.delta}</b>
        </li>
      ))}
    </ul>
  )
}
