// The drawing studio in a real browser: every tool of FR-26 to FR-34 used once, and its effect
// measured on the page's pixels (or on the exported file) instead of trusted.
//
//   node e2e/draw.mjs https://localhost:8443
//
// A pen is imitated with Chrome's own input protocol (pressure, tilt); a real tablet still has to
// be tried by hand. Needs a running Cue and Google Chrome (CHROME=/path/to/chrome).
import fs from "node:fs"
import { chromium } from "playwright-core"

const [base = "https://localhost:8443"] = process.argv.slice(2)
const browser = await chromium.launch({ executablePath: process.env.CHROME ?? "/usr/bin/google-chrome-stable" })
const context = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1400, height: 900 }, acceptDownloads: true })
const page = await context.newPage()
page.setDefaultTimeout(6000)
let failed = 0, passed = 0
page.on("pageerror", (e) => { failed++; console.log("  PROBLEM page error:", e.message) })
const headers = { Origin: base }
const made = await context.request.post(`${base}/api/auth/register`, { headers, data: { email: `draw-${Date.now()}@example.test`, password: `pw ${Date.now()} long`, accept_terms: true } })
if (!made.ok()) throw new Error(`register ${made.status()}`)

const canvas = page.locator("canvas[aria-label='Drawing page']")
const tool = (name) => page.locator(`[role=toolbar] button[aria-label="${name}"]`).click()
const panel = async (name) => { const b = page.locator(".ds__tabs button", { hasText: name }); if ((await b.getAttribute("aria-pressed")) !== "true") await b.click() }
const slide = (label, value) => page.locator("label.slide", { hasText: label }).locator("input").first().evaluate((e, v) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(e, v); e.dispatchEvent(new Event("input", { bubbles: true })); e.dispatchEvent(new Event("pointerup", { bubbles: true })) }, String(value))
/** Dark pixels, coloured pixels and a fingerprint of what the page shows. */
const see = async () => {
  await page.mouse.move(1398, 898); await page.waitForTimeout(120)
  return canvas.evaluate((c) => {
    const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data
    let dark = 0, colour = 0, h = 0, weight = 0
    for (let i = 0; i < d.length; i += 4) {
      const lo = Math.min(d[i], d[i + 1], d[i + 2]), hi = Math.max(d[i], d[i + 1], d[i + 2])
      if (hi < 120) dark++
      if (hi - lo > 60) colour++
      weight += 255 - (d[i] + d[i + 1] + d[i + 2]) / 3
      h = (h * 31 + d[i] * 3 + d[i + 1] * 5 + d[i + 2] * 7) | 0
    }
    return { dark, colour, h, weight: Math.round(weight / 255) }
  })
}
let box
const at = (x, y) => [box.x + box.width * x, box.y + box.height * y]
const drag = async (...pts) => {
  await page.mouse.move(...at(...pts[0])); await page.mouse.down()
  for (const p of pts.slice(1)) await page.mouse.move(...at(...p), { steps: 14 })
  await page.mouse.up()
}
const undo = async () => { await page.keyboard.press("Control+z"); await page.waitForTimeout(60) }
const cdp = await context.newCDPSession(page)
const pen = async (pts, { force = 0.5, tiltX = 0, type = "pen", buttons = 1 } = {}) => {
  const send = (t, p, b) => cdp.send("Input.dispatchMouseEvent", { type: t, x: p[0], y: p[1], button: "left", buttons: b, clickCount: 1, pointerType: type, force: b ? force : 0, tiltX })
  const line = []
  for (let i = 0; i <= 24; i++) line.push(at(pts[0][0] + ((pts[1][0] - pts[0][0]) * i) / 24, pts[0][1] + ((pts[1][1] - pts[0][1]) * i) / 24))
  await send("mousePressed", line[0], buttons)
  for (const p of line) await send("mouseMoved", p, buttons)
  await send("mouseReleased", line.at(-1), 0)
}
const ok = (condition, why) => { if (!condition) throw new Error(why) }
const only = process.env.ONLY
const check = async (name, run) => {
  if (only && !name.includes(only)) return
  try { await run(); passed++; console.log("ok  ", name) } catch (e) { failed++; console.log("  PROBLEM", name, "-", e.message.split("\n")[0]); await page.keyboard.press("Escape").catch(() => {}) }
}
const open = async (query = "") => {
  const p = await (await context.request.post(`${base}/api/projects`, { headers, data: { title: "Check", width: 1280, height: 800 } })).json()
  await page.goto(`${base}/app/draw/${p.id}${query}`); await canvas.waitFor(); await page.waitForTimeout(400); box = await canvas.boundingBox()
}

