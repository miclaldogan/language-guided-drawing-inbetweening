import { createContext, useContext, useEffect, useState, type ReactNode } from "react"
import { Navigate, useLocation } from "react-router-dom"
import { api, ApiError, whenSignedOut, type User } from "./api"

type Session = { user: User | null; ready: boolean; error: ApiError | null; setUser: (u: User | null) => void; retry: () => void; avatar: number; bumpAvatar: () => void }
const Context = createContext<Session>(null!)
export const useSession = () => useContext(Context)

export function SessionHost({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [avatar, setAvatar] = useState(0)
  const [n, setN] = useState(0)
  useEffect(() => {
    whenSignedOut(() => setUser(null))
    api.me().then((u) => { setUser(u); setError(null) }, (e: ApiError) => setError(e.status === 401 ? null : e)).finally(() => setReady(true))
  }, [n])
  return <Context.Provider value={{ user, ready, error, setUser, avatar, bumpAvatar: () => setAvatar(avatar + 1), retry: () => { setReady(false); setN(n + 1) } }}>{children}</Context.Provider>
}

export function RequireUser({ children }: { children: ReactNode }) {
  const { user, ready, error, retry } = useSession()
  const here = useLocation()
  if (!ready) return <div className="boot" role="status">Opening the studio…</div>
  if (error && !user) return <div className="boot"><div className="alert alert--neg" role="alert"><strong>The studio can’t be reached.</strong>{error.message}<div className="alert__actions"><button className="btn" type="button" onClick={retry}>Try again</button></div></div></div>
  return user ? children : <Navigate to="/login" state={{ from: here.pathname }} replace />
}
