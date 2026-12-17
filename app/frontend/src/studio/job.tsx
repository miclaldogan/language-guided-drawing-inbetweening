import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react"
import { Link, useNavigate, useParams } from "react-router-dom"
import { ArrowRight, ChevronLeft, ChevronRight, Copy, Cpu, Download, Info, Pause, Play, RotateCw, Trash2 } from "lucide-react"
import { api, drawingUrl, frameUrl, type Job } from "./api"
import { refreshCredits } from "./balance"
import { stash } from "./drawings"
import { useSession } from "./session"
import { Confirm, duration, Failed, isActive, isExample, jobTitle, message, Pill, useLoad, usePoll, useTitle, useToast, when } from "./ui"
import { at, SHOWCASE } from "../lib/site"

const MODEL_LABEL: Record<string, string> = { "flow-baseline": "Quick preview", tooncrafter: "ToonCrafter", "wan2.1-flf2v-14b": "Wan 2.1 FLF2V 14B" }
const STYLE_NAMES: Record<string, string> = { real: "Realistic", sketch: "Pencil sketch", ink: "Ink", watercolour: "Watercolour", gouache: "Gouache", cartoon: "Cartoon" }

export function JobPage() {
  const { id = "" } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const { data: job, error, reload } = useLoad(() => api.job(id), id)
  const vocabulary = useLoad(api.vocabulary)
  const [ask, setAsk] = useState(false)
  const [busy, setBusy] = useState(false)
  const { user } = useSession()
  usePoll(!!job && isActive(job.status), reload, 1000)
  useTitle(job ? jobTitle(job) : "Animation")
  if (error && !job) return error.status === 404 || error.status === 422 ? <div className="empty"><p>This animation doesn’t exist, or it was deleted.</p><Link className="btn" to="/app/animations">Back to animations</Link></div> : <Failed what="The animation" error={error} retry={reload} />
  if (!job) return <div className="skel" style={{ aspectRatio: "8/5", maxWidth: 900 }} aria-busy="true" />
  const label = (a: string) => vocabulary.data?.actions.find((x) => x.id === a)?.label ?? a.replace(/_/g, " ")
  const example = isExample(job)
  const p = job.inference_params ?? {}
  const n = job.plan?.events.length ?? 0
  // The same drawings, words and plan again. An animation owns its drawings, so they are copied.
  async function again(edit: boolean) {
    setBusy(true)
    try {
      const [start, end] = await Promise.all([api.copyDrawing(job!.start_asset_id, "start_drawing"), api.copyDrawing(job!.end_asset_id, "end_drawing")])
      if (edit) { stash(user!.id, "start_drawing", start, { text: job!.command_text ?? "" }); stash(user!.id, "end_drawing", end); navigate("/app/new"); return }
      const { job_id } = await api.submit(crypto.randomUUID(), start.id, end.id, job!.command_text, job!.plan, job!.style)
      void refreshCredits()
      navigate(`/app/animations/${job_id}`)
    } catch (e) { toast(message(e)) } finally { setBusy(false) }
  }
  return (
    <>
      <div className="dhead">
        <div className="dhead__l"><h1>{jobTitle(job)}</h1><Pill status={job.status} /></div>
        <div className="titlerow__acts">
          {isActive(job.status) ? <button className="btn" type="button" onClick={async () => { try { await api.cancel(job.id) } catch (e) { toast(message(e)) } await reload() }}>Cancel</button>
            : <button className="btn btn--danger" type="button" onClick={() => setAsk(true)}><Trash2 />Delete</button>}
          {(job.status === "failed" || job.status === "cancelled") && <button className="btn btn--primary" type="button" disabled={busy} onClick={() => again(false)}><RotateCw />Try again</button>}
          <button className="btn" type="button" disabled={busy} onClick={() => again(true)}><Copy />Duplicate and edit</button>
          {job.status === "done" && <a className="btn btn--primary" href={at(`/api/jobs/${job.id}/video?download=true`)} download><Download />Download MP4</a>}
          {job.status === "done" && <a className="btn" href={at(`/api/jobs/${job.id}/frames.zip`)} download>Frames (ZIP)</a>}
        </div>
      </div>
      {example && (
        <div className="example">
          <Cpu aria-hidden="true" />
          <div>
            <p><b>Example made on a cloud GPU.</b> Wan 2.1, a 14-billion-parameter video model, drew these {p.frames} frames from the two pictures{job.command_text ? " and the sentence" : " alone, with no sentence"}. One clip takes about {job.duration_seconds ? Math.round(job.duration_seconds / 60) : 9} minutes on an {p.made_on?.split(", ").pop() ?? "GPU"}, so it was made ahead of time{SHOWCASE ? "." : "; new animations on this computer use the quick preview."}</p>
            {p.pair && <Link className="textlink" to={`/app/animations/${p.pair}`}>{job.command_text ? "Compare: the same pictures without the sentence" : "Compare: the same pictures with the sentence"}<ArrowRight aria-hidden="true" /></Link>}
          </div>
        </div>
      )}
      <div className="dgrid">
        <div className="dmain">{job.status === "done" ? <Player job={job} video={example} /> : <Progress job={job} />}</div>
        <aside className="dside">
          <section className="card"><h2>What went in</h2>
            <div className="ends">
              <figure><div className="drawing"><img src={drawingUrl(job.start_asset_id)} alt="First picture" /></div><figcaption>First picture</figcaption></figure>
              <figure><div className="drawing"><img src={drawingUrl(job.end_asset_id)} alt="Last picture" /></div><figcaption>Last picture</figcaption></figure>
            </div>
            <p className={`said${job.command_text ? "" : " said--none"}`}>{job.command_text ? `“${job.command_text}”` : "No sentence, only the two pictures."}</p>
          </section>
          <section className="card"><h2>How it was made</h2>
            <dl className="kv">
              {example && p.prompt && <div><dt>Prompt</dt><dd className="l prompt">{p.prompt}</dd></div>}
              <div><dt>Model</dt><dd>{job.model_name ? `${MODEL_LABEL[job.model_name] ?? job.model_name} ${job.model_version}` : <span className="dash">not started</span>}</dd></div>
              <div><dt>Style</dt><dd>{STYLE_NAMES[job.style] ?? job.style}</dd></div>
              <div><dt>Seed</dt><dd>{job.seed}</dd></div>
              <div><dt>Generation</dt><dd>{example && job.duration_seconds != null ? `about ${Math.round(job.duration_seconds / 60)} min, ${p.steps} steps` : job.duration_seconds != null ? duration(job.duration_seconds) : <span className="dash">–</span>}</dd></div>
              {example && p.made_on && <div><dt>Made on</dt><dd>{p.made_on}</dd></div>}
              <div><dt>Created</dt><dd>{when(job.created_at)}</dd></div>
              <div><dt>Job</dt><dd className="mono">{job.id.slice(0, 8)}</dd></div>
            </dl>
          </section>
          {n > 0 && (
            <section className="card"><h2>Approved plan</h2>
              <ol className="plist">{job.plan!.events.map((e, i) => <li key={e.order}><span className="cue__n">{e.order}</span><span>{i === 0 ? "First" : i === n - 1 ? "Last" : "Then"}: {label(e.action)}</span></li>)}</ol>
              {job.model_name === "flow-baseline" && <p className="note"><Info />Made with the quick preview, which blends the two pictures and doesn’t use the plan. The plan is stored for the trained model.</p>}
              {job.model_name === "tooncrafter" && <p className="note"><Info />Made with ToonCrafter on the GPU. Your sentence guides it as a hint; the step-by-step plan is not followed yet.</p>}
              {example && <p className="note"><Info />Wan read the sentence itself. The plan is how Cue’s rule-based reader understood it; parts it doesn’t know yet are left out.</p>}
            </section>
          )}
        </aside>
      </div>
      {ask && <Confirm title="Delete this animation?" text={`“${jobTitle(job)}”, its video and its two drawings are removed. This can’t be undone.`} action="Delete" onClose={() => setAsk(false)} onYes={async () => { await api.deleteJob(job.id); toast("Animation deleted"); navigate("/app/animations") }} />}
    </>
  )
}

