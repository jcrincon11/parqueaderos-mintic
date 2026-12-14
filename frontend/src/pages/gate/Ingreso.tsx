import { Bike, Car, LogOut, Motorbike, Ticket as TicketIcon, Zap, type LucideIcon } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, gateApi, type GateCatalog, type GateCategory, type Ticket, type TipoPersona } from '../../api'
import { BrandHeader, InstitutionalShell } from '../../components/brand'
import { Button, Card, SlowServerNotice, Spinner, cx, inputCls } from '../../components/ui'
import { previewPlate } from '../../lib'
import { fmtBogota, GATE_CATEGORY_LABEL, isVisibleCategory, LAST_TICKET_KEY, lastTicketToday, needsPlate, todayBogota } from '../../ticket'


const ALL_TYPES: { key: Exclude<GateCategory, 'OFICIAL'>; label: string; icon: LucideIcon }[] = [
  { key: 'CARRO', label: 'Carro', icon: Car },
  { key: 'MOTO', label: 'Moto', icon: Motorbike },
  { key: 'BICICLETA', label: 'Bicicleta', icon: Bike },
  { key: 'PATINETA', label: 'Patineta', icon: Zap },
]
// Categorías archivadas durante el piloto: ver PILOT_CATEGORIES en ticket.ts.
const TYPES = ALL_TYPES.filter(t => isVisibleCategory(t.key))
const PERSONAS: { key: TipoPersona; label: string }[] = [
  { key: 'FUNCIONARIO', label: 'Funcionario' }, { key: 'CONTRATISTA', label: 'Contratista' }, { key: 'VISITANTE', label: 'Visitante' },
]

