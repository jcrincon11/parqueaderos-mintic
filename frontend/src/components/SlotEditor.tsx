import { Eraser, Lock, Save, TriangleAlert, Trophy, Undo2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { ApiError, type Conflict, type DayField, type Slot, type SlotPatch, type SlotUpdateResult } from '../api'
import { DAYS, TEXT_FIELDS, excelRef, previewPlate, slotLabel, type TextField } from '../lib'
import { Badge, Button, cx, inputCls, useToast } from './ui'

type Draft = Partial<Record<TextField | DayField, string | null>>

interface Props {
  slot: Slot
  editable: string[]                       // campos que este actor puede modificar
  onSave: (patch: SlotPatch) => Promise<SlotUpdateResult>
  onSaved?: (s: Slot) => void
  checkPlate?: (placa: string) => Promise<Conflict[]>
  onRelease?: () => Promise<SlotUpdateResult> // "Limpiar / Liberar cupo"
  extra?: ReactNode                        // controles extra (admin: área, sorteo)
  areaName?: string | null
  blockOnConflict?: boolean                // portal: no se puede guardar una placa duplicada
}

export function SlotEditor({ slot, editable, onSave, onSaved, onRelease, checkPlate, extra, areaName, blockOnConflict }: Props) {
  const toast = useToast()
  const [draft, setDraft] = useState<Draft>({})
  const [saving, setSaving] = useState(false)
  const [releasing, setReleasing] = useState(false)
  const [conflicts, setConflicts] = useState<Conflict[]>([])
  const fields = TEXT_FIELDS[slot.category]
  const can = (f: string) => editable.includes(f)
  const value = (f: TextField | DayField) => (f in draft ? draft[f] : slot[f]) ?? ''
  const dirty = Object.keys(draft).length > 0
  const hasData = editable.some(f => slot[f as TextField | DayField] != null && !(f === 'cargo' && slot.is_sorteo))
  const canRelease = Boolean(onRelease) && editable.length > 0 && hasData
  const blocked = Boolean(blockOnConflict) && draft.placa != null && conflicts.length > 0

  useEffect(() => { setDraft({}) }, [slot.updated_at])

  // Advertencia de placa duplicada mientras se escribe (debounce)
  const placaDraft = draft.placa
  const checkRef = useRef(checkPlate)
  checkRef.current = checkPlate
  useEffect(() => {
    const check = checkRef.current
    if (!check || placaDraft == null) return
    if (!placaDraft.trim()) { setConflicts([]); return }
    const t = setTimeout(() => { check(placaDraft).then(setConflicts).catch(() => {}) }, 400)
    return () => clearTimeout(t)
  }, [placaDraft])

  const set = (f: TextField | DayField, v: string | null) => setDraft(d => {
    const orig = slot[f] ?? ''
    const next = { ...d }
    if ((v ?? '') === orig) delete next[f]
    else next[f] = v
    return next
  })

  async function save() {
    setSaving(true)
    try {
      const patch: SlotPatch = {}
      for (const [k, v] of Object.entries(draft)) (patch as Record<string, string | null>)[k] = v === '' ? null : v
      const res = await onSave(patch)
      setConflicts(res.conflicts)
      onSaved?.(res.slot)
      setDraft({})
      if (res.conflicts.length) toast('warn', `Guardado, pero la placa ${res.conflicts[0].plate} ya está en ${res.conflicts[0].ref}`)
      else toast('ok', `${slotLabel(slot)} guardado`)
    } catch (e) {
      toast('error', e instanceof ApiError ? e.message : 'Error al guardar')
    } finally { setSaving(false) }
  }

  async function release() {
    if (!onRelease) return
    if (!confirm(`¿Liberar ${slotLabel(slot)}? Se borrarán los datos del funcionario y del vehículo; la plaza quedará vacante este mes.`)) return
    setReleasing(true)
    try {
      const res = await onRelease()
      onSaved?.(res.slot); setDraft({}); setConflicts([])
      toast('ok', `${slotLabel(slot)} liberado`)
    } catch (e) {
      toast('error', e instanceof ApiError ? e.message : 'No se pudo liberar el cupo')
    } finally { setReleasing(false) }
  }

  const placaPreview = useMemo(() => {
    const p = draft.placa
    if (!p) return null
    const n = previewPlate(p)
    return n !== p ? n : null
  }, [draft.placa])

  return (
    <div className={cx('rounded-xl bg-white p-4 ring-1 transition', dirty ? 'ring-2 ring-tic shadow-md' : 'ring-slate-200',
      slot.is_sorteo && 'border-l-4 border-l-sorteo')}>
      {/* Cabecera: datos bloqueados */}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-lg bg-gov px-2.5 py-1 text-sm font-semibold text-white">
          <Lock className="size-3.5 opacity-60" />{slotLabel(slot)}
        </span>
        {slot.is_sorteo && <Badge tone="green"><Trophy className="size-3" />SORTEO</Badge>}
        {slot.is_fixed && <Badge tone="amber"><Lock className="size-3" />Plaza fija</Badge>}
        {areaName !== undefined && <Badge tone={areaName ? 'indigo' : 'red'}>{areaName ?? 'Sin macro-área'}</Badge>}
        {slot.area_label && !fields.some(f => f.key === 'area_label') && <span className="truncate text-xs text-gris" title="Texto original del Excel">{slot.area_label}</span>}
        <span className="ml-auto text-[11px] text-slate-400">{excelRef(slot)}</span>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[repeat(auto-fit,minmax(10rem,1fr))]">
        {fields.map(f => (
          <label key={f.key} className={cx('block', f.key === 'observaciones' && 'sm:col-span-2 lg:col-span-1')}>
            <span className="mb-1 flex items-center gap-1 text-xs font-medium text-gris">
              {f.label}{!can(f.key) && <Lock className="size-3" />}
            </span>
            {f.key === 'placa' ? (
              <textarea
                rows={Math.min(3, Math.max(1, String(value('placa')).split('\n').length))}
                className={cx(inputCls, 'resize-y font-mono uppercase')}
                value={value('placa')}
                disabled={!can('placa')}
                onChange={e => set('placa', e.target.value)}
                placeholder={can('placa') ? 'ABC123, XYZ789' : ''}
                title="Una o varias placas: separe con coma o con Enter"
              />
            ) : (
              <input
                className={inputCls}
                value={value(f.key)}
                disabled={!can(f.key)}
                onChange={e => set(f.key, e.target.value)}
                placeholder={can(f.key) ? '—' : ''}
              />
            )}
            {f.key === 'placa' && placaPreview && <span className="mt-1 block text-xs text-gris">Se guardará como <b className="font-mono">{placaPreview}</b></span>}
          </label>
        ))}
      </div>

      {slot.category === 'PATINETA' && (
        <div className="mt-3">
          <span className="mb-1 block text-xs font-medium text-gris">Disponibilidad según teletrabajo</span>
          <div className="grid grid-cols-5 gap-2">
            {DAYS.map(d => {
              const v = String(value(d.key))
              return (
                <div key={d.key} className="text-center">
                  <div className="mb-1 text-[11px] font-medium text-gris">{d.label}</div>
                  <div className="inline-flex overflow-hidden rounded-lg ring-1 ring-slate-300">
                    {(['1', 'DISP'] as const).map(opt => (
                      <button key={opt} type="button" disabled={!can(d.key)} onClick={() => set(d.key, opt)}
                        title={opt === '1' ? 'Asiste (ocupado)' : 'Disponible por teletrabajo'}
                        className={cx('px-2 py-1 text-xs font-semibold transition disabled:cursor-not-allowed',
                          v === opt ? (opt === '1' ? 'bg-slate-800 text-white' : 'bg-emerald-500 text-white') : 'bg-white text-gris hover:bg-slate-50')}>
                        {opt}
                      </button>
                    ))}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {conflicts.length > 0 && (
        <div role="alert" className={cx('mt-3 flex gap-2 rounded-lg p-2.5 text-sm ring-1',
          blocked ? 'bg-red-50 text-red-800 ring-red-200' : 'bg-amber-50 text-amber-900 ring-amber-200')}>
          <TriangleAlert className="mt-0.5 size-4 shrink-0" />
          <div>
            {conflicts.map(c => <div key={c.slot_id}>La placa <b className="font-mono">{c.plate}</b> ya está registrada en {c.ref}{c.area ? ` (${c.area})` : ''}.</div>)}
            {blocked && <div className="mt-1 font-semibold">No se puede guardar una placa que ya figura en otra plaza este mes.</div>}
          </div>
        </div>
      )}

      {(extra || dirty || canRelease) && (
        <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-3">
          {extra}
          <div className="ml-auto flex flex-wrap gap-2">
            {canRelease && !dirty && (
              <Button variant="danger" loading={releasing} onClick={release} title="El funcionario salió: dejar la plaza vacante">
                <Eraser className="size-4" />Limpiar / Liberar cupo
              </Button>
            )}
            {dirty && (<>
              <Button variant="ghost" onClick={() => { setDraft({}); setConflicts([]) }}><Undo2 className="size-4" />Descartar</Button>
              <Button loading={saving} disabled={blocked} onClick={save}><Save className="size-4" />Guardar</Button>
            </>)}
          </div>
        </div>
      )}
    </div>
  )
}