function Progress({ job }: { job: Job }) {
  const [now, setNow] = useState(Date.now())
  const active = isActive(job.status)
  useEffect(() => {
    if (!active) return
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [active])
  const since = (now - new Date(job.started_at ?? job.created_at).getTime()) / 1000
  const big = { queued: "Waiting for a worker", running: "Drawing the in-betweens", failed: "It didn’t work", cancelled: "Cancelled", done: "Done" }[job.status]
  return (
    <section className={`card${job.status === "running" ? " is-running" : ""}`}>
      <div className="statusline"><p className="statusline__big" role="status">{big}</p>{active && <p className="statusline__time"><b>{duration(Math.max(Math.floor(since), 0)).replace(".0", "")}</b>{job.status === "queued" ? "in the queue" : "so far"}</p>}</div>
      <div className="genstage">
        <figure><div className="drawing"><img src={drawingUrl(job.start_asset_id)} alt="Start drawing" /></div><figcaption>Frame 1, yours</figcaption></figure>
        <div className="ticks-wrap"><div className="ticks" aria-hidden="true">{Array.from({ length: 16 }, (_, i) => <span key={i} className={i === 0 || i === 15 ? "k" : ""} style={{ "--i": i } as CSSProperties} />)}</div></div>
        <figure><div className="drawing"><img src={drawingUrl(job.end_asset_id)} alt="End drawing" /></div><figcaption>Frame 16, yours</figcaption></figure>
      </div>
      {job.status === "failed" && <div className="alert alert--neg" role="alert" style={{ marginTop: 16 }}><strong>{job.error_message}</strong>Your drawings are safe.</div>}
      {active && <p className="note"><Info />You can leave this page. The animation will be in your library.</p>}
    </section>
  )
}

function Player({ job, video }: { job: Job; video: boolean }) {
  const [mode, setMode] = useState<"video" | "frames">(video ? "video" : "frames")
  const tabs = (
    <div className="seg" role="tablist" aria-label="Show">
      {(["video", "frames"] as const).map((m) => <button key={m} type="button" role="tab" aria-selected={mode === m} onClick={() => setMode(m)}>{m === "video" ? "Video" : "Frame by frame"}</button>)}
    </div>
  )
  if (mode === "video") return (
    <div className="player">
      <div className="screen"><video key={job.id} src={at(`/api/jobs/${job.id}/video`)} autoPlay loop muted playsInline controls aria-label={jobTitle(job)} /></div>
      <div className="controls">{tabs}<span className="controls__count">{job.inference_params?.frames ?? job.frame_count} frames{job.inference_params?.fps ? `, ${job.inference_params.fps} per second` : ", 12 per second"}</span></div>
    </div>
  )
  return <Frames job={job} tabs={tabs} own={!video} />
}

function Frames({ job, tabs, own }: { job: Job; tabs: ReactNode; own: boolean }) {
  const n = job.frame_count ?? 16
  const [frame, setFrame] = useState(1)
  const [playing, setPlaying] = useState(false)
  const [loop, setLoop] = useState(true)
  const [ready, setReady] = useState(0)
  const [broken, setBroken] = useState(false)
  const started = useRef(false)
  useEffect(() => {
    let alive = true
    for (let i = 1; i <= n; i++) {
      const img = new Image()
      img.onload = () => alive && setReady((r) => r + 1)
      img.onerror = () => alive && setBroken(true)
      img.src = frameUrl(job.id, i)
    }
    return () => { alive = false; setReady(0) }
  }, [job.id, n])
  useEffect(() => {
    if (ready === n && !started.current && !matchMedia("(prefers-reduced-motion: reduce)").matches && !document.documentElement.hasAttribute("data-calm")) { started.current = true; setPlaying(true) }
  }, [ready, n])
  useEffect(() => {
    if (!playing) return
    const last = frame === n
    const t = setTimeout(() => { if (!last) setFrame(frame + 1); else if (loop) setFrame(1); else setPlaying(false) }, last ? 700 : frame === 1 ? 400 : 1000 / 12)
    return () => clearTimeout(t)
  }, [playing, frame, loop, n])
  const go = (f: number) => { setPlaying(false); setFrame(Math.min(Math.max(f, 1), n)) }
  function toggle() { if (!playing && frame === n) setFrame(1); setPlaying(!playing) }
  function keys(e: KeyboardEvent) {
    if (e.key === "ArrowLeft") { e.preventDefault(); go(frame - 1) }
    else if (e.key === "ArrowRight") { e.preventDefault(); go(frame + 1) }
    else if (e.key === " " && (e.target as Element).tagName === "DIV") { e.preventDefault(); toggle() }
  }
  if (broken) return <div className="alert alert--neg" role="alert"><strong>The frames couldn’t be loaded.</strong>The animation itself may still be fine.<div className="alert__actions"><button className="btn" type="button" onClick={() => location.reload()}>Try again</button></div></div>
  return (
    <div className="player" onKeyDown={keys}>
      <div className="screen" tabIndex={0} role="group" aria-label={`Frame ${frame} of ${n}`}>
        <img src={frameUrl(job.id, frame)} alt="" />
        <span className="screen__tag">Frame {frame}{own && (frame === 1 || frame === n) ? ", your drawing" : ""}</span>
      </div>
      <div className="controls">
        {tabs}
        <button className="btn btn--icon" type="button" aria-label={playing ? "Pause" : "Play"} onClick={toggle}>{playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}</button>
        <button className="btn btn--icon" type="button" aria-label="Previous frame" disabled={frame === 1} onClick={() => go(frame - 1)}><ChevronLeft /></button>
        <button className="btn btn--icon" type="button" aria-label="Next frame" disabled={frame === n} onClick={() => go(frame + 1)}><ChevronRight /></button>
        <span className="controls__count">Frame {frame} of {n}</span>
        <div className="controls__end"><label className="toggle"><input type="checkbox" checked={loop} onChange={(e) => setLoop(e.target.checked)} />Loop</label></div>
      </div>
      <div className="scrubber">{Array.from({ length: n }, (_, i) => <button key={i} type="button" tabIndex={i + 1 === frame ? 0 : -1} aria-label={`Frame ${i + 1}`} aria-current={i + 1 === frame} className={`${i === 0 || i === n - 1 ? "k" : ""}${i + 1 < frame ? " past" : ""}`} onClick={() => go(i + 1)} />)}</div>
      <div className="scrub__labels">{own ? <><span>Your drawing</span><span>Your drawing</span></> : <><span>First</span><span>Last</span></>}</div>
    </div>
  )
}
