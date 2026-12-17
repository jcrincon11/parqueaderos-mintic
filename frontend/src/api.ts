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
export interface Submission {
  macro_area_id: number; area: string; first_submitted_at: string; submitted_at: string
  filled: number; empty: number; times: number
}
export interface SubmitResult { submission: Submission; resend: boolean; all_submitted: boolean }
export interface PortalInfo { area: string; area_slug: string; period: Period | null; read_only: boolean; submission: Submission | null }

export type Role = 'admin' | 'editor' | 'consulta' | 'porteria' | 'ocupacion'
export type Permission = 'read' | 'write' | 'audit' | 'links' | 'critical' | 'gate' | 'occupancy'
export interface Me {
  id: number; email: string; name: string | null; role: Role; permissions: Permission[]; must_change_password: boolean
}
export interface LoginResult { access_token: string; token_type: string; expires_at: string; user: Me }
export interface User {
  id: number; email: string; name: string | null; role: Role; is_active: boolean; must_change_password: boolean
  activated: boolean; invite_pending: boolean; created_at: string; last_login_at: string | null
}
export interface InviteResult {
  user: User; activation_link: string | null; temp_password: string | null; login_url: string
  email_sent: boolean; smtp_configured: boolean; expires_at: string | null
}
export interface InviteInfo { email: string; name: string | null; role: Role; reset: boolean }

export const ROLE_LABELS: Record<Role, string> = {
  admin: 'Administrador', editor: 'Editor / Coordinador', consulta: 'Consulta (solo lectura)',
  porteria: 'Portería (celador)', ocupacion: 'Ocupación (solo tablero)',
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

/** Base del backend: vacío en local (proxy de Vite) y la URL de Render en producción. */
export const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '')

/** Token de sesión (JWT, vence en el servidor a las 10 h). */
const SESSION_KEY = 'parq_session'
export const session = {
  get: () => localStorage.getItem(SESSION_KEY) ?? '',
  set: (t: string) => localStorage.setItem(SESSION_KEY, t),
  clear: () => localStorage.removeItem(SESSION_KEY),
}
/** Se dispara cuando el servidor rechaza la sesión (vencida, rol cambiado…). */
export const SESSION_EXPIRED = 'parq:session-expired'

const authHeaders = (): Record<string, string> => {
  const t = session.get()
  return t ? { Authorization: `Bearer ${t}` } : {}
}

async function request<T>(path: string, init: RequestInit = {}, auth = false): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body) headers.set('Content-Type', 'application/json')
  if (auth) for (const [k, v] of Object.entries(authHeaders())) headers.set(k, v)
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers })
  if (auth && res.status === 401) {
    session.clear()
    window.dispatchEvent(new Event(SESSION_EXPIRED))
  }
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

export const authApi = {
  login: (email: string, password: string) =>
    request<LoginResult>('/api/auth/login', { method: 'POST', body: json({ email, password }) }),
  me: () => request<Me>('/api/auth/me', {}, true),
  updateMe: (body: { name: string | null }) =>
    request<Me>('/api/auth/me', { method: 'PATCH', body: json(body) }, true),
  forgot: (email: string) =>
    request<{ message: string }>('/api/auth/forgot-password', { method: 'POST', body: json({ email }) }),
  invite: (token: string) => request<InviteInfo>(`/api/auth/invite/${encodeURIComponent(token)}`),
  activate: (token: string, password: string) =>
    request<LoginResult>('/api/auth/activate', { method: 'POST', body: json({ token, password }) }),
  changePassword: (current_password: string, new_password: string) =>
    request<LoginResult>('/api/auth/change-password', { method: 'POST', body: json({ current_password, new_password }) }, true),
}

export const usersApi = {
  list: () => request<User[]>('/api/users', {}, true),
  create: (body: { email: string; name?: string; role: Role }) =>
    request<InviteResult>('/api/users', { method: 'POST', body: json(body) }, true),
  patch: (id: number, body: { name?: string | null; role?: Role; is_active?: boolean }) =>
    request<User>(`/api/users/${id}`, { method: 'PATCH', body: json(body) }, true),
  /** link: enlace de un solo uso · temp: nueva contraseña temporal */
  invite: (id: number, mode: 'link' | 'temp' = 'link') =>
    request<InviteResult>(`/api/users/${id}/invite`, { method: 'POST', body: json({ mode }) }, true),
  remove: (id: number) => request<void>(`/api/users/${id}`, { method: 'DELETE' }, true),
}

