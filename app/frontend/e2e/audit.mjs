// The whole flow in a real browser, then every page checked for accessibility and layout.
//
//   node e2e/audit.mjs https://localhost:8443 [folder for screenshots]
//
// Needs a running Cue and Google Chrome (CHROME=/path/to/chrome). Makes one made-up account with
// drawings generated here, so no participant's picture is involved. Fails on: a WCAG 2.2 A/AA
// violation found by axe, sideways scrolling, a target under 24 px (WCAG 2.5.8), or a console
// error (which includes anything the Content-Security-Policy blocks). Targets under the 40 px of
// NFR-10 are listed.
import fs from "node:fs"
import path from "node:path"
import { createRequire } from "node:module"
import { chromium } from "playwright-core"

const [base = "https://localhost:8443", shots] = process.argv.slice(2)
const axe = fs.readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8")
const problems = []
const small = new Map()
const note = (what) => { problems.push(what); console.log("  PROBLEM", what) }
if (shots) fs.mkdirSync(shots, { recursive: true })

const browser = await chromium.launch({ executablePath: process.env.CHROME ?? "/usr/bin/google-chrome-stable" })
const context = await browser.newContext({ ignoreHTTPSErrors: true, bypassCSP: false, viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1.5 })
const page = await context.newPage()
page.setDefaultTimeout(15000)
let where = "start"
page.on("console", (m) => { if (m.type() === "error" && !/status of (401|402|404|422)/.test(m.text())) note(`${where}: console: ${m.text().slice(0, 300)}`) })
page.on("pageerror", (e) => note(`${where}: ${e.message}`))
const shot = async (name) => { if (shots) await page.screenshot({ path: path.join(shots, `${name}.png`) }) }
const step = async (name, run) => {
  where = name
  try { await run(); console.log("ok  ", name) } catch (e) { note(`${name}: ${e.message.split("\n")[0]}`); await shot(`FAILED-${name.replace(/\W+/g, "-")}`) }
}

/** A figure in a pose, drawn by the browser itself. */
const drawing = (pose) => page.evaluate((p) => {
  const c = Object.assign(document.createElement("canvas"), { width: 1024, height: 640 })
  const g = c.getContext("2d")
  g.fillStyle = "#faf7f0"; g.fillRect(0, 0, 1024, 640)
  g.strokeStyle = "#26201c"; g.lineWidth = 9; g.lineCap = g.lineJoin = "round"
  const line = (...pts) => { g.beginPath(); pts.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke() }
  const hip = [p.x, 380], neck = [p.x + 150 * Math.sin(p.lean), 380 - 150 * Math.cos(p.lean)]
  const head = [neck[0] + 48 * Math.sin(p.lean + p.nod), neck[1] - 48 * Math.cos(p.lean + p.nod)]
  line([p.x - 34, 560], [p.x - 12, 470], hip, [p.x + 26, 470], [p.x + 40, 560])
  line(hip, neck)
  const shoulder = [hip[0] + (neck[0] - hip[0]) * 0.88, hip[1] + (neck[1] - hip[1]) * 0.88]
  for (const d of [-0.4, 0.3]) {
    const a = p.arm + d, elbow = [shoulder[0] + 72 * Math.sin(a), shoulder[1] + 72 * Math.cos(a)]
    line(shoulder, elbow, [elbow[0] + 68 * Math.sin(a + 0.15), elbow[1] + 68 * Math.cos(a + 0.15)])
  }
  g.beginPath(); g.arc(head[0], head[1], 36, 0, 7); g.stroke()
  g.lineWidth = 4; line([120, 566], [900, 566])
  return c.toDataURL("image/png").split(",")[1]
}, pose).then((b64) => Buffer.from(b64, "base64"))

const email = `browser-${Date.now()}@example.test`
const headers = { Origin: base }
let done, project
const poses = {}
const upload = async (kind, title, buffer) => {
  const r = await context.request.post(`${base}/api/assets`, { headers, multipart: { kind, title, file: { name: "d.png", mimeType: "image/png", buffer } } })
  if (!r.ok()) throw new Error(`upload ${r.status()}`)
  return (await r.json()).id
}

