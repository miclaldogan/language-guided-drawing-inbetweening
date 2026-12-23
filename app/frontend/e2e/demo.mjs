// Films the demo video: the whole flow in a real browser, with Turkish captions.
//
//   node e2e/demo.mjs https://localhost:8443 demo.mp4 [studio.png]
//
// Needs a running Cue, Google Chrome and ffmpeg. The account is made up and the drawings are
// generated here, so no participant appears in the film.
import { execFileSync } from "node:child_process"
import fs from "node:fs"
import os from "node:os"
import path from "node:path"
import { chromium } from "playwright-core"

const [base = "https://localhost:8443", out = "demo.mp4", still] = process.argv.slice(2)
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "cue-demo-"))
const browser = await chromium.launch({ executablePath: process.env.CHROME ?? "/usr/bin/google-chrome-stable" })
const context = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1280, height: 720 } })
const page = await context.newPage()
page.setDefaultTimeout(15000)
const cdp = await context.newCDPSession(page)
const frames = []
cdp.on("Page.screencastFrame", ({ data, metadata, sessionId }) => {
  const file = path.join(dir, `${String(frames.length).padStart(5, "0")}.jpg`)
  fs.writeFileSync(file, Buffer.from(data, "base64")); frames.push([file, metadata.timestamp])
  cdp.send("Page.screencastFrameAck", { sessionId }).catch(() => {})
})
const wait = (s) => page.waitForTimeout(s * 1000)
const say = async (text, seconds = 0) => {
  await page.evaluate((t) => {
    let e = document.getElementById("demo-caption")
    if (!e) { e = document.createElement("div"); e.id = "demo-caption"; e.setAttribute("popover", "manual"); document.body.append(e) }
    Object.assign(e.style, { position: "fixed", inset: "auto auto 28px 50%", transform: "translateX(-50%)", margin: "0", border: "0", padding: "12px 22px", borderRadius: "12px", background: "rgba(16,10,18,0.92)", color: "#fff", font: "500 21px/1.35 system-ui, sans-serif", maxWidth: "1000px", width: "max-content", textAlign: "center", pointerEvents: "none" })
    e.textContent = t; e.showPopover?.()
  }, text)
  if (seconds) await wait(seconds)
}
const type = async (selector, text) => { await page.fill(selector, ""); await page.locator(selector).pressSequentially(text, { delay: 45 }) }
const drawing = (p) => page.evaluate((p) => {
  const c = Object.assign(document.createElement("canvas"), { width: 1024, height: 640 }), g = c.getContext("2d")
  g.fillStyle = "#faf7f0"; g.fillRect(0, 0, 1024, 640); g.strokeStyle = "#26201c"; g.lineWidth = 9; g.lineCap = g.lineJoin = "round"
  const line = (...pts) => { g.beginPath(); pts.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke() }
  const hip = [p.x, 380], neck = [p.x + 150 * Math.sin(p.lean), 380 - 150 * Math.cos(p.lean)], sh = [hip[0] + (neck[0] - hip[0]) * 0.88, hip[1] + (neck[1] - hip[1]) * 0.88]
  line([p.x - 34, 560], [p.x - 12, 470], hip, [p.x + 26, 470], [p.x + 40, 560]); line(hip, neck)
  for (const d of [-0.4, 0.3]) { const a = p.arm + d, e = [sh[0] + 72 * Math.sin(a), sh[1] + 72 * Math.cos(a)]; line(sh, e, [e[0] + 68 * Math.sin(a + 0.15), e[1] + 68 * Math.cos(a + 0.15)]) }
  g.beginPath(); g.arc(neck[0] + 48 * Math.sin(p.lean + 0.1), neck[1] - 48 * Math.cos(p.lean + 0.1), 36, 0, 7); g.stroke(); g.lineWidth = 4; line([120, 566], [900, 566])
  return c.toDataURL("image/png").split(",")[1]
}, p).then((b) => ({ name: "pose.png", mimeType: "image/png", buffer: Buffer.from(b, "base64") }))

await page.goto(base); await wait(1)
const [stand, bow] = [await drawing({ x: 450, lean: 0, arm: 0.1 }), await drawing({ x: 500, lean: 0.55, arm: 0.2 })]
await cdp.send("Page.startScreencast", { format: "jpeg", quality: 88, maxWidth: 1280, maxHeight: 720, everyNthFrame: 2 })
await say("Cue: iki resim ve bir cümleden kısa animasyon", 5)
await page.goto(`${base}/register`); await say("Hesap açılır; yeni hesaba 20 kredi yüklenir")
await type("#nm", "Demo"); await type("#em", "demo@example.test".replace("demo", `demo-${Date.now() % 1e6}`)); await page.fill("#pw", `pw ${Date.now()} long`)
await page.locator("form input[type=checkbox]").first().check(); await wait(1); await page.click("button[type=submit]"); await page.waitForURL("**/app"); await say("Kişisel panel", 2.5)

