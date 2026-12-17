import { at } from "../lib/site"

export type Prefs = { time_zone?: string; reduced_motion?: boolean; mail_job_done?: boolean; mail_job_failed?: boolean; canvas_width?: number; canvas_height?: number }
export type User = {
  id: string; email: string; display_name: string | null; username: string | null; bio: string | null
  email_verified: boolean; phone: string | null; preferences: Prefs; has_avatar: boolean; has_password: boolean
  deletion_requested_at: string | null
}
export type Method = "totp" | "email" | "sms" | "recovery"
export type Login = { user: User | null; mfa: Method[] }
export type Provider = "google" | "github"
export type Security = { has_password: boolean; identities: { provider: Provider; email: string; created_at: string }[]; mfa: Method[]; recovery_codes_left: number; phone: string | null; recent: boolean }
export type DeviceSession = { id: string; user_agent: string | null; ip: string | null; created_at: string; last_seen_at: string; current: boolean }
export type SecurityEvent = { kind: string; detail: string | null; ip: string | null; user_agent: string | null; created_at: string }
export type Notice = { id: string; job_id: string | null; kind: "job_done" | "job_failed"; command_text: string | null; created_at: string; read_at: string | null }
export type Project = { id: string; title: string; width: number; height: number; version: number; created_at: string; updated_at: string; trashed_at: string | null }
export type Kind = "start_drawing" | "end_drawing"
export type Drawing = { id: string; kind: Kind; content_type: string; byte_size: number; width: number; height: number; created_at: string; title: string | null; job_id: string | null; favourite: boolean; collection: string | null; trashed_at: string | null }
export type Event = { order: number; action: string; region: string; span?: [number, number] | null }
export type Plan = { schema_version?: 1; source: string; events: Event[] }
export type Status = "queued" | "running" | "done" | "failed" | "cancelled"
/** Set by the worker, or by dev/seed_examples.py for results made elsewhere (example: true). */
export type JobParams = {
  example?: boolean; title?: string | null; model?: string; made_on?: string; steps?: number
  frames?: number; fps?: number; size?: string; prompt?: string; pair?: string | null
}
export type Job = {
  id: string; status: Status; command_text: string | null; plan: Plan | null; seed: number
  inference_params: JobParams
  start_asset_id: string; end_asset_id: string; frame_count: number | null
  style: StyleId; model_name: string | null; model_version: string | null
  created_at: string; started_at: string | null; finished_at: string | null
  duration_seconds: number | null; error_code: string | null; error_message: string | null
}
export type Stats = Record<Status, number> & { drawings: number }
export type StyleId = "real" | "sketch" | "ink" | "watercolour" | "gouache" | "cartoon"
export type Style = { id: StyleId; label: string; note: string }
export type Prices = { plan_price_usd: number; plan_credits: number; welcome_credits: number; picture_cost: number; generation_cost: number; test_mode: boolean }
export type CreditEntry = { id: string; delta: number; reason: string; job_id: string | null; created_at: string }
export type Subscription = { plan: string; status: "active" | "cancelled"; provider: string; current_period_end: string; cancelled_at: string | null }
export type Billing = { balance: number; subscription: Subscription | null; entries: CreditEntry[]; prices: Prices }
export type Action = { id: string; region: string; label: string; end_state: string; conflicts_with: string[] }
export type Vocabulary = { max_events: number; regions: string[]; actions: Action[] }

export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

let onSignedOut: () => void = () => {}
export function whenSignedOut(fn: () => void) { onSignedOut = fn }

