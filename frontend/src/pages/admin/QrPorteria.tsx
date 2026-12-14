import { Printer } from 'lucide-react'
import QRCode from 'qrcode'
import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { Button } from '../../components/ui'
import { PILOT_CATEGORIES } from '../../ticket'

/*
 * Cartel imprimible con el QR fijo del formulario de ingreso (/ingreso), tamaño carta.
 *
 * Todas las medidas del cartel van en `cqw` (1 cqw = 1 % del ancho de la hoja): la vista
 * previa en pantalla y la hoja impresa (8,5 × 11 in) son el mismo diseño a distinta escala.
 * Al imprimir se oculta la aplicación entera y solo queda una copia del cartel montada en
 * <body> (portal), así no salen páginas en blanco detrás de la hoja.
 */
const SHEET_CSS = `
.qr-sheet { container-type: inline-size; aspect-ratio: 8.5 / 11; background: white; color: var(--color-gov); }
.qr-print { display: none; }
@media print {
  @page { size: letter; margin: 0; }
  html, body { background: white !important; }
  body > *:not(.qr-print) { display: none !important; }
  .qr-print { display: block; width: 8.5in; height: 10.96in; overflow: hidden; }
  .qr-sheet { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
}`

const isBikePilot = PILOT_CATEGORIES?.length === 1 && PILOT_CATEGORIES[0] === 'BICICLETA'

const CORNERS = [
  'left-0 top-0 border-l-[0.9cqw] border-t-[0.9cqw] rounded-tl-[1.8cqw]',
  'right-0 top-0 border-r-[0.9cqw] border-t-[0.9cqw] rounded-tr-[1.8cqw]',
  'left-0 bottom-0 border-l-[0.9cqw] border-b-[0.9cqw] rounded-bl-[1.8cqw]',
  'right-0 bottom-0 border-r-[0.9cqw] border-b-[0.9cqw] rounded-br-[1.8cqw]',
]

const STEPS =['Pídale la plaza al celador', 'Escanee el código', 'Diligencie sus datos']

function Cartel({ url, svg }: { url: string; svg: string }) {
  return (
    <div className="qr-sheet">
      <div className="flex h-full flex-col p-[6cqw]">
        {/* Co-branding: logotipo TIC a color, separador de 1 px y nombre del servicio */}
        <header className="flex items-center gap-[3cqw] border-b-[0.6cqw] border-tic pb-[3cqw]">
          <img src="/logo-tic-color.svg" alt="TIC" draggable={false}
            className="block h-[13cqw] w-auto p-[0.5cqw]" style={{ aspectRatio: '55 / 100' }} />
          <span className="h-[10cqw] w-px bg-gris" aria-hidden />
          <div className="min-w-0 leading-[1.1]">
            <div className="text-[4.6cqw] font-extrabold">{isBikePilot ? 'Parqueadero de bicicletas' : 'Parqueadero'}</div>
            <div className="mt-[0.6cqw] text-[2.6cqw] font-semibold text-gris">Control de ingreso</div>
          </div>
        </header>

        <h2 className="mt-[5cqw] text-center text-[8.4cqw] leading-none font-black">Registre su ingreso</h2>

        {/* El QR dentro de un visor con esquinas en ocre */}
        <div className="relative mx-auto mt-[4.5cqw] w-[56cqw] p-[1.6cqw]">
          {CORNERS.map((pos) => (
            <span key={pos} aria-hidden className={`absolute size-[9cqw] border-tic ${pos}`} />
          ))}
          <div className="aspect-square w-full [&>svg]:block [&>svg]:size-full" role="img"
            aria-label={`Código QR a ${url}`} dangerouslySetInnerHTML={{ __html: svg }} />
        </div>

        <p className="mt-[3cqw] text-center text-[2.2cqw] text-gris">¿No puede escanear? Escriba en el navegador:</p>
        <p className="mt-[0.6cqw] text-center text-[3cqw] font-extrabold break-all">{url.replace(/^https?:\/\//, '')}</p>

        <ol className="mt-auto grid grid-cols-3 gap-[3cqw] pt-[4cqw]">
          {STEPS.map((step, i) => (
            <li key={step} className="flex items-center gap-[1.8cqw]">
              <span className="grid size-[7cqw] shrink-0 place-items-center rounded-full bg-gov text-[3.6cqw] font-black text-white ring-[0.6cqw] ring-tic">
                {i + 1}
              </span>
              <span className="text-[2.5cqw] leading-tight font-bold">{step}</span>
            </li>
          ))}
        </ol>

        <footer className="mt-[4.5cqw]">
          <p className="text-center text-[1.8cqw] font-semibold text-gris">
            Ministerio de Tecnologías de la Información y las Comunicaciones
          </p>
          <div className="mt-[1.4cqw] flex h-[1.4cqw]" aria-hidden>
            <span className="w-1/2 bg-flag-yellow" /><span className="w-1/4 bg-flag-blue" /><span className="w-1/4 bg-flag-red" />
          </div>
        </footer>
      </div>
    </div>
  )
}

export default function QrPorteria() {
  const url = `${window.location.origin}/ingreso`
  const [svg, setSvg] = useState('')
  useEffect(() => {
    const gov = getComputedStyle(document.documentElement).getPropertyValue('--color-gov').trim() || '#002552'
    QRCode.toString(url, { type: 'svg', margin: 2, errorCorrectionLevel: 'M', color: { dark: gov, light: '#FFFFFF' } })
      .then(setSvg).catch(() => setSvg(''))
  }, [url])

  return (
    <div>
      <style>{SHEET_CSS}</style>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-extrabold text-gov">QR de portería</h1>
          <p className="text-sm text-gris">Imprima este cartel en hoja carta y péguelo en la entrada del parqueadero.</p>
        </div>
        <Button onClick={() => window.print()}><Printer className="size-4" /> Imprimir</Button>
      </div>
      <div className="mx-auto max-w-[560px] shadow-lg ring-1 ring-slate-200">
        <Cartel url={url} svg={svg} />
      </div>
      {createPortal(<div className="qr-print"><Cartel url={url} svg={svg} /></div>, document.body)}
    </div>
  )
}
