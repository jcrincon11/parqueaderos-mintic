/** Ticket de ingreso: se dibuja en el navegador (canvas) y se descarga como PNG o PDF, sin dependencias. */
import type { GateCategory, Ticket } from './api'

export const GATE_CATEGORY_LABEL: Record<GateCategory, string> = {
  CARRO: 'Carro', MOTO: 'Moto', BICICLETA: 'Bicicleta', PATINETA: 'Patineta eléctrica', OFICIAL: 'Vehículo oficial',
}

/**
 * Piloto (dic. 2026 – mar. 2027): solo bicicletas. Las demás categorías quedan archivadas,
 * no eliminadas: siguen en el backend, el catálogo y el Excel, solo se ocultan en pantalla.
 * Para reactivarlas, deje PILOT_CATEGORIES en null.
 */
export const PILOT_CATEGORIES: GateCategory[] | null = ['BICICLETA']
export const isVisibleCategory = (c: GateCategory) => !PILOT_CATEGORIES || PILOT_CATEGORIES.includes(c)

const GOV = '#002552'
const TIC = '#E8A045'
const GRIS = '#585756'
const W = 1080

/** Fecha y hora en Colombia (UTC−5), p. ej. «11/12/2026 7:42 a. m.». */
export function fmtBogota(iso: string, withDate = true): string {
  const d = new Date(iso)
  const opts: Intl.DateTimeFormatOptions = { timeZone: 'America/Bogota', hour: 'numeric', minute: '2-digit', hour12: true }
  if (withDate) Object.assign(opts, { day: '2-digit', month: '2-digit', year: 'numeric' })
  return d.toLocaleString('es-CO', opts).replace(/\s+/g, ' ')
}

export function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = reject
    img.src = src
  })
}

export async function drawTicket(t: Ticket, logo: HTMLImageElement | null): Promise<HTMLCanvasElement> {
  await document.fonts?.ready
  const rows: [string, string][] = [
    ['Nombre', t.nombre],
    ...(t.placa ? [['Placa', t.placa] as [string, string]] : []),
    ...(t.dependencia ? [['Dependencia', t.dependencia] as [string, string]] : []),
    ['Registro', fmtBogota(t.entry_at)],
    ['Confirmado por', t.entry_confirmed_by ?? '—'],
    ...(t.released_at ? [['Salida', fmtBogota(t.released_at)] as [string, string]] : []),
  ]
  const H = Math.max(1600, 860 + rows.length * 130 + 140)
  const c = document.createElement('canvas')
  c.width = W; c.height = H
  const g = c.getContext('2d')!
  const font = (weight: number, size: number) => `${weight} ${size}px "Nunito Sans", Verdana, sans-serif`
  g.fillStyle = '#FFFFFF'; g.fillRect(0, 0, W, H)
  // Franja institucional con el logotipo TIC blanco (sin otros textos de marca)
  g.fillStyle = GOV; g.fillRect(0, 0, W, 300)
  g.fillStyle = TIC; g.fillRect(0, 300, W, 14)
  // Si el logo no cargó (conexión débil) el ticket se genera igual, sin él
  const lh = 220, lw = logo ? lh * (logo.width / logo.height) : 0
  if (logo) g.drawImage(logo, 70, 40, lw, lh)
  g.fillStyle = '#FFFFFF'; g.fillRect(70 + lw + 40, 70, 3, 160)
  g.textBaseline = 'alphabetic'
  g.font = font(800, 54); g.fillText('Ticket de parqueadero', 70 + lw + 80, 145)
  g.font = font(600, 36); g.fillStyle = 'rgba(255,255,255,0.85)'; g.fillText('Control de ingreso', 70 + lw + 80, 205)

  g.fillStyle = GRIS; g.font = font(600, 36); g.fillText('Folio', 70, 400)
  g.fillStyle = GOV; g.font = font(900, 96); g.fillText(`N.º ${t.id}`, 70, 500)

  // Plaza destacada
  g.fillStyle = '#fdf4e8'; g.fillRect(70, 550, W - 140, 230)
  g.fillStyle = TIC; g.fillRect(70, 550, 12, 230)
  g.fillStyle = GRIS; g.font = font(600, 36); g.fillText(GATE_CATEGORY_LABEL[t.category], 120, 620)
  g.fillStyle = GOV; g.font = font(900, 120)
  g.fillText(t.plaza != null ? `Plaza ${t.plaza}` : 'Sin plaza', 120, 740)

  let y = 860
  for (const [k, v] of rows) {
    g.fillStyle = GRIS; g.font = font(600, 32); g.fillText(k, 70, y)
    g.fillStyle = '#1e293b'; g.font = font(700, 46)
    let text = v
    while (g.measureText(text).width > W - 140 && text.length > 4) text = text.slice(0, -2)
    g.fillText(text === v ? v : `${text}…`, 70, y + 56)
    y += 130
  }
  g.fillStyle = '#e2e8f0'; g.fillRect(70, H - 150, W - 140, 2)
  g.fillStyle = GRIS; g.font = font(400, 28)
  g.fillText('Ministerio de Tecnologías de la Información y las Comunicaciones', 70, H - 95)
  g.fillText('Presente este ticket si el personal de vigilancia lo solicita.', 70, H - 50)
  return c
}

