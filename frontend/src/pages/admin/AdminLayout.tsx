import { CalendarDays, History, LayoutDashboard, Link2, ListChecks, LogOut } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useState, type FormEvent } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { adminApi, adminToken, ApiError, type MacroArea, type Period } from '../../api'
import { BrandHeader, InstitutionalShell } from '../../components/brand'
import { Button, Card, Spinner, cx, inputCls } from '../../components/ui'

interface AdminCtx {
  periods: Period[]
  areas: MacroArea[]
  current: Period | null
  setCurrentId: (id: number) => void
  reload: () => Promise<void>
}
const Ctx = createContext<AdminCtx>(null!)
export const useAdmin = () => useContext(Ctx)

const NAV = [
  { to: '/admin', end: true, label: 'Vista global', icon: LayoutDashboard },
  { to: '/admin/plazas', label: 'Plazas', icon: ListChecks },
  { to: '/admin/periodos', label: 'Periodos', icon: CalendarDays },
  { to: '/admin/enlaces', label: 'Enlaces por área', icon: Link2 },
  { to: '/admin/auditoria', label: 'Auditoría', icon: History },
]

function Login({ onOk }: { onOk: () => void }) {
  const [key, setKey] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true); setErr('')
    adminToken.set(key)
    try { await adminApi.ping(); onOk() } catch { adminToken.clear(); setErr('Clave incorrecta') } finally { setBusy(false) }
  }
  return (
    <InstitutionalShell header={<BrandHeader subtitle="Administración" />}>
      <div className="grid place-items-center px-4 py-20">
        <Card className="w-full max-w-sm border-t-4 border-t-tic p-6">
          <h1 className="text-xl font-extrabold text-gov">Ingreso de administración</h1>
          <p className="mb-5 text-sm text-gris">Gestión de Parqueaderos</p>
          <form onSubmit={submit} className="space-y-3">
            <input type="password" autoFocus className={inputCls} placeholder="Clave de administrador" value={key} onChange={e => setKey(e.target.value)} aria-label="Clave de administrador" />
            {err && <p className="text-sm text-red-600">{err}</p>}
            <Button className="w-full" loading={busy}>Ingresar</Button>
          </form>
        </Card>
      </div>
    </InstitutionalShell>
  )
}

export default function AdminLayout() {
  const [authed, setAuthed] = useState<boolean | null>(null)
  const [periods, setPeriods] = useState<Period[]>([])
  const [areas, setAreas] = useState<MacroArea[]>([])
  const [currentId, setCurrentId] = useState<number | null>(null)

  const reload = useCallback(async () => {
    const [p, a] = await Promise.all([adminApi.periods(), adminApi.areas()])
    setPeriods(p); setAreas(a)
    setCurrentId(id => (id && p.some(x => x.id === id)) ? id : (p.find(x => x.is_active) ?? p[0])?.id ?? null)
  }, [])

  useEffect(() => {
    if (!adminToken.get()) { setAuthed(false); return }
    reload().then(() => setAuthed(true)).catch(e => { if (e instanceof ApiError && e.status === 401) adminToken.clear(); setAuthed(false) })
  }, [reload])

  if (authed === null) return <InstitutionalShell><Spinner /></InstitutionalShell>
  if (!authed) return <Login onOk={() => reload().then(() => setAuthed(true))} />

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
          <button onClick={() => { adminToken.clear(); setAuthed(false) }} title="Cerrar sesión"
            className="rounded-lg p-1.5 text-white/80 hover:bg-white/10 hover:text-white"><LogOut className="size-5" /><span className="sr-only">Cerrar sesión</span></button>
        </>} />
      }>
        <div className="mx-auto flex max-w-7xl flex-col lg:flex-row">
          <aside className="border-b border-slate-200 bg-white lg:sticky lg:top-24 lg:w-56 lg:shrink-0 lg:self-start lg:border-0 lg:bg-transparent lg:py-6 lg:pl-8">
            <nav className="flex gap-1 overflow-x-auto px-3 py-2 lg:flex-col lg:px-0 lg:py-0" aria-label="Administración">
              {NAV.map(n => (
                <NavLink key={n.to} to={n.to} end={n.end}
                  className={({ isActive }) => cx('flex shrink-0 items-center gap-2.5 rounded-r-lg border-l-4 px-3 py-2 text-sm font-bold transition',
                    isActive ? 'border-tic bg-white text-gov shadow-sm' : 'border-transparent text-gris hover:bg-white hover:text-gov')}>
                  <n.icon className="size-4" />{n.label}
                </NavLink>
              ))}
            </nav>
          </aside>
          <main className="min-w-0 flex-1 px-4 py-6 lg:px-8"><Outlet /></main>
        </div>
      </InstitutionalShell>
    </Ctx.Provider>
  )
}
