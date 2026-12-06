import { CircleCheck, Eye, TriangleAlert } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { adminApi, type Duplicate, type MacroArea, type Period, type Slot } from '../api'
import { ADMIN_EDITABLE, CATEGORIES } from '../lib'
import { SlotEditor } from './SlotEditor'
import { Badge, Modal, Spinner } from './ui'

/**
 * Detalle de las placas duplicadas del mes. Administrador y coordinador corrigen ahí mismo
 * (placa, liberar cupo, observaciones…); consulta solo ve. Cada guardado refresca el listado.
 */
export function DuplicatesModal({ open, onClose, period, areas, dups, writable, onChanged }: {
  open: boolean; onClose: () => void; period: Period; areas: MacroArea[]; dups: Duplicate[]
  writable: boolean; onChanged: () => Promise<void> | void
}) {
  const [slots, setSlots] = useState<Map<number, Slot> | null>(null)
  const areaName = useMemo(() => Object.fromEntries(areas.map(a => [a.id, a.name])), [areas])

  // Datos completos de las plazas en conflicto (se recargan cuando cambia el listado)
  const ids = dups.flatMap(d => d.slots.map(s => s.slot_id)).join(',')
  useEffect(() => {
    if (!open) return
    adminApi.slots(period.id).then(all => setSlots(new Map(all.map(s => [s.id, s])))).catch(() => setSlots(new Map()))
  }, [open, period.id, ids])

  const saved = (s: Slot) => {
    setSlots(m => m && new Map(m).set(s.id, s))
    onChanged()
  }

  const total = dups.reduce((n, d) => n + d.slots.length, 0)

  return (
    <Modal open={open} onClose={onClose} size="xl"
      title={<span className="flex items-center gap-2">
        {dups.length ? <TriangleAlert className="size-5 text-amber-500" /> : <CircleCheck className="size-5 text-emerald-600" />}
        Placas duplicadas · {period.name}</span>}
      subtitle={dups.length
        ? <>{dups.length} {dups.length === 1 ? 'placa aparece' : 'placas aparecen'} en {total} plazas.{' '}
          {writable ? 'Corrija la placa, libere el cupo que sobra o ajuste las observaciones y pulse Guardar.'
            : <span className="inline-flex items-center gap-1"><Eye className="size-3.5" />Solo lectura.</span>}</>
        : 'No quedan placas duplicadas en el mes.'}>
      {dups.length === 0 ? (
        <p className="flex items-center justify-center gap-2 py-10 text-sm font-semibold text-emerald-700">
          <CircleCheck className="size-5" />Todos los duplicados quedaron resueltos.</p>
      ) : !slots ? <Spinner /> : (
        <div className="space-y-6">
          {dups.map(d => (
            <section key={d.plate} aria-label={`Placa ${d.plate}`}>
              <h3 className="mb-2 flex flex-wrap items-center gap-2">
                <span className="rounded-md bg-gov px-2.5 py-1 font-mono text-base font-bold tracking-wider text-white">{d.plate}</span>
                <Badge tone="amber">en {d.slots.length} plazas</Badge>
              </h3>
              <div className="space-y-3 border-l-4 border-tic pl-3">
                {d.slots.map(c => {
                  const s = slots.get(c.slot_id)
                  if (!s) return null
                  const cat = CATEGORIES.find(x => x.key === s.category)!
                  return (
                    <div key={s.id}>
                      <div className="mb-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-gris">
                        <span className="inline-flex items-center gap-1 font-bold text-gov"><cat.icon className="size-3.5" />{cat.label}</span>
                        <span>Macro-área: <b className="text-slate-700">{s.macro_area_id ? areaName[s.macro_area_id] : 'sin asignar'}</b></span>
                      </div>
                      <SlotEditor slot={s} editable={writable ? ADMIN_EDITABLE : []}
                        areaName={s.macro_area_id ? areaName[s.macro_area_id] : null}
                        onSave={patch => adminApi.updateSlot(s.id, patch)} onSaved={saved}
                        onRelease={writable ? () => adminApi.release(s.id) : undefined}
                        checkPlate={placa => adminApi.checkPlate(period.id, placa, s.id)} />
                    </div>
                  )
                })}
              </div>
            </section>
          ))}
        </div>
      )}
    </Modal>
  )
}
