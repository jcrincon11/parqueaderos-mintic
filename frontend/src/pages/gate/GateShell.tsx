import { CircleUserRound, KeyRound, LayoutDashboard, LogOut } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { ROLE_LABELS, type Permission } from '../../api'
import { useAuth } from '../../auth'
import { BrandHeader, InstitutionalShell } from '../../components/brand'
import { Spinner } from '../../components/ui'
import { homeFor } from '../../lib'
import Login from '../Login'

/** Layout de portería y ocupación: pide sesión y el permiso; sin acceso al panel de asignación mensual. */
export default function GateShell({ perm, subtitle, children }: { perm: Permission | Permission[]; subtitle: string; children: ReactNode }) {
  const { user, ready, can, signOut } = useAuth()
  const { pathname } = useLocation()
  if (!ready) return <InstitutionalShell><Spinner slowNotice /></InstitutionalShell>
  if (!user) return <Login />
  if (!(Array.isArray(perm) ? perm : [perm]).some(can)) return <Navigate to={homeFor(user)} replace />
  return (
    <InstitutionalShell header={
      <BrandHeader subtitle={subtitle} right={<>
        {can('read') && (
          <Link to="/admin" className="flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm font-bold ring-1 ring-white/40 hover:bg-white/10">
            <LayoutDashboard className="size-4" /> Panel
          </Link>
        )}
        <Link to="/mi-cuenta" title="Mi cuenta" className="flex items-center gap-2 rounded-lg px-1.5 py-1 text-right leading-tight hover:bg-white/10">
          <span className="hidden sm:block">
            <span className="block text-xs font-bold">{user.name ?? user.email}</span>
            <span className="block text-[11px] text-white/75">{ROLE_LABELS[user.role]}</span>
          </span>
          <CircleUserRound className="size-5" /><span className="sr-only">Mi cuenta</span>
        </Link>
        <button onClick={signOut} title="Cerrar sesión" className="rounded-lg p-1.5 text-white/80 hover:bg-white/10 hover:text-white">
          <LogOut className="size-5" /><span className="sr-only">Cerrar sesión</span>
        </button>
      </>} />
    }>
      {user.must_change_password && pathname !== '/mi-cuenta' && (
        <div className="mx-auto max-w-3xl px-3 pt-4">
          <Link to="/mi-cuenta" className="flex items-center gap-2 rounded-lg bg-tic-50 px-3 py-2 text-sm font-bold text-tic-700 ring-1 ring-tic/60">
            <KeyRound className="size-4" /> Está usando una contraseña temporal. Cámbiela aquí.
          </Link>
        </div>
      )}
      {children}
    </InstitutionalShell>
  )
}
