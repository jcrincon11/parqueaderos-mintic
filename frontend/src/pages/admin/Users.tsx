import { Check, Copy, KeyRound, Link2, MailCheck, MailWarning, Pencil, Trash2, UserPlus, X } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, ROLE_LABELS, usersApi, type InviteResult, type Role, type User } from '../../api'
import { useAuth } from '../../auth'
import { Badge, Button, Card, Empty, Spinner, Toggle, cx, inputCls, useToast } from '../../components/ui'
import { fmtDate } from '../../lib'

const ROLES: { key: Role; desc: string }[] = [
  { key: 'admin', desc: 'Acceso total, incluida la gestión de usuarios y eliminación de periodos.' },
  { key: 'editor', desc: 'Ve y edita cupos, periodos y enlaces, y ve el tablero de ocupación. Sin gestión de usuarios.' },
  { key: 'consulta', desc: 'Solo lectura: cupos, vehículos, funcionarios, placas y reportes.' },
  { key: 'porteria', desc: 'Cuenta del celador: confirma ingresos y libera plazas. No ve el panel de asignación.' },
  { key: 'ocupacion', desc: 'Áreas interesadas: tablero de ocupación en vivo y reporte semanal. No ve nada más.' },
]

function CopyButton({ text, label = 'Copiar' }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    await navigator.clipboard.writeText(text)
    setCopied(true); setTimeout(() => setCopied(false), 1500)
  }
  return (
    <Button type="button" variant={copied ? 'secondary' : 'primary'} className="shrink-0 px-2.5 py-1.5" onClick={copy}>
      {copied ? <><Check className="size-4 text-emerald-600" />Copiado</> : <><Copy className="size-4" />{label}</>}
    </Button>
  )
}

/** Resultado de crear un usuario o restablecer su acceso: credenciales temporales o enlace de un solo uso. */
function InviteBox({ r, onClose }: { r: InviteResult; onClose: () => void }) {
  const mail = r.email_sent
    ? <><MailCheck className="size-4 shrink-0 text-emerald-700" />Correo enviado a {r.user.email}. También puede entregarle estos datos directamente:</>
    : <><MailWarning className="size-4 shrink-0 text-tic-700" />
      {r.smtp_configured ? 'No se pudo enviar el correo' : 'El envío de correo aún no está configurado'}: entregue estos datos a {r.user.email}</>
  return (
    <div className="rounded-lg border-l-4 border-tic bg-tic-50 p-4 text-sm ring-1 ring-tic/40">
      <p className="mb-3 flex items-center gap-2 font-semibold text-gov">{mail}</p>
      {r.temp_password ? (
        <>
          <dl className="grid gap-2 rounded-lg bg-white p-3 ring-1 ring-slate-200 sm:grid-cols-[auto_1fr] sm:items-center sm:gap-x-4">
            <dt className="text-xs font-semibold text-gris">Usuario</dt>
            <dd className="font-mono font-bold text-slate-900 break-all">{r.user.email}</dd>
            <dt className="text-xs font-semibold text-gris">Contraseña temporal</dt>
            <dd className="flex items-center gap-2">
              <code className="flex-1 font-mono text-base font-bold tracking-wide text-gov">{r.temp_password}</code>
              <CopyButton text={r.temp_password} />
            </dd>
            <dt className="text-xs font-semibold text-gris">Ingreso</dt>
            <dd className="truncate text-xs text-slate-700">{r.login_url}</dd>
          </dl>
          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-gris">
            <span className="flex-1">Al ingresar se le recomendará cambiarla en Mi cuenta. No se volverá a mostrar: cópiela ahora.</span>
            <CopyButton label="Copiar todo"
              text={`Usuario: ${r.user.email}\nContraseña temporal: ${r.temp_password}\nIngreso: ${r.login_url}`} />
            <button type="button" className="font-semibold text-gov hover:underline" onClick={onClose}>Cerrar</button>
          </div>
        </>
      ) : r.activation_link && (
        <>
          <div className="flex items-center gap-2 rounded-lg bg-white px-3 py-2 ring-1 ring-slate-200">
            <code className="min-w-0 flex-1 truncate text-xs text-slate-700">{r.activation_link}</code>
            <CopyButton text={r.activation_link} />
          </div>
          <div className="mt-2 flex items-center text-xs text-gris">
            <span className="flex-1">Enlace personal de un solo uso: deja de funcionar al usarse o si se genera uno nuevo.</span>
            <button type="button" className="font-semibold text-gov hover:underline" onClick={onClose}>Cerrar</button>
          </div>
        </>
      )}
    </div>
  )
}

