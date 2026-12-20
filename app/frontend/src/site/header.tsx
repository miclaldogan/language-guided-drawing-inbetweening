import { ArrowUpRight } from "lucide-react"
import { at } from "../lib/site"

export function Header() {
  return (
    <header className="fixed inset-x-0 top-0 z-50 px-5 pt-5 sm:px-10">
      <nav aria-label="Main" className="mx-auto flex max-w-[1600px] items-center justify-between">
        <a href={at("/")} className="flex h-11 items-center gap-2.5 rounded-full bg-night-2/95 px-4 text-chalk ring-1 ring-chalk/10" aria-label="Cue, home">
          <svg viewBox="0 0 40 28" className="h-6 w-auto" aria-hidden>
            <rect x="1" y="4" width="14" height="20" rx="2" fill="none" stroke="currentColor" strokeWidth="2.2" />
            <rect x="25" y="4" width="14" height="20" rx="2" fill="none" stroke="currentColor" strokeWidth="2.2" />
            <circle cx="20" cy="14" r="3.2" fill="#ff4f8b" />
          </svg>
          <span className="font-heading text-xl font-[700] tracking-[-0.03em]">Cue</span>
        </a>
        <div className="flex items-center gap-1 rounded-full bg-night-2/95 p-1 ring-1 ring-chalk/10">
          {[["#how", "How it works"], ["#try", "Try free"], ["#pricing", "Pricing"]].map(([href, label]) => (
            <a key={href} href={href} className="hidden h-10 items-center rounded-full px-4 text-sm text-chalk/80 transition-colors hover:bg-chalk/10 hover:text-chalk sm:inline-flex">{label}</a>
          ))}
          <a href={at("/login")} className="inline-flex h-10 items-center rounded-full px-4 text-sm text-chalk/80 transition-colors hover:bg-chalk/10 hover:text-chalk">Sign in</a>
          <a href={at("/register")} className="inline-flex items-center h-10 gap-1 rounded-full bg-chalk px-4 text-sm font-semibold text-ink transition-transform duration-150 active:scale-[0.97]">
            Start free <ArrowUpRight className="size-3.5" />
          </a>
        </div>
      </nav>
    </header>
  )
}