function save(blob: Blob, filename: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

export function downloadPng(canvas: HTMLCanvasElement, filename: string) {
  canvas.toBlob(b => b && save(b, filename), 'image/png')
}

/** PDF de una página que incrusta el ticket como JPEG (/DCTDecode). */
export function downloadPdf(canvas: HTMLCanvasElement, filename: string) {
  const b64 = canvas.toDataURL('image/jpeg', 0.92).split(',')[1]
  const jpg = Uint8Array.from(atob(b64), ch => ch.charCodeAt(0))
  const pw = 360, ph = Math.round(360 * (canvas.height / canvas.width))
  const enc = new TextEncoder()
  const chunks: Uint8Array[] = []
  const offsets: number[] = []
  let len = 0
  const push = (part: string | Uint8Array) => {
    const bytes = typeof part === 'string' ? enc.encode(part) : part
    chunks.push(bytes); len += bytes.length
  }
  const obj = (n: number, body: string | Uint8Array[]) => {
    offsets[n] = len
    push(`${n} 0 obj\n`)
    if (typeof body === 'string') push(body)
    else body.forEach(push)
    push('\nendobj\n')
  }
  const content = `q ${pw} 0 0 ${ph} 0 0 cm /Im0 Do Q`
  push('%PDF-1.4\n')
  obj(1, '<< /Type /Catalog /Pages 2 0 R >>')
  obj(2, '<< /Type /Pages /Kids [3 0 R] /Count 1 >>')
  obj(3, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${pw} ${ph}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>`)
  obj(4, [enc.encode(`<< /Type /XObject /Subtype /Image /Width ${canvas.width} /Height ${canvas.height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpg.length} >>\nstream\n`), jpg, enc.encode('\nendstream')])
  obj(5, `<< /Length ${content.length} >>\nstream\n${content}\nendstream`)
  const xref = len
  push(`xref\n0 6\n0000000000 65535 f \n${offsets.slice(1).map(o => `${String(o).padStart(10, '0')} 00000 n \n`).join('')}`)
  push(`trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`)
  save(new Blob(chunks as BlobPart[], { type: 'application/pdf' }), filename)
}

export const LAST_TICKET_KEY = 'parq_last_ticket'
/** Fecha de hoy en Colombia, AAAA-MM-DD. */
export const todayBogota = () => new Date().toLocaleDateString('en-CA', { timeZone: 'America/Bogota' })
/** Último ticket guardado en este celular, solo si es de hoy (hora Colombia). */
export function lastTicketToday(): string | null {
  try {
    const v = JSON.parse(localStorage.getItem(LAST_TICKET_KEY) ?? 'null') as { code: string; day: string } | null
    return v && v.day === todayBogota() ? v.code : null
  } catch { return null }
}
export const needsPlate = (c: GateCategory) => c === 'CARRO' || c === 'MOTO' || c === 'OFICIAL'
