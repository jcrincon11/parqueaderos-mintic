import { LoaderCircle, ServerCog, X } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useId, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(' ')
}

type Variant = 'primary' | 'secondary' | 'danger' | 'ghost'
const VARIANTS: Record<Variant, string> = {
  primary: 'bg-gov text-white hover:bg-gov-700 shadow-sm',
  secondary: 'bg-white text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50',
  danger: 'bg-white text-red-600 ring-1 ring-red-200 hover:bg-red-50',
  ghost: 'text-slate-600 hover:bg-slate-100',
}

export function Button({ variant = 'primary', loading, className, children, disabled, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean }) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={cx('inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition',
        'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-tic disabled:opacity-50 disabled:cursor-not-allowed',
        VARIANTS[variant], className)}
    >
      {loading && <LoaderCircle className="size-4 animate-spin" />}
      {children}
    </button>
  )
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cx('rounded-xl bg-white ring-1 ring-slate-200 shadow-sm', className)}>{children}</div>
}

const BADGE = {
  slate: 'bg-slate-100 text-slate-700 ring-slate-200',
  green: 'bg-sorteo-50 text-sorteo-800 ring-sorteo',
  amber: 'bg-amber-50 text-amber-800 ring-amber-200',
  red: 'bg-red-50 text-red-700 ring-red-200',
  indigo: 'bg-gov-50 text-gov ring-gov/20',
  tic: 'bg-tic-50 text-tic-700 ring-tic/60',
  emerald: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
}
export function Badge({ tone = 'slate', children, className }: { tone?: keyof typeof BADGE; children: ReactNode; className?: string }) {
  return <span className={cx('inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset whitespace-nowrap', BADGE[tone], className)}>{children}</span>
}

export function Toggle({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label?: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={checked} disabled={disabled} onClick={() => onChange(!checked)}
      className="inline-flex items-center gap-2 text-sm disabled:opacity-50">
      <span className={cx('relative h-6 w-11 rounded-full transition', checked ? 'bg-tic' : 'bg-slate-300')}>
        <span className={cx('absolute top-0.5 size-5 rounded-full bg-white shadow transition-all', checked ? 'left-5.5' : 'left-0.5')} />
      </span>
      {label && <span className="font-medium text-slate-700">{label}</span>}
    </button>
  )
}

/** true cuando `active` lleva más de `ms` en curso (p. ej. el servidor de Render despertando). */
export function useSlow(active: boolean, ms = 3000) {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    if (!active) { setSlow(false); return }
    const t = setTimeout(() => setSlow(true), ms)
    return () => clearTimeout(t)
  }, [active, ms])
  return slow
}

/** Aviso de "arranque en frío": el plan gratuito de Render suspende el backend por inactividad. */
export function SlowServerNotice({ active, className }: { active: boolean; className?: string }) {
  const slow = useSlow(active)
  if (!slow) return null
  return (
    <div role="status" className={cx('flex items-start gap-2 rounded-lg bg-tic-50 px-3 py-2.5 text-sm text-gov ring-1 ring-tic/60', className)}>
      <ServerCog className="mt-0.5 size-4 shrink-0 text-tic-700" />
      <span>Conectando con el servidor institucional, esto puede tardar hasta 45 segundos la primera vez…</span>
    </div>
  )
}

export function Spinner({ label = 'Cargando…', slowNotice }: { label?: string; slowNotice?: boolean }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-16 text-gris">
      <div className="flex items-center gap-2"><LoaderCircle className="size-5 animate-spin" />{label}</div>
      {slowNotice && <SlowServerNotice active className="max-w-md" />}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center text-sm text-gris">{children}</div>
}

export const inputCls = 'w-full rounded-lg border-0 bg-white px-2.5 py-1.5 text-sm ring-1 ring-slate-300 placeholder:text-slate-400 focus:ring-2 focus:ring-tic disabled:bg-slate-50 disabled:text-gris'

// --- Ventana modal --------------------------------------------------------------
/** Diálogo accesible: Esc o clic en el fondo cierran; bloquea el scroll de la página. */
export function Modal({ open, onClose, title, subtitle, children, footer, size = 'lg' }: {
  open: boolean; onClose: () => void; title: ReactNode; subtitle?: ReactNode; children: ReactNode
  footer?: ReactNode; size?: 'md' | 'lg' | 'xl'
}) {
  const titleId = useId()
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    window.addEventListener('keydown', onKey)
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = prev }
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-gov/50 p-3 backdrop-blur-[2px] sm:p-6"
      onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}>
      <div role="dialog" aria-modal="true" aria-labelledby={titleId}
        className={cx('my-auto flex max-h-[calc(100vh-1.5rem)] w-full flex-col overflow-hidden rounded-xl bg-slate-50 shadow-2xl ring-1 ring-slate-200 sm:max-h-[calc(100vh-3rem)]',
          size === 'md' ? 'max-w-lg' : size === 'lg' ? 'max-w-3xl' : 'max-w-5xl')}>
        <div className="flex items-start gap-3 border-b-4 border-tic bg-white px-5 py-4">
          <div className="min-w-0 flex-1">
            <h2 id={titleId} className="text-lg font-extrabold text-gov">{title}</h2>
            {subtitle && <div className="mt-0.5 text-sm text-gris">{subtitle}</div>}
          </div>
          <button type="button" onClick={onClose} className="rounded-lg p-1.5 text-gris hover:bg-slate-100 hover:text-gov" title="Cerrar (Esc)">
            <X className="size-5" /><span className="sr-only">Cerrar</span>
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto p-5">{children}</div>
        {footer && <div className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-200 bg-white px-5 py-3">{footer}</div>}
      </div>
    </div>
  )
}

// --- Toasts -----------------------------------------------------------------
type Toast = { id: number; tone: 'ok' | 'error' | 'warn'; text: string }
const ToastCtx = createContext<(tone: Toast['tone'], text: string) => void>(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const push = useCallback((tone: Toast['tone'], text: string) => {
    const id = Date.now() + Math.random()
    setToasts(t => [...t, { id, tone, text }])
    setTimeout(() => setToasts(t => t.filter(x => x.id !== id)), tone === 'ok' ? 2500 : 6000)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-4 right-4 z-50 flex w-80 flex-col gap-2" aria-live="polite">
        {toasts.map(t => (
          <div key={t.id} className={cx('rounded-lg px-4 py-3 text-sm shadow-lg ring-1',
            t.tone === 'ok' && 'bg-emerald-600 text-white ring-emerald-700',
            t.tone === 'error' && 'bg-red-600 text-white ring-red-700',
            t.tone === 'warn' && 'bg-amber-50 text-amber-900 ring-amber-300')}>{t.text}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}
