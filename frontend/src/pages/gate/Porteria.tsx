import { BellRing, Check, LogOut as ExitIcon, Search, UserPen, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError, gateApi, type GateCatalog, type GateCategory, type GateEntry, type TipoPersona } from '../../api'
import { Badge, Button, Card, Empty, Modal, Spinner, cx, inputCls, useToast } from '../../components/ui'
import { previewPlate } from '../../lib'
import { fmtBogota, GATE_CATEGORY_LABEL, isVisibleCategory, needsPlate, todayBogota } from '../../ticket'
import GateShell from './GateShell'

const NAME_KEY = 'parq_porteria_nombre'
const POLL_MS = 10000
type Tab = 'pendientes' | 'dentro' | 'registrar'

export default function Porteria() {
  return <GateShell perm="gate" subtitle="Portería"><PorteriaBody /></GateShell>
}

function PorteriaBody() {
  const toast = useToast()
  const [by, setBy] = useState(() => localStorage.getItem(NAME_KEY) ?? '')
  const [askName, setAskName] = useState(!localStorage.getItem(NAME_KEY))
  const [tab, setTab] = useState<Tab>('pendientes')
  const [pending, setPending] = useState<GateEntry[] | null>(null)
  const [inside, setInside] = useState<GateEntry[] | null>(null)
  const [busy, setBusy] = useState<number | null>(null)
  const lastCount = useRef(0)

  const refresh = useCallback(async () => {
    try {
      const [p, i] = await Promise.all([gateApi.pending(), gateApi.inside()])
      if (p.length > lastCount.current) navigator.vibrate?.([200, 100, 200])
      lastCount.current = p.length
      setPending(p); setInside(i)
    } catch { /* se reintenta en el siguiente ciclo */ }
  }, [])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, POLL_MS)
    return () => clearInterval(id)
  }, [refresh])

  async function act(e: GateEntry, kind: 'confirm' | 'reject' | 'release') {
    if (!by) { setAskName(true); return }
    setBusy(e.id)
    try {
      await gateApi[kind](e.id, by)
      toast('ok', kind === 'confirm' ? `Ingreso confirmado: plaza ${e.plaza ?? '—'}` : kind === 'reject' ? 'Registro rechazado' : `Plaza ${e.plaza ?? ''} liberada`)
      await refresh()
    } catch (err) {
      toast('error', err instanceof ApiError ? err.message : 'No se pudo completar la acción')
      await refresh()
    } finally { setBusy(null) }
  }

  const count = pending?.length ?? 0
  return (
    <main className="mx-auto max-w-3xl px-3 py-4">
      <div className={cx('sticky top-[84px] z-20 mb-3 flex items-center gap-2 rounded-xl px-3 py-2.5 text-sm font-extrabold shadow-sm',
        count > 0 ? 'bg-flag-red text-white' : 'bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200')} role="status" aria-live="polite">
        <BellRing className={cx('size-5', count > 0 && 'animate-bounce')} />
        {count > 0 ? `${count} ${count === 1 ? 'ingreso pendiente' : 'ingresos pendientes'} por confirmar` : 'Sin ingresos pendientes'}
      </div>

      <div className="mb-3 flex items-center justify-between gap-2 text-sm">
        <span className="text-gris">Confirma: <b className="text-gov">{by || '—'}</b></span>
        <button onClick={() => setAskName(true)} className="flex items-center gap-1 font-bold text-gov hover:underline"><UserPen className="size-4" /> Cambiar</button>
      </div>

      <div role="tablist" className="mb-4 grid grid-cols-3 gap-1 rounded-xl bg-slate-100 p-1">
        {([['pendientes', `Pendientes (${count})`], ['dentro', `Dentro (${inside?.length ?? 0})`], ['registrar', 'Registrar']] as [Tab, string][]).map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={cx('rounded-lg px-2 py-2 text-sm font-bold transition', tab === k ? 'bg-gov text-white shadow' : 'text-gris hover:text-gov')}>{label}</button>
        ))}
      </div>

      {tab === 'pendientes' && (pending === null ? <Spinner slowNotice /> : pending.length === 0
        ? <Empty>No hay ingresos por confirmar.</Empty>
        : <div className="space-y-3">{pending.map(e => (
            <EntryCard key={e.id} e={e}>
              <Button onClick={() => act(e, 'confirm')} loading={busy === e.id} className="flex-1 py-2.5"><Check className="size-4" /> Confirmar</Button>
              <Button variant="danger" onClick={() => act(e, 'reject')} disabled={busy === e.id} className="py-2.5"><X className="size-4" /> Rechazar</Button>
            </EntryCard>))}
          </div>)}

      {tab === 'dentro' && <InsideList inside={inside} busy={busy} onRelease={e => act(e, 'release')} />}
      {tab === 'registrar' && <DirectEntry by={by} onNeedName={() => setAskName(true)} onDone={() => { refresh(); setTab('dentro') }} />}

      <NameModal open={askName} initial={by} onSave={n => { localStorage.setItem(NAME_KEY, n); setBy(n); setAskName(false) }}
        onClose={() => by && setAskName(false)} />
    </main>
  )
}