await step("landing page", async () => {
  await page.goto(base); await page.waitForTimeout(1200)
  poses.stand = await drawing({ x: 420, lean: 0, nod: 0, arm: 0.1 })
  poses.bow = await drawing({ x: 520, lean: 0.9, nod: 0.3, arm: 0.2 })
  poses.up = await drawing({ x: 520, lean: 0, nod: -0.3, arm: 2.9 })
  await shot("landing")
})
await step("create an account", async () => {
  await page.goto(`${base}/register`)
  await page.fill("#nm", "Demo"); await page.fill("#em", email); await page.fill("#pw", `pw ${Date.now()} long`)
  const terms = page.locator("form input[type=checkbox]"); if (await terms.count()) await terms.first().check()
  await shot("register"); await page.click("button[type=submit]"); await page.waitForURL("**/app")
})
await step("two drawings and a sentence become a video", async () => {
  await page.goto(`${base}/app/new`)
  const file = (buffer) => ({ name: "pose.png", mimeType: "image/png", buffer })
  await page.locator("[aria-label='First picture'] input[type=file]").setInputFiles(file(poses.stand)); await page.waitForTimeout(700)
  await page.locator("[aria-label='Last picture'] input[type=file]").setInputFiles(file(poses.bow)); await page.waitForTimeout(700)
  await shot("new-drawings")
  await page.click("text=Continue to motion")
  await page.fill("#ins", "Do a backflip."); await page.click("text=Preview plan"); await page.waitForSelector(".alert--warn"); await shot("new-refused")
  await page.fill("#ins", "Before bowing, she walks forward."); await page.click("text=Preview plan"); await page.waitForSelector(".lanes")
  // The plan can be changed by hand: swap the two motions, take one out, put it back, swap again.
  const first = () => page.locator("button[aria-label$=' later']").first().getAttribute("aria-label")
  const was = await first(); await page.locator("button[aria-label$=' later']").first().click(); if ((await first()) === was) throw new Error("the order did not change")
  await page.locator("button[aria-label='Remove bow']").click(); if (await page.locator("button[aria-label='Remove bow']").count()) throw new Error("the motion was not removed")
  await page.locator(".acts button", { hasText: /^bow$/ }).click(); await page.locator("button[aria-label='Remove bow']").waitFor()
  await page.check(".approve input"); await shot("new-plan")
  for (let i = 0; i < 3 && !/animations\//.test(page.url()); i++) {
    await page.locator("button:enabled", { hasText: /^(Continue|Generate|Make|Create)/ }).last().click(); await page.waitForTimeout(900); await shot(`new-step-${i}`)
  }
  await page.waitForURL("**/app/animations/*"); await page.waitForSelector(".player", { timeout: 60000 })
  await page.waitForTimeout(600); await shot("result"); done = page.url()
})
await step("the other seeds: styles, drawings, a drawing project", async () => {
  for (const [a, b, style] of [["stand", "up", "ink"], ["up", "bow", "watercolour"]].slice(0, 1)) {
    const r = await context.request.post(`${base}/api/jobs`, { headers: { ...headers, "Idempotency-Key": crypto.randomUUID() }, data: { start_asset_id: await upload("start_drawing", "Standing", poses[a]), end_asset_id: await upload("end_drawing", "Arms up", poses[b]), style } })
    if (r.status() !== 202) throw new Error(`job ${r.status()}`)
  }
  await upload("start_drawing", "Deep bow", poses.bow)
  project = (await (await context.request.post(`${base}/api/projects`, { headers, data: { title: "Key drawing", width: 1280, height: 800 } })).json()).id
})

await step("the result: play, step, scrub, download", async () => {
  await page.goto(done); await page.waitForSelector(".player"); const count = page.locator(".controls__count")
  await page.locator(".controls button", { hasText: "Frame by frame" }).click().catch(() => {})
  if (await page.locator("[aria-label=Pause]").count()) await page.click("[aria-label=Pause]")
  await page.locator(".scrubber button").nth(6).click(); await count.filter({ hasText: "Frame 7 of 16" }).waitFor()
  await page.click("[aria-label='Next frame']"); await count.filter({ hasText: "Frame 8 of 16" }).waitFor()
  await page.click("[aria-label='Previous frame']"); await count.filter({ hasText: "Frame 7 of 16" }).waitFor()
  await page.click("[aria-label=Play]"); await count.filter({ hasNotText: "Frame 7 of 16" }).waitFor()
  for (const [label, head] of [["Download MP4", "ftyp"], ["Frames (ZIP)", "PK"]]) {
    const [file] = await Promise.all([page.waitForEvent("download"), page.locator("a,button", { hasText: label }).first().click()])
    if (!fs.readFileSync(await file.path()).subarray(0, 12).toString("latin1").includes(head)) throw new Error(`${label}: wrong file`)
  }
})
await step("the library: filter, search, delete with a question first", async () => {
  await upload("start_drawing", "Spare", poses.up)
  await page.goto(`${base}/app/animations`); const cards = page.locator(".lib > *"); await cards.first().waitFor(); const n = await cards.count()
  await page.locator(".filter button", { hasText: "Stopped" }).click(); await page.locator("text=Nothing matches.").waitFor(); await page.locator(".filter button", { hasText: "All" }).click()
  await page.fill("[aria-label='Search instructions']", "bowing"); if ((await cards.count()) !== 1) throw new Error("search"); await page.fill("[aria-label='Search instructions']", "")
  await page.locator("[aria-label='More for Untitled animation']").click(); await page.locator("[role=menuitem]", { hasText: "Delete" }).click()
  await page.locator("dialog[open] button", { hasText: "Keep" }).click(); if ((await cards.count()) !== n) throw new Error("deleted without a yes")
  await page.locator("[aria-label='More for Untitled animation']").click(); await page.locator("[role=menuitem]", { hasText: "Delete" }).click()
  await page.locator("dialog[open] button", { hasText: /^Delete$/ }).click(); await page.waitForFunction((k) => document.querySelectorAll(".lib > *").length === k, n - 1)
})