/** Nombre editable en línea (también en la fila del propio administrador). */
function NameCell({ u, self, onSave }: { u: User; self: boolean; onSave: (name: string | null) => Promise<boolean> }) {
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState(u.name ?? '')
  const [busy, setBusy] = useState(false)

  async function save(e?: FormEvent) {
    e?.preventDefault()
    if (value.trim() === (u.name ?? '')) { setEditing(false); return }
    setBusy(true)
    if (await onSave(value.trim() || null)) setEditing(false)
    setBusy(false)
  }

  if (editing) return (
    <form onSubmit={save} className="flex items-center gap-1">
      <input autoFocus className={cx(inputCls, 'min-w-40 py-1')} maxLength={160} value={value} placeholder="Nombre completo"
        aria-label={`Nombre de ${u.email}`} onChange={e => setValue(e.target.value)}
        onKeyDown={e => { if (e.key === 'Escape') { setValue(u.name ?? ''); setEditing(false) } }} />
      <Button className="px-2 py-1" loading={busy} title="Guardar nombre"><Check className="size-4" /><span className="sr-only">Guardar</span></Button>
      <Button type="button" variant="ghost" className="px-2 py-1" title="Cancelar"
        onClick={() => { setValue(u.name ?? ''); setEditing(false) }}><X className="size-4" /><span className="sr-only">Cancelar</span></Button>
    </form>
  )
  return (
    <div className="group flex items-center gap-1.5">
      <span className={cx('font-semibold', u.name ? 'text-slate-800' : 'italic text-slate-400')}>{u.name ?? 'Sin nombre'}</span>
      {self && <span className="text-xs font-normal text-gris">(usted)</span>}
      <button type="button" onClick={() => { setValue(u.name ?? ''); setEditing(true) }} title="Editar nombre"
        className="rounded p-1 text-gris opacity-70 hover:bg-slate-100 hover:text-gov group-hover:opacity-100">
        <Pencil className="size-3.5" /><span className="sr-only">Editar nombre de {u.email}</span>
      </button>
    </div>
  )
}

