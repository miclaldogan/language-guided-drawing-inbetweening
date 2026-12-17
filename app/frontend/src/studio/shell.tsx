import { useEffect, useRef, useState } from "react"
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom"
import { Bell, CircleHelp, Clapperboard, Coins, House, Images, LogOut, Menu, Palette, Plus, Trash2, UserRound } from "lucide-react"
import { api, type Notice } from "./api"
import { setCredits } from "./balance"
import { CreditBadge } from "./credits"
import { ShowcaseBanner } from "./showcase"
import { SHOWCASE } from "../lib/site"
import { useSession } from "./session"
import { Avatar, Mark, message, setTimeZone, useLoad, usePoll, useToast, when } from "./ui"

const NAV = [
  { to: "/app", label: "Overview", icon: House, end: true },
  { to: "/app/animations", label: "Animations", icon: Clapperboard },
  { to: "/app/drawings", label: "My drawings", icon: Images },
  { to: "/app/trash", label: "Trash", icon: Trash2 },
  { to: "/app/style", label: "Style a picture", icon: Palette },
  { to: "/app/credits", label: "Credits", icon: Coins },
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
  setTimeZone(user!.preferences.time_zone)
  useEffect(() => { document.documentElement.toggleAttribute("data-calm", !!user!.preferences.reduced_motion) }, [user])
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
          <nav className="nav" aria-label="Account"><NavLink to="/app/account/profile" className={pathname.startsWith("/app/account") ? "active" : undefined}><UserRound />Account</NavLink><Link to="/help"><CircleHelp />Help</Link></nav>
          <button className="who" type="button" onClick={async () => {
            try { await api.logout(); setCredits(null); navigate("/login"); setUser(null) } catch (e) { toast(message(e)) }
          }}>
            <Avatar />
            <span><span className="who__name" style={{ display: "block" }}>{name}</span><span className="who__mail"><LogOut style={{ width: 11, height: 11, display: "inline", marginRight: 4 }} aria-hidden="true" />Log out</span></span>
          </button>
        </div>
      </aside>
      <header className="topbar">
        <button className="btn btn--ghost btn--icon menu-btn" type="button" aria-label={menu ? "Close menu" : "Open menu"} aria-expanded={menu} onClick={() => setMenu(!menu)}><Menu /></button>
        <nav className="crumbs" aria-label="Breadcrumb">{pathname.startsWith("/app/animations/") ? <><Link to="/app/animations">Animations</Link><span>/</span><b>Animation</b></> : <b>{here}</b>}</nav>
        <div className="topbar__end"><CreditBadge /><Notices /></div>
      </header>
      <main className="sheet" id="main" tabIndex={-1} ref={main}><div className="sheet__in"><Banners /><Outlet /></div></main>
    </div>
  )
}

function Banners() {
  const { user, setUser } = useSession()
  const toast = useToast()
  return (
    <>
      {SHOWCASE && <ShowcaseBanner />}
      {user!.deletion_requested_at && <div className="alert alert--neg banner" role="status"><strong>This account is going to be deleted.</strong><button className="textlink" type="button" onClick={async () => { try { await api.restoreAccount(); setUser({ ...user!, deletion_requested_at: null }) } catch (e) { toast(message(e)) } }}>Keep my account</button></div>}
      {!SHOWCASE && !user!.email_verified && <div className="alert alert--warn banner" role="status"><span><strong>Confirm your email.</strong> We sent a link to {user!.email}.</span><span className="banner__acts"><button className="textlink" type="button" onClick={async () => { try { await api.resendVerification(); toast("Link sent") } catch (e) { toast(message(e)) } }}>Send it again</button>{import.meta.env.DEV && <a className="textlink" href="/__outbox" target="_blank" rel="noreferrer">Local outbox</a>}</span></div>}
    </>
  )
}

function Notices() {
  const { data, reload, setData } = useLoad<Notice[]>(api.notices)
  const [open, setOpen] = useState(false)
  usePoll(true, reload, 20_000)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: Event) => { if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) setOpen(false) }
    addEventListener("keydown", close); addEventListener("mousedown", close)
    return () => { removeEventListener("keydown", close); removeEventListener("mousedown", close) }
  }, [open])
  const unread = data?.filter((n) => !n.read_at).length ?? 0
  return (
    <div className="notices" ref={box}>
      <button className="btn btn--ghost btn--icon" type="button" aria-expanded={open} aria-label={unread ? `Notifications, ${unread} new` : "Notifications"} onClick={() => {
        if (open && unread) { void api.readNotices(); setData(data!.map((n) => ({ ...n, read_at: n.read_at ?? "now" }))) }
        setOpen(!open)
      }}><Bell />{unread > 0 && <span className="notices__n">{unread}</span>}</button>
      {open && (
        <div className="notices__list">
          <h2>Notifications</h2>
          {data?.length ? <ul>{data.map((n) => <li key={n.id} className={n.read_at ? "" : "is-new"}><Link to={`/app/animations/${n.job_id}`} onClick={() => { setOpen(false); void api.readNotices().then(reload) }}><b>{n.kind === "job_done" ? "Animation ready" : "Animation failed"}</b><span>{n.command_text ?? "Untitled animation"}</span><small>{when(n.created_at)}</small></Link></li>)}</ul> : <p className="muted">Nothing yet.</p>}
        </div>
      )}
    </div>
  )
}