const pages = {
  "home": "/", "sign-in": "/login", "sign-up": "/register", "forgot": "/forgot-password", "privacy": "/privacy", "terms": "/terms", "help": "/help",
  "overview": "/app", "new": "/app/new", "animations": "/app/animations", "result": done?.replace(base, ""), "drawings": "/app/drawings", "trash": "/app/trash",
  "style": "/app/style", "credits": "/app/credits", "draw": `/app/draw/${project}`,
  ...Object.fromEntries(["profile", "methods", "two-step", "sessions", "history", "notifications", "preferences", "data"].map((t) => [`account-${t}`, `/app/account/${t}`])),
}
// Three windows side by side: a visitor's for the pages that send a signed-in person away, the
// account's for the rest.
const session = await context.storageState()
const visitor = new Set(["home", "sign-in", "sign-up", "forgot"])
await Promise.all([[1280, 800], [820, 1100], [360, 740]].map(async ([width, height]) => {
  const open = async (storageState) => {
    const p = await (await browser.newContext({ ignoreHTTPSErrors: true, storageState, viewport: { width, height }, deviceScaleFactor: 1.5, hasTouch: width < 1000 })).newPage()
    p.on("console", (m) => { if (m.type() === "error" && !/status of (401|404)/.test(m.text())) note(`${width}px ${p.url()}: console: ${m.text().slice(0, 300)}`) })
    p.on("pageerror", (e) => note(`${width}px ${p.url()}: ${e.message}`))
    return p
  }
  const [out, signedIn] = [await open(undefined), await open(session)]
  for (const [name, url] of Object.entries(pages)) {
    if (!url) continue
    const p = visitor.has(name) ? out : signedIn, at = `${name} at ${width}px`
    try {
      await p.goto(base + url); await p.waitForLoadState("networkidle"); await p.waitForTimeout(150)
      const wide = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)
      if (wide > 1) note(`${at}: scrolls sideways by ${wide}px`)
      const targets = await p.evaluate(() => [...document.querySelectorAll("a[href],button,input,select,textarea,[role=button],[role=tab],[role=slider]")].flatMap((e) => {
        const label = e.closest("label"), box = (/^(checkbox|radio|file)$/.test(e.type) && label ? label : e).getBoundingClientRect(), css = getComputedStyle(e)
        if (box.width <= 1 || box.height <= 1 || css.visibility === "hidden" || e.closest("[inert],[aria-hidden=true]")) return []
        const inText = e.tagName === "A" && css.display === "inline" && e.closest("p,li,span,label,strong,div.alert")
        return !inText && Math.min(box.width, box.height) < 39.5 ? [[(e.getAttribute("aria-label") || e.textContent || e.name || e.className || e.tagName).trim().slice(0, 40), Math.round(box.width), Math.round(box.height)]] : []
      }))
      for (const [label, w, h] of targets) {
        if (Math.min(w, h) < 24) note(`${at}: target "${label}" is ${w}x${h}`)
        else if (width < 1000) small.set(`${name}: ${label}`, `${w}x${h}`)
      }
      if (width !== 820) {
        await p.evaluate(axe)
        const found = await p.evaluate(() => window.axe.run({ exclude: ["[aria-hidden=true].select-none"] }, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }).then((r) => r.violations.map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0].target} ${v.nodes[0].any[0]?.message ?? ""}`)))
        for (const v of found) note(`${at}: ${v.slice(0, 260)}`)
        if (shots) await p.screenshot({ path: path.join(shots, `${width}-${name}.png`) })
      }
      console.log("ok  ", at)
    } catch (e) { note(`${at}: ${e.message.split("\n")[0]}`) }
  }
}))
await browser.close()
console.log(`\n${small.size} targets between 24 and 40 px on touch widths`)
for (const [k, v] of small) console.log("  ", k, v)
console.log(`${problems.length} problems on ${Object.keys(pages).length} pages`)
process.exit(problems.length ? 1 : 0)
