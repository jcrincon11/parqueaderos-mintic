import { CalendarDays, CircleUserRound, History, KeyRound, ClipboardPen, DoorOpen, LayoutDashboard, Link2, ListChecks, LogOut, MonitorCheck, QrCode, Users, X } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { Link, Navigate, NavLink, Outlet, useLocation } from 'react-router-dom'
import { adminApi, ROLE_LABELS, type Me, type MacroArea, type Period, type Permission } from '../../api'
import { useAuth } from '../../auth'
import { BrandHeader, InstitutionalShell } from '../../components/brand'
import { Spinner, cx } from '../../components/ui'
import { homeFor } from '../../lib'
import Login from '../Login'

interface AdminCtx {
  periods: Period[]
  areas: MacroArea[]
  current: Period | null
  setCurrentId: (id: number) => void
  reload: () => Promise<void>
}
const Ctx = createContext<AdminCtx>(null!)
export const useAdmin = () => useContext(Ctx)

const NAV: { to: string; end?: boolean; label: string; icon: typeof LayoutDashboard; perm: Permission }[] = [
  { to: '/admin', end: true, label: 'Vista global', icon: LayoutDashboard, perm: 'read' },
  { to: '/admin/plazas', label: 'Plazas', icon: ListChecks, perm: 'read' },
  { to: '/admin/periodos', label: 'Periodos', icon: CalendarDays, perm: 'read' },
  { to: '/admin/enlaces', label: 'Enlaces por área', icon: Link2, perm: 'links' },
  { to: '/admin/auditoria', label: 'Auditoría', icon: History, perm: 'audit' },
  { to: '/admin/usuarios', label: 'Usuarios', icon: Users, perm: 'critical' },
  { to: '/ocupacion', label: 'Ocupación en vivo', icon: MonitorCheck, perm: 'occupancy' },
  { to: '/porteria', label: 'Portería', icon: DoorOpen, perm: 'gate' },
  { to: '/ingreso', label: 'Formulario de ingreso', icon: ClipboardPen, perm: 'gate' },
  { to: '/admin/qr', label: 'QR de portería', icon: QrCode, perm: 'gate' },
  { to: '/admin/cuenta', label: 'Mi cuenta', icon: CircleUserRound, perm: 'read' },
]

/** Protege una ruta según el permiso del rol. */
export function RequirePerm({ perm, children }: { perm: Permission; children: React.ReactNode }) {
  const { can } = useAuth()
  return can(perm) ? <>{children}</> : <Navigate to="/admin" replace />
}

/** Recomienda cambiar la contraseña temporal; se puede ocultar durante la sesión del navegador. */
function TempPasswordNotice({ user, onAccount }: { user: Me; onAccount: boolean }) {
  const key = `parq_temp_notice_hidden_${user.id}`
  const [hidden, setHidden] = useState(() => sessionStorage.getItem(key) === '1')
  if (!user.must_change_password || hidden) return null
  return (
    <div role="status" className="mb-5 flex flex-wrap items-center gap-3 rounded-lg border-l-4 border-tic bg-tic-50 px-4 py-3 text-sm ring-1 ring-tic/40">
      <KeyRound className="size-5 shrink-0 text-tic-700" />
      <p className="min-w-0 flex-1 text-slate-800">
        <b className="text-gov">Estás usando una contraseña temporal generada automáticamente.</b>{' '}
        Te recomendamos cambiarla por una clave personal en Mi cuenta.
      </p>
      {!onAccount && <Link to="/admin/cuenta" className="rounded-lg bg-gov px-3 py-1.5 text-xs font-bold text-white hover:bg-gov-700">Ir a Mi cuenta</Link>}
      <button type="button" onClick={() => { sessionStorage.setItem(key, '1'); setHidden(true) }}
        className="rounded p-1 text-gris hover:bg-white hover:text-gov" title="Recordármelo más tarde">
        <X className="size-4" /><span className="sr-only">Ocultar aviso</span>
      </button>
    </div>
  )
}

