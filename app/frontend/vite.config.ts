import fs from "node:fs"
import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig, type Plugin } from "vite"

const api = process.env.CUE_API_URL ?? "http://127.0.0.1:8000"
const outbox = process.env.CUE_MAIL_OUTBOX ?? path.resolve(import.meta.dirname, "../backend/outbox")

/** Development only: shows the messages the API wrote to its local outbox. */
function localOutbox(): Plugin {
  const escape = (s: string) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!)
  return {
    name: "cue-local-outbox",
    apply: "serve",
    configureServer(server) {
      server.middlewares.use("/__outbox", (req, res) => {
        const here = ["127.0.0.1", "::1", "::ffff:127.0.0.1"].includes(req.socket.remoteAddress ?? "")
        if (!here) { res.statusCode = 403; res.end(); return }
        const files = fs.existsSync(outbox) ? fs.readdirSync(outbox).filter((f) => f.endsWith(".txt")).sort().reverse().slice(0, 20) : []
        const mails = files.map((f) => `<pre>${escape(fs.readFileSync(path.join(outbox, f), "utf8")).replace(/https?:\/\/\S+/g, (u) => `<a href="${u}">${u}</a>`)}</pre>`)
        res.setHeader("Content-Type", "text/html; charset=utf-8")
        res.end(`<!doctype html><title>Local outbox</title><style>body{font:15px/1.5 system-ui;max-width:720px;margin:40px auto;padding:0 16px}pre{white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #ddd;border-radius:8px;padding:16px}</style><h1>Local outbox</h1>${mails.join("") || "<p>No messages yet.</p>"}`)
      })
    },
  }
}

export default defineConfig({
  base: process.env.CUE_BASE ?? "/",  // /cue/ for the showcase on iclaldogan.tech
  plugins: [react(), tailwindcss(), localOutbox()],
  resolve: {
    alias: { "@": path.resolve(import.meta.dirname, "./src") },
  },
  server: { proxy: { "/api": api } },
  preview: { proxy: { "/api": api } },
})
