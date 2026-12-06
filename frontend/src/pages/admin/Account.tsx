import { CircleUserRound, KeyRound } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ApiError, authApi, ROLE_LABELS } from '../../api'
import { useAuth } from '../../auth'
import { PasswordChecklist, PasswordInput, passwordOk } from '../../components/PasswordField'
import { Button, Card, inputCls, useToast } from '../../components/ui'

export default function Account() {
  const { user, signIn, setUser } = useAuth()
  const toast = useToast()
  const [name, setName] = useState(user?.name ?? '')
  const [savingName, setSavingName] = useState(false)
  const [cur, setCur] = useState('')
  const [pwd, setPwd] = useState('')
  const [pwd2, setPwd2] = useState('')
  const [busy, setBusy] = useState(false)
  if (!user) return null

  const fail = (e: unknown) => toast('error', e instanceof ApiError ? e.message : 'Error')
  const nameChanged = name.trim() !== (user.name ?? '')

  async function saveName(e: FormEvent) {
    e.preventDefault()
    setSavingName(true)
    try {
      const me = await authApi.updateMe({ name: name.trim() || null })
      setUser(me); setName(me.name ?? '')
      toast('ok', 'Nombre actualizado')
    } catch (e) { fail(e) } finally { setSavingName(false) }
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      signIn(await authApi.changePassword(cur, pwd))
      setCur(''); setPwd(''); setPwd2('')
      toast('ok', 'Contraseña actualizada. Las demás sesiones se cerraron.')
    } catch (e) { fail(e) } finally { setBusy(false) }
  }

  return (
    <div className="max-w-lg space-y-4">
      <h1 className="text-2xl font-extrabold text-gov">Mi cuenta</h1>

      <Card className="border-l-4 border-l-tic p-5">
        <div className="flex items-center gap-3">
          <CircleUserRound className="size-10 shrink-0 text-gov" />
          <div className="min-w-0">
            <div className="truncate text-lg font-extrabold text-gov">{user.name ?? 'Sin nombre registrado'}</div>
            <div className="truncate text-sm text-gris">{user.email} · {ROLE_LABELS[user.role]}</div>
          </div>
        </div>
        <form onSubmit={saveName} className="mt-4 flex flex-wrap items-end gap-2 border-t border-slate-100 pt-4">
          <label className="min-w-0 flex-1"><span className="mb-1 block text-xs font-semibold text-gris">Nombre completo</span>
            <input className={inputCls} maxLength={160} value={name} onChange={e => setName(e.target.value)}
              placeholder="Nombres y apellidos" autoComplete="name" /></label>
          <Button variant="secondary" loading={savingName} disabled={!nameChanged}>Guardar nombre</Button>
        </form>
      </Card>

      <Card className="p-5">
        <h2 className="mb-1 flex items-center gap-2 font-bold text-gov"><KeyRound className="size-5" />Cambiar contraseña</h2>
        {user.must_change_password && (
          <p className="mb-3 text-sm text-gris">Está usando la contraseña temporal que le asignaron. Escríbala en «Contraseña actual» y elija una personal.</p>
        )}
        <form onSubmit={submit} className="mt-3 space-y-3">
          <PasswordInput id="cur" label={user.must_change_password ? 'Contraseña actual (temporal)' : 'Contraseña actual'}
            autoComplete="current-password" value={cur} onChange={setCur} />
          <PasswordInput id="new" label="Nueva contraseña" autoComplete="new-password" value={pwd} onChange={setPwd} />
          <PasswordChecklist value={pwd} />
          <PasswordInput id="new2" label="Confirmar nueva contraseña" autoComplete="new-password" value={pwd2} onChange={setPwd2} />
          {pwd2 && pwd !== pwd2 && <p className="text-sm text-red-600">Las contraseñas no coinciden.</p>}
          <Button loading={busy} disabled={!cur || !passwordOk(pwd) || pwd !== pwd2}>Guardar contraseña</Button>
        </form>
      </Card>
    </div>
  )
}
