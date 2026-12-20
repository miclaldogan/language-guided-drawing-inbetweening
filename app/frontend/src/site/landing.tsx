import { useEffect, useRef, useState, type DragEvent } from "react"
import { motion, useReducedMotion } from "motion/react"
import { ArrowRight, ArrowUpRight, Check, ImagePlus, LoaderCircle, Sparkles } from "lucide-react"
import { Cue } from "@/lib/cue"
import { Sketch } from "./sketch"
import { at, SHOWCASE } from "../lib/site"

const ease = [0.23, 1, 0.32, 1] as const

function Rise({ children, delay = 0, className }: { children: React.ReactNode; delay?: number; className?: string }) {
  const reduce = useReducedMotion()
  return (
    <motion.div className={className} initial={reduce ? false : { opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-10% 0px" }} transition={{ duration: 0.7, delay, ease }}>
      {children}
    </motion.div>
  )
}

const H2 = "font-heading text-[clamp(2.2rem,1.4rem+3.4vw,5rem)] font-[740] leading-[0.92] tracking-[-0.045em]"
const SECTION = "px-5 py-[clamp(88px,11vw,170px)] sm:px-10"

/* ---------- hero: two pictures, one sentence, motion ---------- */

const LINES = ["She opens her arms, then lowers them.", "He waves, then steps back.", "Look up first, then walk forward."]

function Typing() {
  const reduce = useReducedMotion()
  const [i, setI] = useState(0)
  const [n, setN] = useState(reduce ? LINES[0].length : 0)
  useEffect(() => {
    if (reduce) return
    const line = LINES[i]
    const t = setTimeout(() => {
      if (n < line.length) setN(n + 1)
      else { setI((i + 1) % LINES.length); setN(0) }
    }, n < line.length ? 42 : 2200)
    return () => clearTimeout(t)
  }, [i, n, reduce])
  return (
    <span aria-live="off">
      {LINES[i].slice(0, n)}
      <span className="ml-0.5 inline-block h-[1em] w-[2px] translate-y-[0.15em] animate-pulse bg-pink" aria-hidden />
    </span>
  )
}

function Frame({ label, pose, caption }: { label: string; pose: typeof Cue.START; caption: string }) {
  return (
    <figure className="rounded-2xl bg-paper p-2 shadow-[0_30px_60px_-24px_rgb(0_0_0/0.85)]">
      <Sketch pose={pose} className="aspect-[8/5] w-full" label={label} />
      <figcaption className="px-1 pb-0.5 pt-2 text-[13px] font-medium text-ink/70">{caption}</figcaption>
    </figure>
  )
}

export function Hero() {
  return (
    <section className="relative overflow-hidden bg-night px-5 pb-[clamp(64px,8vw,120px)] pt-32 text-chalk sm:px-10">
      <div aria-hidden className="pointer-events-none absolute -top-40 left-1/2 h-[640px] w-[900px] -translate-x-1/2 rounded-full bg-pink/20 blur-[140px]" />
      <div className="relative mx-auto max-w-[1600px]">
        <p className="inline-flex items-center gap-2 rounded-full bg-chalk/10 px-3 py-1 text-sm text-chalk/80 ring-1 ring-chalk/15">
          <Sparkles className="size-3.5 text-pink" /> Frames and words in, motion out
        </p>
        <h1 className="mt-6 max-w-[14ch] font-heading text-[clamp(2.8rem,1.6rem+6vw,8.6rem)] font-[760] leading-[0.86] tracking-[-0.05em]">
          Two pictures. One sentence. <span className="text-pink">Motion.</span>
        </h1>
        <p className="mt-7 max-w-[46ch] text-[clamp(1.1rem,1rem+0.45vw,1.4rem)] leading-snug text-chalk/80">
          Put down the first and the last picture, say what happens in between, choose a style.
          Cue reads the order you wrote and draws the frames in the middle.
        </p>
        <div className="mt-8 flex flex-wrap items-center gap-3">
          <a href="#try" className="group inline-flex h-12 items-center gap-2 rounded-full bg-pink px-6 font-semibold text-[#160a10] transition-transform duration-150 ease-out active:scale-[0.97]">
            Try one picture free <ArrowRight className="size-4 transition-transform duration-200 group-hover:translate-x-0.5" />
          </a>
          <a href={at("/register")} className="inline-flex h-12 items-center gap-2 rounded-full px-5 font-medium ring-1 ring-chalk/25 transition-colors hover:bg-chalk/10">
            Create an account <ArrowUpRight className="size-4" />
          </a>
          <span className="text-sm text-chalk/55">20 credits when you sign up. No card.</span>
        </div>

        <div className="mt-16 grid items-center gap-5 lg:grid-cols-[1fr_1.15fr_1fr]">
          <Frame pose={Cue.START} label="First picture: standing, facing forward" caption="Frame 1 · your first picture" />
          <div className="rounded-2xl bg-night-2 p-6 ring-1 ring-chalk/12">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-chalk/50">What happens in between?</p>
            <p className="mt-3 min-h-[3.2em] font-heading text-[clamp(1.25rem,1.05rem+0.8vw,1.9rem)] leading-snug tracking-[-0.02em]"><Typing /></p>
            <div className="mt-5 flex flex-wrap gap-2 text-sm">
              {["Pencil sketch", "Watercolour", "Cartoon", "Realistic"].map((s, k) => (
                <span key={s} className={`rounded-full px-3 py-1 ring-1 ${k === 1 ? "bg-pink text-[#160a10] ring-pink" : "text-chalk/70 ring-chalk/20"}`}>{s}</span>
              ))}
            </div>
          </div>
          <Frame pose={Cue.END} label="Last picture: turned, smiling" caption="Frame 16 · your last picture" />
        </div>
      </div>
    </section>
  )
}

/* ---------- how it works ---------- */

const STEPS = [
  ["Add the ends", "Upload a photo or a drawing for the first frame and one for the last. Or draw them in the studio."],
  ["Say the middle", "Write what happens, in plain words: “first she waves, then she steps back”. Cue turns it into a plan you can read."],
  ["Check the plan", "Cue shows the order it understood. Move a step, remove one, or rewrite the sentence until it is right."],
  ["Pick a style", "Pencil, ink, watercolour, gouache, cartoon, or realistic. Every frame is drawn the same way."],
] as const

export function HowItWorks() {
  return (
    <section id="how" aria-labelledby="how-title" className={`${SECTION} bg-paper text-ink`}>
      <div className="mx-auto max-w-[1600px]">
        <Rise><h2 id="how-title" className={`${H2} max-w-[16ch]`}>From two frames to a moving shot, in four steps.</h2></Rise>
        <ol className="mt-14 grid gap-5 md:grid-cols-2 xl:grid-cols-4">
          {STEPS.map(([t, d], k) => (
            <li key={t}><Rise delay={k * 0.06} className="h-full">
              <div className="h-full rounded-2xl bg-white/70 p-6 ring-1 ring-ink/10">
                <span className="font-heading text-5xl font-[700] tracking-[-0.05em] text-pink tabular-nums">{k + 1}</span>
                <h3 className="mt-4 text-xl font-semibold tracking-[-0.01em]">{t}</h3>
                <p className="mt-2 leading-relaxed text-ink/70">{d}</p>
              </div>
            </Rise></li>
          ))}
        </ol>
      </div>
    </section>
  )
}

/* ---------- same ends, different story ---------- */

type Beat = { label: string; from: number; to: number; lane: string }
const STORIES: { sentence: string; beats: Beat[] }[] = [
  { sentence: "She opens her arms, then lowers them.", beats: [
    { label: "Arms open", from: 2, to: 9, lane: "Arms" }, { label: "Arms down", from: 9, to: 15, lane: "Arms" }] },
  { sentence: "She looks up, waves, then steps back.", beats: [
    { label: "Look up", from: 1, to: 5, lane: "Head" }, { label: "Wave", from: 5, to: 10, lane: "Arms" }, { label: "Step back", from: 10, to: 15, lane: "Travel" }] },
  { sentence: "She bows, then straightens up.", beats: [
    { label: "Bow", from: 2, to: 8, lane: "Torso" }, { label: "Straighten", from: 8, to: 15, lane: "Torso" }] },
]
const LANES = ["Travel", "Torso", "Head", "Arms"]

export function SameEnds() {
  const [k, setK] = useState(0)
  const story = STORIES[k]
  return (
    <section aria-labelledby="ends-title" className={`${SECTION} bg-night text-chalk`}>
      <div className="mx-auto grid max-w-[1600px] gap-12 lg:grid-cols-12">
        <Rise className="lg:col-span-5">
          <h2 id="ends-title" className={H2}>Same first frame.<br />Same last frame.<br /><span className="text-pink">Another story.</span></h2>
          <p className="mt-6 max-w-[42ch] text-lg leading-relaxed text-chalk/70">
            When someone ends where they started, a video model given only the two pictures has nothing to go on and
            stands still. The sentence is what tells Cue what happened in between.
          </p>
          <div className="mt-8 flex flex-col gap-2" role="radiogroup" aria-label="Sentences">
            {STORIES.map((s, i) => (
              <button key={s.sentence} type="button" role="radio" aria-checked={i === k} onClick={() => setK(i)}
                className={`rounded-2xl px-5 py-3.5 text-left text-[1.05rem] transition-colors ${i === k ? "bg-pink text-[#160a10]" : "bg-night-2 text-chalk/80 ring-1 ring-chalk/12 hover:bg-chalk/10"}`}>
                “{s.sentence}”
              </button>
            ))}
          </div>
        </Rise>
        <Rise delay={0.08} className="lg:col-span-7">
          <div className="rounded-3xl bg-night-2 p-5 ring-1 ring-chalk/10 sm:p-7">
            <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-4">
              <Frame pose={Cue.START} label="First frame" caption="Frame 1" />
              <ArrowRight className="size-5 text-chalk/40" aria-hidden />
              <Frame pose={Cue.START} label="Last frame, the same pose as the first" caption="Frame 16 · same pose" />
            </div>
            <p className="mt-7 text-xs font-semibold uppercase tracking-[0.14em] text-chalk/50">The plan Cue reads from the sentence</p>
            <div className="mt-3 space-y-2" aria-live="polite">
              {LANES.map((lane) => (
                <div key={lane} className="grid grid-cols-[4.5rem_1fr] items-center gap-3">
                  <span className="text-sm text-chalk/55">{lane}</span>
                  <div className="relative h-9 rounded-lg bg-night ring-1 ring-chalk/8">
                    {story.beats.filter((b) => b.lane === lane).map((b) => (
                      <motion.span key={`${k}-${b.label}`} initial={{ opacity: 0, scaleX: 0.6 }} animate={{ opacity: 1, scaleX: 1 }} transition={{ duration: 0.35, ease }}
                        style={{ left: `${(b.from / 16) * 100}%`, width: `${((b.to - b.from) / 16) * 100}%`, transformOrigin: "left" }}
                        className="absolute inset-y-1 flex items-center rounded-md bg-pink/90 px-2 text-sm font-medium text-[#160a10]">
                        {b.label}
                      </motion.span>
                    ))}
                  </div>
                </div>
              ))}
              <div className="grid grid-cols-[4.5rem_1fr] gap-3 pt-1 text-xs text-chalk/40 tabular-nums">
                <span />
                <span className="flex justify-between"><span>frame 1</span><span>8</span><span>16</span></span>
              </div>
            </div>
          </div>
          <p className="mt-3 text-sm text-chalk/45">An illustration of the plan. A model that follows it is still research; today the studio draws the frames with a simpler method.</p>
        </Rise>
      </div>
    </section>
  )
}

/* ---------- one free try ---------- */

type Style = { id: string; label: string; note: string }
const FALLBACK: Style[] = [
  { id: "sketch", label: "Pencil sketch", note: "Graphite on warm paper." },
  { id: "ink", label: "Ink", note: "Bold brush lines, no shading." },
  { id: "watercolour", label: "Watercolour", note: "Soft washes that bleed at the edges." },
  { id: "gouache", label: "Gouache", note: "Flat, opaque paint in a small palette." },
  { id: "cartoon", label: "Cartoon", note: "Clean outlines and cel colours." },
  { id: "real", label: "Realistic", note: "Your picture as it is, gently cleaned." },
]

export function TryFree() {
  const [styles, setStyles] = useState<Style[]>(FALLBACK)
  const [style, setStyle] = useState("watercolour")
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState("")
  const [result, setResult] = useState("")
  const [state, setState] = useState<"idle" | "busy" | "used" | "error">("idle")
  const [error, setError] = useState("")
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    fetch(at("/api/styles")).then((r) => (r.ok ? r.json() : null)).then((s: Style[] | null) => {
      if (s?.length) setStyles([...s.filter((x) => x.id !== "real"), ...s.filter((x) => x.id === "real")])
    }).catch(() => {})
  }, [])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])
  useEffect(() => () => { if (result) URL.revokeObjectURL(result) }, [result])

  function take(f?: File | null) {
    if (!f) return
    if (!f.type.startsWith("image/")) { setError("Choose a picture: JPEG, PNG, WebP or HEIC."); setState("error"); return }
    setFile(f); setPreview(URL.createObjectURL(f)); setResult(""); setError("")
    if (state === "error") setState("idle")
  }
  async function run() {
    if (!file) return
    if (SHOWCASE) { setState("error"); setError("This is a showcase copy of Cue, so pictures aren’t styled here. Nothing was uploaded."); return }
    setState("busy"); setError("")
    const body = new FormData()
    body.append("style", style)
    body.append("file", file)
    try {
      const res = await fetch(at("/api/styles/try"), { method: "POST", body, credentials: "same-origin" })
      if (res.ok) { setResult(URL.createObjectURL(await res.blob())); setState("used"); return }
      const data = await res.json().catch(() => null)
      if (data?.error?.code === "guest_try_used") { setState("used"); setError(data.error.message); return }
      setState("error"); setError(data?.error?.message ?? "That didn’t work. Try another picture.")
    } catch {
      setState("error"); setError("The server didn’t answer. Try again in a moment.")
    }
  }
  const drop = {
    onDragOver: (e: DragEvent) => { e.preventDefault(); setOver(true) },
    onDragLeave: () => setOver(false),
    onDrop: (e: DragEvent) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]) },
  }
  const used = state === "used"
  return (
    <section id="try" aria-labelledby="try-title" className={`${SECTION} bg-paper text-ink`}>
      <div className="mx-auto grid max-w-[1600px] gap-12 lg:grid-cols-12">
        <Rise className="lg:col-span-4">
          <h2 id="try-title" className={H2}>Try it on your own picture.</h2>
          <p className="mt-6 max-w-[38ch] text-lg leading-relaxed text-ink/70">
            One picture, one style, no account. Your picture is styled and sent back; it is not stored.
            For more pictures and for animation, create a free account.
          </p>
          <fieldset className="mt-8">
            <legend className="text-sm font-semibold text-ink/60">Style</legend>
            <div className="mt-3 grid grid-cols-2 gap-2">
              {styles.map((s) => (
                <label key={s.id} className={`cursor-pointer rounded-xl px-3.5 py-2.5 ring-1 transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-pink ${style === s.id ? "bg-ink text-paper ring-ink" : "bg-white/70 ring-ink/12 hover:bg-white"}`}>
                  <input type="radio" name="style" value={s.id} checked={style === s.id} onChange={() => setStyle(s.id)} className="sr-only" disabled={used} />
                  <span className="block font-medium">{s.label}</span>
                  <span className={`block text-[13px] leading-snug ${style === s.id ? "text-paper/70" : "text-ink/55"}`}>{s.note}</span>
                </label>
              ))}
            </div>
          </fieldset>
        </Rise>
        <Rise delay={0.06} className="lg:col-span-8">
          <div className="grid gap-4 md:grid-cols-2">
            <div {...drop} className={`relative flex aspect-[4/3] flex-col items-center justify-center overflow-hidden rounded-3xl bg-white/70 ring-1 transition-colors ${over ? "ring-2 ring-pink" : "ring-ink/12"}`}>
              {preview ? <img src={preview} alt="Your picture" className="size-full object-contain" /> : (
                <button type="button" onClick={() => input.current?.click()} className="flex flex-col items-center gap-3 p-6 text-center">
                  <ImagePlus className="size-8 text-pink" />
                  <span className="text-lg font-semibold">Drop a picture or browse</span>
                  <span className="text-sm text-ink/55">A photo of a person works best: whole body, plain background.</span>
                </button>
              )}
              {preview && !used && <button type="button" onClick={() => input.current?.click()} className="absolute bottom-3 left-3 rounded-full bg-ink/80 px-3 py-1.5 text-sm text-paper">Change</button>}
              <input ref={input} type="file" accept="image/*" hidden aria-label="Your picture" onChange={(e) => { take(e.target.files?.[0]); e.target.value = "" }} />
            </div>
            <div className="relative flex aspect-[4/3] items-center justify-center overflow-hidden rounded-3xl bg-ink text-paper">
              {result ? <img src={result} alt={`Your picture in ${styles.find((s) => s.id === style)?.label ?? style}`} className="size-full object-contain" />
                : state === "busy" ? <LoaderCircle className="size-8 animate-spin text-pink" aria-label="Styling" />
                : <p className="max-w-[26ch] p-6 text-center text-paper/60">The styled picture appears here.</p>}
            </div>
          </div>
          <div className="mt-5 flex flex-wrap items-center gap-4">
            {!used ? (
              <button type="button" disabled={!file || state === "busy"} onClick={run}
                className="inline-flex h-12 items-center gap-2 rounded-full bg-pink px-6 font-semibold text-[#160a10] transition-transform duration-150 active:scale-[0.97] disabled:opacity-40">
                {state === "busy" ? "Styling…" : "Style my picture"} <Sparkles className="size-4" />
              </button>
            ) : (
              <a href={at("/register")} className="inline-flex h-12 items-center gap-2 rounded-full bg-ink px-6 font-semibold text-paper">
                Create a free account to go on <ArrowUpRight className="size-4" />
              </a>
            )}
            {error && <p role="alert" className="text-[15px] text-[#b4234f]">{error}</p>}
            {result && <a href={result} download="cue-picture.jpg" className="text-[15px] font-medium underline underline-offset-4">Download</a>}
          </div>
        </Rise>
      </div>
    </section>
  )
}

