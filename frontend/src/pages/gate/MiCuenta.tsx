import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useAuth } from '../../auth'
import { homeFor } from '../../lib'
import Account from '../admin/Account'
import GateShell from './GateShell'

/** «Mi cuenta» para portería y ocupación (no tienen acceso a /admin/cuenta): nombre y cambio de contraseña. */
export default function MiCuenta() {
  const { user } = useAuth()
  return (
    <GateShell perm={['gate', 'occupancy']} subtitle="Mi cuenta">
      <main className="mx-auto max-w-3xl px-4 py-6">
        {user && <Link to={homeFor(user)} className="mb-4 inline-flex items-center gap-1.5 text-sm font-bold text-gov hover:underline"><ArrowLeft className="size-4" /> Volver</Link>}
        <Account />
      </main>
    </GateShell>
  )
}
