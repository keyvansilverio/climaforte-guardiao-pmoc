import React, { useState } from 'react'
import {
  Wrench,
  CalendarClock,
  RefreshCw,
  Plus,
  Copy,
  Check,
  Download,
  FileSpreadsheet,
  BellRing,
  CheckCircle2,
  X,
  Loader2,
  Search,
  AlertCircle,
} from 'lucide-react'
import { api } from '../api'
import {
  formatBRL,
  formatBRLFull,
  formatDateBR,
  formatMonthShort,
  formatPercent,
  copyToClipboard,
  getCategoryLabel,
  BILLING_STATUS_OPTIONS,
  getBillingStatusMeta,
} from '../utils/format'

function getCategoryBadgeCls(cat) {
  switch (cat) {
    case 'PECA_EXCLUIDA':
    case 'PECAS_EXCLUIDAS':
      return 'bg-rose-50 text-rose-700 border-rose-200'
    case 'FRANQUIA_EXCEDIDA':
      return 'bg-amber-50 text-amber-800 border-amber-200'
    case 'DANO_TERCEIRO':
      return 'bg-purple-50 text-purple-700 border-purple-200'
    case 'FORA_DO_ANEXO':
    case 'EQUIPAMENTO_FORA_ANEXO':
      return 'bg-blue-50 text-blue-700 border-blue-200'
    case 'TETO_EXCEDIDO':
      return 'bg-orange-50 text-orange-800 border-orange-200'
    case 'COBERTO':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200'
    default:
      return 'bg-slate-100 text-slate-700 border-slate-200'
  }
}