/* ---------- pricing ---------- */

type Prices = { plan_price_usd: number; plan_credits: number; welcome_credits: number; picture_cost: number; generation_cost: number; test_mode: boolean }
const DEFAULT_PRICES: Prices = { plan_price_usd: 4, plan_credits: 300, welcome_credits: 20, picture_cost: 1, generation_cost: 10, test_mode: true }

export function Pricing() {
  const [p, setP] = useState(DEFAULT_PRICES)
  useEffect(() => { fetch(at("/api/billing/prices")).then((r) => (r.ok ? r.json() : null)).then((x) => x && setP(x)).catch(() => {}) }, [])
  const plans = [
    { name: "Try", price: "Free", note: "No account", items: ["One styled picture", "Every style", "Marked with a small “Cue”"], cta: ["Try it now", "#try"], strong: false },
    { name: "Account", price: "Free", note: `${p.welcome_credits} credits once`, items: [`${p.welcome_credits / p.picture_cost} styled pictures, or ${Math.floor(p.welcome_credits / p.generation_cost)} animations`, "Drawing studio and library", "Motion plans from your sentence"], cta: ["Create an account", "/register"], strong: false },
    { name: "Cue Monthly", price: `$${p.plan_price_usd}`, note: "per month", items: [`${p.plan_credits} credits every month`, `About ${Math.floor(p.plan_credits / p.generation_cost)} animations or ${p.plan_credits / p.picture_cost} pictures`, "Commercial use of what you make", "Cancel any time"], cta: ["Start the plan", "/app/billing"], strong: true },
  ]
  return (
    <section id="pricing" aria-labelledby="price-title" className={`${SECTION} bg-night text-chalk`}>
      <div className="mx-auto max-w-[1600px]">
        <Rise className="grid gap-6 md:grid-cols-12">
          <h2 id="price-title" className={`${H2} md:col-span-7`}>Pay with credits.<br /><span className="text-pink">Four dollars a month.</span></h2>
          <p className="max-w-[40ch] self-end text-lg leading-relaxed text-chalk/70 md:col-span-4 md:col-start-9">
            A styled picture costs {p.picture_cost} credit, an animation {p.generation_cost}. If a generation fails or you cancel it, the credits come back.
          </p>
        </Rise>
        <div className="mt-14 grid gap-5 lg:grid-cols-3">
          {plans.map((pl, k) => (
            <Rise key={pl.name} delay={k * 0.06}>
              <div className={`flex h-full flex-col rounded-3xl p-7 ${pl.strong ? "bg-pink text-[#160a10]" : "bg-night-2 ring-1 ring-chalk/12"}`}>
                <h3 className="text-lg font-semibold">{pl.name}</h3>
                <p className="mt-4 font-heading text-6xl font-[720] tracking-[-0.05em] tabular-nums">{pl.price}</p>
                <p className={pl.strong ? "text-[#160a10]/70" : "text-chalk/55"}>{pl.note}</p>
                <ul className="mt-6 flex-1 space-y-2.5">
                  {pl.items.map((it) => <li key={it} className="flex gap-2.5"><Check className="mt-0.5 size-4 shrink-0" />{it}</li>)}
                </ul>
                <a href={pl.cta[1]} className={`mt-8 inline-flex h-12 items-center justify-center gap-2 rounded-full font-semibold transition-transform duration-150 active:scale-[0.97] ${pl.strong ? "bg-[#160a10] text-pink" : "bg-chalk text-ink"}`}>
                  {pl.cta[0]} <ArrowRight className="size-4" />
                </a>
              </div>
            </Rise>
          ))}
        </div>
        {p.test_mode && <p className="mt-6 text-sm text-chalk/50">Payments are in test mode while Cue is in development: starting the plan adds the credits without charging a card.</p>}
      </div>
    </section>
  )
}

