import { KeyRound, Lock } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { ApiError, authApi, ROLE_LABELS, type InviteInfo } from '../api'
import { useAuth } from '../auth'
import { BrandHeader, InstitutionalShell } from '../components/brand'
import { PasswordChecklist, PasswordInput, passwordOk } from '../components/PasswordField'
import { Button, Card, Empty, SlowServerNotice, Spinner } from '../components/ui'

/** Página pública del enlace de invitación / restablecimiento: la persona crea su contraseña. */
export default function Activate() {
  const { token = '' } = useParams()
  const { signIn } = useAuth()
  const navigate = useNavigate()
  const [info, setInfo] = useState<InviteInfo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [pwd, setPwd] = useState('')
  const [pwd2, setPwd2] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    authApi.invite(token).then(setInfo).catch(e => setError(e instanceof ApiError ? e.message : 'No se pudo validar el enlace'))
  }, [token])

  const match = pwd === pwd2
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!passwordOk(pwd) || !match) return
    setBusy(true); setErr('')
    try {
      signIn(await authApi.activate(token, pwd))
      navigate('/admin', { replace: true })
    } catch (e) { setErr(e instanceof ApiError ? e.message : 'Error') } finally { setBusy(false) }
  }

  return (
    <InstitutionalShell header={<BrandHeader subtitle={info?.reset ? 'Restablecer contraseña' : 'Activar cuenta'} />}>
      <div className="grid place-items-center px-4 py-16">
        {error ? (
          <div className="w-full max-w-md"><Empty><Lock className="mx-auto mb-3 size-8 text-gris" />{error}</Empty></div>
        ) : !info ? <Spinner label="Validando enlace…" slowNotice /> : (
          <Card className="w-full max-w-md border-t-4 border-t-tic p-6">
            <h1 className="flex items-center gap-2 text-xl font-extrabold text-gov">
              <KeyRound className="size-5" />{info.reset ? 'Cree una nueva contraseña' : 'Active su cuenta'}
            </h1>
            <p className="mt-1 text-sm text-gris">
              {info.name ? <>{info.name} · </> : null}<b className="text-slate-700">{info.email}</b><br />
              Rol: {ROLE_LABELS[info.role]}
            </p>
            <form onSubmit={submit} className="mt-5 space-y-3">
              <PasswordInput id="pwd" label="Nueva contraseña" autoComplete="new-password" autoFocus value={pwd} onChange={setPwd} />
              <PasswordChecklist value={pwd} />
              <PasswordInput id="pwd2" label="Confirmar contraseña" autoComplete="new-password" value={pwd2} onChange={setPwd2} />
              {pwd2 && !match && <p className="text-sm text-red-600">Las contraseñas no coinciden.</p>}
              {err && <p className="text-sm text-red-600" role="alert">{err}</p>}
              <SlowServerNotice active={busy} />
              <Button className="w-full" loading={busy} disabled={!passwordOk(pwd) || !match}>
                {info.reset ? 'Guardar contraseña' : 'Activar e ingresar'}
              </Button>
            </form>
          </Card>
        )}
      </div>
    </InstitutionalShell>
  )
}
