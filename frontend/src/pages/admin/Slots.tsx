import { Minus, Plus, Search } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { adminApi, ApiError, type Category, type Slot, type SlotPatch } from '../../api'
import { useAuth } from '../../auth'
import { SlotEditor } from '../../components/SlotEditor'
import { Button, Empty, Spinner, Toggle, cx, inputCls, useToast } from '../../components/ui'
import { ADMIN_EDITABLE, CATEGORIES, slotLabel } from '../../lib'
import { useAdmin } from './AdminLayout'


export default function Slots() {
  const { current, areas } = useAdmin()
  const { can } = useAuth()
  const writable = can('write')
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const [slots, setSlots] = useState<Slot[] | null>(null)
  const [tab, setTab] = useState<Category>((params.get('cat') as Category) || 'CARRO')
  const [q, setQ] = useState('')
  const area = params.get('sin_area') ? 'none' : params.get('area') ?? 'all'

  useEffect(() => { if (current) { setSlots(null); adminApi.slots(current.id).then(setSlots) } }, [current])

  const areaName = useMemo(() => Object.fromEntries(areas.map(a => [a.id, a.name])), [areas])
  const replace = useCallback((s: Slot) => setSlots(all => all!.map(x => x.id === s.id ? s : x)), [])
  const checkPlate = (s: Slot) => (placa: string) => adminApi.checkPlate(s.period_id, placa, s.id)

  async function quick(s: Slot, patch: SlotPatch) {
    try { const r = await adminApi.updateSlot(s.id, patch); replace(r.slot); toast('ok', `${slotLabel(s)} actualizado`) }
    catch (e) { toast('error', e instanceof ApiError ? e.message : 'Error') }
  }

  // Cupos compartidos: el servidor devuelve todos los cupos que quedan en la plaza
  const [busy, setBusy] = useState<number | null>(null)
  async function changeCupos(s: Slot, action: 'add' | 'remove') {
    if (action === 'remove' && !confirm(`¿Quitar ${slotLabel(s)}? La plaza ${s.slot_number} quedará con un cupo menos.`)) return
    setBusy(s.id)
    try {
      const plaza = action === 'add' ? await adminApi.addCupo(s.id) : await adminApi.removeCupo(s.id)
      setSlots(all => [...all!.filter(x => !(x.category === s.category && x.slot_number === s.slot_number)), ...plaza])
      toast('ok', action === 'add' ? `La plaza ${s.slot_number} ahora tiene ${plaza.length} cupos` : `${slotLabel(s)} quitado`)
    } catch (e) { toast('error', e instanceof ApiError ? e.message : 'Error') }
    finally { setBusy(null) }
  }

  if (!current) return <Empty>Seleccione o cree un periodo.</Empty>
  if (!slots) return <Spinner />

  const t = q.toLowerCase()
  // Cada cupo va junto a los demás de su plaza (un cupo agregado tiene fila nueva al final de la hoja)
  const firstRow = new Map<string, number>()
  for (const s of slots) {
    const k = `${s.category}:${s.slot_number ?? `r${s.excel_row}`}`
    firstRow.set(k, Math.min(firstRow.get(k) ?? Infinity, s.excel_row))
  }
  const rowOf = (s: Slot) => firstRow.get(`${s.category}:${s.slot_number ?? `r${s.excel_row}`}`)!
  const shown = slots.filter(s => s.category === tab)
    .sort((a, b) => a.sheet_name.localeCompare(b.sheet_name) || rowOf(a) - rowOf(b) || a.slot_index - b.slot_index)
    .filter(s => area === 'all' || (area === 'none' ? s.macro_area_id == null : String(s.macro_area_id) === area))
    .filter(s => !t || [slotLabel(s), s.nombre, s.placa, s.dependencia, s.area_label, s.cargo, s.observaciones].some(v => v?.toLowerCase().includes(t)))

  const setArea = (v: string) => {
    const p = new URLSearchParams(params)
    p.delete('sin_area'); p.delete('area')
    if (v === 'none') p.set('sin_area', '1'); else if (v !== 'all') p.set('area', v)
    setParams(p, { replace: true })
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-gov">Plazas · {current.name}</h1>

      <nav className="flex gap-1 overflow-x-auto rounded-xl bg-white p-1 ring-1 ring-slate-200">
        {CATEGORIES.map(c => (
          <button key={c.key} onClick={() => setTab(c.key)}
            className={cx('flex shrink-0 items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium',
              tab === c.key ? 'bg-gov text-white' : 'text-slate-600 hover:bg-slate-100')}>
            <c.icon className="size-4" />{c.label}
          </button>
        ))}
      </nav>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative w-72">
          <Search className="pointer-events-none absolute left-2.5 top-2 size-4 text-slate-400" />
          <input className={cx(inputCls, 'pl-8')} placeholder="Buscar plaza, nombre, placa…" value={q} onChange={e => setQ(e.target.value)} />
        </div>
        <select className={cx(inputCls, 'w-auto')} value={area} onChange={e => setArea(e.target.value)}>
          <option value="all">Todas las macro-áreas</option>
          <option value="none">⚠ Sin macro-área</option>
          {areas.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <span className="text-sm text-gris">{shown.length} cupos</span>
      </div>

      <div className="space-y-3">
        {shown.length === 0 ? <Empty>Sin cupos para este filtro.</Empty> : shown.map(s => (
          <SlotEditor key={s.id} slot={s} editable={writable ? ADMIN_EDITABLE : []}
            areaName={s.macro_area_id ? areaName[s.macro_area_id] : null}
            onSave={patch => adminApi.updateSlot(s.id, patch)} onSaved={replace} checkPlate={checkPlate(s)}
            onRelease={writable ? () => adminApi.release(s.id) : undefined}
            extra={!writable ? undefined :
              <div className="flex flex-wrap items-center gap-4">
                <label className="flex items-center gap-2 text-sm">
                  <span className="text-gris">Macro-área</span>
                  <select className={cx(inputCls, 'w-auto py-1')} value={s.macro_area_id ?? ''}
                    onChange={e => quick(s, { macro_area_id: e.target.value ? Number(e.target.value) : null })}>
                    <option value="">— sin asignar —</option>
                    {areas.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
                  </select>
                </label>
                <Toggle checked={s.is_sorteo} label="Sorteo (verde)" onChange={v => quick(s, { is_sorteo: v })} />
                <Toggle checked={s.is_fixed} label="Fija" onChange={v => quick(s, { is_fixed: v })} />
                {s.slot_number != null && (s.slot_index === 1 || !s.is_double) && (
                  <Button variant="secondary" className="py-1" loading={busy === s.id} onClick={() => changeCupos(s, 'add')}
                    title={`La plaza ${s.slot_number} se comparte: se agrega un cupo más (como la plaza 32)`}>
                    <Plus className="size-4" />Cupo compartido
                  </Button>
                )}
                {s.is_double && s.slot_index > 1 && (
                  <Button variant="ghost" className="py-1" loading={busy === s.id} onClick={() => changeCupos(s, 'remove')}
                    title="Quitar este cupo de la plaza (debe estar vacío)">
                    <Minus className="size-4" />Quitar cupo
                  </Button>
                )}
              </div>
            } />
        ))}
      </div>
    </div>
  )
}
