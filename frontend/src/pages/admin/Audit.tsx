import { ArrowRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { adminApi, type AuditEntry } from '../../api'
import { Badge, Card, Spinner, inputCls, cx } from '../../components/ui'
import { fmtDate } from '../../lib'
import { useAdmin } from './AdminLayout'

const ACTIONS: Record<string, string> = {
  update_slot: 'Edición', create_period: 'Nuevo periodo', delete_period: 'Periodo eliminado', open_period: 'Apertura', close_period: 'Cierre',
  activate_period: 'Activación', regen_token: 'Token regenerado', bici_note: 'Nota sorteo', release_slot: 'Cupo liberado',
  invite_user: 'Usuario invitado', activate_user: 'Cuenta activada', update_user: 'Usuario modificado',
  delete_user: 'Usuario eliminado', reset_link: 'Enlace de clave', reset_password: 'Clave restablecida',
  change_password: 'Cambio de clave', forgot_password: 'Recuperación de clave',
  temp_password: 'Nueva clave temporal', area_submit: 'Subió lo diligenciado',
}

function Val({ v }: { v: string | null }) {
  return v == null || v === '' ? <span className="italic text-slate-400">vacío</span> : <span className="whitespace-pre-wrap break-words">{v}</span>
}

export function AuditTable({ entries }: { entries: AuditEntry[] }) {
  if (!entries.length) return <p className="text-sm text-gris">Sin registros.</p>
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-xs uppercase text-gris">
          <tr><th className="py-2 pr-4 font-medium">Fecha / hora</th><th className="pr-4 font-medium">Quién</th><th className="pr-4 font-medium">Acción</th>
            <th className="pr-4 font-medium">Plaza</th><th className="pr-4 font-medium">Campo</th><th className="font-medium">Anterior → Nuevo</th></tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {entries.map(e => (
            <tr key={e.id} className="align-top">
              <td className="py-2 pr-4 whitespace-nowrap text-gris">{fmtDate(e.created_at)}</td>
              <td className="pr-4"><Badge tone={e.actor.startsWith('area:') ? 'slate' : 'indigo'}>{e.actor.replace('area:', '')}</Badge></td>
              <td className="pr-4 whitespace-nowrap">{ACTIONS[e.action] ?? e.action}</td>
              <td className="pr-4 whitespace-nowrap text-slate-600">{e.slot_ref ?? '—'}</td>
              <td className="pr-4 font-mono text-xs">{e.field ?? ''}</td>
              <td className="max-w-md">
                <div className="flex flex-wrap items-center gap-1.5"><Val v={e.old_value} /><ArrowRight className="size-3.5 text-slate-400" /><Val v={e.new_value} /></div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Audit() {
  const { current } = useAdmin()
  const [entries, setEntries] = useState<AuditEntry[] | null>(null)
  const [q, setQ] = useState('')
  const [allPeriods, setAllPeriods] = useState(false)

  useEffect(() => {
    setEntries(null)
    adminApi.audit(allPeriods ? undefined : current?.id).then(setEntries)
  }, [current, allPeriods])

  const t = q.toLowerCase()
  const shown = entries?.filter(e => !t || [e.actor, e.slot_ref, e.field, e.old_value, e.new_value].some(v => v?.toLowerCase().includes(t)))

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-gov">Auditoría</h1>
      <div className="flex flex-wrap items-center gap-3">
        <input className={cx(inputCls, 'max-w-xs')} placeholder="Filtrar por área, plaza, valor…" value={q} onChange={e => setQ(e.target.value)} />
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={allPeriods} onChange={e => setAllPeriods(e.target.checked)} />Todos los periodos
        </label>
      </div>
      <Card className="p-5">{shown ? <AuditTable entries={shown} /> : <Spinner />}</Card>
    </div>
  )
}
