import { Download, RefreshCw, Search } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { gateApi, type GateEntry, type LiveBoard, type LivePlaza, type WeekReport } from '../../api'
import { Button, Card, Empty, Modal, Spinner, cx, inputCls, useToast } from '../../components/ui'
import { fmtBogota, GATE_CATEGORY_LABEL, isVisibleCategory, todayBogota } from '../../ticket'
import GateShell from './GateShell'

const POLL_MS = 20000
// Durante el piloto solo se muestran las categorías de PILOT_CATEGORIES (ticket.ts); las demás quedan archivadas.
const ORDER = (['CARRO', 'MOTO', 'BICICLETA', 'PATINETA'] as const).filter(isVisibleCategory)
const SHOW_OFICIALES = isVisibleCategory('OFICIAL')
const LABEL: Record<string, string> = { CARRO: 'Carros', MOTO: 'Motos', BICICLETA: 'Bicicletas', PATINETA: 'Patinetas' }
const WEEKDAYS = ['Domingo', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado']

export default function Ocupacion() {
  return <GateShell perm="occupancy" subtitle="Ocupación del parqueadero"><OcupacionBody /></GateShell>
}

function OcupacionBody() {
  const [tab, setTab] = useState<'vivo' | 'semana'>('vivo')
  return (
    <main className="mx-auto max-w-7xl px-4 py-6 lg:px-8">
      <div role="tablist" className="mb-5 inline-flex gap-1 rounded-xl bg-slate-100 p-1">
        {([['vivo', 'En vivo'], ['semana', 'Reporte semanal']] as const).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={cx('rounded-lg px-4 py-2 text-sm font-bold', tab === k ? 'bg-gov text-white shadow' : 'text-gris hover:text-gov')}>{l}</button>
        ))}
      </div>
      {tab === 'vivo' ? <Live /> : <Week />}
    </main>
  )
}

function Live() {
  const [board, setBoard] = useState<LiveBoard | null>(null)
  const [failed, setFailed] = useState(false)
  const [q, setQ] = useState('')
  const [open, setOpen] = useState<{ category: string; p: LivePlaza } | null>(null)

  const load = useCallback(() => {
    gateApi.live().then(b => { setBoard(b); setFailed(false) }).catch(() => setFailed(true))
  }, [])
  useEffect(() => {
    load()
    const id = setInterval(load, POLL_MS)
    return () => clearInterval(id)
  }, [load])

  if (!board) return failed ? <Empty>No se pudo cargar el tablero. Se reintentará en unos segundos.</Empty> : <Spinner slowNotice />
  const everyone = [...ORDER.flatMap(c => (board.plazas[c] ?? []).flatMap(p => p.occupants)), ...(SHOW_OFICIALES ? board.oficiales : [])]
  const needle = q.trim().toUpperCase().replace(/[\s-]/g, '')
  const found = needle ? everyone.filter(e => [e.nombre, e.placa ?? ''].some(v => v.toUpperCase().replace(/[\s-]/g, '').includes(needle))) : []

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-extrabold text-gov">Ocupación en este momento</h1>
        <span className={cx('flex items-center gap-1.5 text-xs font-semibold', failed ? 'text-red-700' : 'text-gris')}>
          <RefreshCw className="size-3.5" /> {failed ? 'Sin conexión, mostrando la última lectura' : `Actualizado ${fmtBogota(board.as_of, false)}`}
        </span>
      </div>

      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {ORDER.map(c => board.summary.find(s => s.category === c)).filter(Boolean).map(s => (
          <Card key={s!.category} className="border-l-4 border-tic p-4">
            <div className="text-sm font-bold text-gris">{LABEL[s!.category]}</div>
            <div className="mt-1 text-3xl font-black text-gov">{s!.free}<span className="ml-1 text-base font-bold text-gris">libres</span></div>
            <div className="text-xs text-gris">{s!.occupied} ocupadas de {s!.total}</div>
          </Card>
        ))}
      </div>

      <label className="relative mb-2 block max-w-md">
        <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-gris" />
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="¿Dónde está? Buscar por nombre o placa" className={cx(inputCls, 'py-2 pl-8')} />
      </label>
      {needle && (
        <Card className="mb-6 p-3">
          {found.length === 0 ? <p className="text-sm text-gris">Nadie dentro con esa búsqueda.</p> : (
            <ul className="divide-y divide-slate-100 text-sm">{found.map(e => (
              <li key={e.id} className="py-1.5"><b className="text-gov">{e.nombre}</b> · {GATE_CATEGORY_LABEL[e.category]}{e.plaza != null && ` · plaza ${e.plaza}`}{e.placa && ` · ${e.placa}`} · desde {fmtBogota(e.entry_at, false)}</li>
            ))}</ul>
          )}
        </Card>
      )}

      <div className="mb-3 flex flex-wrap gap-3 text-xs font-semibold text-gris">
        <span className="flex items-center gap-1.5"><span className="size-3 rounded bg-emerald-100 ring-1 ring-emerald-300" /> Libre</span>
        <span className="flex items-center gap-1.5"><span className="size-3 rounded bg-gov" /> Ocupada</span>
        <span className="flex items-center gap-1.5"><span className="size-3 rounded bg-tic" /> Doble con un lugar libre</span>
      </div>
      {ORDER.map(c => (
        <section key={c} className="mb-6">
          <h2 className="mb-2 text-lg font-extrabold text-gov">{LABEL[c]}</h2>
          <div className="grid grid-cols-[repeat(auto-fill,minmax(3.25rem,1fr))] gap-1.5">
            {(board.plazas[c] ?? []).map(p => {
              const n = p.occupants.length
              const full = n >= p.capacity
              return (
                <button key={p.plaza} disabled={n === 0} onClick={() => setOpen({ category: c, p })}
                  title={n ? p.occupants.map(o => o.nombre).join(' / ') : 'Libre'}
                  className={cx('flex h-12 flex-col items-center justify-center rounded-lg text-sm font-extrabold ring-1 transition',
                    n === 0 && 'bg-emerald-50 text-emerald-800 ring-emerald-200',
                    n > 0 && full && 'bg-gov text-white ring-gov hover:bg-gov-700',
                    n > 0 && !full && 'bg-tic text-gov ring-tic')}>
                  {p.plaza}
                  {p.capacity > 1 && <span className="text-[10px] font-bold opacity-80">{n}/{p.capacity}</span>}
                </button>
              )
            })}
          </div>
        </section>
      ))}

      {SHOW_OFICIALES && <section className="mb-6">
        <h2 className="mb-2 text-lg font-extrabold text-gov">Vehículos oficiales dentro ({board.oficiales.length})</h2>
        {board.oficiales.length === 0 ? <Empty>No hay vehículos oficiales dentro.</Empty> : (
          <Card className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs text-gris"><tr><th className="px-3 py-2">Placa</th><th className="px-3 py-2">Conductor</th><th className="px-3 py-2">Directivo</th><th className="px-3 py-2">Ingreso</th></tr></thead>
              <tbody>{board.oficiales.map(e => (
                <tr key={e.id} className="border-t border-slate-100"><td className="px-3 py-2 font-mono font-bold">{e.placa}</td><td className="px-3 py-2">{e.conductor}</td>
                  <td className="px-3 py-2">{e.con_directivo} · {e.nombre}</td><td className="px-3 py-2">{fmtBogota(e.entry_at, false)}</td></tr>
              ))}</tbody>
            </table>
          </Card>
        )}
      </section>}

      <Modal open={!!open} onClose={() => setOpen(null)} size="md" title={open ? `${LABEL[open.category]} · plaza ${open.p.plaza}` : ''}>
        {open && <ul className="space-y-3">{open.p.occupants.map(o => <OccupantRow key={o.id} e={o} />)}</ul>}
      </Modal>
    </>
  )
}

