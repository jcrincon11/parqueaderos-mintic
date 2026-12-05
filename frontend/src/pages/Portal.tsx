import { CalendarDays, Lock, LockOpen, Search } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { ApiError, portalApi, type Category, type PortalInfo, type Slot } from '../api'
import { BrandHeader, InstitutionalShell } from '../components/brand'
import { SlotEditor } from '../components/SlotEditor'
import { Empty, Spinner, cx, inputCls } from '../components/ui'
import { CATEGORIES, isOccupied, slotLabel } from '../lib'

export default function Portal() {
  const { token = '' } = useParams()
  const [info, setInfo] = useState<PortalInfo | null>(null)
  const [slots, setSlots] = useState<Slot[]>([])
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Category>('CARRO')
  const [q, setQ] = useState('')

  useEffect(() => {
    Promise.all([portalApi.info(token), portalApi.slots(token)])
      .then(([i, s]) => {
        setInfo(i); setSlots(s)
        const first = CATEGORIES.find(c => s.some(x => x.category === c.key))
        if (first) setTab(first.key)
      })
      .catch(e => setError(e instanceof ApiError ? e.message : 'No se pudo cargar'))
  }, [token])

  const checkPlate = useCallback((slotId: number) => (placa: string) => portalApi.checkPlate(token, placa, slotId), [token])
  const counts = useMemo(() => Object.fromEntries(CATEGORIES.map(c => [c.key, slots.filter(s => s.category === c.key).length])), [slots])
  const visible = slots.filter(s => s.category === tab).filter(s => {
    if (!q) return true
    const t = q.toLowerCase()
    return [slotLabel(s), s.nombre, s.placa, s.dependencia, s.area_label, s.cargo].some(v => v?.toLowerCase().includes(t))
  })

  if (error) return (
    <InstitutionalShell>
      <div className="mx-auto my-24 max-w-md px-4"><Empty><Lock className="mx-auto mb-3 size-8 text-gris" />{error}</Empty></div>
    </InstitutionalShell>
  )
  if (!info) return <InstitutionalShell><Spinner slowNotice /></InstitutionalShell>

  const replace = (s: Slot) => setSlots(all => all.map(x => x.id === s.id ? { ...s, editable_fields: x.editable_fields } : x))

  return (
    <InstitutionalShell header={
      <BrandHeader subtitle="Registro por área" right={<>
        <span className="inline-flex items-center gap-1.5 rounded-md bg-white/10 px-2 py-1 text-xs font-bold ring-1 ring-white/30">
          <CalendarDays className="size-3.5" />{info.period?.name ?? 'Sin periodo activo'}</span>
        {info.read_only
          ? <span className="inline-flex items-center gap-1.5 rounded-md bg-flag-red px-2 py-1 text-xs font-bold"><Lock className="size-3.5" />Cerrado · solo lectura</span>
          : <span className="inline-flex items-center gap-1.5 rounded-md bg-tic px-2 py-1 text-xs font-bold text-gov"><LockOpen className="size-3.5" />Periodo abierto</span>}
      </>} />
    }>
      <div className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-5xl px-4 py-5">
          <p className="text-xs font-bold uppercase tracking-wider text-tic-700">Macro-área</p>
          <h1 className="text-2xl font-extrabold text-gov">{info.area}</h1>
        </div>
      </div>

      <main className="mx-auto max-w-5xl px-4 py-6">
        <div className="mb-4 rounded-lg bg-tic-50 px-4 py-3 text-sm text-gov ring-1 ring-tic/60">
          Puede actualizar los datos del funcionario y del vehículo en las plazas asignadas a su área, o liberar una plaza si el funcionario sale.
          No se puede registrar una placa que ya figure en otra plaza del mes.
          El número de plaza, el área y la etiqueta <b>SORTEO</b> los gestiona la administración.
        </div>

        <nav className="mb-4 flex gap-1 overflow-x-auto rounded-xl bg-white p-1 ring-1 ring-slate-200" role="tablist">
          {CATEGORIES.map(c => (
            <button key={c.key} role="tab" aria-selected={tab === c.key} onClick={() => setTab(c.key)}
              className={cx('flex shrink-0 items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition',
                tab === c.key ? 'bg-gov text-white' : 'text-slate-600 hover:bg-slate-100')}>
              <c.icon className="size-4" />{c.label}
              <span className={cx('rounded-full px-1.5 text-xs', tab === c.key ? 'bg-white/20' : 'bg-slate-100')}>{counts[c.key]}</span>
            </button>
          ))}
        </nav>

        {counts[tab] > 0 && (
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <div className="relative max-w-xs flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-2 size-4 text-slate-400" />
              <input className={cx(inputCls, 'pl-8')} placeholder="Buscar nombre, placa o plaza" value={q} onChange={e => setQ(e.target.value)} />
            </div>
            <span className="text-sm text-gris">
              {slots.filter(s => s.category === tab && isOccupied(s)).length} de {counts[tab]} ocupados
            </span>
          </div>
        )}

        <div className="space-y-3">
          {visible.length === 0
            ? <Empty>{counts[tab] ? 'Sin resultados para la búsqueda.' : 'Su área no tiene plazas asignadas en esta categoría.'}</Empty>
            : visible.map(s => (
              <SlotEditor key={s.id} slot={s} editable={s.editable_fields ?? []}
                onSave={patch => portalApi.update(token, s.id, patch)}
                onRelease={() => portalApi.release(token, s.id)}
                onSaved={replace}
                checkPlate={checkPlate(s.id)} blockOnConflict />
            ))}
        </div>
      </main>
    </InstitutionalShell>
  )
}