const project = await (await context.request.post(`${base}/api/projects`, { headers: { Origin: base }, data: { title: "Key drawing", width: 1280, height: 800 } })).json()
await page.goto(`${base}/app/draw/${project.id}`); const canvas = page.locator("canvas[aria-label='Drawing page']"); await canvas.waitFor(); await wait(0.6)
await say("Resimler stüdyoda çizilebilir: fırçalar, katmanlar, kalem basıncı")
const b = await canvas.boundingBox(), stroke = async (...pts) => { await page.mouse.move(b.x + b.width * pts[0][0], b.y + b.height * pts[0][1]); await page.mouse.down(); for (const p of pts.slice(1)) await page.mouse.move(b.x + b.width * p[0], b.y + b.height * p[1], { steps: 9 }); await page.mouse.up() }
await page.locator(".ds__brush > button[aria-pressed]").nth(4).click()
const ring = Array.from({ length: 13 }, (_, i) => [0.45 + 0.038 * Math.sin((i * Math.PI) / 6), 0.24 - 0.065 * Math.cos((i * Math.PI) / 6)])
await stroke(...ring); await stroke([0.45, 0.31], [0.452, 0.42], [0.45, 0.52]); await stroke([0.45, 0.35], [0.41, 0.42], [0.39, 0.5]); await stroke([0.45, 0.35], [0.49, 0.42], [0.51, 0.49]); await stroke([0.45, 0.52], [0.43, 0.61], [0.42, 0.7]); await stroke([0.45, 0.52], [0.475, 0.61], [0.49, 0.7]); await stroke([0.25, 0.71], [0.7, 0.71])
if (still) { await page.evaluate(() => document.getElementById("demo-caption").hidePopover()); await page.screenshot({ path: still }) }
await say("Resimler stüdyoda çizilebilir: fırçalar, katmanlar, kalem basıncı", 2)

await page.goto(`${base}/app/new`); await say("Ya da yüklenebilir: ilk ve son kare")
await page.setInputFiles("[aria-label='First picture'] input[type=file]", stand); await wait(1.5); await page.setInputFiles("[aria-label='Last picture'] input[type=file]", bow); await wait(2)
await page.click("text=Continue to motion"); await say("Hareket İngilizce bir cümleyle anlatılır. Anlaşılmayan cümle nedeniyle reddedilir")
await type("#ins", "Do a backflip."); await page.click("text=Preview plan"); await page.waitForSelector(".alert--warn"); await wait(3.5)
await say("“Eğilmeden önce yürür”: cümledeki ilk sözcük değil, anlamdaki sıra okunur"); await type("#ins", "Before bowing, she walks forward."); await page.click("text=Preview plan"); await page.waitForSelector(".lanes"); await wait(4)
await say("Plan elle düzeltilebilir: sıra değiştirilir, sonra geri alınır")
await page.locator("button[aria-label$=' later']").first().click(); await wait(2); await page.locator("button[aria-label$=' later']").first().click(); await wait(1.5)
await page.check(".approve input"); await say("Kullanıcı onaylamadan üretim başlamaz", 2); await page.click("text=Continue to style"); await say("Altı çizim üslubundan biri seçilir", 1.5)
await page.locator("label,[role=radio]", { hasText: "Ink" }).first().click(); await wait(1.5); await page.locator("button:enabled", { hasText: /^Generate/ }).click()
await page.waitForURL("**/app/animations/*"); await say("İş kuyruğa girer; sayfa kapatılsa da üretim sürer"); await page.waitForSelector(".player", { timeout: 60000 }); await wait(2)
await say("On altı kare: ilki ve sonuncusu kullanıcının resimleri"); if (await page.locator("[aria-label=Pause]").count()) await page.click("[aria-label=Pause]")
for (let i = 0; i < 16; i++) { await page.locator(".scrubber button").nth(i).click(); await wait(0.3) }
await page.click("[aria-label=Play]"); await say("Kareler burada CPU'daki optik akış yöntemiyle üretildi; GPU varsa ToonCrafter kullanılır", 5)
await say("Sınır: plan kaydedilir, ancak bugünkü yöntem karelerde bu sırayı henüz izlemez", 6)
await page.locator("text=How it was made").scrollIntoViewIfNeeded(); await say("Yöntem, tohum ve süre her sonuçla birlikte saklanır", 3.5)
await page.goto(`${base}/app/animations`); await say("Bütün çalışmalar kişisel kitaplıkta; yalnız sahibi görür", 4)
await cdp.send("Page.stopScreencast"); const end = Date.now() / 1000
await browser.close()
const list = frames.map(([f, t], i) => `file '${f}'\nduration ${Math.max(0.01, (frames[i + 1]?.[1] ?? end) - t).toFixed(3)}`).join("\n") + `\nfile '${frames.at(-1)[0]}'\n`
fs.writeFileSync(path.join(dir, "list.txt"), list)
execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", path.join(dir, "list.txt"), "-vf", "fps=30,scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,format=yuv420p", "-c:v", "libx264", "-crf", "20", "-movflags", "+faststart", out])
fs.rmSync(dir, { recursive: true })
console.log(`${out}: ${frames.length} pictures`)