async function call<T>(method: string, path: string, body?: unknown, headers: Record<string, string> = {}): Promise<T> {
  let res: Response
  try {
    res = await fetch(at(`/api${path}`), {
      method,
      credentials: "same-origin",
      headers: body instanceof FormData || body === undefined ? headers : { "Content-Type": "application/json", ...headers },
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, "offline", "The server didn’t answer. Check your connection and try again.")
  }
  if (res.ok) return (res.status === 204 ? undefined : await res.json()) as T
  const data = await res.json().catch(() => null)
  if (res.status === 401 && data?.error?.code === "unauthenticated") onSignedOut()
  const offline = !data?.error && res.status >= 500
  throw new ApiError(res.status, data?.error?.code ?? "unknown", offline ? "The server isn’t available right now. Try again in a moment." : data?.error?.message ?? "Something went wrong.")
}

async function blob(path: string): Promise<Blob> {
  const res = await fetch(at(`/api${path}`), { credentials: "same-origin" }).catch(() => null)
  if (res?.ok) return res.blob()
  const data = await res?.json().catch(() => null)
  throw new ApiError(res?.status ?? 0, data?.error?.code ?? "offline", data?.error?.message ?? "The server didn’t answer. Try again.")
}

const post = <T = void>(path: string, body?: unknown, headers?: Record<string, string>) => call<T>("POST", path, body, headers)

export const api = {
  me: () => call<User>("GET", "/auth/me"),
  login: (email: string, password: string) => post<Login>("/auth/login", { email, password }),
  register: (email: string, password: string, display_name: string | null) => post<User>("/auth/register", { email, password, display_name, accept_terms: true }),
  signup: () => call<{ provider: Provider; email: string; name: string | null }>("GET", "/auth/oauth/signup"),
  finishSignup: (display_name: string | null) => post<User>("/auth/oauth/signup", { display_name, accept_terms: true }),
  cancelSignup: () => call<void>("DELETE", "/auth/oauth/signup"),
  logout: () => post("/auth/logout"),
  forgot: (email: string) => post("/auth/password/forgot", { email }),
  reset: (token: string, password: string) => post("/auth/password/reset", { token, password }),
  changePassword: (current_password: string, new_password: string) => post("/auth/password/change", { current_password, new_password }),
  updateMe: (body: Partial<Pick<User, "display_name" | "username" | "bio">> & { preferences?: Prefs }) => call<User>("PATCH", "/auth/me", body),
  providers: () => call<{ providers: Provider[] }>("GET", "/auth/providers"),
  secondStep: () => call<Login>("GET", "/auth/2fa"),
  sendSecondStep: (method: "email" | "sms") => post("/auth/2fa/send", { method }),
  finishSecondStep: (method: Method, code: string) => post<Login>("/auth/2fa", { method, code }),
  reauth: (body: { password?: string; code?: string }) => post("/auth/reauth", body),
  sendReauth: () => post("/auth/reauth/send"),
  verifyEmail: (token: string) => post("/auth/email/verify", { token }),
  resendVerification: () => post("/auth/email/resend"),
  changeEmail: (email: string) => post("/auth/email/change", { email }),
  link: (p: Provider) => post<{ url: string }>(`/auth/oauth/${p}/link`),
  unlink: (p: Provider) => call<void>("DELETE", `/auth/identities/${p}`),

  security: () => call<Security>("GET", "/security"),
  addPassword: (new_password: string) => post("/security/password", { new_password }),
  sessions: () => call<DeviceSession[]>("GET", "/security/sessions"),
  endSession: (id?: string) => call<void>("DELETE", `/security/sessions${id ? `/${id}` : ""}`),
  events: () => call<SecurityEvent[]>("GET", "/security/events"),
  beginTotp: () => post<{ secret: string; uri: string; qr_svg: string }>("/security/totp"),
  confirmTotp: (code: string) => post<{ codes: string[] }>("/security/totp/confirm", { code }),
  enableEmailCodes: () => post<{ codes: string[] }>("/security/mfa/email"),
  sendPhone: (phone: string) => post("/security/phone", { phone }),
  confirmPhone: (code: string) => post<{ codes: string[] }>("/security/phone/confirm", { code }),
  disableMfa: (m: Method) => call<void>("DELETE", `/security/mfa/${m}`),
  renewCodes: () => post<{ codes: string[] }>("/security/recovery-codes"),

  setAvatar: (file: Blob) => { const f = new FormData(); f.set("file", file, "avatar"); return call<void>("PUT", "/account/avatar", f) },
  removeAvatar: () => call<void>("DELETE", "/account/avatar"),
  exportData: () => blob("/account/export"),
  deleteAccount: () => post("/account/delete"),
  restoreAccount: () => post("/account/restore"),
  notices: () => call<Notice[]>("GET", "/account/notifications"),
  readNotices: () => post("/account/notifications/read"),

  projects: (trashed = false) => call<Project[]>("GET", `/projects?trashed=${trashed}`),
  project: (id: string) => call<Project>("GET", `/projects/${id}`),
  createProject: (title: string, width: number, height: number) => post<Project>("/projects", { title, width, height }),
  updateProject: (id: string, body: { title?: string; trashed?: boolean }) => call<Project>("PATCH", `/projects/${id}`, body),
  deleteProject: (id: string) => call<void>("DELETE", `/projects/${id}`),
  projectFile: (id: string, version?: number) => blob(`/projects/${id}/content${version ? `?version=${version}` : ""}`),
  projectVersions: (id: string) => call<{ number: number; byte_size: number; created_at: string }[]>("GET", `/projects/${id}/versions`),
  saveProject: (id: string, base: number, width: number, height: number, file: Blob, preview: Blob) => {
    const f = new FormData()
    f.set("base_version", String(base)); f.set("width", String(width)); f.set("height", String(height))
    f.set("file", file, "project.zip"); f.set("preview", preview, "preview.png")
    return call<Project>("PUT", `/projects/${id}/content`, f)
  },

  drawings: (trashed = false) => call<Drawing[]>("GET", `/assets?trashed=${trashed}`),
  upload: (kind: Kind, file: Blob, title: string) => {
    const form = new FormData()
    form.set("kind", kind)
    form.set("file", file, "drawing.png")
    if (title) form.set("title", title.slice(0, 120))
    return post<Drawing>("/assets", form)
  },
  updateDrawing: (id: string, body: { title?: string; favourite?: boolean; collection?: string | null; trashed?: boolean }) => call<Drawing>("PATCH", `/assets/${id}`, body),
  copyDrawing: (id: string, kind: Kind) => post<Drawing>(`/assets/${id}/copy`, { kind }),
  deleteDrawing: (id: string) => call<void>("DELETE", `/assets/${id}`),

  stats: () => call<Stats>("GET", "/jobs/stats"),
  jobs: (cursor?: string | null) => call<{ items: Job[]; next_cursor: string | null }>("GET", `/jobs?limit=24${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`),
  job: (id: string) => call<Job>("GET", `/jobs/${id}`),
  submit: (key: string, start_asset_id: string, end_asset_id: string, command_text: string | null, plan: Plan | null, style: StyleId) =>
    post<{ job_id: string }>("/jobs", { start_asset_id, end_asset_id, command_text, plan, style }, { "Idempotency-Key": key }),
  cancel: (id: string) => post(`/jobs/${id}/cancel`),
  deleteJob: (id: string) => call<void>("DELETE", `/jobs/${id}`),

  styles: () => call<Style[]>("GET", "/styles"),
  stylePicture: (file: Blob, style: StyleId, title: string) => {
    const form = new FormData()
    form.set("style", style)
    form.set("file", file, "picture")
    if (title) form.set("title", title.slice(0, 120))
    return post<Drawing>("/styles/pictures", form)
  },
  billing: () => call<Billing>("GET", "/billing"),
  subscribe: () => post<Billing>("/billing/subscribe"),
  cancelPlan: () => post<Billing>("/billing/cancel"),

  vocabulary: () => call<Vocabulary>("GET", "/plans/vocabulary"),
  preview: (command_text: string) => post<{ plan: Plan; unread: string[] }>("/plans/preview", { command_text }),
  validate: (plan: Plan) => post<{ valid: boolean; issues: { message: string }[] }>("/plans/validate", plan),
}

export const drawingUrl = (id: string) => at(`/api/assets/${id}/content`)
export const frameUrl = (id: string, n: number) => at(`/api/jobs/${id}/frames/${n}`)
