import { useEffect, useState, type CSSProperties } from "react"
import { Link } from "react-router-dom"
import { Ellipsis, Play, Plus, TriangleAlert } from "lucide-react"
import { api, drawingUrl, frameUrl, type Job, type Stats, type Status } from "./api"
import { useSession } from "./session"
import { Confirm, Failed, isActive, isExample, jobTitle, Pill, Skeletons, useLoad, usePoll, useTitle, useToast, when } from "./ui"
import { Pair } from "./drawings"

export function JobCard({ job, onDelete }: { job: Job; onDelete?: (job: Job) => void }) {
  const title = jobTitle(job)
  const [menu, setMenu] = useState(false)
  useEffect(() => {
    if (!menu) return
    const close = (e: Event) => { if (!(e instanceof KeyboardEvent) || e.key === "Escape") setMenu(false) }
    addEventListener("click", close); addEventListener("keydown", close)
    return () => { removeEventListener("click", close); removeEventListener("keydown", close) }
  }, [menu])
  return (
    <article className={`job job--${job.status}`}>
      <Link className="job__link" to={`/app/animations/${job.id}`}>
        <div className={`job__thumb${isActive(job.status) || job.status === "cancelled" ? " job__thumb--dim" : ""}`}>
          <img src={job.status === "done" ? frameUrl(job.id, 8) : drawingUrl(job.start_asset_id)} alt="" loading="lazy" width={512} height={320} />
          {job.status === "done" && <span className="job__play" aria-hidden="true"><Play fill="currentColor" /></span>}
          {isExample(job) && <span className="job__badge" title="Made ahead of time with Wan 2.1 on a cloud GPU">Wan 2.1 example</span>}
          {job.status === "failed" && <div className="job__fail"><TriangleAlert /></div>}
          {isActive(job.status) && <div className="job__ticks">{Array.from({ length: 16 }, (_, i) => <span key={i} className={i === 0 || i === 15 ? "k" : ""} style={{ "--i": i } as CSSProperties} />)}</div>}
        </div>
        <div className="job__meta">
          <span className="job__title">{title}</span><span className="job__status"><Pill status={job.status} /></span>
          <span className="job__date">{when(job.created_at)}</span>
          {job.status === "failed" && <span className="job__reason">{job.error_message}</span>}
        </div>
      </Link>
      {onDelete && !isActive(job.status) && (
        <>
          <button className="job__more" type="button" aria-label={`More for ${title}`} aria-haspopup="menu" aria-expanded={menu} onClick={(e) => { e.stopPropagation(); setMenu(!menu) }}><Ellipsis /></button>
          {menu && <div className="menu" role="menu"><button role="menuitem" type="button" autoFocus onClick={() => onDelete(job)}>Delete animation</button></div>}
        </>
      )}
    </article>
  )
}

export function Overview() {
  useTitle("Overview")
  const { user } = useSession()
  const { data, error, reload } = useLoad(async () => {
    const [stats, jobs, drawings] = await Promise.all([api.stats(), api.jobs(), api.drawings()])
    return { stats, jobs: jobs.items, drawings }
  })
  usePoll(!!data && data.stats.queued + data.stats.running > 0, reload)
  const name = user!.display_name?.split(" ")[0]
  const s = data?.stats
  const running = s ? s.queued + s.running : 0
  return (
    <>
      <div className="titlerow">
        <div><h1>{name ? `Hello, ${name}` : "Your studio"}</h1><p className="titlerow__sub">{!s ? "Opening your studio…" : total(s) === 0 ? "Bring two drawings and say what happens between them." : running ? `${running} ${running === 1 ? "animation is" : "animations are"} being made.` : "Everything is finished."}</p></div>
        <div className="titlerow__acts"><Link className="btn btn--primary" to="/app/new"><Plus />New animation</Link></div>
      </div>
      {error && !data && <Failed what="Your studio" error={error} retry={reload} />}
      {!data && !error && <Skeletons />}
      {data && s && (
        <>
          <nav className="figures" aria-label="Your work">
            <Link to="/app/animations"><b>{total(s)}</b><span>Animations</span></Link>
            <Link to="/app/animations?status=active"><b>{running}</b><span>In progress</span></Link>
            <Link to="/app/animations?status=done"><b>{s.done}</b><span>Finished</span></Link>
            <Link to="/app/drawings"><b>{s.drawings}</b><span>Drawings</span></Link>
          </nav>
          <section className="block">
            <div className="sec"><h2>Recent animations</h2>{data.jobs.length > 0 && <Link to="/app/animations">See all</Link>}</div>
            {data.jobs.length ? <div className="lib">{data.jobs.slice(0, 4).map((j) => <JobCard key={j.id} job={j} />)}</div> : <Empty />}
          </section>
          {data.drawings.length > 0 && (
            <section className="block">
              <div className="sec"><h2>Recent drawings</h2><Link to="/app/drawings">See all</Link></div>
              <div className="draws">{data.drawings.slice(0, 6).map((d) => <Link key={d.id} className="drawing" to="/app/drawings" aria-label={d.title ?? "Drawing"}><img src={drawingUrl(d.id)} alt="" loading="lazy" /></Link>)}</div>
            </section>
          )}
        </>
      )}
    </>
  )
}
const total = (s: Stats) => s.queued + s.running + s.done + s.failed + s.cancelled