export default function AdminLayout() {
  const { user, ready, can, signOut } = useAuth()
  const location = useLocation()
  const [loaded, setLoaded] = useState(false)
  const [periods, setPeriods] = useState<Period[]>([])
  const [areas, setAreas] = useState<MacroArea[]>([])
  const [currentId, setCurrentId] = useState<number | null>(null)

  const reload = useCallback(async () => {
    const [p, a] = await Promise.all([adminApi.periods(), adminApi.areas()])
    setPeriods(p); setAreas(a)
    setCurrentId(id => (id && p.some(x => x.id === id)) ? id : (p.find(x => x.is_active) ?? p[0])?.id ?? null)
  }, [])

  useEffect(() => {
    if (!user) { setLoaded(false); return }
    if (!user.permissions.includes('read')) return   // portería / ocupación: se redirigen abajo
    reload().then(() => setLoaded(true)).catch(() => setLoaded(true))
  }, [user, reload])

  if (!ready) return <InstitutionalShell><Spinner slowNotice /></InstitutionalShell>
  if (!user) return <Login />
  if (!user.permissions.includes('read')) return <Navigate to={homeFor(user)} replace />
  if (!loaded) return <InstitutionalShell><Spinner slowNotice /></InstitutionalShell>

  const current = periods.find(p => p.id === currentId) ?? null

  return (
    <Ctx.Provider value={{ periods, areas, current, setCurrentId, reload }}>
      <InstitutionalShell header={
        <BrandHeader subtitle="Administración" right={<>
          <label className="sr-only" htmlFor="period">Periodo</label>
          <select id="period" value={currentId ?? ''} onChange={e => setCurrentId(Number(e.target.value))}
            className="rounded-lg border-0 bg-white/10 px-2.5 py-1.5 text-sm font-bold text-white ring-1 ring-white/40 focus:ring-2 focus:ring-tic [&>option]:text-slate-800">
            {periods.length === 0 && <option value="">— sin periodos —</option>}
            {periods.map(p => <option key={p.id} value={p.id}>{p.name}{p.is_active ? ' (activo)' : ''}</option>)}
          </select>
          {current && (current.is_open
            ? <span className="rounded-md bg-tic px-2 py-1 text-xs font-bold text-gov">Abierto</span>
            : <span className="rounded-md bg-flag-red px-2 py-1 text-xs font-bold">Cerrado</span>)}
          {current?.is_active && <span className="rounded-md px-2 py-1 text-xs font-bold ring-1 ring-white/40">Visible en enlaces</span>}
          <NavLink to="/admin/cuenta" className="hidden text-right leading-tight hover:underline md:block" title="Mi cuenta">
            <div className="text-xs font-bold">{user.name ?? user.email}</div>
            <div className="text-[11px] text-white/75">{user.name ? `${user.email} · ` : ''}{ROLE_LABELS[user.role]}</div>
          </NavLink>
          <button onClick={signOut} title="Cerrar sesión"
            className="rounded-lg p-1.5 text-white/80 hover:bg-white/10 hover:text-white"><LogOut className="size-5" /><span className="sr-only">Cerrar sesión</span></button>
        </>} />
      }>
        <div className="mx-auto flex max-w-7xl flex-col lg:flex-row">
          <aside className="border-b border-slate-200 bg-white lg:sticky lg:top-24 lg:w-56 lg:shrink-0 lg:self-start lg:border-0 lg:bg-transparent lg:py-6 lg:pl-8">
            <nav className="flex gap-1 overflow-x-auto px-3 py-2 lg:flex-col lg:px-0 lg:py-0" aria-label="Administración">
              {NAV.filter(n => can(n.perm)).map(n => (
                <NavLink key={n.to} to={n.to} end={n.end}
                  className={({ isActive }) => cx('flex shrink-0 items-center gap-2.5 rounded-r-lg border-l-4 px-3 py-2 text-sm font-bold transition',
                    isActive ? 'border-tic bg-white text-gov shadow-sm' : 'border-transparent text-gris hover:bg-white hover:text-gov')}>
                  <n.icon className="size-4" />{n.label}
                </NavLink>
              ))}
            </nav>
          </aside>
          <main className="min-w-0 flex-1 px-4 py-6 lg:px-8">
            <TempPasswordNotice user={user} onAccount={location.pathname === '/admin/cuenta'} />
            {user.role === 'consulta' && location.pathname !== '/admin/cuenta' && (
              <p className="mb-4 rounded-lg bg-slate-100 px-3 py-2 text-xs font-semibold text-gris ring-1 ring-slate-200">
                Acceso de consulta: solo lectura.
              </p>
            )}
            <Outlet />
          </main>
        </div>
      </InstitutionalShell>
    </Ctx.Provider>
  )
}