function OccupantRow({ e }: { e: GateEntry }) {
  return (
    <li className="rounded-lg bg-slate-50 p-3 text-sm ring-1 ring-slate-200">
      <div className="font-extrabold text-gov">{e.nombre}</div>
      <div className="text-gris">{[e.placa, e.dependencia, e.tipo_persona.toLowerCase()].filter(Boolean).join(' · ')}</div>
      <div className="text-gris">Ingreso {fmtBogota(e.entry_at, false)} · confirmó {e.entry_confirmed_by ?? '—'}</div>
    </li>
  )
}

function mondayOf(isoDay: string): string {
  const d = new Date(`${isoDay}T12:00:00`)
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7))
  return d.toLocaleDateString('en-CA')
}

function Week() {
  const toast = useToast()
  const [start, setStart] = useState(() => mondayOf(todayBogota()))
  const [report, setReport] = useState<WeekReport | null>(null)
  const [downloading, setDownloading] = useState(false)

  useEffect(() => {
    let cancel = false
    gateApi.week(start).then(r => { if (!cancel) setReport(r) }).catch(() => toast('error', 'No se pudo cargar la semana'))
    return () => { cancel = true }
  }, [start, toast])

  async function download() {
    setDownloading(true)
    try { await gateApi.downloadWeek(start) } catch { toast('error', 'No se pudo generar el Excel') } finally { setDownloading(false) }
  }

  return (
    <>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <label className="block">
          <span className="mb-1 block text-sm font-bold text-gov">Semana (cualquier día)</span>
          <input type="date" value={start} onChange={e => e.target.value && setStart(mondayOf(e.target.value))} className={cx(inputCls, 'w-48')} />
        </label>
        <Button onClick={download} loading={downloading}><Download className="size-4" /> Descargar Excel</Button>
      </div>
      {!report ? <Spinner slowNotice /> : report.days.map(d => {
        const date = new Date(`${d.date}T12:00:00`)
        return (
          <section key={d.date} className="mb-5">
            <h2 className="mb-2 text-base font-extrabold text-gov">{WEEKDAYS[date.getDay()]} {date.toLocaleDateString('es-CO')} <span className="font-semibold text-gris">· {d.entries.length} ingresos</span></h2>
            {d.entries.length === 0 ? <p className="text-sm text-gris">Sin registros.</p> : (
              <Card className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs text-gris"><tr>
                    <th className="px-3 py-2">Tipo</th><th className="px-3 py-2">Plaza</th><th className="px-3 py-2">Placa</th><th className="px-3 py-2">Nombre</th>
                    <th className="px-3 py-2">Hora registro</th><th className="px-3 py-2">Hora salida</th><th className="px-3 py-2">Confirmó</th></tr></thead>
                  <tbody>{d.entries.map(e => (
                    <tr key={e.id} className="border-t border-slate-100">
                      <td className="px-3 py-1.5">{GATE_CATEGORY_LABEL[e.category]}</td><td className="px-3 py-1.5">{e.plaza ?? '—'}</td>
                      <td className="px-3 py-1.5 font-mono">{e.placa ?? ''}</td><td className="px-3 py-1.5 font-semibold">{e.nombre}</td>
                      <td className="px-3 py-1.5">{fmtBogota(e.entry_at, false)}</td><td className="px-3 py-1.5">{e.released_at ? fmtBogota(e.released_at, false) : ''}</td><td className="px-3 py-1.5">{e.entry_confirmed_by ?? ''}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </Card>
            )}
          </section>
        )
      })}
    </>
  )
}