/* ---------- questions ---------- */

const FAQ = [
  ["What can I upload?", "A photo or a drawing, in any common picture format. People work best: the whole body, a plain background, and the same framing in the first and last picture."],
  ["Which languages can I write in?", "English today. Turkish is next. Keep it to up to three motions in order, like “first she waves, then she sits down”."],
  ["What happens to my pictures?", "The free try is not stored. Pictures in your account stay private to you until you delete them; deleted items leave the trash after 30 days."],
  ["Can I use the results commercially?", "Yes, with a monthly plan, as long as you have the right to use the pictures you uploaded. Don’t upload people without their permission."],
  ["Is the model finished?", "No. The language plan and the styles work now; a video model that follows the plan is still research, so today the order in your sentence is saved but does not change the frames."],
] as const

export function Questions() {
  return (
    <section aria-labelledby="faq-title" className={`${SECTION} bg-paper text-ink`}>
      <div className="mx-auto grid max-w-[1600px] gap-10 lg:grid-cols-12">
        <Rise className="lg:col-span-4"><h2 id="faq-title" className={H2}>Questions</h2></Rise>
        <div className="divide-y divide-ink/12 lg:col-span-7 lg:col-start-6">
          {FAQ.map(([q, a]) => (
            <details key={q} className="group py-5">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-6 text-xl font-semibold tracking-[-0.01em]">
                {q}<span className="text-2xl text-pink transition-transform duration-200 group-open:rotate-45" aria-hidden>+</span>
              </summary>
              <p className="mt-3 max-w-[62ch] leading-relaxed text-ink/70">{a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  )
}

export function Closing() {
  return (
    <section aria-labelledby="close-title" className={`${SECTION} bg-pink text-[#160a10]`}>
      <div className="mx-auto max-w-[1600px]">
        <h2 id="close-title" className="font-heading text-[clamp(3rem,1.6rem+6vw,8.5rem)] font-[780] leading-[0.85] tracking-[-0.05em]">Bring two pictures.<br />Say the middle.</h2>
        <div className="mt-10 flex flex-wrap gap-3">
          <a href={at("/register")} className="group inline-flex h-14 items-center gap-3 rounded-full bg-[#160a10] px-7 text-lg font-semibold text-pink transition-transform duration-150 active:scale-[0.97]">
            Start free <ArrowUpRight className="size-5 transition-transform duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
          </a>
          <a href="#try" className="inline-flex h-14 items-center rounded-full px-6 text-lg font-medium ring-1 ring-[#160a10]/30">Try one picture</a>
        </div>
      </div>
    </section>
  )
}
