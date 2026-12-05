import { useState, type FormEvent } from 'react'
import { ApiError, authApi } from '../api'
import { useAuth } from '../auth'
import { BrandHeader, InstitutionalShell } from '../components/brand'
import { PasswordInput } from '../components/PasswordField'
import { Button, Card, inputCls } from '../components/ui'

export default function Login() {
  const { signIn } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true); setErr('')
    try { signIn(await authApi.login(email, password)) }
    catch (e) { setErr(e instanceof ApiError ? e.message : 'No se pudo conectar con el servidor') }
    finally { setBusy(false) }
  }

  return (
    <InstitutionalShell header={<BrandHeader subtitle="Administración" />}>
      <div className="grid place-items-center px-4 py-20">
        <Card className="w-full max-w-sm border-t-4 border-t-tic p-6">
          <h1 className="text-xl font-extrabold text-gov">Iniciar sesión</h1>
          <p className="mb-5 text-sm text-gris">Gestión de Parqueaderos · acceso con su correo institucional</p>
          <form onSubmit={submit} className="space-y-3">
            <label htmlFor="email" className="block">
              <span className="mb-1 block text-xs font-semibold text-gris">Correo electrónico</span>
              <input id="email" type="email" autoFocus required autoComplete="username" className={inputCls}
                placeholder="usuario@mintic.gov.co" value={email} onChange={e => setEmail(e.target.value)} />
            </label>
            <PasswordInput id="password" label="Contraseña" autoComplete="current-password" value={password} onChange={setPassword} />
            {err && <p className="text-sm text-red-600" role="alert">{err}</p>}
            <Button className="w-full" loading={busy} disabled={!email || !password}>Ingresar</Button>
          </form>
          <p className="mt-4 text-xs text-gris">¿Olvidó su contraseña? Solicite al administrador un enlace de restablecimiento.</p>
        </Card>
      </div>
    </InstitutionalShell>
  )
}
