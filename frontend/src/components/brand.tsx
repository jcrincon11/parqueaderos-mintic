import type { ReactNode } from 'react'
import { cx } from './ui'

/** Logotipo GOV.CO (marca de texto). */
export function GovCoMark({ className }: { className?: string }) {
  return (
    <a href="https://www.gov.co" target="_blank" rel="noreferrer" aria-label="Portal del Estado colombiano GOV.CO"
      className={cx('inline-flex items-center gap-1.5 font-extrabold tracking-wide text-white', className)}>
      <span className="grid size-5 place-items-center rounded-full bg-white text-[10px] font-black text-gov">co</span>
      GOV.CO
    </a>
  )
}

/** Franja superior GOV.CO */
export function GovBar() {
  return (
    <div className="border-b border-flag-blue bg-gov">
      <div className="mx-auto flex h-9 max-w-7xl items-center px-4 text-sm lg:px-8">
        <GovCoMark />
      </div>
    </div>
  )
}

/**
 * Identificador vertical oficial "TIC" (versión blanca sobre azul), archivo en /public.
 * Ley 2345 de 2023: solo las siglas TIC, sin "MinTIC" ni eslóganes.
 *
 * - Proporción original 55 × 100 (viewBox del archivo oficial): solo se fija la altura y
 *   el ancho se calcula con aspect-ratio, nunca se deforma.
 * - Área de reserva: margen libre alrededor del logo igual al alto de la franja de la
 *   bandera (≈ 4/100 de la altura del logo). Nada puede invadir ese espacio.
 */
const TIC_LOGO_SRC = '/logo-tic-blanco.svg'
const TIC_RATIO = 55 / 100
const TIC_RESERVE = 0.04   // fracción de la altura del logo

export function TicMark({ height = 56, className }: { height?: number; className?: string }) {
  const reserve = Math.round(height * TIC_RESERVE)
  return (
    <span className={cx('inline-block shrink-0', className)} style={{ padding: reserve }}>
      <img src={TIC_LOGO_SRC} alt="TIC" height={height} width={Math.round(height * TIC_RATIO)}
        style={{ height, width: 'auto', aspectRatio: '55 / 100' }} className="block select-none" draggable={false} />
    </span>
  )
}

/** Barra sticky institucional con co-branding. */
export function BrandHeader({ right, subtitle }: { right?: ReactNode; subtitle?: ReactNode }) {
  return (
    <header className="sticky top-0 z-30 border-b-4 border-tic bg-gov text-white shadow-md">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 lg:px-8">
        <TicMark height={56} />
        <span className="h-12 w-px shrink-0 bg-white" aria-hidden />
        <div className="min-w-0 flex-1 leading-tight">
          <div className="text-lg font-extrabold">Gestión de Parqueaderos</div>
          <div className="text-sm font-semibold text-white/80">Subdirección Administrativa{subtitle && <> · {subtitle}</>}</div>
        </div>
        {right && <div className="flex flex-wrap items-center gap-2">{right}</div>}
      </div>
    </header>
  )
}

/** Pie de página institucional (Resolución 1519). */
export function InstitutionalFooter() {
  return (
    <footer className="mt-auto bg-gov text-white">
      <div className="mx-auto grid max-w-7xl gap-6 px-4 py-8 text-sm leading-relaxed lg:grid-cols-[auto_1fr] lg:px-8">
        <TicMark height={72} />
        <div className="space-y-1.5">
          <p className="text-base font-extrabold">Ministerio de Tecnologías de la Información y las Comunicaciones</p>
          <p>Edificio Murillo Toro, Cra. 8a entre calles 12A y 12B, Bogotá D.C., Colombia - Código Postal 111711</p>
          <p>
            Conmutador: <a className="underline-offset-2 hover:underline" href="tel:+576013443460">+57 (601) 344 34 60</a>
            {' · '}Línea Gratuita: <a className="underline-offset-2 hover:underline" href="tel:018000914014">01-800-0914014</a>
            {' · '}Correo: <a className="font-semibold underline underline-offset-2" href="mailto:minticresponde@mintic.gov.co">minticresponde@mintic.gov.co</a>
          </p>
          <p>Horario de Atención: Lunes a viernes de 8:30 a.m. - 4:30 p.m. Jornada Continua</p>
        </div>
      </div>
      <div className="border-t border-white/20">
        <div className="mx-auto flex h-12 max-w-7xl items-center px-4 lg:px-8"><GovCoMark /></div>
      </div>
    </footer>
  )
}

/** Envoltura de página: GOV.CO + header sticky + contenido + footer. */
export function InstitutionalShell({ header, children }: { header?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <GovBar />
      {header ?? <BrandHeader />}
      <div className="flex-1">{children}</div>
      <InstitutionalFooter />
    </div>
  )
}
