import { Check, Copy, MailCheck, MailWarning, RefreshCw, Trash2, UserPlus } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, ROLE_LABELS, usersApi, type InviteResult, type Role, type User } from '../../api'
import { useAuth } from '../../auth'
import { Badge, Button, Card, Empty, Spinner, Toggle, cx, inputCls, useToast } from '../../components/ui'
import { fmtDate } from '../../lib'

const ROLES: { key: Role; desc: string }[] = [
  { key: 'admin', desc: 'Acceso total, incluida la gestión de usuarios y eliminación de periodos.' },
  { key: 'editor', desc: 'Ve y edita cupos, periodos y enlaces. Sin gestión de usuarios.' },
  { key: 'consulta', desc: 'Solo lectura: cupos, vehículos, funcionarios, placas y reportes.' },
]

function InviteBox({ r, onClose }: { r: InviteResult; onClose: () => void }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    await navigator.clipboard.writeText(r.activation_link)
    setCopied(true); setTimeout(() => setCopied(false), 1500)
  }
  return (
    <div className={cx('rounded-lg p-4 text-sm ring-1', r.email_sent ? 'bg-emerald-50 ring-emerald-200' : 'bg-tic-50 ring-tic/60')}>
      <p className="mb-2 flex items-center gap-2 font-semibold text-gov">
        {r.email_sent
          ? <><MailCheck className="size-4 text-emerald-700" />Correo enviado a {r.user.email}</>
          : <><MailWarning className="size-4 text-tic-700" />
            {r.smtp_configured ? 'No se pudo enviar el correo' : 'El envío de correo (SMTP) aún no está configurado'}: comparta este enlace con {r.user.email}</>}
      </p>
      <div className="flex items-center gap-2 rounded-lg bg-white px-3 py-2 ring-1 ring-slate-200">
        <code className="min-w-0 flex-1 truncate text-xs text-slate-700">{r.activation_link}</code>
        <Button variant={copied ? 'secondary' : 'primary'} className="px-2.5 py-1.5" onClick={copy}>
          {copied ? <><Check className="size-4 text-emerald-600" />Copiado</> : <><Copy className="size-4" />Copiar</>}
        </Button>
      </div>
      <div className="mt-2 flex items-center text-xs text-gris">
        <span className="flex-1">Enlace personal de un solo uso · vence {fmtDate(r.expires_at)}</span>
        <button className="font-semibold text-gov hover:underline" onClick={onClose}>Cerrar</button>
      </div>
    </div>
  )
}

export default function Users() {
  const { user: me } = useAuth()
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
    try { await usersApi.patch(u.id, body); await load(); toast('ok', msg) } catch (e) { fail(e) }
  }

  async function reissue(u: User) {
    try { setInvite(await usersApi.invite(u.id)); await load() } catch (e) { fail(e) }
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
          <label className="block"><span className="mb-1 block text-xs font-semibold text-gris">Nombre (opcional)</span>
            <input className={inputCls} value={name} onChange={e => setName(e.target.value)} /></label>
          <Button loading={busy} disabled={!email}>Crear e invitar</Button>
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
          Se enviará un correo con un enlace seguro para que la persona cree su contraseña
          (mín. 8 caracteres, una mayúscula, un número y un carácter especial).
        </p>
        {invite && <div className="mt-4"><InviteBox r={invite} onClose={() => setInvite(null)} /></div>}
      </Card>

      {!users ? <Spinner /> : users.length === 0 ? <Empty>No hay usuarios.</Empty> : (
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-gris">
              <tr><th className="px-4 py-3 font-semibold">Usuario</th><th className="px-4 font-semibold">Rol</th>
                <th className="px-4 font-semibold">Estado</th><th className="px-4 font-semibold">Último ingreso</th><th className="px-4" /></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map(u => {
                const self = u.id === me?.id
                return (
                  <tr key={u.id} className={cx(!u.is_active && 'opacity-60')}>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-800">{u.name ?? '—'}{self && <span className="ml-1.5 text-xs font-normal text-gris">(usted)</span>}</div>
                      <div className="text-xs text-gris">{u.email}</div>
                    </td>
                    <td className="px-4">
                      <select className={cx(inputCls, 'w-56 py-1')} value={u.role} disabled={self} aria-label={`Rol de ${u.email}`}
                        onChange={e => patch(u, { role: e.target.value as Role }, `Rol de ${u.email} actualizado`)}>
                        {ROLES.map(r => <option key={r.key} value={r.key}>{ROLE_LABELS[r.key]}</option>)}
                      </select>
                    </td>
                    <td className="px-4">
                      <div className="flex flex-wrap items-center gap-2">
                        {u.activated ? <Badge tone="emerald">Activa</Badge> : <Badge tone="amber">Invitación pendiente</Badge>}
                        <Toggle checked={u.is_active} disabled={self} label={u.is_active ? 'Habilitado' : 'Deshabilitado'}
                          onChange={v => patch(u, { is_active: v }, v ? `${u.email} habilitado` : `${u.email} deshabilitado`)} />
                      </div>
                    </td>
                    <td className="px-4 whitespace-nowrap text-gris">{u.last_login_at ? fmtDate(u.last_login_at) : '—'}</td>
                    <td className="px-4">
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" className="whitespace-nowrap px-2 py-1 text-xs" disabled={!u.is_active} onClick={() => reissue(u)}
                          title={u.activated ? 'Generar enlace para restablecer la contraseña' : 'Reenviar invitación'}>
                          <RefreshCw className="size-3.5" />{u.activated ? 'Restablecer clave' : 'Reenviar invitación'}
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
