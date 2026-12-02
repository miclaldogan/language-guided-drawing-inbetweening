export type User = { id: string; email: string; display_name: string | null }
export type Kind = "start_drawing" | "end_drawing"
export type Drawing = { id: string; kind: Kind; content_type: string; byte_size: number; width: number; height: number; created_at: string; title: string | null; job_id: string | null }
export type Event = { order: number; action: string; region: string; span?: [number, number] | null }
export type Plan = { schema_version?: 1; source: string; events: Event[] }
export type Status = "queued" | "running" | "done" | "failed" | "cancelled"
export type Job = {
  id: string; status: Status; command_text: string | null; plan: Plan | null; seed: number
  start_asset_id: string; end_asset_id: string; frame_count: number | null
  model_name: string | null; model_version: string | null
  created_at: string; started_at: string | null; finished_at: string | null
  duration_seconds: number | null; error_code: string | null; error_message: string | null
}
export type Stats = Record<Status, number> & { drawings: number }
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
    res = await fetch(`/api${path}`, {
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

const post = <T = void>(path: string, body?: unknown, headers?: Record<string, string>) => call<T>("POST", path, body, headers)

export const api = {
  me: () => call<User>("GET", "/auth/me"),
  login: (email: string, password: string) => post<User>("/auth/login", { email, password }),
  register: (email: string, password: string, display_name: string | null) => post<User>("/auth/register", { email, password, display_name }),
  logout: () => post("/auth/logout"),
  forgot: (email: string) => post("/auth/password/forgot", { email }),
  reset: (token: string, password: string) => post("/auth/password/reset", { token, password }),
  changePassword: (current_password: string, new_password: string) => post("/auth/password/change", { current_password, new_password }),
  rename: (display_name: string | null) => call<User>("PATCH", "/auth/me", { display_name }),

  drawings: () => call<Drawing[]>("GET", "/assets"),
  upload: (kind: Kind, file: Blob, title: string) => {
    const form = new FormData()
    form.set("kind", kind)
    form.set("file", file, "drawing.png")
    if (title) form.set("title", title.slice(0, 120))
    return post<Drawing>("/assets", form)
  },
  renameDrawing: (id: string, title: string) => call<Drawing>("PATCH", `/assets/${id}`, { title }),
  copyDrawing: (id: string, kind: Kind) => post<Drawing>(`/assets/${id}/copy`, { kind }),
  deleteDrawing: (id: string) => call<void>("DELETE", `/assets/${id}`),

  stats: () => call<Stats>("GET", "/jobs/stats"),
  jobs: (cursor?: string | null) => call<{ items: Job[]; next_cursor: string | null }>("GET", `/jobs?limit=24${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`),
  job: (id: string) => call<Job>("GET", `/jobs/${id}`),
  submit: (key: string, start_asset_id: string, end_asset_id: string, command_text: string | null, plan: Plan | null) =>
    post<{ job_id: string }>("/jobs", { start_asset_id, end_asset_id, command_text, plan }, { "Idempotency-Key": key }),
  cancel: (id: string) => post(`/jobs/${id}/cancel`),
  deleteJob: (id: string) => call<void>("DELETE", `/jobs/${id}`),

  vocabulary: () => call<Vocabulary>("GET", "/plans/vocabulary"),
  preview: (command_text: string) => post<{ plan: Plan; unread: string[] }>("/plans/preview", { command_text }),
  validate: (plan: Plan) => post<{ valid: boolean; issues: { message: string }[] }>("/plans/validate", plan),
}

export const drawingUrl = (id: string) => `/api/assets/${id}/content`
export const frameUrl = (id: string, n: number) => `/api/jobs/${id}/frames/${n}`
