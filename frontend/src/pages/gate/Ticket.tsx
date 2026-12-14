import { CircleCheck, Clock, Download, FileText, LogOut, QrCode, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError, gateApi, type Ticket as TicketT } from '../../api'
import { BrandHeader, InstitutionalShell } from '../../components/brand'
import { Button, Card, Spinner } from '../../components/ui'
import { downloadPdf, downloadPng, drawTicket, fmtBogota, GATE_CATEGORY_LABEL, loadImage } from '../../ticket'

const POLL_MS = 5000

/** Recuadro que recuerda registrar la salida volviendo a escanear el QR. */
function ExitReminder() {
  return (
    <section aria-labelledby="salida-titulo" className="mt-5 rounded-xl border-l-8 border-tic bg-tic-50 p-4 ring-1 ring-tic/60">
      <h2 id="salida-titulo" className="flex items-center gap-2 text-lg font-extrabold text-gov">
        <LogOut className="size-6 shrink-0 text-tic-700" aria-hidden /> Al salir, registre su salida
      </h2>
      <ol className="mt-2 space-y-1.5 text-base text-slate-800">
        <li className="flex gap-2"><b className="text-gov">1.</b><span>Vuelva a escanear el <b>código QR del parqueadero</b> <QrCode className="inline size-4 align-[-2px] text-gov" aria-hidden /> con este mismo celular.</span></li>
        <li className="flex gap-2"><b className="text-gov">2.</b><span>Toque el botón <b>«Registrar mi salida»</b>.</span></li>
      </ol>
      <p className="mt-2 text-sm font-semibold text-tic-700">Así su ticket queda completo, con la hora de entrada y la de salida.</p>
    </section>
  )
}

export default function Ticket() {
  const { code = '' } = useParams()
  const [t, setT] = useState<TicketT | null>(null)
  const [notFound, setNotFound] = useState(false)
  const [offline, setOffline] = useState(false)
  const [preview, setPreview] = useState('')
  const canvas = useRef<HTMLCanvasElement | null>(null)

  // Consulta el estado; mientras esté PENDIENTE se repite cada 5 s (también sobrevive a recargas)
  useEffect(() => {
    let stop = false
    let timer: ReturnType<typeof setTimeout>
    const tick = async () => {
      try {
        const r = await gateApi.ticket(code)
        if (stop) return
        setT(r); setOffline(false)
        if (r.status === 'PENDIENTE') timer = setTimeout(tick, POLL_MS)
      } catch (err) {
        if (stop) return
        if (err instanceof ApiError && err.status === 404) { setNotFound(true); return }
        setOffline(true)
        timer = setTimeout(tick, POLL_MS)
      }
    }
    tick()
    return () => { stop = true; clearTimeout(timer) }
  }, [code])

  useEffect(() => {
    if (!t || t.status === 'PENDIENTE' || t.status === 'RECHAZADO') return
    let cancelled = false
    loadImage('/logo-tic-blanco.png').catch(() => null).then(logo => drawTicket(t, logo)).then(c => {
      if (cancelled) return
      canvas.current = c
      setPreview(c.toDataURL('image/png'))
    })
    return () => { cancelled = true }
  }, [t])

  const header = <BrandHeader subtitle="Ingreso al parqueadero" />
  if (notFound) return (
    <InstitutionalShell header={header}>
      <main className="mx-auto max-w-lg px-4 py-10 text-center">
        <h1 className="text-xl font-extrabold text-gov">Ticket no encontrado</h1>
        <Link to="/ingreso" className="mt-4 inline-block font-bold text-gov underline">Hacer un nuevo registro</Link>
      </main>
    </InstitutionalShell>
  )
  if (!t) return <InstitutionalShell header={header}><Spinner slowNotice /></InstitutionalShell>

  const filename = `ticket_parqueadero_${t.id}`
  return (
    <InstitutionalShell header={header}>
      <main className="mx-auto max-w-lg px-4 py-6">
        {offline && <p className="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-800 ring-1 ring-amber-200">Sin conexión. Reintentando…</p>}

        {t.status === 'PENDIENTE' && (
          <Card className="p-6 text-center">
            <Clock className="mx-auto size-12 animate-pulse text-tic" aria-hidden />
            <h1 className="mt-3 text-xl font-extrabold text-gov">Espere la confirmación del celador</h1>
            <p className="mt-2 text-sm text-gris">Muéstrele esta pantalla. Cuando confirme, aquí aparecerá su ticket para descargar. Puede cerrar esta página y volver luego desde el formulario.</p>
            <dl className="mt-4 grid grid-cols-2 gap-2 text-left text-sm">
              <dt className="text-gris">Folio</dt><dd className="font-bold text-gov">N.º {t.id}</dd>
              <dt className="text-gris">Vehículo</dt><dd className="font-bold text-gov">{GATE_CATEGORY_LABEL[t.category]}</dd>
              <dt className="text-gris">Plaza</dt><dd className="font-bold text-gov">{t.plaza ?? '—'}</dd>
              {t.placa && <><dt className="text-gris">Placa</dt><dd className="font-bold text-gov">{t.placa}</dd></>}
              <dt className="text-gris">Registro</dt><dd className="font-bold text-gov">{fmtBogota(t.entry_at)}</dd>
            </dl>
          </Card>
        )}
        {t.status === 'PENDIENTE' && <ExitReminder />}

        {t.status === 'RECHAZADO' && (
          <Card className="p-6 text-center">
            <TriangleAlert className="mx-auto size-12 text-flag-red" aria-hidden />
            <h1 className="mt-3 text-xl font-extrabold text-gov">El celador rechazó el registro</h1>
            <p className="mt-2 text-sm text-gris">Verifique los datos (sobre todo la plaza y la placa) y regístrese de nuevo.</p>
            <Link to="/ingreso" className="mt-4 inline-block rounded-lg bg-gov px-4 py-2.5 text-sm font-bold text-white">Registrarme de nuevo</Link>
          </Card>
        )}

        {(t.status === 'DENTRO' || t.status === 'LIBERADO') && (
          <>
            <p className="mb-3 flex items-center gap-2 text-base font-extrabold text-gov"><CircleCheck className="size-5 text-emerald-600" />
              {t.status === 'LIBERADO' && t.released_at ? `Salida registrada a las ${fmtBogota(t.released_at, false)}` : 'Ingreso confirmado'}
            </p>
            {preview ? <img src={preview} alt={`Ticket N.º ${t.id}, plaza ${t.plaza ?? ''}`} className="w-full rounded-xl shadow-md ring-1 ring-slate-200" /> : <Spinner label="Generando ticket…" />}
            <div className="mt-4 grid grid-cols-2 gap-2">
              <Button disabled={!preview} onClick={() => canvas.current && downloadPng(canvas.current, `${filename}.png`)} className="py-3"><Download className="size-4" /> Imagen</Button>
              <Button variant="secondary" disabled={!preview} onClick={() => canvas.current && downloadPdf(canvas.current, `${filename}.pdf`)} className="py-3"><FileText className="size-4" /> PDF</Button>
            </div>
            {t.status === 'DENTRO' && <ExitReminder />}
          </>
        )}
      </main>
    </InstitutionalShell>
  )
}
