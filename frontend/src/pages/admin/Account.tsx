import { KeyRound } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ApiError, authApi, ROLE_LABELS } from '../../api'
import { useAuth } from '../../auth'
import { PasswordChecklist, PasswordInput, passwordOk } from '../../components/PasswordField'
import { Button, Card, useToast } from '../../components/ui'

export default function Account() {
  const { user, signIn } = useAuth()
  const toast = useToast()
  const [cur, setCur] = useState('')
  const [pwd, setPwd] = useState('')
  const [pwd2, setPwd2] = useState('')
  const [busy, setBusy] = useState(false)
  if (!user) return null

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      signIn(await authApi.changePassword(cur, pwd))
      setCur(''); setPwd(''); setPwd2('')
      toast('ok', 'Contraseña actualizada. Las demás sesiones se cerraron.')
    } catch (e) { toast('error', e instanceof ApiError ? e.message : 'Error') } finally { setBusy(false) }
  }

  return (
    <div className="max-w-lg space-y-4">
      <h1 className="text-2xl font-extrabold text-gov">Mi cuenta</h1>
      <Card className="p-5 text-sm">
        <div className="font-semibold text-slate-800">{user.name ?? user.email}</div>
        <div className="text-gris">{user.email} · {ROLE_LABELS[user.role]}</div>
      </Card>
      <Card className="p-5">
        <h2 className="mb-4 flex items-center gap-2 font-bold text-gov"><KeyRound className="size-5" />Cambiar contraseña</h2>
        <form onSubmit={submit} className="space-y-3">
          <PasswordInput id="cur" label="Contraseña actual" autoComplete="current-password" value={cur} onChange={setCur} />
          <PasswordInput id="new" label="Nueva contraseña" autoComplete="new-password" value={pwd} onChange={setPwd} />
          <PasswordChecklist value={pwd} />
          <PasswordInput id="new2" label="Confirmar nueva contraseña" autoComplete="new-password" value={pwd2} onChange={setPwd2} />
          {pwd2 && pwd !== pwd2 && <p className="text-sm text-red-600">Las contraseñas no coinciden.</p>}
          <Button loading={busy} disabled={!cur || !passwordOk(pwd) || pwd !== pwd2}>Guardar</Button>
        </form>
      </Card>
    </div>
  )
}
