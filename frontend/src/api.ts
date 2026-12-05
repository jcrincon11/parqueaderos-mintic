export type Category = 'CARRO' | 'MOTO' | 'PATINETA' | 'BICICLETA'
export type DayField = 'day_mon' | 'day_tue' | 'day_wed' | 'day_thu' | 'day_fri'

export interface MacroArea { id: number; slug: string; name: string; access_code: string; token_updated_at: string }

export interface Period {
  id: number; name: string; year: number; month: number
  is_open: boolean; is_active: boolean; bici_note: string | null; source: string; created_at: string
}

export interface Slot {
  id: number; period_id: number; macro_area_id: number | null
  sheet_name: string; excel_row: number; category: Category
  slot_number: number | null; slot_index: number; is_double: boolean
  area_label: string | null; is_sorteo: boolean; is_fixed: boolean
  placa: string | null; cargo: string | null; dependencia: string | null
  nombre: string | null; observaciones: string | null
  day_mon: string | null; day_tue: string | null; day_wed: string | null; day_thu: string | null; day_fri: string | null
  updated_at: string
  editable_fields?: string[]
}

export type SlotPatch = Partial<Pick<Slot,
  'placa' | 'cargo' | 'dependencia' | 'nombre' | 'observaciones' | DayField |
  'area_label' | 'is_sorteo' | 'is_fixed' | 'macro_area_id'>>

export interface Conflict { plate: string; slot_id: number; ref: string; area: string | null }
export interface SlotUpdateResult { slot: Slot; changed: string[]; conflicts: Conflict[] }
export interface Occupancy { category: Category; total: number; occupied: number; sorteo: number; unassigned: number }
export interface Duplicate { plate: string; slots: Conflict[] }
export interface AuditEntry {
  id: number; period_id: number | null; slot_id: number | null; actor: string; action: string
  slot_ref: string | null; field: string | null; old_value: string | null; new_value: string | null; created_at: string
}
export interface PortalInfo { area: string; area_slug: string; period: Period | null; read_only: boolean }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

/** Base del backend: vacío en local (proxy de Vite) y la URL de Render en producción. */
export const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '')

const ADMIN_KEY = 'parq_admin_token'
export const adminToken = {
  get: () => localStorage.getItem(ADMIN_KEY) ?? '',
  set: (t: string) => localStorage.setItem(ADMIN_KEY, t),
  clear: () => localStorage.removeItem(ADMIN_KEY),
}

async function request<T>(path: string, init: RequestInit = {}, admin = false): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body) headers.set('Content-Type', 'application/json')
  if (admin) headers.set('X-Admin-Token', adminToken.get())
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers })
  if (!res.ok) {
    let msg = res.statusText
    try {
      const body = await res.json()
      msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch { /* sin cuerpo JSON */ }
    throw new ApiError(res.status, msg)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

const json = (body: unknown) => JSON.stringify(body)

export const adminApi = {
  ping: () => request<{ ok: boolean }>('/api/admin/ping', {}, true),
  periods: () => request<Period[]>('/api/periods', {}, true),
  createPeriod: (body: { year: number; month: number; source: 'template' | 'clone'; clone_from_id?: number; activate?: boolean }) =>
    request<Period>('/api/periods', { method: 'POST', body: json(body) }, true),
  patchPeriod: (id: number, body: { is_open?: boolean; is_active?: boolean; bici_note_date?: string }) =>
    request<Period>(`/api/periods/${id}`, { method: 'PATCH', body: json(body) }, true),
  deletePeriod: (id: number) => request<void>(`/api/periods/${id}`, { method: 'DELETE' }, true),
  slots: (periodId: number, params: Record<string, string> = {}) =>
    request<Slot[]>(`/api/periods/${periodId}/slots?${new URLSearchParams(params)}`, {}, true),
  updateSlot: (id: number, body: SlotPatch) =>
    request<SlotUpdateResult>(`/api/slots/${id}`, { method: 'PATCH', body: json(body) }, true),
  release: (id: number) => request<SlotUpdateResult>(`/api/slots/${id}/release`, { method: 'POST' }, true),
  checkPlate: (periodId: number, placa: string, slotId: number) =>
    request<Conflict[]>(`/api/periods/${periodId}/check-plate?${new URLSearchParams({ placa, slot_id: String(slotId) })}`, {}, true),
  occupancy: (periodId: number) => request<Occupancy[]>(`/api/periods/${periodId}/occupancy`, {}, true),
  duplicates: (periodId: number) => request<Duplicate[]>(`/api/periods/${periodId}/duplicates`, {}, true),
  areas: () => request<MacroArea[]>('/api/macro-areas', {}, true),
  regenerate: (id: number) => request<MacroArea>(`/api/macro-areas/${id}/regenerate`, { method: 'POST' }, true),
  audit: (periodId?: number) =>
    request<AuditEntry[]>(`/api/audit${periodId ? `?period_id=${periodId}` : ''}`, {}, true),
  async exportPeriod(p: Period) {
    const res = await fetch(`${API_BASE}/api/periods/${p.id}/export`, { headers: { 'X-Admin-Token': adminToken.get() } })
    if (!res.ok) throw new ApiError(res.status, 'No se pudo exportar')
    const blob = await res.blob()
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `parqueaderos_${p.year}_${String(p.month).padStart(2, '0')}.xlsx`
    a.click()
    URL.revokeObjectURL(a.href)
  },
}

export const portalApi = {
  info: (code: string) => request<PortalInfo>(`/api/portal/${encodeURIComponent(code)}`),
  slots: (code: string) => request<Slot[]>(`/api/portal/${encodeURIComponent(code)}/slots`),
  checkPlate: (code: string, placa: string, slotId: number) =>
    request<Conflict[]>(`/api/portal/${encodeURIComponent(code)}/check-plate?${new URLSearchParams({ placa, slot_id: String(slotId) })}`),
  release: (code: string, slotId: number) =>
    request<SlotUpdateResult>(`/api/portal/${encodeURIComponent(code)}/slots/${slotId}/release`, { method: 'POST' }),
  update: (code: string, slotId: number, body: SlotPatch) =>
    request<SlotUpdateResult>(`/api/portal/${encodeURIComponent(code)}/slots/${slotId}`, { method: 'PATCH', body: json(body) }),
}