export default function Ingreso() {
  const navigate = useNavigate()
  const [catalog, setCatalog] = useState<GateCatalog | null>(null)
  const [loadError, setLoadError] = useState('')
  const [category, setCategory] = useState<Exclude<GateCategory, 'OFICIAL'> | null>(TYPES.length === 1 ? TYPES[0].key : null)
  const [plaza, setPlaza] = useState('')
  const [placa, setPlaca] = useState('')
  const [nombre, setNombre] = useState('')
  const [dependencia, setDependencia] = useState('')
  const [documento, setDocumento] = useState('')
  const [tipo, setTipo] = useState<TipoPersona | null>(null)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const last = lastTicketToday()
  // Si este celular tiene un ingreso confirmado de hoy, lo primero es ofrecer registrar la salida
  const [inside, setInside] = useState<Ticket | null>(null)
  const [exiting, setExiting] = useState(false)
  const [exitError, setExitError] = useState('')

  useEffect(() => {
    gateApi.catalog().then(setCatalog).catch(() => setLoadError('No se pudo cargar el formulario. Revise su conexión e intente de nuevo.'))
    if (last) gateApi.ticket(last).then(t => { if (t.status === 'DENTRO') setInside(t) }).catch(() => {})
  }, [last])

  async function registerExit() {
    if (!inside) return
    setExitError(''); setExiting(true)
    try {
      await gateApi.exit(inside.ticket_code)
      navigate(`/ingreso/ticket/${inside.ticket_code}`)
    } catch (err) {
      setExitError(err instanceof ApiError ? err.message : 'No se pudo registrar la salida. Intente de nuevo.')
    } finally { setExiting(false) }
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    if (!category) return setError('Seleccione el tipo de vehículo.')
    if (!plaza) return setError('Seleccione la plaza que le asignó el celador.')
    if (!tipo) return setError('Indique si es funcionario, contratista o visitante.')
    setSending(true)
    try {
      const t = await gateApi.createEntry({
        category, plaza: Number(plaza), placa: needsPlate(category) ? placa : null, nombre,
        dependencia: dependencia || null, documento: documento || null, tipo_persona: tipo,
      })
      localStorage.setItem(LAST_TICKET_KEY, JSON.stringify({ code: t.ticket_code, day: todayBogota() }))
      navigate(`/ingreso/ticket/${t.ticket_code}`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo enviar el registro. Intente de nuevo.')
    } finally { setSending(false) }
  }

  const header = <BrandHeader subtitle="Ingreso al parqueadero" />
  if (loadError) return <InstitutionalShell header={header}><p className="mx-auto max-w-lg p-6 text-sm font-semibold text-red-700">{loadError}</p></InstitutionalShell>
  if (!catalog) return <InstitutionalShell header={header}><Spinner slowNotice /></InstitutionalShell>

  const plazas = category ? catalog.categories[category] ?? [] : []
  return (
    <InstitutionalShell header={header}>
      <main className="mx-auto max-w-lg px-4 py-6">
        <h1 className="text-2xl font-extrabold text-gov">Registre su ingreso</h1>
        <p className="mt-1 text-sm text-gris">Diligencie sus datos con la plaza que le asignó el celador. Cuando él confirme, podrá descargar su ticket.</p>
        {inside && (
          <Card className="mt-4 border-l-8 border-tic p-4">
            <h2 className="flex items-center gap-2 text-lg font-extrabold text-gov"><LogOut className="size-6 text-tic-700" aria-hidden /> ¿Va saliendo?</h2>
            <p className="mt-1 text-sm text-gris">
              Tiene un ingreso de hoy: {GATE_CATEGORY_LABEL[inside.category]}{inside.plaza != null && `, plaza ${inside.plaza}`}, desde las {fmtBogota(inside.entry_at, false)}.
            </p>
            {exitError && <p role="alert" className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm font-semibold text-red-700 ring-1 ring-red-200">{exitError}</p>}
            <Button onClick={registerExit} loading={exiting} className="mt-3 w-full py-3 text-base"><LogOut className="size-5" /> Registrar mi salida</Button>
            <SlowServerNotice active={exiting} />
          </Card>
        )}
        {last && !inside && (
          <Link to={`/ingreso/ticket/${last}`} className="mt-4 flex items-center gap-2 rounded-lg bg-tic-50 px-3 py-2 text-sm font-bold text-tic-700 ring-1 ring-tic/60">
            <TicketIcon className="size-4" /> Ver mi último ticket de hoy
          </Link>
        )}
        {inside && <h2 className="mt-6 text-base font-bold text-gov">¿Va a ingresar otro vehículo? Diligencie el formulario</h2>}
        <Card className="mt-4 p-4">
          <form onSubmit={submit} className="space-y-5">
            <fieldset>
              <legend className="mb-2 text-sm font-bold text-gov">Tipo de vehículo</legend>
              <div className="grid grid-cols-2 gap-2">
                {TYPES.map(t => (
                  <button type="button" key={t.key} aria-pressed={category === t.key}
                    onClick={() => { setCategory(t.key); setPlaza('') }}
                    className={cx('flex items-center gap-2 rounded-lg px-3 py-3 text-base font-bold ring-1 transition',
                      category === t.key ? 'bg-gov text-white ring-gov' : 'bg-white text-gov ring-slate-300 hover:bg-slate-50')}>
                    <t.icon className="size-5" />{t.label}
                  </button>
                ))}
              </div>
            </fieldset>

            {category && (
              <label className="block">
                <span className="mb-1 block text-sm font-bold text-gov">Plaza asignada por el celador</span>
                <select required value={plaza} onChange={e => setPlaza(e.target.value)} className={cx(inputCls, 'py-2.5 text-base')}>
                  <option value="">Seleccione la plaza…</option>
                  {plazas.map(n => <option key={n} value={n}>Plaza {n}</option>)}
                </select>
              </label>
            )}

            {category && needsPlate(category) && (
              <label className="block">
                <span className="mb-1 block text-sm font-bold text-gov">Placa</span>
                <input required value={placa} onChange={e => setPlaca(e.target.value)} onBlur={() => setPlaca(previewPlate(placa))}
                  autoCapitalize="characters" maxLength={20} placeholder="ABC123" className={cx(inputCls, 'py-2.5 text-base uppercase')} />
              </label>
            )}

            <label className="block">
              <span className="mb-1 block text-sm font-bold text-gov">Nombre completo</span>
              <input required value={nombre} onChange={e => setNombre(e.target.value)} maxLength={120} autoComplete="name"
                className={cx(inputCls, 'py-2.5 text-base')} />
            </label>

            <label className="block">
              <span className="mb-1 block text-sm font-bold text-gov">Dependencia</span>
              <input required value={dependencia} onChange={e => setDependencia(e.target.value)} maxLength={120} className={cx(inputCls, 'py-2.5 text-base')} />
            </label>

            <fieldset>
              <legend className="mb-2 text-sm font-bold text-gov">Usted es</legend>
              <div className="grid grid-cols-3 gap-2">
                {PERSONAS.map(p => (
                  <button type="button" key={p.key} aria-pressed={tipo === p.key} onClick={() => setTipo(p.key)}
                    className={cx('rounded-lg px-2 py-2.5 text-sm font-bold ring-1 transition',
                      tipo === p.key ? 'bg-gov text-white ring-gov' : 'bg-white text-gov ring-slate-300 hover:bg-slate-50')}>
                    {p.label}
                  </button>
                ))}
              </div>
            </fieldset>

            <label className="block">
              <span className="mb-1 block text-sm font-bold text-gov">Cédula</span>
              <input required value={documento} onChange={e => setDocumento(e.target.value.replace(/\D/g, ''))} inputMode="numeric" maxLength={20}
                className={cx(inputCls, 'py-2.5 text-base')} />
            </label>

            {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm font-semibold text-red-700 ring-1 ring-red-200">{error}</p>}
            <Button type="submit" loading={sending} className="w-full py-3 text-base">Enviar registro</Button>
            <SlowServerNotice active={sending} />
          </form>
        </Card>
      </main>
    </InstitutionalShell>
  )
}
