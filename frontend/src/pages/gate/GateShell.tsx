import { LayoutDashboard, LogOut } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { ROLE_LABELS, type Permission } from '../../api'
import { useAuth } from '../../auth'
import { BrandHeader, InstitutionalShell } from '../../components/brand'
import { Spinner } from '../../components/ui'
import { homeFor } from '../../lib'
import Login from '../Login'

/** Layout de portería y ocupación: pide sesión y el permiso; sin acceso al panel de asignación mensual. */
export default function GateShell({ perm, subtitle, children }: { perm: Permission; subtitle: string; children: ReactNode }) {
  const { user, ready, can, signOut } = useAuth()
  if (!ready) return <InstitutionalShell><Spinner slowNotice /></InstitutionalShell>
  if (!user) return <Login />
  if (!can(perm)) return <Navigate to={homeFor(user)} replace />
  return (
    <InstitutionalShell header={
      <BrandHeader subtitle={subtitle} right={<>
        {can('read') && (
          <Link to="/admin" className="flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm font-bold ring-1 ring-white/40 hover:bg-white/10">
            <LayoutDashboard className="size-4" /> Panel
          </Link>
        )}
        <div className="hidden text-right leading-tight sm:block">
          <div className="text-xs font-bold">{user.name ?? user.email}</div>
          <div className="text-[11px] text-white/75">{ROLE_LABELS[user.role]}</div>
        </div>
        <button onClick={signOut} title="Cerrar sesión" className="rounded-lg p-1.5 text-white/80 hover:bg-white/10 hover:text-white">
          <LogOut className="size-5" /><span className="sr-only">Cerrar sesión</span>
        </button>
      </>} />
    }>
      {children}
    </InstitutionalShell>
  )
}