function Empty() {
  return <div className="empty"><Pair /><p>No animations yet. Add two drawings to make your first one.</p><Link className="btn" to="/app/new"><Plus />New animation</Link></div>
}

const FILTERS: [string, string, (s: Status) => boolean][] = [
  ["", "All", () => true],
  ["active", "In progress", isActive],
  ["done", "Finished", (s) => s === "done"],
  ["failed", "Stopped", (s) => s === "failed" || s === "cancelled"],
]
export function Animations() {
  useTitle("Animations")
  const toast = useToast()
  const [filter, setFilter] = useState(() => new URLSearchParams(location.search).get("status") ?? "")
  const [query, setQuery] = useState("")
  const [more, setMore] = useState<Job[]>([])
  const [cursor, setCursor] = useState<string | null>(null)
  const [doomed, setDoomed] = useState<Job | null>(null)
  const { data, error, reload } = useLoad(async () => {
    const page = await api.jobs()
    setCursor((c) => (more.length ? c : page.next_cursor))
    return page.items
  })
  const all = data ? [...data, ...more.filter((m) => !data.some((d) => d.id === m.id))] : []
  usePoll(all.some((j) => isActive(j.status)), reload)
  const test = (FILTERS.find((f) => f[0] === filter) ?? FILTERS[0])[2]
  const shown = all.filter((j) => test(j.status) && jobTitle(j).toLowerCase().includes(query.trim().toLowerCase()))
  return (
    <>
      <div className="titlerow">
        <div><h1>Animations</h1><p className="titlerow__sub">{data ? `${all.length}${cursor ? "+" : ""} ${all.length === 1 ? "animation" : "animations"}` : "Loading…"}</p></div>
        <div className="titlerow__acts"><Link className="btn btn--primary" to="/app/new"><Plus />New animation</Link></div>
      </div>
      {error && !data && <Failed what="Your animations" error={error} retry={reload} />}
      {!data && !error && <Skeletons n={8} />}
      {data && all.length === 0 && <Empty />}
      {data && all.length > 0 && (
        <>
          <div className="tools">
            <div className="filter" role="group" aria-label="Show">{FILTERS.map(([id, label]) => <button key={id} type="button" aria-pressed={filter === id} onClick={() => setFilter(id)}>{label}</button>)}</div>
            <input className="input" type="search" aria-label="Search instructions" placeholder="Search instructions" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
          {shown.length ? <div className="lib">{shown.map((j) => <JobCard key={j.id} job={j} onDelete={setDoomed} />)}</div> : <div className="empty"><p>Nothing matches.</p><button className="btn" type="button" onClick={() => { setFilter(""); setQuery("") }}>Show everything</button></div>}
          {cursor && <p style={{ marginTop: 24 }}><button className="btn" type="button" onClick={async () => { const p = await api.jobs(cursor); setMore([...more, ...p.items]); setCursor(p.next_cursor) }}>Load more</button></p>}
        </>
      )}
      {doomed && <Confirm title="Delete this animation?" text={`“${jobTitle(doomed)}”, its video and its two drawings are removed. This can’t be undone.`} action="Delete" onClose={() => setDoomed(null)} onYes={async () => { await api.deleteJob(doomed.id); setMore(more.filter((m) => m.id !== doomed.id)); await reload(); toast("Animation deleted") }} />}
    </>
  )
}
