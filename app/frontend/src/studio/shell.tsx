import { useEffect, useRef, useState } from "react"
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom"
import { Clapperboard, House, Images, LogOut, Menu, Plus, UserRound } from "lucide-react"
import { api } from "./api"
import { useSession } from "./session"
import { Mark, message, useToast } from "./ui"

const NAV = [
  { to: "/app", label: "Overview", icon: House, end: true },
  { to: "/app/animations", label: "Animations", icon: Clapperboard },
  { to: "/app/drawings", label: "My drawings", icon: Images },
  { to: "/app/new", label: "New animation", icon: Plus },
]

export function Shell() {
  const { user, setUser } = useSession()
  const [menu, setMenu] = useState(false)
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const toast = useToast()
  const main = useRef<HTMLElement>(null)
  const first = useRef(true)
  useEffect(() => {
    setMenu(false)
    if (first.current) { first.current = false; return }
    main.current?.focus({ preventScroll: true })
    main.current?.scrollTo(0, 0)
  }, [pathname])
  useEffect(() => {
    if (!menu) return
    const close = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false)
    addEventListener("keydown", close)
    return () => removeEventListener("keydown", close)
  }, [menu])
  const name = user!.display_name || user!.email.split("@")[0]
  const here = [...NAV].reverse().find((n) => pathname.startsWith(n.to) && (n.to !== "/app" || pathname === "/app"))?.label ?? (pathname.startsWith("/app/account") ? "Account" : "Studio")
  return (
    <div className={`shell${menu ? " is-menu" : ""}`} onClick={(e) => menu && !(e.target as Element).closest(".side, .menu-btn") && setMenu(false)}>
      <a className="skip" href="#main">Skip to content</a>
      <aside className="side" aria-label="Studio">
        <Link className="brand" to="/"><Mark />Cue</Link>
        <div className="scope"><span>Studio</span><b>{name}</b></div>
        <nav className="nav" aria-label="Main">
          {NAV.map(({ to, label, icon: Icon, end }) => <NavLink key={to} to={to} end={end}><Icon />{label}</NavLink>)}
        </nav>
        <div className="side__foot">
          <nav className="nav" aria-label="Account"><NavLink to="/app/account"><UserRound />Account</NavLink></nav>
          <button className="who" type="button" onClick={async () => {
            try { await api.logout(); navigate("/login"); setUser(null) } catch (e) { toast(message(e)) }
          }}>
            <span className="avatar" aria-hidden="true">{name[0]?.toLocaleUpperCase("tr")}</span>
            <span><span className="who__name" style={{ display: "block" }}>{name}</span><span className="who__mail"><LogOut style={{ width: 11, height: 11, display: "inline", marginRight: 4 }} aria-hidden="true" />Log out</span></span>
          </button>
        </div>
      </aside>
      <header className="topbar">
        <button className="btn btn--ghost btn--icon menu-btn" type="button" aria-label={menu ? "Close menu" : "Open menu"} aria-expanded={menu} onClick={() => setMenu(!menu)}><Menu /></button>
        <nav className="crumbs" aria-label="Breadcrumb">{pathname.startsWith("/app/animations/") ? <><Link to="/app/animations">Animations</Link><span>/</span><b>Animation</b></> : <b>{here}</b>}</nav>
      </header>
      <main className="sheet" id="main" tabIndex={-1} ref={main}><div className="sheet__in"><Outlet /></div></main>
    </div>
  )
}
