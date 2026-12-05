import { ArrowLeft, MailCheck } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ApiError, authApi } from '../api'
import { useAuth } from '../auth'
import { BrandHeader, InstitutionalShell } from '../components/brand'
import { PasswordInput } from '../components/PasswordField'
import { Button, Card, SlowServerNotice, inputCls } from '../components/ui'

const INSTITUTIONAL = /@mintic\.gov\.co$/i

function EmailInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <label htmlFor="email" className="block">
      <span className="mb-1 block text-xs font-semibold text-gris">Correo institucional</span>
      <input id="email" type="email" autoFocus required autoComplete="username" className={inputCls}
        placeholder="usuario@mintic.gov.co" value={value} onChange={e => onChange(e.target.value)} />
    </label>
  )
}

function ForgotForm({ initialEmail, onBack }: { initialEmail: string; onBack: () => void }) {
  const [email, setEmail] = useState(initialEmail)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState<string | null>(null)
  const [err, setErr] = useState('')
  const valid = INSTITUTIONAL.test(email.trim())

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!valid) return
    setBusy(true); setErr('')
    try { setDone((await authApi.forgot(email.trim())).message) }
    catch (e) { setErr(e instanceof ApiError ? e.message : 'No se pudo conectar con el servidor') }
    finally { setBusy(false) }
  }

  return (
    <>
      <h1 className="text-xl font-extrabold text-gov">Recuperar contraseña</h1>
      {done ? (
        <div className="mt-4 space-y-4">
          <p role="status" className="flex gap-2 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900 ring-1 ring-emerald-200">
            <MailCheck className="mt-0.5 size-4 shrink-0" />{done}
          </p>
          <Button variant="secondary" className="w-full" onClick={onBack}><ArrowLeft className="size-4" />Volver a iniciar sesión</Button>
        </div>
      ) : (
        <>
          <p className="mb-5 text-sm text-gris">Ingrese su correo institucional y le enviaremos un enlace para crear una nueva contraseña.</p>
          <form onSubmit={submit} className="space-y-3">
            <EmailInput value={email} onChange={setEmail} />
            {email && !valid && <p className="text-xs text-gris">Use su correo <b>@mintic.gov.co</b>.</p>}
            {err && <p className="text-sm text-red-600" role="alert">{err}</p>}
            <SlowServerNotice active={busy} />
            <Button className="w-full" loading={busy} disabled={!valid}>Enviar enlace de recuperación</Button>
          </form>
          <button type="button" onClick={onBack} className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-gov hover:underline">
            <ArrowLeft className="size-4" />Volver a iniciar sesión
          </button>
        </>
      )}
    </>
  )
}

export default function Login() {
  const { signIn } = useAuth()
  const [mode, setMode] = useState<'login' | 'forgot'>('login')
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
          {mode === 'forgot' ? <ForgotForm initialEmail={email} onBack={() => setMode('login')} /> : (
            <>
              <h1 className="text-xl font-extrabold text-gov">Iniciar sesión</h1>
              <p className="mb-5 text-sm text-gris">Gestión de Parqueaderos · acceso con su correo institucional</p>
              <form onSubmit={submit} className="space-y-3">
                <EmailInput value={email} onChange={setEmail} />
                <PasswordInput id="password" label="Contraseña" autoComplete="current-password" value={password} onChange={setPassword} />
                {err && <p className="text-sm text-red-600" role="alert">{err}</p>}
                <SlowServerNotice active={busy} />
                <Button className="w-full" loading={busy} disabled={!email || !password}>Ingresar</Button>
              </form>
              <button type="button" onClick={() => setMode('forgot')} className="mt-4 text-sm font-semibold text-gov hover:underline">
                ¿Olvidó su contraseña?
              </button>
            </>
          )}
        </Card>
      </div>
    </InstitutionalShell>
  )
}