export default function AuditAndIpca({
  subTab,
  onSubTabChange,
  workOrders,
  ipcaList,
  contracts,
  loading,
  onDataChanged,
  onToast,
}) {
  // OS filters
  const [onlyBillable, setOnlyBillable] = useState(true)
  const [statusFilter, setStatusFilter] = useState('')
  const [osQuery, setOsQuery] = useState('')
  const [auditing, setAuditing] = useState(false)
  const [updatingOs, setUpdatingOs] = useState(null)
  const [copiedKey, setCopiedKey] = useState(null)

  // Simulate new OS modal
  const [simModalOpen, setSimModalOpen] = useState(false)
  const [simSubmitting, setSimSubmitting] = useState(false)
  const [simForm, setSimForm] = useState({
    contract_id: contracts?.[0]?.contrato_id || 'PMOC-001',
    tipo_os_auvo: 'CORRETIVA',
    data_exec: '2026-12-29',
    tag_equipamento: '',
    descricao_tecnico: '',
    peca_custo_est_rs: '0',
  })

  // IPCA filters
  const [ipcaFilter, setIpcaFilter] = useState('TODOS')
  const [ipcaQuery, setIpcaQuery] = useState('')
  const [notifyingId, setNotifyingId] = useState(null)

  const osList = Array.isArray(workOrders) ? workOrders : []
  const ipcaItems = Array.isArray(ipcaList) ? ipcaList : []
  const contractOptions = Array.isArray(contracts) ? contracts : []

  // Filtered OS
  const filteredOs = osList.filter((wo) => {
    if (onlyBillable && !wo.faturavel_extra) return false
    if (statusFilter && wo.status_faturamento !== statusFilter) return false
    if (osQuery.trim()) {
      const q = osQuery.trim().toLowerCase()
      return (
        wo.os_num?.toLowerCase().includes(q) ||
        wo.cliente_nome?.toLowerCase().includes(q) ||
        wo.descricao_tecnico?.toLowerCase().includes(q) ||
        wo.motivo_resumido?.toLowerCase().includes(q) ||
        wo.tag_equipamento?.toLowerCase().includes(q)
      )
    }
    return true
  })

  const totalBillableOs = osList.filter((w) => w.faturavel_extra)
  const totalBillableValue = totalBillableOs.reduce(
    (sum, w) => sum + (Number(w.valor_estimado_faturavel_rs) || 0),
    0,
  )
  const totalAlreadyBilled = totalBillableOs
    .filter((w) => w.status_faturamento === 'FATURADO')
    .reduce(
      (sum, w) =>
        sum +
        (Number(w.valor_faturado_extra_rs) ||
          Number(w.valor_estimado_faturavel_rs) ||
          0),
      0,
    )

  // Filtered IPCA
  const overdueOnly = ipcaItems.filter((i) => i.status_ipca === 'ATRASADO')
  const upcomingOnly = ipcaItems.filter((i) => i.status_ipca === 'VENCE_30D')
  const totalIpcaMonthlyLoss = overdueOnly.reduce(
    (sum, i) => sum + (Number(i.perda_mensal_rs) || 0),
    0,
  )

  const filteredIpca = ipcaItems.filter((item) => {
    if (ipcaFilter === 'ATRASADO' && item.status_ipca !== 'ATRASADO')
      return false
    if (ipcaFilter === 'VENCE_30D' && item.status_ipca !== 'VENCE_30D')
      return false
    if (
      ipcaFilter === 'NAO_NOTIFICADO' &&
      item.status_ipca_notificacao === 'NOTIFICADO'
    )
      return false
    if (ipcaQuery.trim()) {
      const q = ipcaQuery.trim().toLowerCase()
      return (
        item.cliente_nome?.toLowerCase().includes(q) ||
        item.cnpj?.toLowerCase().includes(q) ||
        item.contrato_id?.toLowerCase().includes(q)
      )
    }
    return true
  })

  const handleRerunAudit = async () => {
    setAuditing(true)
    try {
      const res = await api.runWorkOrderAudit()
      onToast?.(
        `Auditoria concluída: ${res.total_faturaveis_extra} OS extras identificadas (${formatBRL(res.valor_total_estimado_rs)}).`,
        'success',
      )
      await onDataChanged?.()
    } catch (err) {
      onToast?.(err.message || 'Erro ao executar auditoria.', 'error')
    } finally {
      setAuditing(false)
    }
  }

  const handleStatusChange = async (wo, nextStatus) => {
    setUpdatingOs(wo.os_num)
    try {
      const payload = { status_faturamento: nextStatus }
      if (nextStatus === 'FATURADO' && (!wo.valor_faturado_extra_rs || wo.valor_faturado_extra_rs <= 0)) {
        payload.valor_faturado_extra_rs = wo.valor_estimado_faturavel_rs
      }
      await api.updateWorkOrderStatus(wo.os_num, payload)
      onToast?.(
        `Status da ${wo.os_num} atualizado para "${getBillingStatusMeta(nextStatus).label}".`,
        'success',
      )
      await onDataChanged?.()
    } catch (err) {
      onToast?.(err.message || 'Erro ao atualizar status da OS.', 'error')
    } finally {
      setUpdatingOs(null)
    }
  }

  const handleCopy = async (key, text, label = 'Copiado!') => {
    if (!text) {
      onToast?.('Nenhum texto disponível para cópia.', 'info')
      return
    }
    const ok = await copyToClipboard(text)
    if (ok) {
      setCopiedKey(key)
      onToast?.(label, 'success')
      setTimeout(() => setCopiedKey(null), 2000)
    } else {
      onToast?.('Não foi possível copiar.', 'error')
    }
  }

  const handleSimulateSubmit = async (e) => {
    e.preventDefault()
    if (!simForm.descricao_tecnico.trim()) {
      onToast?.('Descreva o relato do técnico para simular a auditoria.', 'error')
      return
    }
    setSimSubmitting(true)
    try {
      const created = await api.createWorkOrder({
        contract_id: simForm.contract_id,
        tipo_os_auvo: simForm.tipo_os_auvo,
        data_exec: simForm.data_exec,
        tag_equipamento: simForm.tag_equipamento.trim() || null,
        descricao_tecnico: simForm.descricao_tecnico.trim(),
        peca_custo_est_rs: Number(simForm.peca_custo_est_rs) || 0,
      })
      setSimModalOpen(false)
      setSimForm((prev) => ({
        ...prev,
        tag_equipamento: '',
        descricao_tecnico: '',
        peca_custo_est_rs: '0',
      }))
      onToast?.(
        created.faturavel_extra
          ? `Nova ${created.os_num} sinalizada como FATURÁVEL (${formatBRLFull(created.valor_estimado_faturavel_rs)})!`
          : `Nova ${created.os_num} auditada como COBERTA pelo contrato.`,
        created.faturavel_extra ? 'success' : 'info',
      )
      if (!created.faturavel_extra) setOnlyBillable(false)
      await onDataChanged?.()
    } catch (err) {
      onToast?.(err.message || 'Erro ao simular nova OS.', 'error')
    } finally {
      setSimSubmitting(false)
    }
  }

  const handleMarkIpcaNotified = async (item) => {
    setNotifyingId(item.contrato_id)
    try {
      await api.markIpcaNotified(item.contrato_id)
      onToast?.(
        `${item.cliente_nome} marcado como notificado para reajuste IPCA.`,
        'success',
      )
      await onDataChanged?.()
    } catch (err) {
      onToast?.(err.message || 'Erro ao marcar notificação.', 'error')
    } finally {
      setNotifyingId(null)
    }
  }

  const openSimulateModal = () => {
    if (contractOptions.length > 0 && !contractOptions.some((c) => c.contrato_id === simForm.contract_id)) {
      setSimForm((prev) => ({
        ...prev,
        contract_id: contractOptions[0].contrato_id,
      }))
    }
    setSimModalOpen(true)
  }

  return (
    <div className="space-y-5">
      {/* Sub-tab Switcher */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="inline-flex rounded-xl bg-slate-200/80 p-1 self-start">
          <button
            type="button"
            onClick={() => onSubTabChange('os')}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs sm:text-sm font-bold transition-all ${
              subTab === 'os'
                ? 'bg-white text-navy-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Wrench className="w-4 h-4" />
            <span>Auditor de OS (Auvo)</span>
            <span className="px-1.5 py-0.5 rounded-full text-[11px] bg-rose-100 text-rose-700 tabular-nums">
              {totalBillableOs.length}
            </span>
          </button>

          <button
            type="button"
            onClick={() => onSubTabChange('ipca')}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs sm:text-sm font-bold transition-all ${
              subTab === 'ipca'
                ? 'bg-white text-navy-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <CalendarClock className="w-4 h-4" />
            <span>Reajustes IPCA</span>
            <span className="px-1.5 py-0.5 rounded-full text-[11px] bg-blue-100 text-blue-700 tabular-nums">
              {overdueOnly.length} atrasados
            </span>
          </button>
        </div>

        {/* Sub-tab specific quick actions */}
        {subTab === 'os' ? (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleRerunAudit}
              disabled={auditing}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs sm:text-sm font-bold shadow-sm transition-colors disabled:opacity-60"
            >
              <RefreshCw
                className={`w-4 h-4 ${auditing ? 'animate-spin' : ''}`}
              />
              <span>Re-executar Auditoria</span>
            </button>
            <button
              type="button"
              onClick={openSimulateModal}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-navy-900 hover:bg-navy-800 text-white text-xs sm:text-sm font-bold shadow-sm transition-colors"
            >
              <Plus className="w-4 h-4" />
              <span>Simular Nova OS</span>
            </button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <a
              href={api.exportUrls.executiveCsv}
              download
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs sm:text-sm font-bold shadow-sm"
            >
              <Download className="w-4 h-4" />
              <span>Exportar CSV</span>
            </a>
            <a
              href={api.exportUrls.offlineXlsx}
              download
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs sm:text-sm font-bold shadow-sm"
            >
              <FileSpreadsheet className="w-4 h-4" />
              <span>Exportar Planilha (.xlsx)</span>
            </a>
          </div>
        )}
      </div>

      {/* ====================================================== */}
      {/* SUB-TAB A: AUDITOR DE OS (AUVO)                        */}
      {/* ====================================================== */}
      {subTab === 'os' && (
        <div className="space-y-4">
          {/* Summary Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="bg-white rounded-xl border border-slate-200 p-4">
              <div className="text-xs font-semibold text-slate-500">
                Total OS Auditadas
              </div>
              <div className="text-2xl font-extrabold text-slate-900 tabular-nums mt-1">
                {osList.length}
              </div>
            </div>
            <div className="bg-white rounded-xl border border-rose-200 p-4">
              <div className="text-xs font-semibold text-rose-700">
                OS Faturáveis Extra
              </div>
              <div className="text-2xl font-extrabold text-rose-600 tabular-nums mt-1">
                {totalBillableOs.length}
              </div>
            </div>
            <div className="bg-white rounded-xl border border-emerald-200 p-4">
              <div className="text-xs font-semibold text-emerald-700">
                Potencial Faturável (Mês)
              </div>
              <div className="text-2xl font-extrabold text-emerald-700 tabular-nums mt-1">
                {formatBRL(totalBillableValue)}
              </div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-4">
              <div className="text-xs font-semibold text-slate-500">
                Já Faturado Extra
              </div>
              <div className="text-2xl font-extrabold text-slate-900 tabular-nums mt-1">
                {formatBRL(totalAlreadyBilled)}
              </div>
            </div>
          </div>

          {/* Filter Bar */}
          <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div className="relative flex-1 max-w-md">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={osQuery}
                onChange={(e) => setOsQuery(e.target.value)}
                placeholder="Buscar por OS, cliente, peça ou texto do técnico..."
                className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 text-xs sm:text-sm focus:outline-none focus:border-navy-900"
              />
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={onlyBillable}
                  onChange={(e) => setOnlyBillable(e.target.checked)}
                  className="rounded border-slate-300 text-navy-900"
                />
                Mostrar somente OS faturáveis extra
              </label>

              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-700 bg-white focus:outline-none focus:border-navy-900"
              >
                <option value="">Todos os status</option>
                {BILLING_STATUS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Work Orders Table */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse min-w-[960px]">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-[11px] uppercase tracking-wider text-slate-500">
                    <th className="py-3 px-4 font-bold">OS / Data</th>
                    <th className="py-3 px-4 font-bold">Cliente / Tag</th>
                    <th className="py-3 px-4 font-bold">
                      Relato do Técnico (Auvo)
                    </th>
                    <th className="py-3 px-4 font-bold">Motivo Detectado</th>
                    <th className="py-3 px-4 font-bold text-right">
                      Estimado Faturável
                    </th>
                    <th className="py-3 px-4 font-bold">Status Cobrança</th>
                    <th className="py-3 px-4 font-bold text-right">Ação</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs sm:text-sm">
                  {loading && osList.length === 0 && (
                    <tr>
                      <td
                        colSpan={7}
                        className="py-10 text-center text-slate-400"
                      >
                        Carregando ordens de serviço...
                      </td>
                    </tr>
                  )}
                  {!loading && filteredOs.length === 0 && (
                    <tr>
                      <td
                        colSpan={7}
                        className="py-10 text-center text-slate-500"
                      >
                        Nenhuma OS encontrada com os filtros atuais.
                      </td>
                    </tr>
                  )}
                  {filteredOs.map((wo) => {
                    const statusMeta = getBillingStatusMeta(
                      wo.status_faturamento,
                    )
                    const isCopied = copiedKey === `os-${wo.os_num}`
                    return (
                      <tr
                        key={wo.os_num}
                        className="hover:bg-slate-50/80 transition-colors align-top"
                      >
                        <td className="py-3.5 px-4 whitespace-nowrap">
                          <div className="font-mono font-extrabold text-navy-900 text-xs">
                            {wo.os_num}
                          </div>
                          <div className="text-[11px] text-slate-500 mt-0.5">
                            {formatDateBR(wo.data_exec)}
                          </div>
                          <span className="inline-block mt-1 px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-semibold">
                            {wo.tipo_os_auvo}
                          </span>
                        </td>

                        <td className="py-3.5 px-4 max-w-[190px]">
                          <div className="font-bold text-slate-900 text-xs sm:text-sm leading-snug">
                            {wo.cliente_nome}
                          </div>
                          <div className="text-[11px] text-slate-500 font-mono mt-0.5">
                            {wo.contract_id}
                            {wo.tag_equipamento
                              ? ` • ${wo.tag_equipamento}`
                              : ' • Sem tag'}
                          </div>
                        </td>

                        <td className="py-3.5 px-4 max-w-[290px]">
                          <p className="text-xs text-slate-700 leading-relaxed">
                            {wo.descricao_tecnico}
                          </p>
                          {wo.clausula_referencia && (
                            <div className="text-[11px] font-semibold text-indigo-700 mt-1">
                              Ref.: {wo.clausula_referencia}
                            </div>
                          )}
                          {wo.peca_custo_est_rs > 0 && (
                            <div className="text-[11px] text-slate-500 mt-0.5 tabular-nums">
                              Custo peça est.:{' '}
                              {formatBRLFull(wo.peca_custo_est_rs)}
                            </div>
                          )}
                        </td>

                        <td className="py-3.5 px-4 max-w-[220px]">
                          <span
                            className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold border ${getCategoryBadgeCls(
                              wo.categoria_motivo,
                            )}`}
                          >
                            {getCategoryLabel(wo.categoria_motivo)}
                          </span>
                          {wo.motivo_resumido && (
                            <p className="text-[11px] text-slate-600 mt-1 leading-snug">
                              {wo.motivo_resumido}
                            </p>
                          )}
                        </td>

                        <td className="py-3.5 px-4 text-right whitespace-nowrap">
                          {wo.faturavel_extra ? (
                            <div className="font-extrabold text-emerald-700 text-sm tabular-nums">
                              {formatBRLFull(wo.valor_estimado_faturavel_rs)}
                            </div>
                          ) : (
                            <div className="text-xs font-semibold text-slate-400">
                              Coberto (R$ 0)
                            </div>
                          )}
                        </td>

                        <td className="py-3.5 px-4 whitespace-nowrap">
                          {wo.faturavel_extra ? (
                            <select
                              value={wo.status_faturamento}
                              disabled={updatingOs === wo.os_num}
                              onChange={(e) =>
                                handleStatusChange(wo, e.target.value)
                              }
                              className={`px-2.5 py-1.5 rounded-lg border text-xs font-bold cursor-pointer focus:outline-none ${statusMeta.cls}`}
                            >
                              {BILLING_STATUS_OPTIONS.map((opt) => (
                                <option key={opt.value} value={opt.value}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <span className="px-2 py-1 rounded-lg bg-slate-100 text-slate-500 text-xs font-semibold">
                              Não Faturável
                            </span>
                          )}
                        </td>

                        <td className="py-3.5 px-4 text-right whitespace-nowrap">
                          {wo.faturavel_extra && wo.texto_orcamento_whatsapp ? (
                            <button
                              type="button"
                              onClick={() =>
                                handleCopy(
                                  `os-${wo.os_num}`,
                                  wo.texto_orcamento_whatsapp,
                                  `Copiado! Mensagem da ${wo.os_num} pronta para o WhatsApp.`,
                                )
                              }
                              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                                isCopied
                                  ? 'bg-emerald-600 text-white'
                                  : 'bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200'
                              }`}
                            >
                              {isCopied ? (
                                <>
                                  <Check className="w-3.5 h-3.5" />
                                  <span>Copiado!</span>
                                </>
                              ) : (
                                <>
                                  <Copy className="w-3.5 h-3.5" />
                                  <span>Copiar WhatsApp</span>
                                </>
                              )}
                            </button>
                          ) : (
                            <span className="text-xs text-slate-400">—</span>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ====================================================== */}
      {/* SUB-TAB B: REAJUSTES IPCA                              */}
      {/* ====================================================== */}
      {subTab === 'ipca' && (
        <div className="space-y-4">
          {/* Summary Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="bg-white rounded-xl border border-rose-200 p-4">
              <div className="text-xs font-semibold text-rose-700">
                Contratos IPCA Atrasados
              </div>
              <div className="text-2xl font-extrabold text-rose-600 tabular-nums mt-1">
                {overdueOnly.length}
              </div>
            </div>
            <div className="bg-white rounded-xl border border-amber-200 p-4">
              <div className="text-xs font-semibold text-amber-700">
                Vencem nos Próximos 30d
              </div>
              <div className="text-2xl font-extrabold text-amber-600 tabular-nums mt-1">
                {upcomingOnly.length}
              </div>
            </div>
            <div className="bg-white rounded-xl border border-emerald-200 p-4">
              <div className="text-xs font-semibold text-emerald-700">
                Ganho Mensal Recuperável
              </div>
              <div className="text-2xl font-extrabold text-emerald-700 tabular-nums mt-1">
                {formatBRL(totalIpcaMonthlyLoss)}
                <span className="text-xs font-semibold text-slate-400 ml-1">
                  /mês
                </span>
              </div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-4">
              <div className="text-xs font-semibold text-slate-500">
                Impacto Anualizado (12m)
              </div>
              <div className="text-2xl font-extrabold text-slate-900 tabular-nums mt-1">
                {formatBRL(totalIpcaMonthlyLoss * 12)}
              </div>
            </div>
          </div>

          {/* Filters */}
          <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div className="relative flex-1 max-w-md">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={ipcaQuery}
                onChange={(e) => setIpcaQuery(e.target.value)}
                placeholder="Buscar cliente ou CNPJ..."
                className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 text-xs sm:text-sm focus:outline-none focus:border-navy-900"
              />
            </div>

            <div className="flex flex-wrap gap-1.5">
              {[
                { id: 'TODOS', label: `Todos (${ipcaItems.length})` },
                { id: 'ATRASADO', label: `Atrasados (${overdueOnly.length})` },
                {
                  id: 'VENCE_30D',
                  label: `Próximos 30d (${upcomingOnly.length})`,
                },
                { id: 'NAO_NOTIFICADO', label: 'Aguardando Notificação' },
              ].map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setIpcaFilter(f.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition-colors ${
                    ipcaFilter === f.id
                      ? 'bg-navy-900 text-white border-navy-900'
                      : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>

          {/* IPCA Table */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse min-w-[980px]">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-[11px] uppercase tracking-wider text-slate-500">
                    <th className="py-3 px-4 font-bold">Cliente</th>
                    <th className="py-3 px-4 font-bold text-right">
                      Mensalidade Atual
                    </th>
                    <th className="py-3 px-4 font-bold">Aniversário / Ciclo</th>
                    <th className="py-3 px-4 font-bold text-right">
                      IPCA Acum.
                    </th>
                    <th className="py-3 px-4 font-bold text-right">
                      Novo Valor Sugerido
                    </th>
                    <th className="py-3 px-4 font-bold text-right">
                      Ganho Mensal
                    </th>
                    <th className="py-3 px-4 font-bold text-right">
                      Notificação
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs sm:text-sm">
                  {filteredIpca.length === 0 ? (
                    <tr>
                      <td
                        colSpan={7}
                        className="py-10 text-center text-slate-500"
                      >
                        Nenhum contrato encontrado para este filtro.
                      </td>
                    </tr>
                  ) : (
                    filteredIpca.map((item) => {
                      const isNotified =
                        item.status_ipca_notificacao === 'NOTIFICADO'
                      const isUpcoming = item.status_ipca === 'VENCE_30D'
                      const isCopied = copiedKey === `ipca-${item.contrato_id}`
                      return (
                        <tr
                          key={item.contrato_id}
                          className="hover:bg-slate-50/80 transition-colors"
                        >
                          <td className="py-3.5 px-4">
                            <div className="font-bold text-slate-900">
                              {item.cliente_nome}
                            </div>
                            <div className="text-[11px] text-slate-500 font-mono">
                              {item.contrato_id} • {item.cnpj}
                            </div>
                          </td>

                          <td className="py-3.5 px-4 text-right font-semibold text-slate-700 tabular-nums whitespace-nowrap">
                            {formatBRLFull(item.mensalidade_atual_rs)}
                          </td>

                          <td className="py-3.5 px-4 whitespace-nowrap">
                            <div className="flex items-center gap-1.5">
                              {isUpcoming ? (
                                <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-200">
                                  Vence em 30d
                                </span>
                              ) : (
                                <span
                                  className={`px-2 py-0.5 rounded-full text-[11px] font-bold border ${
                                    item.ciclos_atrasados >= 2
                                      ? 'bg-rose-50 text-rose-700 border-rose-200'
                                      : 'bg-blue-50 text-blue-700 border-blue-200'
                                  }`}
                                >
                                  {item.ciclos_atrasados}{' '}
                                  {item.ciclos_atrasados === 1
                                    ? 'ciclo atrasado'
                                    : 'ciclos atrasados'}
                                </span>
                              )}
                            </div>
                            <div className="text-[11px] text-slate-500 mt-0.5">
                              {item.indice_reajuste} •{' '}
                              {formatMonthShort(item.mes_aniversario_reajuste)}{' '}
                              (último: {item.ano_ultimo_reajuste})
                            </div>
                          </td>

                          <td className="py-3.5 px-4 text-right font-bold text-slate-800 tabular-nums whitespace-nowrap">
                            {formatPercent(item.percentual_acumulado, 2)}
                          </td>

                          <td className="py-3.5 px-4 text-right font-bold text-navy-900 tabular-nums whitespace-nowrap">
                            {formatBRLFull(item.novo_valor_sugerido_rs)}
                          </td>

                          <td className="py-3.5 px-4 text-right font-extrabold text-emerald-700 tabular-nums whitespace-nowrap">
                            +{formatBRLFull(item.perda_mensal_rs)}/mês
                          </td>

                          <td className="py-3.5 px-4 text-right whitespace-nowrap">
                            <div className="inline-flex items-center gap-1.5">
                              {item.texto_notificacao_cliente && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    handleCopy(
                                      `ipca-${item.contrato_id}`,
                                      item.texto_notificacao_cliente,
                                      `Copiado! Aviso de reajuste IPCA de ${item.cliente_nome}.`,
                                    )
                                  }
                                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold"
                                  title="Copiar texto de notificação"
                                >
                                  {isCopied ? (
                                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                                  ) : (
                                    <Copy className="w-3.5 h-3.5" />
                                  )}
                                  <span>Aviso</span>
                                </button>
                              )}

                              {isNotified ? (
                                <span className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs font-bold">
                                  <CheckCircle2 className="w-3.5 h-3.5" />
                                  Notificado
                                </span>
                              ) : (
                                <button
                                  type="button"
                                  disabled={notifyingId === item.contrato_id}
                                  onClick={() => handleMarkIpcaNotified(item)}
                                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-xs font-bold transition-colors disabled:opacity-60"
                                >
                                  {notifyingId === item.contrato_id ? (
                                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                  ) : (
                                    <BellRing className="w-3.5 h-3.5" />
                                  )}
                                  <span>Marcar Notificado</span>
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      )
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ====================================================== */}
      {/* MODAL: SIMULAR NOVA OS (LIVE AUDIT TEST)               */}
      {/* ====================================================== */}
      {simModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-sm"
            onClick={() => setSimModalOpen(false)}
          />
          <div className="relative z-10 w-full max-w-lg bg-white rounded-2xl shadow-2xl overflow-hidden">
            <div className="px-6 py-4 bg-navy-900 text-white flex items-center justify-between">
              <div>
                <h3 className="text-base font-bold">
                  Simular Nova OS do Auvo
                </h3>
                <p className="text-xs text-slate-300">
                  Teste ao vivo as regras contratuais e geração do texto de
                  WhatsApp
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSimModalOpen(false)}
                className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10"
                aria-label="Fechar modal"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form
              onSubmit={handleSimulateSubmit}
              className="p-6 space-y-4 text-sm"
            >
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  Cliente / Contrato PMOC
                </label>
                <select
                  value={simForm.contract_id}
                  onChange={(e) =>
                    setSimForm({ ...simForm, contract_id: e.target.value })
                  }
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 focus:outline-none focus:border-navy-900"
                >
                  {contractOptions.map((c) => (
                    <option key={c.contrato_id} value={c.contrato_id}>
                      {c.contrato_id} — {c.cliente_nome}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Tipo de OS
                  </label>
                  <select
                    value={simForm.tipo_os_auvo}
                    onChange={(e) =>
                      setSimForm({ ...simForm, tipo_os_auvo: e.target.value })
                    }
                    className="w-full px-3 py-2 rounded-xl border border-slate-300"
                  >
                    <option value="CORRETIVA">Corretiva</option>
                    <option value="EMERGENCIAL">Emergencial</option>
                    <option value="PREVENTIVA">Preventiva</option>
                    <option value="RETORNO">Retorno</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Data Execução
                  </label>
                  <input
                    type="date"
                    value={simForm.data_exec}
                    onChange={(e) =>
                      setSimForm({ ...simForm, data_exec: e.target.value })
                    }
                    className="w-full px-3 py-2 rounded-xl border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Custo Peça (R$)
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={simForm.peca_custo_est_rs}
                    onChange={(e) =>
                      setSimForm({
                        ...simForm,
                        peca_custo_est_rs: e.target.value,
                      })
                    }
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 tabular-nums"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  Tag do Equipamento (deixe em branco para testar fora do Anexo)
                </label>
                <input
                  type="text"
                  value={simForm.tag_equipamento}
                  onChange={(e) =>
                    setSimForm({ ...simForm, tag_equipamento: e.target.value })
                  }
                  placeholder="Ex.: VRF-01, CHILLER-01 ou vazio"
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 focus:outline-none focus:border-navy-900"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  Relato do Técnico em Campo
                </label>
                <textarea
                  rows={3}
                  required
                  value={simForm.descricao_tecnico}
                  onChange={(e) =>
                    setSimForm({
                      ...simForm,
                      descricao_tecnico: e.target.value,
                    })
                  }
                  placeholder="Ex.: Troca de placa inversora queimada no VRF / Tubulação perfurada por obra de terceiro..."
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 focus:outline-none focus:border-navy-900"
                />
              </div>

              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 flex items-start gap-2 text-xs text-slate-600">
                <AlertCircle className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                <span>
                  O motor de auditoria verifica automaticamente franquia de
                  visitas, tag do anexo, peças excluídas, teto e danos de
                  terceiros.
                </span>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setSimModalOpen(false)}
                  className="px-4 py-2 rounded-xl border border-slate-300 text-slate-700 font-bold text-xs sm:text-sm hover:bg-slate-50"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={simSubmitting}
                  className="inline-flex items-center gap-2 px-5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs sm:text-sm disabled:opacity-60"
                >
                  {simSubmitting ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Plus className="w-4 h-4" />
                  )}
                  <span>Registrar e Auditar OS</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
