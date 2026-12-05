import { Check, Eye, EyeOff, X } from 'lucide-react'
import { useState } from 'react'
import { cx, inputCls } from './ui'

/** Misma política que el backend (app/security.py). */
export const PASSWORD_RULES: { label: string; test: (p: string) => boolean }[] = [
  { label: 'Mínimo 8 caracteres', test: p => p.length >= 8 },
  { label: 'Al menos 1 letra mayúscula', test: p => /[A-ZÁÉÍÓÚÑ]/.test(p) },
  { label: 'Al menos 1 número', test: p => /[0-9]/.test(p) },
  { label: 'Al menos 1 carácter especial (@ * # $ ! …)', test: p => /[^A-Za-z0-9ÁÉÍÓÚÑáéíóúñ\s]/.test(p) },
]
export const passwordOk = (p: string) => PASSWORD_RULES.every(r => r.test(p)) && new TextEncoder().encode(p).length <= 72

export function PasswordInput({ id, value, onChange, label, autoComplete, autoFocus }: {
  id: string; value: string; onChange: (v: string) => void; label: string; autoComplete?: string; autoFocus?: boolean
}) {
  const [show, setShow] = useState(false)
  return (
    <label htmlFor={id} className="block">
      <span className="mb-1 block text-xs font-semibold text-gris">{label}</span>
      <span className="relative block">
        <input id={id} type={show ? 'text' : 'password'} className={cx(inputCls, 'pr-9')} value={value} autoFocus={autoFocus}
          autoComplete={autoComplete} onChange={e => onChange(e.target.value)} />
        <button type="button" onClick={() => setShow(s => !s)} aria-label={show ? 'Ocultar contraseña' : 'Mostrar contraseña'}
          className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-1 text-gris hover:text-gov">
          {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
        </button>
      </span>
    </label>
  )
}

export function PasswordChecklist({ value }: { value: string }) {
  return (
    <ul className="space-y-1 text-xs" aria-label="Requisitos de la contraseña">
      {PASSWORD_RULES.map(r => {
        const ok = r.test(value)
        return (
          <li key={r.label} className={cx('flex items-center gap-1.5', ok ? 'text-emerald-700' : 'text-gris')}>
            {ok ? <Check className="size-3.5" /> : <X className="size-3.5" />}{r.label}
          </li>
        )
      })}
    </ul>
  )
}