function EntryCard({ e, children }: { e: GateEntry; children?: React.ReactNode }) {
  const old = e.work_date !== todayBogota()
  return (
    <Card className="p-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-xs font-bold uppercase text-gris">{GATE_CATEGORY_LABEL[e.category]} · N.º {e.id}</div>
          <div className="text-lg font-extrabold text-gov">{e.plaza != null ? `Plaza ${e.plaza}` : 'Sin plaza'}{e.placa && <span className="ml-2 font-mono text-base">{e.placa}</span>}</div>
          <div className="truncate text-sm font-bold text-slate-800">{e.nombre}</div>
          <div className="text-xs text-gris">{[e.dependencia, e.tipo_persona.toLowerCase(), e.conductor && `conductor: ${e.conductor}`, e.con_directivo && `${e.con_directivo.toLowerCase()} directivo`].filter(Boolean).join(' · ')}</div>
        </div>
        <div className="shrink-0 text-right text-xs text-gris">
          {old ? <Badge tone="amber">{fmtBogota(e.entry_at)}</Badge> : fmtBogota(e.entry_at, false)}
        </div>
      </div>
      {e.warnings.map(w => <p key={w} className="mt-2 rounded-md bg-amber-50 px-2 py-1 text-xs font-bold text-amber-800 ring-1 ring-amber-200">⚠ {w}</p>)}
      {e.assigned_to && <p className="mt-2 text-xs text-gris">Asignada hoy a <b>{e.assigned_to}</b> (referencia)</p>}
      {children && <div className="mt-3 flex gap-2">{children}</div>}
    </Card>
  )
}

function InsideList({ inside, busy, onRelease }: { inside: GateEntry[] | null; busy: number | null; onRelease: (e: GateEntry) => void }) {
  const [q, setQ] = useState('')
  const [confirming, setConfirming] = useState<number | null>(null)
  if (inside === null) return <Spinner slowNotice />
  const needle = q.trim().toUpperCase().replace(/[\s-]/g, '')
  const rows = inside.filter(e => !needle || [e.nombre, e.placa ?? '', String(e.plaza ?? '')].some(v => v.toUpperCase().replace(/[\s-]/g, '').includes(needle)))
  return (
    <>
      <label className="relative mb-3 block">
        <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-gris" />
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar por placa, nombre o plaza" className={cx(inputCls, 'py-2 pl-8 text-base')} />
      </label>
      {rows.length === 0 ? <Empty>No hay vehículos dentro{q && ' con esa búsqueda'}.</Empty> : (
        <div className="space-y-2">{rows.map(e => (
          <EntryCard key={e.id} e={e}>
            {confirming === e.id ? <>
              <Button variant="danger" onClick={() => { onRelease(e); setConfirming(null) }} loading={busy === e.id} className="flex-1">Sí, liberar plaza</Button>
              <Button variant="secondary" onClick={() => setConfirming(null)}>Cancelar</Button>
            </> : <Button variant="secondary" onClick={() => setConfirming(e.id)} className="flex-1"><ExitIcon className="size-4" /> Liberar plaza</Button>}
          </EntryCard>))}
        </div>
      )}
    </>
  )
}

// Durante el piloto solo las categorías de PILOT_CATEGORIES (ticket.ts); las demás quedan archivadas.
const DIRECT_TYPES = (['CARRO', 'MOTO', 'BICICLETA', 'PATINETA', 'OFICIAL'] as GateCategory[]).filter(isVisibleCategory)
const PERSONAS: TipoPersona[] = ['FUNCIONARIO', 'CONTRATISTA', 'VISITANTE']
const CON_DIRECTIVO = ['CON', 'SIN', 'UNP', 'PARTICULAR']