export const adminApi = {
  periods: () => request<Period[]>('/api/periods', {}, true),
  createPeriod: (body: { year: number; month: number; source: 'template' | 'clone'; clone_from_id?: number; activate?: boolean; clear_sorteo?: boolean }) =>
    request<Period>('/api/periods', { method: 'POST', body: json(body) }, true),
  patchPeriod: (id: number, body: { is_open?: boolean; is_active?: boolean; bici_note_date?: string }) =>
    request<Period>(`/api/periods/${id}`, { method: 'PATCH', body: json(body) }, true),
  deletePeriod: (id: number) => request<void>(`/api/periods/${id}`, { method: 'DELETE' }, true),
  slots: (periodId: number, params: Record<string, string> = {}) =>
    request<Slot[]>(`/api/periods/${periodId}/slots?${new URLSearchParams(params)}`, {}, true),
  updateSlot: (id: number, body: SlotPatch) =>
    request<SlotUpdateResult>(`/api/slots/${id}`, { method: 'PATCH', body: json(body) }, true),
  release: (id: number) => request<SlotUpdateResult>(`/api/slots/${id}/release`, { method: 'POST' }, true),
  /** La plaza recibe un cupo más (queda compartida). Devuelve todos los cupos de la plaza. */
  addCupo: (id: number) => request<Slot[]>(`/api/slots/${id}/add-cupo`, { method: 'POST' }, true),
  /** Quita un cupo vacío de una plaza compartida. Devuelve los cupos que quedan. */
  removeCupo: (id: number) => request<Slot[]>(`/api/slots/${id}/cupo`, { method: 'DELETE' }, true),
  checkPlate: (periodId: number, placa: string, slotId: number) =>
    request<Conflict[]>(`/api/periods/${periodId}/check-plate?${new URLSearchParams({ placa, slot_id: String(slotId) })}`, {}, true),
  occupancy: (periodId: number) => request<Occupancy[]>(`/api/periods/${periodId}/occupancy`, {}, true),
  duplicates: (periodId: number) => request<Duplicate[]>(`/api/periods/${periodId}/duplicates`, {}, true),
  submissions: (periodId: number) => request<Submission[]>(`/api/periods/${periodId}/submissions`, {}, true),
  areas: () => request<MacroArea[]>('/api/macro-areas', {}, true),
  regenerate: (id: number) => request<MacroArea>(`/api/macro-areas/${id}/regenerate`, { method: 'POST' }, true),
  audit: (periodId?: number) =>
    request<AuditEntry[]>(`/api/audit${periodId ? `?period_id=${periodId}` : ''}`, {}, true),
  async exportPeriod(p: Period) {
    const res = await fetch(`${API_BASE}/api/periods/${p.id}/export`, { headers: authHeaders() })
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
  /** «Subir lo diligenciado»: registra el envío del área y avisa por correo a la administración */
  submit: (code: string) => request<SubmitResult>(`/api/portal/${encodeURIComponent(code)}/submit`, { method: 'POST' }),
  update: (code: string, slotId: number, body: SlotPatch) =>
    request<SlotUpdateResult>(`/api/portal/${encodeURIComponent(code)}/slots/${slotId}`, { method: 'PATCH', body: json(body) }),
}

// --- Control de ingreso por QR -------------------------------------------------
export type GateCategory = 'CARRO' | 'MOTO' | 'BICICLETA' | 'PATINETA' | 'OFICIAL'
export type GateStatus = 'PENDIENTE' | 'DENTRO' | 'LIBERADO' | 'RECHAZADO'
export type TipoPersona = 'FUNCIONARIO' | 'CONTRATISTA' | 'VISITANTE'
export interface GateEntry {
  id: number; category: GateCategory; plaza: number | null; placa: string | null; nombre: string
  dependencia: string | null; tipo_persona: TipoPersona; conductor: string | null; con_directivo: string | null
  status: GateStatus; entry_at: string; entry_confirmed_at: string | null; entry_confirmed_by: string | null
  released_at: string | null
  work_date: string; warnings: string[]; assigned_to: string | null
}
export interface Ticket extends GateEntry { ticket_code: string }
export interface GateCatalog { categories: Record<string, number[]>; capacity: Record<string, Record<string, number>> }
export interface GateEntryIn {
  category: GateCategory; plaza: number | null; placa?: string | null; nombre: string
  documento?: string | null; dependencia?: string | null; tipo_persona: TipoPersona
}
export interface PorteriaEntryIn extends GateEntryIn { conductor?: string | null; con_directivo?: string | null; confirmed_by: string }
export interface LiveCategory { category: string; total: number; occupied: number; free: number }
export interface LivePlaza { plaza: number; capacity: number; occupants: GateEntry[] }
export interface LiveBoard { as_of: string; summary: LiveCategory[]; plazas: Record<string, LivePlaza[]>; oficiales: GateEntry[] }
export interface WeekReport { start: string; days: { date: string; entries: GateEntry[] }[] }

const by = (confirmed_by: string): RequestInit => ({ method: 'POST', body: json({ confirmed_by }) })

export const gateApi = {
  catalog: () => request<GateCatalog>('/api/gate/catalog'),
  createEntry: (body: GateEntryIn) => request<Ticket>('/api/gate/entries', { method: 'POST', body: json(body) }),
  ticket: (code: string) => request<Ticket>(`/api/gate/entries/by-ticket/${encodeURIComponent(code)}`),
  exit: (code: string) => request<Ticket>(`/api/gate/entries/by-ticket/${encodeURIComponent(code)}/exit`, { method: 'POST' }),
  pending: () => request<GateEntry[]>('/api/gate/porteria/pending', {}, true),
  inside: () => request<GateEntry[]>('/api/gate/porteria/inside', {}, true),
  directEntry: (body: PorteriaEntryIn) =>
    request<GateEntry>('/api/gate/porteria/entries', { method: 'POST', body: json(body) }, true),
  confirm: (id: number, confirmedBy: string) => request<GateEntry>(`/api/gate/porteria/entries/${id}/confirm`, by(confirmedBy), true),
  reject: (id: number, confirmedBy: string) => request<GateEntry>(`/api/gate/porteria/entries/${id}/reject`, by(confirmedBy), true),
  release: (id: number, confirmedBy: string) => request<GateEntry>(`/api/gate/porteria/entries/${id}/release`, by(confirmedBy), true),
  live: () => request<LiveBoard>('/api/gate/occupancy/live', {}, true),
  week: (start: string) => request<WeekReport>(`/api/gate/occupancy/week?start=${encodeURIComponent(start)}`, {}, true),
  downloadWeek: async (start: string) => {
    const res = await fetch(`${API_BASE}/api/gate/occupancy/week/export?start=${encodeURIComponent(start)}`, { headers: authHeaders() })
    if (!res.ok) throw new ApiError(res.status, 'No se pudo generar el Excel')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(await res.blob())
    a.download = `ingresos_semana_${start}.xlsx`
    a.click()
    URL.revokeObjectURL(a.href)
  },
}
