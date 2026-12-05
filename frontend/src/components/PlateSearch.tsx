import { Search, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { adminApi, type MacroArea, type Period, type Slot } from '../api'
import { categoryLabel, CATEGORIES, isOccupied, slotLabel } from '../lib'
import { Badge, Card, cx, inputCls } from './ui'

const MAX_RESULTS = 25
/** Mayúsculas, sin tildes, espacios ni guiones: "qpz-070" encuentra "QPZ 070". */
const squash = (v: string | null | undefined) =>
  (v ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase().replace(/[\s\-.]+/g, '')

type Status = 'Sorteo' | 'Activo' | 'Disponible'
function statusOf(s: Slot): Status {
  if (s.is_sorteo) return 'Sorteo'
  return isOccupied(s) ? 'Activo' : 'Disponible'
}
const STATUS_TONE = { Sorteo: 'green', Activo: 'indigo', Disponible: 'slate' } as const

/** Buscador instantáneo por placa, funcionario o dependencia (vista global / rol de consulta). */
export function PlateSearch({ period, areas, refreshKey }: { period: Period; areas: MacroArea[]; refreshKey?: number }) {
  const [slots, setSlots] = useState<Slot[] | null>(null)
  const [q, setQ] = useState('')

  useEffect(() => { adminApi.slots(period.id).then(setSlots).catch(() => setSlots([])) }, [period.id, refreshKey])

  const areaName = useMemo(() => Object.fromEntries(areas.map(a => [a.id, a.name])), [areas])
  const term = squash(q)
  const results = useMemo(() => {
    if (!slots || term.length < 2) return []
    return slots.filter(s => [s.placa, s.nombre, s.dependencia, s.area_label, s.macro_area_id ? areaName[s.macro_area_id] : null]
      .some(v => squash(v).includes(term)))
  }, [slots, term, areaName])

  return (
    <Card className="border-l-4 border-l-tic p-5">
      <label htmlFor="plate-search" className="mb-2 block font-bold text-gov">Buscar placa, funcionario o dependencia</label>
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 size-5 -translate-y-1/2 text-slate-400" />
        <input id="plate-search" className={cx(inputCls, 'py-2.5 pl-10 pr-10 text-base')} autoComplete="off"
          placeholder="Ej.: ABC123, Pérez, Oficina TI…" value={q} onChange={e => setQ(e.target.value)} />
        {q && <button type="button" onClick={() => setQ('')} aria-label="Limpiar búsqueda"
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-gris hover:text-gov"><X className="size-4" /></button>}
      </div>
      <p className="mt-1.5 text-xs text-gris">Periodo {period.name}{slots ? ` · ${slots.length} cupos` : ' · cargando…'}</p>

      {term.length >= 2 && slots && (
        results.length === 0
          ? <p className="mt-4 text-sm text-gris">Sin coincidencias para “{q}”.</p>
          : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-gris">
                  <tr><th className="py-2 pr-4 font-semibold">Placa</th><th className="pr-4 font-semibold">Estado</th>
                    <th className="pr-4 font-semibold">Tipo</th><th className="pr-4 font-semibold">Plaza / Espacio</th>
                    <th className="pr-4 font-semibold">Funcionario</th><th className="font-semibold">Macro-área / Dependencia</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {results.slice(0, MAX_RESULTS).map(s => {
                    const st = statusOf(s)
                    const Icon = CATEGORIES.find(c => c.key === s.category)!.icon
                    return (
                      <tr key={s.id} className="align-top">
                        <td className="py-2 pr-4 font-mono font-bold whitespace-pre text-slate-900">{s.placa ?? '—'}</td>
                        <td className="pr-4"><Badge tone={STATUS_TONE[st]}>{st}</Badge>{s.is_fixed && <Badge tone="amber" className="ml-1">Fija</Badge>}</td>
                        <td className="pr-4 whitespace-nowrap"><span className="inline-flex items-center gap-1.5"><Icon className="size-4 text-gris" />{categoryLabel(s.category)}</span></td>
                        <td className="pr-4">
                          <div className="whitespace-nowrap font-semibold">{slotLabel(s)}</div>
                          {s.category !== 'BICICLETA' && s.area_label && <div className="text-xs text-gris">{s.area_label}</div>}
                        </td>
                        <td className="pr-4">{s.nombre ?? <span className="text-slate-400">—</span>}</td>
                        <td>
                          <div>{s.macro_area_id ? areaName[s.macro_area_id] : <span className="text-red-600">Sin macro-área</span>}</div>
                          {(s.dependencia || (s.category === 'BICICLETA' && s.area_label)) &&
                            <div className="text-xs text-gris">{s.dependencia ?? s.area_label}</div>}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              {results.length > MAX_RESULTS && <p className="mt-2 text-xs text-gris">Mostrando {MAX_RESULTS} de {results.length}. Refine la búsqueda.</p>}
            </div>
          )
      )}
    </Card>
  )
}