export default function Users() {
  const { user: me, setUser } = useAuth()
  const toast = useToast()
  const [users, setUsers] = useState<User[] | null>(null)
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [role, setRole] = useState<Role>('consulta')
  const [busy, setBusy] = useState(false)
  const [invite, setInvite] = useState<InviteResult | null>(null)

  const load = () => usersApi.list().then(setUsers)
  useEffect(() => { load() }, [])

  const fail = (e: unknown) => toast('error', e instanceof ApiError ? e.message : 'Error')

  async function create(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      const r = await usersApi.create({ email, name: name || undefined, role })
      setInvite(r); setEmail(''); setName(''); await load()
      toast('ok', `Usuario ${r.user.email} creado`)
    } catch (e) { fail(e) } finally { setBusy(false) }
  }

  async function patch(u: User, body: Parameters<typeof usersApi.patch>[1], msg: string) {
    try { await usersApi.patch(u.id, body); await load(); toast('ok', msg); return true } catch (e) { fail(e); return false }
  }

  async function saveName(u: User, value: string | null) {
    const ok = await patch(u, { name: value }, 'Nombre actualizado')
    if (ok && me && u.id === me.id) setUser({ ...me, name: value })   // refleja el cambio en el encabezado
    return ok
  }

  async function reissue(u: User, mode: 'link' | 'temp') {
    if (mode === 'temp' && u.activated &&
      !confirm(`¿Generar una nueva contraseña temporal para ${u.email}? Su contraseña actual dejará de funcionar.`)) return
    try {
      setInvite(await usersApi.invite(u.id, mode)); await load()
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (e) { fail(e) }
  }

  async function remove(u: User) {
    if (!confirm(`¿Eliminar el usuario ${u.email}? Perderá el acceso de inmediato.`)) return
    try { await usersApi.remove(u.id); await load(); toast('ok', 'Usuario eliminado') } catch (e) { fail(e) }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-gov">Usuarios y roles</h1>
        <p className="text-sm text-gris">
          Las dependencias no necesitan usuario: diligencian sus plazas con el enlace único de su macro-área (menú <b>Enlaces por área</b>).
        </p>
      </div>

      <Card className="p-5">
        <h2 className="mb-4 flex items-center gap-2 font-bold text-gov"><UserPlus className="size-5" />Añadir usuario</h2>
        <form onSubmit={create} className="grid gap-4 lg:grid-cols-[1fr_1fr_auto] lg:items-end">
          <label className="block"><span className="mb-1 block text-xs font-semibold text-gris">Correo institucional *</span>
            <input type="email" required className={inputCls} placeholder="nombre@mintic.gov.co" value={email} onChange={e => setEmail(e.target.value)} /></label>
          <label className="block"><span className="mb-1 block text-xs font-semibold text-gris">Nombre completo (recomendado)</span>
            <input className={inputCls} maxLength={160} placeholder="Nombres y apellidos" value={name} onChange={e => setName(e.target.value)} /></label>
          <Button loading={busy} disabled={!email}>Crear usuario</Button>
          <fieldset className="grid gap-2 sm:grid-cols-3 lg:col-span-3">
            <legend className="mb-1 text-xs font-semibold text-gris">Rol</legend>
            {ROLES.map(r => (
              <button type="button" key={r.key} onClick={() => setRole(r.key)} aria-pressed={role === r.key}
                className={cx('rounded-lg p-3 text-left ring-1 transition',
                  role === r.key ? 'bg-tic-50 ring-2 ring-tic' : 'bg-white ring-slate-300 hover:bg-slate-50')}>
                <div className="text-sm font-bold text-gov">{ROLE_LABELS[r.key]}</div>
                <div className="text-xs text-gris">{r.desc}</div>
              </button>
            ))}
          </fieldset>
        </form>
        <p className="mt-3 text-xs text-gris">
          Se genera una contraseña temporal (a partir del nombre o del correo) para que la persona ingrese de inmediato;
          si el correo está configurado, también se le envía. Al ingresar se le recomendará cambiarla.
        </p>
        {invite && <div className="mt-4"><InviteBox r={invite} onClose={() => setInvite(null)} /></div>}
      </Card>

      {!users ? <Spinner /> : users.length === 0 ? <Empty>No hay usuarios.</Empty> : (
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-gris">
              <tr><th className="px-4 py-3 font-semibold">Usuario</th><th className="px-4 font-semibold">Rol</th>
                <th className="px-4 font-semibold">Estado</th>
                <th className="px-4 text-right font-semibold">Restablecer acceso</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map(u => {
                const self = u.id === me?.id
                return (
                  <tr key={u.id} className={cx(!u.is_active && 'opacity-60')}>
                    <td className="px-4 py-3">
                      <NameCell u={u} self={self} onSave={v => saveName(u, v)} />
                      <div className="text-xs text-gris">{u.email}</div>
                      <div className="text-[11px] text-slate-400">Último ingreso: {u.last_login_at ? fmtDate(u.last_login_at) : 'nunca'}</div>
                    </td>
                    <td className="px-4">
                      <select className={cx(inputCls, 'w-52 min-w-52 py-1')} value={u.role} disabled={self} aria-label={`Rol de ${u.email}`}
                        onChange={e => patch(u, { role: e.target.value as Role }, `Rol de ${u.email} actualizado`)}>
                        {ROLES.map(r => <option key={r.key} value={r.key}>{ROLE_LABELS[r.key]}</option>)}
                      </select>
                    </td>
                    <td className="px-4">
                      <div className="flex flex-wrap items-center gap-2">
                        {!u.activated ? <Badge tone="amber">Invitación pendiente</Badge>
                          : u.must_change_password ? <Badge tone="amber">Clave temporal</Badge>
                          : <Badge tone="emerald">Activa</Badge>}
                        <Toggle checked={u.is_active} disabled={self} label={u.is_active ? 'Habilitado' : 'Deshabilitado'}
                          onChange={v => patch(u, { is_active: v }, v ? `${u.email} habilitado` : `${u.email} deshabilitado`)} />
                      </div>
                    </td>
                    <td className="px-4">
                      <div className="flex justify-end gap-1">
                        {!self && <Button variant="ghost" className="whitespace-nowrap px-2 py-1 text-xs" disabled={!u.is_active}
                          onClick={() => reissue(u, 'temp')} title="Generar una nueva contraseña temporal para entregarla directamente">
                          <KeyRound className="size-3.5" />Clave temporal</Button>}
                        <Button variant="ghost" className="whitespace-nowrap px-2 py-1 text-xs" disabled={!u.is_active}
                          onClick={() => reissue(u, 'link')}
                          title={u.activated ? 'Generar un enlace de un solo uso para que cree su propia contraseña' : 'Reenviar invitación'}>
                          <Link2 className="size-3.5" />{u.activated ? 'Enlace' : 'Reenviar invitación'}
                        </Button>
                        {!self && <Button variant="danger" className="px-2 py-1" onClick={() => remove(u)} title="Eliminar usuario">
                          <Trash2 className="size-4" /><span className="sr-only">Eliminar</span></Button>}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  )
}
