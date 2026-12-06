import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { authApi, session, SESSION_EXPIRED, type LoginResult, type Me, type Permission } from './api'

interface AuthCtx {
  user: Me | null
  ready: boolean
  can: (p: Permission) => boolean
  signIn: (r: LoginResult) => void
  signOut: () => void
  /** Actualiza el perfil en memoria (p. ej. tras editar el nombre). */
  setUser: (u: Me) => void
}
const Ctx = createContext<AuthCtx>(null!)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null>(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    if (!session.get()) { setReady(true); return }
    authApi.me().then(setUser).catch(() => session.clear()).finally(() => setReady(true))
  }, [])

  useEffect(() => {
    const onExpired = () => setUser(null)
    window.addEventListener(SESSION_EXPIRED, onExpired)
    return () => window.removeEventListener(SESSION_EXPIRED, onExpired)
  }, [])

  const signIn = useCallback((r: LoginResult) => { session.set(r.access_token); setUser(r.user) }, [])
  const signOut = useCallback(() => { session.clear(); setUser(null) }, [])
  const can = useCallback((p: Permission) => Boolean(user?.permissions.includes(p)), [user])

  return <Ctx.Provider value={{ user, ready, can, signIn, signOut, setUser }}>{children}</Ctx.Provider>
}