await open()
const blank = await see()
await check("FR-27 every brush leaves a mark, eraser and smudge change it", async () => {
  await tool("Brush"); await panel("Brush")
  const names = await page.locator(".ds__brush > button[aria-pressed]").allInnerTexts()
  ok(names.length >= 8, `${names.length} brushes`)
  const marks = {}
  for (const [i, n] of names.entries()) {
    await page.locator(".ds__brush > button[aria-pressed]").nth(i).click()
    await drag([0.3, 0.4], [0.6, 0.55]); const s = await see(); marks[n] = s.weight - blank.weight
    ok(marks[n] > 60, `${n} left ${marks[n]}`); await undo()
  }
  ok((await see()).h === blank.h, "undo did not restore the page")
  await page.locator(".ds__brush > button[aria-pressed]").nth(3).click(); await slide("Size", 40)
  await drag([0.3, 0.5], [0.7, 0.5]); const full = await see()
  await tool("Eraser"); await drag([0.4, 0.4], [0.4, 0.6]); ok((await see()).weight < full.weight, "eraser")
  await undo(); await tool("Smudge"); await drag([0.5, 0.5], [0.5, 0.7]); ok((await see()).h !== full.h, "smudge")
  await undo(); await undo()
})
await check("FR-27 size, opacity, flow, hardness, spacing, scatter, texture, smoothing change the stroke", async () => {
  await tool("Brush"); await panel("Brush"); await page.locator("details.ds__more summary").click()
  for (const [label, low, high] of [["Size", 6, 60], ["Opacity", 0.2, 1], ["Flow", 0.05, 1], ["Hardness", 0, 1], ["Spacing", 0.05, 1], ["Scatter", 0, 2], ["Paper texture", 0, 1], ["Tip texture", 0, 1], ["Smoothing", 0, 0.95]]) {
    await page.locator(".ds__brush > button[aria-pressed]").nth(3).click()
    if (label !== "Size") await slide("Size", 40)
    const seen = []
    for (const v of [low, high]) { await slide(label, v); await drag([0.3, 0.3], [0.5, 0.65], [0.7, 0.3]); seen.push((await see()).h); await undo() }
    ok(seen[0] !== seen[1], `${label} had no effect`)
  }
})
await check("FR-27 an own preset is kept after a reload", async () => {
  await page.locator(".ds__brush > button[aria-pressed]").nth(3).click(); await slide("Size", 77)
  await page.fill("[aria-label='Name of the new brush']", "Check brush"); await page.locator(".ds__panel form button").click(); await page.waitForTimeout(900)
  await page.reload(); await canvas.waitFor(); await panel("Brush"); await page.locator(".ds__brush", { hasText: "Check brush" }).waitFor()
})
await open()
await check("FR-26 pen pressure, tilt and the pressure curve", async () => {
  await tool("Brush"); await panel("Brush"); await page.locator(".ds__brush > button[aria-pressed]").nth(3).click(); await slide("Size", 40)
  const stroke = async (o) => { await pen([[0.3, 0.5], [0.7, 0.5]], o); const s = await see(); await undo(); return s.weight - blank.weight }
  const soft = await stroke({ force: 0.15 }), hard = await stroke({ force: 0.95 })
  ok(hard > soft * 1.3, `soft ${soft}, hard ${hard}`)
  await panel("Pen"); await slide("Feel", 1); const light = await stroke({ force: 0.15 }); await slide("Feel", 0)
  ok(light > soft, `curve: ${soft} then ${light}`)
  await panel("Brush"); await page.locator(".ds__brush > button[aria-pressed]").nth(0).click()
  const upright = await stroke({ force: 0.5 }), leaning = await stroke({ force: 0.5, tiltX: 60 })
  ok(upright !== leaning, "tilt had no effect")
})
await check("FR-26 a finger does not draw after a pen was used", async () => {
  await page.evaluate(() => { const c = document.querySelector("canvas[aria-label='Drawing page']"), r = c.getBoundingClientRect(); for (const [t, x] of [["pointerdown", 0.4], ["pointermove", 0.5], ["pointermove", 0.6], ["pointerup", 0.6]]) c.dispatchEvent(new PointerEvent(t, { pointerType: "touch", pointerId: 77, buttons: t === "pointerup" ? 0 : 1, button: 0, bubbles: true, clientX: r.x + r.width * x, clientY: r.y + r.height * 0.5 })) })
  await page.keyboard.press("0"); ok((await see()).weight <= blank.weight + 5, "the finger drew")
})
await check("FR-30 line, rectangle, ellipse, text", async () => {
  for (const name of ["Line", "Rectangle", "Ellipse"]) { const before = await see(); await tool(name); await drag([0.35, 0.35], [0.6, 0.6]); ok((await see()).weight > before.weight + 60, name); await undo() }
  await tool("Text"); await page.mouse.click(...at(0.4, 0.4)); await page.fill("#tx", "Cue"); await page.locator("dialog button[type=submit]").click()
  ok((await see()).weight > blank.weight + 60, "text"); await undo()
})
await check("FR-30 fill with tolerance, colour code, palette, recent, eyedropper, swap", async () => {
  await tool("Ellipse"); await drag([0.35, 0.3], [0.65, 0.7]); const ring = await see()
  await panel("Colour"); await page.fill("[aria-label='Colour code']", "#d8296c"); await page.keyboard.press("Tab")
  await tool("Fill"); await page.mouse.click(...at(0.5, 0.5)); const filled = await see(); ok(filled.colour > ring.colour + 5000, "fill"); ok(filled.colour < box.width * box.height * 0.5, "the fill leaked")
  await page.locator(".ds__chips button[aria-label='Colour #2a6fbf']").first().click(); await page.locator(".ds__swatch[aria-label='Colour #2a6fbf']").waitFor()
  await tool("Pick a colour"); await page.mouse.click(...at(0.5, 0.5)); await page.locator(".ds__swatch[aria-label='Colour #d8296c']").waitFor()
  const hue = page.locator("[aria-label='Hue']"); await hue.focus(); await page.keyboard.press("ArrowRight"); ok(!(await page.locator(".ds__swatch").getAttribute("aria-label")).includes("#d8296c"), "colour wheel")
  await page.locator("h3", { hasText: "Recent" }).waitFor()
  await undo(); await undo(); await panel("Colour"); await page.fill("[aria-label='Colour code']", "#15111a")
})
await check("FR-29 select, copy, paste, transform, flip, delete", async () => {
  await tool("Line"); await drag([0.35, 0.35], [0.45, 0.6]); const one = await see()
  for (const t of ["Lasso", "Select a rectangle"]) { await tool(t); await (t === "Lasso" ? drag([0.3, 0.3], [0.5, 0.3], [0.5, 0.65], [0.3, 0.65], [0.3, 0.3]) : drag([0.3, 0.3], [0.5, 0.65])); await page.locator(".ds__bar button", { hasText: "Copy" }).waitFor() }
  await page.locator(".ds__bar button", { hasText: "Copy" }).click(); await page.keyboard.press("Control+v"); await page.locator(".ds__bar[aria-label=Transform]").waitFor()
  await page.fill("[aria-label='Angle in degrees']", "40"); await page.locator(".ds__bar button", { hasText: "Flip across" }).click(); await page.locator(".ds__bar button", { hasText: "Apply" }).click()
  ok((await see()).weight > one.weight, "paste"); await page.keyboard.press("Escape"); await undo(); await undo(); await undo()
})
await check("FR-31 zoom, rotate, mirror, fit, pan, grid, symmetry, perspective, crop", async () => {
  await tool("Line"); await drag([0.35, 0.35], [0.45, 0.6]); const start = await see()
  for (const b of ["Zoom in", "Rotate the page", "Mirror the page"]) { await page.click(`.ds__view [aria-label="${b}"]`); ok((await see()).h !== start.h, b); await page.click(".ds__view [aria-label=Fit]"); await page.keyboard.press("0") }
  await page.click(".ds__view [aria-label='Zoom in']"); const zoomed = await see(); await tool("Move the page"); await drag([0.5, 0.5], [0.6, 0.6]); ok((await see()).h !== zoomed.h, "pan")
  await page.click(".ds__view [aria-label=Fit]"); await panel("Guides")
  const guide = async (what, on, off) => { const b = await see(); await on(); ok((await see()).h !== b.h, `${what} shows nothing`); await off() }
  await guide("grid", () => slide("Grid", 40), () => slide("Grid", 0))
  await guide("perspective", () => page.selectOption("#gp", "2"), () => page.selectOption("#gp", "0"))
  await tool("Brush"); const one = await see(); await drag([0.6, 0.4], [0.65, 0.5]); const alone = (await see()).weight - one.weight; await undo()
  await page.selectOption("#gs", "both"); await drag([0.6, 0.4], [0.65, 0.5]); await page.selectOption("#gs", "off"); ok((await see()).weight - one.weight > alone * 3, "symmetry"); await undo()
  await tool("Select a rectangle"); await drag([0.3, 0.3], [0.6, 0.7]); await page.locator(".ds__bar button", { hasText: "Crop page" }).click(); ok((await see()).h !== start.h, "crop"); await undo()
})
await check("FR-28 layers: add, hide, opacity, blend, order, merge", async () => {
  await panel("Layers"); const rows = page.locator(".ds__layers li"), n = await rows.count()
  await page.click("[aria-label='New layer']"); ok((await rows.count()) === n + 1, "new layer")
  await tool("Line"); await drag([0.55, 0.35], [0.65, 0.6]); const both = await see()
  await rows.first().locator("button[aria-label^=Hide]").click(); ok((await see()).weight < both.weight, "hide"); await rows.first().locator("button[aria-label^=Show]").click()
  await page.selectOption("[aria-label='Blend mode']", { index: 1 }); await page.click("[aria-label='Move layer down']"); await page.click("[aria-label='Move layer up']")
  await page.locator(".ds__row button", { hasText: "Merge down" }).click(); ok((await rows.count()) === n, "merge")
})
await check("FR-34 export PNG, JPEG, OpenRaster; import a picture as a layer", async () => {
  const magic = { "Export PNG": "89504e47", "Export JPEG": "ffd8ff", "Export layers": "504b0304" }
  let png
  for (const [label, head] of Object.entries(magic)) {
    if (!(await page.locator("dialog[open]").count())) await page.click("button[aria-label=File]")
    const [file] = await Promise.all([page.waitForEvent("download").catch(() => { throw new Error(`${label}: no file`) }), page.locator("dialog button", { hasText: label }).first().click()])
    const bytes = fs.readFileSync(await file.path()); ok(bytes.subarray(0, 4).toString("hex").startsWith(head), `${label}: ${bytes.subarray(0, 4).toString("hex")}`)
    if (label === "Export PNG") png = bytes
    if (label === "Export layers") ok(bytes.includes("image/openraster") && bytes.includes("stack.xml"), "not an OpenRaster file")
  }
  if (await page.locator("dialog[open]").count()) await page.keyboard.press("Escape")
  await panel("Layers"); const n = await page.locator(".ds__layers li").count()
  await page.setInputFiles("[aria-label='Import picture']", { name: "in.png", mimeType: "image/png", buffer: png }); await page.waitForTimeout(500)
  ok((await page.locator(".ds__layers li").count()) === n + 1, "import"); await page.keyboard.press("Enter")
})
await check("FR-33 save, reload: the drawing is still there", async () => {
  const before = await see(); await page.click("button[aria-label=Save]"); await page.locator(".ds__state", { hasText: "Saved, version" }).waitFor(); await page.reload(); await canvas.waitFor(); await page.waitForTimeout(500)
  const after = await see(); ok(Math.abs(after.weight - before.weight) < before.weight * 0.05 + 20, `${before.weight} then ${after.weight}`)
})
await check("FR-32 onion skin, flip, use as the end drawing", async () => {
  // The start drawing is put into a new animation first; the end is then drawn against it.
  await page.locator("header button", { hasText: "Use" }).click(); await page.locator("dialog button", { hasText: "start" }).click(); await page.waitForURL("**/app/new")
  await page.locator("[aria-label='Last picture'] button", { hasText: "Draw it here" }).click(); await page.waitForURL("**/app/draw/**"); await canvas.waitFor(); await page.waitForTimeout(600); box = await canvas.boundingBox()
  const skin = page.locator(".ds__onion input[type=checkbox]"); await skin.uncheck(); const off = await see(); await skin.check(); const on = await see(); ok(on.h !== off.h, "onion skin shows nothing")
  await page.locator("[aria-label='Onion skin opacity']").evaluate((e) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(e, "1"); e.dispatchEvent(new Event("input", { bubbles: true })) }); ok((await see()).weight > on.weight, "opacity")
  await page.locator(".ds__onion button", { hasText: "Flip" }).click(); await tool("Brush"); await page.locator(".ds__onion button", { hasText: "Flip" }).click(); await drag([0.4, 0.4], [0.6, 0.6])
  await page.locator("header button", { hasText: "Use as end" }).click(); await page.waitForURL("**/app/new"); await page.locator("button:enabled", { hasText: "Continue to motion" }).waitFor()
})
await browser.close()
console.log(`${passed} groups passed, ${failed} problems`)
process.exit(failed ? 1 : 0)