function DirectEntry({ by, onNeedName, onDone }: { by: string; onNeedName: () => void; onDone: () => void }) {
  const toast = useToast()
  const [catalog, setCatalog] = useState<GateCatalog | null>(null)
  const [f, setF] = useState({ category: DIRECT_TYPES[0], plaza: '', placa: '', nombre: '', dependencia: '',
    tipo_persona: 'FUNCIONARIO' as TipoPersona, conductor: '', con_directivo: 'CON' })
  const [sending, setSending] = useState(false)
  const set = (k: keyof typeof f, v: string) => setF(x => ({ ...x, [k]: v }))
  useEffect(() => { gateApi.catalog().then(setCatalog).catch(() => {}) }, [])
  const oficial = f.category === 'OFICIAL'

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!by) return onNeedName()
    setSending(true)
    try {
      await gateApi.directEntry({
        category: f.category, plaza: f.plaza ? Number(f.plaza) : null, placa: needsPlate(f.category) ? f.placa : null,
        nombre: f.nombre, dependencia: f.dependencia || null, tipo_persona: f.tipo_persona,
        conductor: oficial ? f.conductor : null, con_directivo: oficial ? f.con_directivo : null, confirmed_by: by,
      })
      toast('ok', 'Ingreso registrado')
      onDone()
    } catch (err) {
      toast('error', err instanceof ApiError ? err.message : 'No se pudo registrar')
    } finally { setSending(false) }
  }

  const field = 'mb-1 block text-sm font-bold text-gov'
  return (
    <Card className="p-4">
      <form onSubmit={submit} className="space-y-4">
        <p className="text-sm text-gris">Para quien no tiene celular{DIRECT_TYPES.includes('OFICIAL') && ' o para vehículos oficiales'}. Queda confirmado de una vez.</p>
        <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-5">
          {DIRECT_TYPES.map(c => (
            <button type="button" key={c} aria-pressed={f.category === c} onClick={() => setF(x => ({ ...x, category: c, plaza: '' }))}
              className={cx('rounded-lg px-2 py-2 text-xs font-bold ring-1', f.category === c ? 'bg-gov text-white ring-gov' : 'bg-white text-gov ring-slate-300')}>
              {GATE_CATEGORY_LABEL[c]}
            </button>
          ))}
        </div>
        {!oficial && (
          <label className="block"><span className={field}>Plaza</span>
            <select required value={f.plaza} onChange={e => set('plaza', e.target.value)} className={cx(inputCls, 'py-2 text-base')}>
              <option value="">Seleccione…</option>
              {(catalog?.categories[f.category] ?? []).map(n => <option key={n} value={n}>Plaza {n}</option>)}
            </select>
          </label>
        )}
        {needsPlate(f.category) && (
          <label className="block"><span className={field}>Placa</span>
            <input required value={f.placa} onChange={e => set('placa', e.target.value)} onBlur={() => set('placa', previewPlate(f.placa))}
              className={cx(inputCls, 'py-2 text-base uppercase')} /></label>
        )}
        <label className="block"><span className={field}>{oficial ? 'Directivo / pasajero' : 'Nombre'}</span>
          <input required value={f.nombre} onChange={e => set('nombre', e.target.value)} maxLength={120} className={cx(inputCls, 'py-2 text-base')} /></label>
        {oficial && <>
          <label className="block"><span className={field}>Conductor</span>
            <input required value={f.conductor} onChange={e => set('conductor', e.target.value)} maxLength={120} className={cx(inputCls, 'py-2 text-base')} /></label>
          <label className="block"><span className={field}>Ingresa con directivo</span>
            <select value={f.con_directivo} onChange={e => set('con_directivo', e.target.value)} className={cx(inputCls, 'py-2 text-base')}>
              {CON_DIRECTIVO.map(c => <option key={c}>{c}</option>)}
            </select></label>
        </>}
        <label className="block"><span className={field}>Dependencia <span className="font-normal text-gris">(opcional)</span></span>
          <input value={f.dependencia} onChange={e => set('dependencia', e.target.value)} maxLength={120} className={cx(inputCls, 'py-2 text-base')} /></label>
        <label className="block"><span className={field}>Tipo de persona</span>
          <select value={f.tipo_persona} onChange={e => set('tipo_persona', e.target.value)} className={cx(inputCls, 'py-2 text-base')}>
            {PERSONAS.map(p => <option key={p} value={p}>{p.charAt(0) + p.slice(1).toLowerCase()}</option>)}
          </select></label>
        <Button type="submit" loading={sending} className="w-full py-3 text-base">Registrar ingreso</Button>
      </form>
    </Card>
  )
}

function NameModal({ open, initial, onSave, onClose }: { open: boolean; initial: string; onSave: (n: string) => void; onClose: () => void }) {
  return (
    <Modal open={open} onClose={onClose} size="md" title="¿Quién confirma?" subtitle="Su nombre queda en cada ingreso que confirme. Se recuerda en este celular.">
      {open && <NameForm initial={initial} onSave={onSave} />}
    </Modal>
  )
}

function NameForm({ initial, onSave }: { initial: string; onSave: (n: string) => void }) {
  const [name, setName] = useState(initial)
  return (
      <form onSubmit={e => { e.preventDefault(); if (name.trim()) onSave(name.trim()) }} className="space-y-3">
        <input autoFocus required value={name} onChange={e => setName(e.target.value)} maxLength={80} placeholder="Nombre del celador"
          className={cx(inputCls, 'py-2.5 text-base')} />
        <Button type="submit" className="w-full py-2.5">Guardar</Button>
      </form>
  )
}
