import { CalendarPlus, Download, Eye, FileSpreadsheet, Copy, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { adminApi, ApiError, type Period } from '../../api'
import { useAuth } from '../../auth'
import { Badge, Button, Card, Empty, Toggle, cx, inputCls, useToast } from '../../components/ui'
import { MONTHS, fmtDate } from '../../lib'
import { useAdmin } from './AdminLayout'

function nextMonth(periods: Period[]) {
  const last = periods[0]
  if (!last) { const d = new Date(); return { year: d.getFullYear(), month: d.getMonth() + 1 } }
  return last.month === 12 ? { year: last.year + 1, month: 1 } : { year: last.year, month: last.month + 1 }
}

function noteDate(note: string | null) {
  const m = note?.match(/sorteo del (.+)$/i)
  return m ? m[1] : ''
}

export default function Periods() {
  const { periods, reload, setCurrentId } = useAdmin()
  const { can } = useAuth()
  const writable = can('write')
  const toast = useToast()
  const init = nextMonth(periods)
  const [year, setYear] = useState(init.year)
  const [month, setMonth] = useState(init.month)
  const [source, setSource] = useState<'template' | 'clone'>(periods.length ? 'clone' : 'template')
  const [cloneFrom, setCloneFrom] = useState<number | undefined>(periods[0]?.id)
  const [busy, setBusy] = useState(false)
  const [clearSorteo, setClearSorteo] = useState(false)

  async function create(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      const p = await adminApi.createPeriod({ year, month, source, clone_from_id: source === 'clone' ? cloneFrom : undefined, activate: true,
        clear_sorteo: source === 'clone' && clearSorteo })
      await reload(); setCurrentId(p.id)
      toast('ok', `Periodo ${p.name} creado y activado`)
    } catch (err) { toast('error', err instanceof ApiError ? err.message : 'Error') } finally { setBusy(false) }
  }

  async function patch(p: Period, body: Parameters<typeof adminApi.patchPeriod>[1], msg: string) {
    try { await adminApi.patchPeriod(p.id, body); await reload(); toast('ok', msg) }
    catch (err) { toast('error', err instanceof ApiError ? err.message : 'Error') }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-extrabold text-gov">Periodos mensuales</h1>

      {writable && <Card className="p-5">
        <h2 className="mb-4 flex items-center gap-2 font-semibold"><CalendarPlus className="size-5 text-gov" />Nuevo periodo</h2>
        <form onSubmit={create} className="flex flex-wrap items-end gap-4">
          <label className="block"><span className="mb-1 block text-xs font-medium text-gris">Mes</span>
            <select className={cx(inputCls, 'w-40')} value={month} onChange={e => setMonth(+e.target.value)}>
              {MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
            </select></label>
          <label className="block"><span className="mb-1 block text-xs font-medium text-gris">Año</span>
            <input type="number" className={cx(inputCls, 'w-28')} value={year} onChange={e => setYear(+e.target.value)} /></label>
          <fieldset className="flex gap-2">
            {([['clone', 'Copiar del mes anterior', Copy], ['template', 'Importar plantilla_base.xlsx', FileSpreadsheet]] as const).map(([k, label, Icon]) => (
              <button type="button" key={k} disabled={k === 'clone' && !periods.length} onClick={() => setSource(k)}
                className={cx('flex items-center gap-2 rounded-lg px-3 py-2 text-sm ring-1 transition disabled:opacity-40',
                  source === k ? 'bg-tic-50 font-medium text-gov ring-tic/60' : 'bg-white text-slate-600 ring-slate-300 hover:bg-slate-50')}>
                <Icon className="size-4" />{label}
              </button>
            ))}
          </fieldset>
          {source === 'clone' && (
            <label className="block"><span className="mb-1 block text-xs font-medium text-gris">Origen</span>
              <select className={cx(inputCls, 'w-48')} value={cloneFrom} onChange={e => setCloneFrom(+e.target.value)}>
                {periods.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select></label>
          )}
          {source === 'clone' && (
            <label className="flex max-w-xs items-start gap-2 text-sm text-slate-700">
              <input type="checkbox" className="mt-1" checked={clearSorteo} onChange={e => setClearSorteo(e.target.checked)} />
              <span>Limpiar asignaciones de sorteo
                <span className="block text-xs text-gris">Vacía funcionario y vehículo de los cupos de sorteo (quedan listos para el nuevo sorteo). Plazas fijas y demás asignaciones se copian igual.</span>
              </span>
            </label>
          )}
          <Button loading={busy}>Crear {MONTHS[month - 1]} {year}</Button>
        </form>
      </Card>}

      {periods.length === 0 ? <Empty>Aún no hay periodos.</Empty> : (
        <div className="space-y-3">
          {periods.map(p => (
            <Card key={p.id} className="p-5">
              <div className="flex flex-wrap items-center gap-3">
                <div className="min-w-48 flex-1">
                  <div className="flex items-center gap-2">
                    <h3 className="text-lg font-semibold">{p.name}</h3>
                    {p.is_active && <Badge tone="indigo"><Eye className="size-3" />Activo en enlaces</Badge>}
                  </div>
                  <p className="text-xs text-gris">
                    {p.source === 'template' ? 'Importado de plantilla' : 'Clonado'} · creado {fmtDate(p.created_at)}
                  </p>
                </div>
                <Toggle checked={p.is_open} disabled={!writable} label={p.is_open ? 'Periodo abierto' : 'Periodo cerrado'}
                  onChange={v => patch(p, { is_open: v }, v ? `${p.name} abierto` : `${p.name} cerrado: enlaces en solo lectura`)} />
                {writable && !p.is_active && <Button variant="secondary" onClick={() => patch(p, { is_active: true }, `${p.name} es ahora el periodo activo`)}>Activar</Button>}
                <Button variant="secondary" onClick={() => adminApi.exportPeriod(p).catch(() => toast('error', 'No se pudo exportar'))}>
                  <Download className="size-4" />Excel</Button>
                {can('critical') && <Button variant="danger" title="Eliminar periodo" onClick={async () => {
                  if (!confirm(`¿Eliminar ${p.name} y todas sus asignaciones? Esta acción no se puede deshacer.`)) return
                  await adminApi.deletePeriod(p.id); await reload(); toast('ok', 'Periodo eliminado')
                }}><Trash2 className="size-4" /><span className="sr-only">Eliminar</span></Button>}
              </div>
              <BiciNote period={p} readOnly={!writable} onSave={d => patch(p, { bici_note_date: d }, 'Nota de sorteo actualizada')} />
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}

function BiciNote({ period, onSave, readOnly }: { period: Period; onSave: (d: string) => void; readOnly?: boolean }) {
  const [v, setV] = useState(noteDate(period.bici_note))
  const changed = v.trim() && v !== noteDate(period.bici_note)
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4 text-sm">
      <span className="text-gris">Nota <span className="font-mono text-xs">BICICLETAS!H3</span>: “…ganadores sorteo del</span>
      <input className={cx(inputCls, 'w-44')} disabled={readOnly} value={v} onChange={e => setV(e.target.value)} placeholder="25 de Nov de 2026" />
      <span className="text-gris">”</span>
      {changed && <Button variant="secondary" onClick={() => onSave(v)}>Guardar fecha</Button>}
    </div>
  )
}
