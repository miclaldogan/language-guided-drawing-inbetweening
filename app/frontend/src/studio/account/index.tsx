import { Navigate, NavLink, useParams } from "react-router-dom"
import { useSession } from "../session"
import { useTitle } from "../ui"
import { Data } from "./data"
import { Methods } from "./methods"
import { Notifications, Preferences, Profile } from "./profile"
import { History, Sessions } from "./devices"
import { TwoStepSettings } from "./twostep"

const TABS = [
  ["profile", "Profile", Profile], ["methods", "Sign-in methods", Methods], ["two-step", "Two-step verification", TwoStepSettings],
  ["sessions", "Devices", Sessions], ["history", "Security history", History], ["notifications", "Notifications", Notifications],
  ["preferences", "Preferences", Preferences], ["data", "Privacy and data", Data],
] as const

export function Account() {
  const { tab } = useParams()
  const { user } = useSession()
  const found = TABS.find((t) => t[0] === tab)
  useTitle(found?.[1] ?? "Account")
  if (!found) return <Navigate to="/app/account/profile" replace />
  const Page = found[2]
  return (
    <>
      <div className="titlerow"><div><h1>Account</h1><p className="titlerow__sub">{user!.email}</p></div></div>
      <div className="acc">
        <nav className="acc__nav" aria-label="Account sections">{TABS.map(([id, label]) => <NavLink key={id} to={`/app/account/${id}`}>{label}</NavLink>)}</nav>
        <div className="acc__body"><Page /></div>
      </div>
    </>
  )
}
