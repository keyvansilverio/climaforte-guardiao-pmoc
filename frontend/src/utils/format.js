export function formatBRL(value, { decimals = 0 } = {}) {
  const num = Number(value ?? 0)
  if (Number.isNaN(num)) return 'R$ 0'
  return new Intl.NumberFormat('pt-BR', {
    style: 'currency',
    currency: 'BRL',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(num)
}

export function formatBRLFull(value) {
  return formatBRL(value, { decimals: 2 })
}

export function formatPercent(value, decimals = 1) {
  const num = Number(value ?? 0)
  if (Number.isNaN(num)) return '0%'
  return `${num.toFixed(decimals).replace('.', ',')}%`
}

export function formatDateBR(dateStr) {
  if (!dateStr) return '—'
  // Handle YYYY-MM-DD cleanly without timezone shift
  const isoMatch = String(dateStr).match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (isoMatch) {
    return `${isoMatch[3]}/${isoMatch[2]}/${isoMatch[1]}`
  }
  const d = new Date(dateStr)
  if (Number.isNaN(d.getTime())) return String(dateStr)
  return d.toLocaleDateString('pt-BR')
}

export const MONTHS_PT = [
  '',
  'Janeiro',
  'Fevereiro',
  'Março',
  'Abril',
  'Maio',
  'Junho',
  'Julho',
  'Agosto',
  'Setembro',
  'Outubro',
  'Novembro',
  'Dezembro',
]

export const MONTHS_SHORT_PT = [
  '',
  'Jan',
  'Fev',
  'Mar',
  'Abr',
  'Mai',
  'Jun',
  'Jul',
  'Ago',
  'Set',
  'Out',
  'Nov',
  'Dez',
]

export function formatMonthShort(m) {
  const idx = Number(m)
  return MONTHS_SHORT_PT[idx] || String(m || '—')
}

export async function copyToClipboard(text) {
  if (!text) return false
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // fallback below
  }
  try {
    const textarea = document.createElement('textarea')
    textarea.value = text
    textarea.style.position = 'fixed'
    textarea.style.left = '-9999px'
    document.body.appendChild(textarea)
    textarea.focus()
    textarea.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(textarea)
    return ok
  } catch {
    return false
  }
}

export const CATEGORY_LABELS = {
  PECA_EXCLUIDA: 'Peça Excluída',
  PECAS_EXCLUIDAS: 'Peças Excluídas',
  FRANQUIA_EXCEDIDA: 'Franquia Excedida',
  DANO_TERCEIRO: 'Dano de Terceiro',
  FORA_DO_ANEXO: 'Fora do Anexo',
  EQUIPAMENTO_FORA_ANEXO: 'Fora do Anexo',
  TETO_EXCEDIDO: 'Acima do Teto de Peças',
  REAJUSTE_IPCA: 'Reajuste IPCA',
  IPCA_ATRASADO: 'IPCA Atrasado',
  COBERTO: 'Coberto no Contrato',
  OUTRO: 'Fora de Cobertura',
}

export function getCategoryLabel(cat) {
  if (!cat) return 'Fora de Cobertura'
  return CATEGORY_LABELS[cat] || String(cat).replace(/_/g, ' ')
}

export const BILLING_STATUS_OPTIONS = [
  { value: 'PENDENTE', label: 'Pendente' },
  { value: 'ORCAMENTO_ENVIADO', label: 'Orçamento Enviado' },
  { value: 'APROVADO_CLIENTE', label: 'Aprovado Cliente' },
  { value: 'FATURADO', label: 'Faturado' },
]

export function getBillingStatusMeta(status) {
  switch (status) {
    case 'FATURADO':
      return {
        label: 'Faturado',
        cls: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      }
    case 'APROVADO_CLIENTE':
      return {
        label: 'Aprovado Cliente',
        cls: 'bg-blue-50 text-blue-700 border-blue-200',
      }
    case 'ORCAMENTO_ENVIADO':
      return {
        label: 'Orçamento Enviado',
        cls: 'bg-amber-50 text-amber-700 border-amber-200',
      }
    case 'NAO_FATURAVEL':
    case 'NAO_APLICAVEL':
      return {
        label: 'Não Faturável',
        cls: 'bg-slate-100 text-slate-600 border-slate-200',
      }
    case 'PENDENTE':
    default:
      return {
        label: 'Pendente',
        cls: 'bg-rose-50 text-rose-700 border-rose-200',
      }
  }
}
