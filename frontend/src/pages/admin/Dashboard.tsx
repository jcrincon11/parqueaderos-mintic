import { ChevronRight, CircleCheck, Download, RefreshCw, TriangleAlert } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { adminApi, type AuditEntry, type Duplicate, type Occupancy } from '../../api'
import { useAuth } from '../../auth'
import { DuplicatesModal } from '../../components/DuplicatesModal'
import { PlateSearch } from '../../components/PlateSearch'
import { AuditTable } from './Audit'
import { useAdmin } from './AdminLayout'
import { Badge, Button, Card, Empty, Spinner, cx, useToast } from '../../components/ui'
import { CATEGORIES } from '../../lib'

const REFRESH_MS = 15000

export default function Dashboard() {
  const { current, areas } = useAdmin()
  const [tick, setTick] = useState(0)
  const { can } = useAuth()
  const canAudit = can('audit')
  const [dupsOpen, setDupsOpen] = useState(false)
  const toast = useToast()
  const [occ, setOcc] = useState<Occupancy[] | null>(null)
  const [dups, setDups] = useState<Duplicate[]>([])
  const [audit, setAudit] = useState<AuditEntry[]>([])
  const [exporting, setExporting] = useState(false)

  const load = useCallback(async () => {
    if (!current) return
    const [o, d, a] = await Promise.all([adminApi.occupancy(current.id), adminApi.duplicates(current.id),
      canAudit ? adminApi.audit(current.id) : Promise.resolve([])])
    setOcc(o); setDups(d); setAudit(a.slice(0, 8))
  }, [current, canAudit])

  useEffect(() => {
    load()
    const t = setInterval(load, REFRESH_MS)   // "tiempo real" por sondeo
    return () => clearInterval(t)
  }, [load])

  if (!current) return <Empty>No hay periodos. <Link className="font-medium text-gov" to="/admin/periodos">Cree el primero</Link> importando la plantilla.</Empty>
  if (!occ) return <Spinner />

  const unassigned = occ.reduce((n, o) => n + o.unassigned, 0)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex-1">
          <h1 className="text-2xl font-extrabold text-gov">Vista global · {current.name}</h1>
          <p className="text-sm text-gris">Se actualiza automáticamente cada {REFRESH_MS / 1000} s.</p>
        </div>
        <Button variant="secondary" onClick={() => { load(); setTick(t => t + 1) }}><RefreshCw className="size-4" />Actualizar</Button>
        <Button loading={exporting} onClick={async () => {
          setExporting(true)
          try { await adminApi.exportPeriod(current) } catch { toast('error', 'No se pudo exportar') } finally { setExporting(false) }
        }}><Download className="size-4" />Exportar Excel</Button>
      </div>

      <PlateSearch period={current} areas={areas} refreshKey={tick} />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {CATEGORIES.map(c => {
          const o = occ.find(x => x.category === c.key)
          if (!o) return null
          const pct = o.total ? Math.round((o.occupied / o.total) * 100) : 0
          return (
            <Card key={c.key} className="p-5">
              <div className="flex items-center gap-2 text-sm font-medium text-gris"><c.icon className="size-4" />{c.label}</div>
              <div className="mt-2 flex items-baseline gap-1.5">
                <span className="text-3xl font-semibold tabular-nums text-slate-900">{o.occupied}</span>
                <span className="text-slate-400">/ {o.total}</span>
                <span className="ml-auto text-sm font-medium tabular-nums text-slate-600">{pct}%</span>
              </div>
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100">
                <div className="h-full rounded-full bg-tic transition-all" style={{ width: `${pct}%` }} />
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                <Badge>{o.total - o.occupied} libres</Badge>
                {o.sorteo > 0 && <Badge tone="green">{o.sorteo} sorteo</Badge>}
                {o.unassigned > 0 && <Badge tone="red">{o.unassigned} sin área</Badge>}
              </div>
            </Card>
          )
        })}
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card className={cx('p-0 transition', dups.length > 0 && 'border-l-4 border-l-tic hover:shadow-md hover:ring-2 hover:ring-tic')}>
          <button type="button" disabled={dups.length === 0} onClick={() => setDupsOpen(true)}
            className="block w-full rounded-xl p-5 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-tic enabled:cursor-pointer disabled:cursor-default"
            title={dups.length ? 'Ver el detalle de las plazas en conflicto' : undefined}>
            <h2 className="mb-3 flex items-center gap-2 font-semibold">
              {dups.length ? <TriangleAlert className="size-5 text-amber-500" /> : <CircleCheck className="size-5 text-emerald-500" />}
              <span className="flex-1">Placas duplicadas en el mes</span>
              {dups.length > 0 && <Badge tone="amber">{dups.length}</Badge>}
            </h2>
            {dups.length === 0 ? <p className="text-sm text-gris">Sin duplicados.</p> : (<>
              <ul className="divide-y divide-slate-100">
                {dups.slice(0, 4).map(d => (
                  <li key={d.plate} className="py-2 text-sm">
                    <span className="font-mono font-semibold">{d.plate}</span>
                    <span className="ml-2 text-slate-500">{d.slots.map(s => s.ref).join(' · ')}</span>
                  </li>
                ))}
              </ul>
              {dups.length > 4 && <p className="mt-1 text-xs text-gris">y {dups.length - 4} más…</p>}
              <span className="mt-3 inline-flex items-center gap-1 text-sm font-bold text-gov">
                {can('write') ? 'Ver detalle y corregir' : 'Ver detalle'}<ChevronRight className="size-4" /></span>
            </>)}
          </button>
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 font-semibold">Pendientes de asignación</h2>
          {unassigned === 0 ? <p className="text-sm text-gris">Todos los cupos tienen macro-área.</p> : (
            <p className="text-sm text-slate-600">
              Hay <b>{unassigned}</b> cupos sin macro-área: no aparecen en ningún enlace de área.{' '}
              <Link to="/admin/plazas?sin_area=1" className="font-medium text-gov hover:underline">Asignarlos →</Link>
            </p>
          )}
        </Card>
      </div>

      <DuplicatesModal open={dupsOpen} onClose={() => setDupsOpen(false)} period={current} areas={areas} dups={dups}
        writable={can('write')} onChanged={async () => { await load(); setTick(t => t + 1) }} />

      {canAudit && <Card className="p-5">
        <div className="mb-3 flex items-center"><h2 className="flex-1 font-semibold">Últimos cambios</h2>
          <Link to="/admin/auditoria" className="text-sm font-medium text-gov hover:underline">Ver todo</Link></div>
        <AuditTable entries={audit} />
      </Card>}
    </div>
  )
}
