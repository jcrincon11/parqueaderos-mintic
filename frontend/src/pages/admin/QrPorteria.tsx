import { Printer } from 'lucide-react'
import QRCode from 'qrcode'
import { useEffect, useState } from 'react'
import { TicMark } from '../../components/brand'
import { Button } from '../../components/ui'

/** Cartel imprimible con el QR fijo del formulario de ingreso (/ingreso). */
export default function QrPorteria() {
  const url = `${window.location.origin}/ingreso`
  const [svg, setSvg] = useState('')
  useEffect(() => {
    QRCode.toString(url, { type: 'svg', margin: 1, errorCorrectionLevel: 'M', color: { dark: '#002552', light: '#FFFFFF' } })
      .then(setSvg).catch(() => setSvg(''))
  }, [url])

  return (
    <div>
      <style>{`@media print {
        body * { visibility: hidden !important; }
        #qr-cartel, #qr-cartel * { visibility: visible !important; }
        #qr-cartel { position: fixed; inset: 0; margin: 0; box-shadow: none; border: 0; }
        @page { size: letter; margin: 1.5cm; }
      }`}</style>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 print:hidden">
        <div>
          <h1 className="text-2xl font-extrabold text-gov">QR de portería</h1>
          <p className="text-sm text-gris">Imprima este cartel y péguelo en la entrada del parqueadero.</p>
        </div>
        <Button onClick={() => window.print()}><Printer className="size-4" /> Imprimir</Button>
      </div>
      <div id="qr-cartel" className="mx-auto flex max-w-xl flex-col items-center rounded-2xl bg-white p-8 text-center ring-1 ring-slate-200 shadow-sm">
        <div className="mb-4 flex w-full items-center justify-center gap-4 rounded-xl bg-gov px-6 py-4 text-white">
          <TicMark height={72} />
          <span className="h-16 w-px bg-white" aria-hidden />
          <div className="text-left leading-tight">
            <div className="text-xl font-extrabold">Parqueadero</div>
            <div className="text-sm font-semibold text-white/85">Control de ingreso</div>
          </div>
        </div>
        <h2 className="text-3xl font-black text-gov">Registre su ingreso</h2>
        <p className="mt-2 text-base text-gris">1. Pídale la plaza al celador · 2. Escanee el código · 3. Diligencie sus datos</p>
        <div className="my-6 w-72 max-w-full" role="img" aria-label={`Código QR a ${url}`} dangerouslySetInnerHTML={{ __html: svg }} />
        <p className="font-mono text-sm font-bold break-all text-gov">{url}</p>
        <div className="mt-6 h-2 w-full overflow-hidden rounded-full">
          <div className="flex h-full"><span className="w-1/2 bg-flag-yellow" /><span className="w-1/4 bg-flag-blue" /><span className="w-1/4 bg-flag-red" /></div>
        </div>
      </div>
    </div>
  )
}
