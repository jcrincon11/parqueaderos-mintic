import { Bike, Car, type LucideIcon, Motorbike, Zap } from 'lucide-react'
import type { Category, DayField, Me, Slot } from './api'

export const CATEGORIES: { key: Category; label: string; icon: LucideIcon }[] = [
  { key: 'CARRO', label: 'Carros', icon: Car },
  { key: 'MOTO', label: 'Motos', icon: Motorbike },
  { key: 'PATINETA', label: 'Patinetas Eléctricas', icon: Zap },
  { key: 'BICICLETA', label: 'Bicicletas', icon: Bike },
]
export const categoryLabel = (c: Category) => CATEGORIES.find(x => x.key === c)!.label

export const DAYS: { key: DayField; label: string; short: string }[] = [
  { key: 'day_mon', label: 'Lunes', short: 'L' },
  { key: 'day_tue', label: 'Martes', short: 'M' },
  { key: 'day_wed', label: 'Miércoles', short: 'X' },
  { key: 'day_thu', label: 'Jueves', short: 'J' },
  { key: 'day_fri', label: 'Viernes', short: 'V' },
]

export type TextField = 'placa' | 'cargo' | 'dependencia' | 'nombre' | 'observaciones' | 'area_label'

/** Columnas de texto que muestra cada categoría (en el orden del Excel). */
export const TEXT_FIELDS: Record<Category, { key: TextField; label: string }[]> = {
  CARRO: [
    { key: 'placa', label: 'Placa' }, { key: 'area_label', label: 'Espacio' }, { key: 'cargo', label: 'Cargo' },
    { key: 'dependencia', label: 'Dependencia' }, { key: 'nombre', label: 'Nombre' },
    { key: 'observaciones', label: 'Observaciones' },
  ],
  MOTO: [
    { key: 'area_label', label: 'Despacho' }, { key: 'dependencia', label: 'Área' }, { key: 'placa', label: 'Placa' },
    { key: 'nombre', label: 'Nombre funcionario' }, { key: 'observaciones', label: 'Observaciones' },
  ],
  PATINETA: [{ key: 'nombre', label: 'Nombre' }],
  BICICLETA: [
    { key: 'area_label', label: 'Área' }, { key: 'nombre', label: 'Nombre' },
    { key: 'observaciones', label: 'Observaciones' },
  ],
}

export function slotLabel(s: Slot): string {
  if (s.slot_number == null) return `Sin N° (fila ${s.excel_row})`
  const base = s.category === 'BICICLETA' ? `Cupo ${s.slot_number}` : `Plaza ${s.slot_number}`
  return s.is_double ? `${base} - Cupo ${s.slot_index}` : base
}

/** Campos que administrador y coordinador pueden editar en una plaza. */
export const ADMIN_EDITABLE = ['area_label', 'placa', 'cargo', 'dependencia', 'nombre', 'observaciones', 'day_mon', 'day_tue', 'day_wed', 'day_thu', 'day_fri']

export const excelRef = (s: Slot) => `${s.sheet_name.trim()}!fila ${s.excel_row}`

/** Vista previa local de la normalización que hace el servidor. */
export function previewPlate(v: string): string {
  const notes = v.match(/\([^)]*\)/g) ?? []
  const body = v.toUpperCase().replace(/\([^)]*\)/g, ' ')
  const plates: string[] = []
  for (const m of body.matchAll(/\b([A-Z0-9]{2,3})[\s-]*([0-9]{2,3}[A-Z]?)\b/g)) {
    const p = m[1] + m[2]
    if (/[A-Z]/.test(p) && p.length >= 5 && !plates.includes(p)) plates.push(p)
  }
  if (!plates.length) return v.toUpperCase().replace(/[\s-]+/g, '')
  return [plates.join(', '), ...notes].join(' ')
}

export const isOccupied = (s: Slot) => Boolean(s.nombre || (s.category !== 'PATINETA' && s.placa))

export function fmtDate(iso: string) {
  return new Date(iso).toLocaleString('es-CO', { dateStyle: 'medium', timeStyle: 'short' })
}

export const MONTHS = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto',
  'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

/** Pantalla de inicio según el rol: portería y ocupación no entran al panel de asignación mensual. */
export function homeFor(user: Me): string {
  const has = (p: string) => user.permissions.includes(p as Me['permissions'][number])
  if (has('read')) return '/admin'
  if (has('gate')) return '/porteria'
  if (has('occupancy')) return '/ocupacion'
  return '/admin'
}
