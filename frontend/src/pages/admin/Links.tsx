import { Check, CircleCheck, Clock, Copy, ExternalLink, RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { adminApi, type MacroArea, type Slot, type Submission } from '../../api'
import { Badge, Button, Card, useToast } from '../../components/ui'
import { fmtDate } from '../../lib'
import { useAdmin } from './AdminLayout'

const linkFor = (a: MacroArea) => `${window.location.origin}/registro/${a.access_code}`

export default function Links() {
  const { areas, current, reload } = useAdmin()
  const toast = useToast()
  const [copied, setCopied] = useState<number | null>(null)
  const [slots, setSlots] = useState<Slot[]>([])
  const [subs, setSubs] = useState<Submission[]>([])

  useEffect(() => {
    if (!current) return
    adminApi.slots(current.id).then(setSlots)
    adminApi.submissions(current.id).then(setSubs).catch(() => setSubs([]))
  }, [current])
  const withSlots = areas.filter(a => slots.some(s => s.macro_area_id === a.id))
  const sent = withSlots.filter(a => subs.some(s => s.macro_area_id === a.id)).length

  async function copy(a: MacroArea) {
    await navigator.clipboard.writeText(linkFor(a))
    setCopied(a.id); setTimeout(() => setCopied(null), 1500)
  }

  async function regenerate(a: MacroArea) {
    if (!confirm(`¿Regenerar el enlace de ${a.name}? El enlace actual dejará de funcionar de inmediato.`)) return
    await adminApi.regenerate(a.id); await reload()
    toast('ok', `Nuevo enlace generado para ${a.name}`)
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold text-gov">Enlaces únicos por macro-área</h1>
        <p className="text-sm text-gris">Cada enlace solo permite ver y diligenciar las plazas de su área en el periodo activo.</p>
      </div>
      {current && withSlots.length > 0 && (
        <div className={`flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm ring-1 ${sent === withSlots.length ? 'bg-emerald-50 text-emerald-900 ring-emerald-200' : 'bg-white text-slate-700 ring-slate-200'}`}>
          {sent === withSlots.length ? <CircleCheck className="size-4 text-emerald-600" /> : <Clock className="size-4 text-gris" />}
          <span><b>{sent} de {withSlots.length}</b> macro-áreas subieron lo diligenciado en {current.name}.</span>
        </div>
      )}
      <div className="grid gap-3 lg:grid-cols-2">
        {areas.map(a => {
          const n = slots.filter(s => s.macro_area_id === a.id).length
          const sub = subs.find(s => s.macro_area_id === a.id)
          return (
            <Card key={a.id} className="p-4">
              <div className="mb-2 flex items-center gap-2">
                <h3 className="flex-1 font-semibold">{a.name}</h3>
                <Badge>{n} cupos</Badge>
              </div>
              {n > 0 && (sub
                ? <p className="mb-2 flex items-center gap-1.5 text-xs text-emerald-800"><CircleCheck className="size-3.5 text-emerald-600" />
                  Envió el {fmtDate(sub.submitted_at)} · {sub.filled} de {sub.filled + sub.empty} diligenciadas{sub.times > 1 && ` · ${sub.times} envíos`}</p>
                : <p className="mb-2 flex items-center gap-1.5 text-xs text-gris"><Clock className="size-3.5" />Pendiente de envío</p>)}
              <div className="flex items-center gap-2 rounded-lg bg-slate-50 px-3 py-2 ring-1 ring-slate-200">
                <code className="min-w-0 flex-1 truncate text-xs text-slate-700">/registro/{a.access_code}</code>
                <Button variant={copied === a.id ? 'secondary' : 'primary'} className="px-2.5 py-1.5" onClick={() => copy(a)} title="Copiar enlace">
                  {copied === a.id ? <><Check className="size-4 text-emerald-600" />Copiado</> : <><Copy className="size-4" />Copiar</>}
                </Button>
              </div>
              <div className="mt-2 flex items-center gap-2 text-xs text-gris">
                <span className="flex-1">Token generado {fmtDate(a.token_updated_at)}</span>
                <a className="inline-flex items-center gap-1 font-medium text-gov hover:underline" href={`/registro/${a.access_code}`} target="_blank" rel="noreferrer">
                  Abrir<ExternalLink className="size-3" /></a>
                <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => regenerate(a)}><RefreshCw className="size-3.5" />Regenerar</Button>
              </div>
            </Card>
          )
        })}
      </div>
    </div>
  )
}
