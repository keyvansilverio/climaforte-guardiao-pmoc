import React, { useState, useRef } from 'react'
import {
  Upload,
  FileText,
  CheckCircle2,
  AlertTriangle,
  SlidersHorizontal,
  ShieldCheck,
  BookOpen,
  X,
  Loader2,
  Save,
  Lock,
} from 'lucide-react'
import { api } from '../api'
import { formatBRL, formatBRLFull, formatMonthShort } from '../utils/format'

const COVERAGE_OPTIONS = [
  { value: 'SEM_PECAS', label: 'Sem Peças (Somente Mão de Obra)' },
  { value: 'DESGASTE_LEVE', label: 'Desgaste Leve (com Exclusões)' },
  { value: 'COM_TETO', label: 'Com Teto por Peça' },
  { value: 'INTEGRAL_COM_EXCLUSOES', label: 'Integral com Exclusões' },
]

export default function LegalQueue({
  contracts,
  loading,
  onDataChanged,
  onToast,
}) {
  const [filterTab, setFilterTab] = useState('PENDENTE_JURIDICO')
  const [searchText, setSearchText] = useState('')
  const [approvingId, setApprovingId] = useState(null)

  // PDF Upload state
  const [dragActive, setDragActive] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [extractResult, setExtractResult] = useState(null)
  const fileInputRef = useRef(null)

  // Edit drawer state
  const [editingContract, setEditingContract] = useState(null)
  const [editForm, setEditForm] = useState(null)
  const [savingEdit, setSavingEdit] = useState(false)

  const list = Array.isArray(contracts) ? contracts : []
  const pendingCount = list.filter(
    (c) => c.status_revisao !== 'APROVADO_JURIDICO',
  ).length
  const approvedCount = list.filter(
    (c) => c.status_revisao === 'APROVADO_JURIDICO',
  ).length

  const filtered = list.filter((c) => {
    if (
      filterTab === 'PENDENTE_JURIDICO' &&
      c.status_revisao === 'APROVADO_JURIDICO'
    ) {
      return false
    }
    if (
      filterTab === 'APROVADO_JURIDICO' &&
      c.status_revisao !== 'APROVADO_JURIDICO'
    ) {
      return false
    }
    if (searchText.trim()) {
      const q = searchText.trim().toLowerCase()
      return (
        c.cliente_nome?.toLowerCase().includes(q) ||
        c.cnpj?.toLowerCase().includes(q) ||
        c.contrato_id?.toLowerCase().includes(q)
      )
    }
    return true
  })

  const handleFileUpload = async (file) => {
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      onToast?.('Por favor, selecione um arquivo PDF (.pdf).', 'error')
      return
    }
    setUploading(true)
    setExtractResult(null)
    try {
      const res = await api.extractContractPdf(file)
      setExtractResult(res)
      setFilterTab('PENDENTE_JURIDICO')
      onToast?.(
        `Contrato "${res.contract?.cliente_nome || file.name}" extraído e enviado para revisão jurídica!`,
        'success',
      )
      await onDataChanged?.()
    } catch (err) {
      onToast?.(err.message || 'Erro ao processar o PDF do contrato.', 'error')
    } finally {
      setUploading(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }

  const handleApprove = async (contract) => {
    setApprovingId(contract.contrato_id)
    try {
      await api.approveContract(contract.contrato_id)
      onToast?.(
        `Contrato ${contract.cliente_nome} aprovado e liberado para o Atendimento!`,
        'success',
      )
      if (extractResult?.contract?.contrato_id === contract.contrato_id) {
        setExtractResult(null)
      }
      await onDataChanged?.()
    } catch (err) {
      onToast?.(err.message || 'Erro ao aprovar contrato.', 'error')
    } finally {
      setApprovingId(null)
    }
  }

  const openEditModal = (contract) => {
    const cov = contract.cobertura_pecas || {}
    setEditingContract(contract)
    setEditForm({
      mensalidade_atual_rs: contract.mensalidade_atual_rs ?? 0,
      mes_aniversario_reajuste: contract.mes_aniversario_reajuste ?? 1,
      ano_ultimo_reajuste: contract.ano_ultimo_reajuste ?? 2025,
      indice_reajuste: contract.indice_reajuste || 'IPCA',
      franquia_corretivas_mes:
        contract.franquia_corretivas_mes == null
          ? ''
          : String(contract.franquia_corretivas_mes),
      taxa_visita_excedente_rs: contract.taxa_visita_excedente_rs ?? 0,
      sla_horas_critico: contract.sla_horas_critico ?? 24,
      sla_suspende_sem_aprovacao: Boolean(contract.sla_suspende_sem_aprovacao),
      observacoes_juridico: contract.observacoes_juridico || '',
      tipo_cobertura: cov.tipo || 'DESGASTE_LEVE',
      teto_peca_rs:
        cov.teto_peca_rs == null ? '' : String(cov.teto_peca_rs),
      gas_kg_ano_incluido: cov.gas_kg_ano_incluido ?? 0,
      pecas_excluidas_text: (cov.pecas_excluidas || []).join(', '),
      dano_terceiro_excluido: Boolean(cov.dano_terceiro_excluido),
      clausula_dano_terceiro: cov.clausula_dano_terceiro || '',
      clausula_pecas: cov.clausula_pecas || '',
      resumo_texto: cov.resumo_texto || '',
    })
  }

  const handleSaveEdit = async (e) => {
    e.preventDefault()
    if (!editingContract || !editForm) return
    setSavingEdit(true)
    try {
      const pecasExcluidas = editForm.pecas_excluidas_text
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)

      const payload = {
        mensalidade_atual_rs: Number(editForm.mensalidade_atual_rs) || 0,
        mes_aniversario_reajuste: Number(editForm.mes_aniversario_reajuste) || 1,
        ano_ultimo_reajuste: Number(editForm.ano_ultimo_reajuste) || 2025,
        indice_reajuste: editForm.indice_reajuste || 'IPCA',
        franquia_corretivas_mes:
          editForm.franquia_corretivas_mes === ''
            ? null
            : Number(editForm.franquia_corretivas_mes),
        taxa_visita_excedente_rs: Number(editForm.taxa_visita_excedente_rs) || 0,
        sla_horas_critico: Number(editForm.sla_horas_critico) || 24,
        sla_suspende_sem_aprovacao: Boolean(editForm.sla_suspende_sem_aprovacao),
        observacoes_juridico: editForm.observacoes_juridico || null,
        cobertura_pecas: {
          tipo: editForm.tipo_cobertura,
          teto_peca_rs:
            editForm.teto_peca_rs === '' ? null : Number(editForm.teto_peca_rs),
          gas_kg_ano_incluido: Number(editForm.gas_kg_ano_incluido) || 0,
          pecas_excluidas: pecasExcluidas,
          dano_terceiro_excluido: Boolean(editForm.dano_terceiro_excluido),
          clausula_dano_terceiro: editForm.clausula_dano_terceiro || null,
          clausula_pecas: editForm.clausula_pecas || null,
          resumo_texto: editForm.resumo_texto || '',
        },
      }

      await api.updateContract(editingContract.contrato_id, payload)
      onToast?.(
        `Regras do contrato ${editingContract.cliente_nome} atualizadas!`,
        'success',
      )
      setEditingContract(null)
      await onDataChanged?.()
    } catch (err) {
      onToast?.(err.message || 'Erro ao salvar ajustes do contrato.', 'error')
    } finally {
      setSavingEdit(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Upload PDF Widget */}
      <section className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              Importar Novo Contrato PDF
            </h2>
            <p className="text-xs text-slate-500">
              Envie o PDF do contrato PMOC para extrair automaticamente regras
              de peças, franquia, reajuste e citações de cláusulas. Dados
              pessoais/bancários (CPF/PIX) são mascarados automaticamente.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1 rounded-full shrink-0">
            <Lock className="w-3.5 h-3.5" />
            Proteção LGPD Ativa
          </span>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault()
            setDragActive(true)
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragActive(false)
            const dropped = e.dataTransfer.files?.[0]
            if (dropped) handleFileUpload(dropped)
          }}
          className={`border-2 border-dashed rounded-2xl p-6 text-center transition-all ${
            dragActive
              ? 'border-emerald-500 bg-emerald-50/70'
              : 'border-slate-300 bg-slate-50/60 hover:border-slate-400'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            onChange={(e) => handleFileUpload(e.target.files?.[0])}
            className="hidden"
          />

          {uploading ? (
            <div className="flex flex-col items-center justify-center py-2 gap-2">
              <Loader2 className="w-8 h-8 text-emerald-600 animate-spin" />
              <div className="text-sm font-bold text-slate-800">
                Lendo contrato, ocultando dados sensíveis (LGPD) e extraindo
                cláusulas...
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center gap-2.5">
              <div className="w-12 h-12 rounded-2xl bg-navy-900 text-white flex items-center justify-center shadow-sm">
                <Upload className="w-6 h-6" />
              </div>
              <div>
                <p className="text-sm font-bold text-slate-900">
                  Arraste um contrato PDF aqui ou selecione do computador
                </p>
                <p className="text-xs text-slate-500 mt-0.5">
                  Suporta PDFs digitais e escaneados • Entra automaticamente na
                  fila Pendente do Jurídico
                </p>
              </div>
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="mt-1 inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-navy-900 hover:bg-navy-800 text-white text-xs sm:text-sm font-bold shadow-sm transition-colors"
              >
                <FileText className="w-4 h-4" />
                <span>Selecionar PDF do Contrato</span>
              </button>
            </div>
          )}
        </div>

        {/* Newly Extracted Result Notice + PII Scrubbing Banner */}
        {extractResult && (
          <div className="rounded-2xl border border-emerald-300 bg-emerald-50/80 p-4 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-2.5">
                <ShieldCheck className="w-5 h-5 text-emerald-700 shrink-0 mt-0.5" />
                <div className="text-xs sm:text-sm text-emerald-950 space-y-1">
                  <div className="font-bold">
                    Extração concluída:{' '}
                    {extractResult.contract?.cliente_nome} (
                    {extractResult.contract?.contrato_id})
                  </div>
                  <div className="text-emerald-800 font-medium">
                    {extractResult.pii_notice ||
                      `${extractResult.pii_scrubbed_count || 0} dado(s) sensível(is) mascarado(s) antes do armazenamento.`}
                  </div>
                  <div className="flex flex-wrap gap-2 pt-1 text-xs">
                    <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 font-semibold text-emerald-900">
                      Mensalidade:{' '}
                      {formatBRL(extractResult.contract?.mensalidade_atual_rs)}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 font-semibold text-emerald-900">
                      Exclusões:{' '}
                      {(
                        extractResult.contract?.cobertura_pecas
                          ?.pecas_excluidas || []
                      ).join(', ') || 'Verificar'}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 font-semibold text-slate-700">
                      Modo:{' '}
                      {extractResult.modo_extracao === 'ia_conectada'
                        ? 'IA Conectada'
                        : 'Análise Local'}
                    </span>
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setExtractResult(null)}
                className="p-1 rounded-lg text-emerald-700 hover:bg-emerald-100"
                aria-label="Fechar resumo da extração"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Filter Tabs + Search */}
      <section className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="inline-flex rounded-xl bg-slate-200/80 p-1 self-start">
          {[
            {
              id: 'PENDENTE_JURIDICO',
              label: 'Pendentes',
              count: pendingCount,
            },
            {
              id: 'APROVADO_JURIDICO',
              label: 'Aprovados',
              count: approvedCount,
            },
            { id: 'TODOS', label: 'Todos', count: list.length },
          ].map((tab) => {
            const active = filterTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilterTab(tab.id)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs sm:text-sm font-bold transition-all ${
                  active
                    ? 'bg-white text-navy-900 shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <span>{tab.label}</span>
                <span
                  className={`px-1.5 py-0.5 rounded-full text-[11px] tabular-nums ${
                    active
                      ? 'bg-navy-900 text-white'
                      : 'bg-slate-300/70 text-slate-700'
                  }`}
                >
                  {tab.count}
                </span>
              </button>
            )
          })}
        </div>

        <input
          type="text"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          placeholder="Filtrar por cliente, CNPJ ou código..."
          className="px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-sm w-full sm:w-72 focus:outline-none focus:border-navy-900"
        />
      </section>

      {/* Contract Review Cards */}
      {loading && list.length === 0 ? (
        <div className="space-y-4 animate-pulse">
          {[...Array(3)].map((_, i) => (
            <div key={i} className="h-56 bg-slate-200 rounded-2xl" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center">
          <CheckCircle2 className="w-10 h-10 text-emerald-500 mx-auto mb-2" />
          <div className="text-base font-bold text-slate-900">
            Nenhum contrato nesta aba
          </div>
          <p className="text-xs text-slate-500 mt-1">
            {filterTab === 'PENDENTE_JURIDICO'
              ? 'Todos os contratos já foram revisados pelo Jurídico.'
              : 'Tente alterar o filtro ou a busca.'}
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {filtered.map((c) => {
            const isApproved = c.status_revisao === 'APROVADO_JURIDICO'
            const cov = c.cobertura_pecas || {}
            const isLowConfidence = Boolean(c.confianca_baixa_motivo)
            const isApproving = approvingId === c.contrato_id

            return (
              <article
                key={c.contrato_id}
                className={`bg-white rounded-2xl border shadow-sm overflow-hidden ${
                  isLowConfidence && !isApproved
                    ? 'border-amber-300 ring-1 ring-amber-200/70'
                    : 'border-slate-200'
                }`}
              >
                {/* Card Header */}
                <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                        {c.contrato_id}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold border ${
                          isApproved
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            : 'bg-amber-50 text-amber-800 border-amber-200'
                        }`}
                      >
                        {isApproved ? (
                          <CheckCircle2 className="w-3.5 h-3.5" />
                        ) : (
                          <AlertTriangle className="w-3.5 h-3.5" />
                        )}
                        {isApproved
                          ? 'Aprovado pelo Jurídico'
                          : 'Pendente de Aprovação'}
                      </span>
                      {isLowConfidence && (
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-rose-50 text-rose-700 border border-rose-200">
                          <AlertTriangle className="w-3.5 h-3.5" />
                          Baixa Confiança / Revisão Manual
                        </span>
                      )}
                    </div>
                    <h3 className="text-base sm:text-lg font-extrabold text-slate-900">
                      {c.cliente_nome}
                    </h3>
                    <div className="text-xs text-slate-500 flex flex-wrap gap-x-3 gap-y-1">
                      <span>CNPJ: {c.cnpj}</span>
                      <span>
                        Mensalidade:{' '}
                        <strong className="text-slate-800 tabular-nums">
                          {formatBRL(c.mensalidade_atual_rs)}
                        </strong>
                      </span>
                      <span>
                        Reajuste: {c.indice_reajuste} (
                        {formatMonthShort(c.mes_aniversario_reajuste)} • último:{' '}
                        {c.ano_ultimo_reajuste})
                      </span>
                    </div>
                  </div>

                  {/* Action Buttons */}
                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => openEditModal(c)}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs sm:text-sm font-bold transition-colors"
                    >
                      <SlidersHorizontal className="w-4 h-4" />
                      <span>Ajustar Regras</span>
                    </button>

                    {!isApproved && (
                      <button
                        type="button"
                        onClick={() => handleApprove(c)}
                        disabled={isApproving}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs sm:text-sm font-bold shadow-sm transition-colors disabled:opacity-60"
                      >
                        {isApproving ? (
                          <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                          <CheckCircle2 className="w-4 h-4" />
                        )}
                        <span>Aprovar Contrato</span>
                      </button>
                    )}
                  </div>
                </div>

                {/* Low Confidence Alert Banner */}
                {isLowConfidence && (
                  <div className="px-4 sm:px-5 py-2.5 bg-amber-50 border-b border-amber-200 flex items-start gap-2 text-xs text-amber-900">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <div>
                      <span className="font-bold">Alerta de leitura PDF: </span>
                      {c.confianca_baixa_motivo}
                    </div>
                  </div>
                )}

                {/* Extracted Rules Summary Grid */}
                <div className="p-4 sm:p-5 space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                    <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                      <div className="text-slate-500 font-medium">
                        Cobertura de Peças
                      </div>
                      <div className="font-bold text-slate-900 mt-0.5">
                        {COVERAGE_OPTIONS.find((o) => o.value === cov.tipo)
                          ?.label || cov.tipo}
                      </div>
                      {cov.teto_peca_rs != null && cov.teto_peca_rs > 0 && (
                        <div className="text-slate-600 mt-0.5 tabular-nums">
                          Teto: {formatBRLFull(cov.teto_peca_rs)}
                        </div>
                      )}
                    </div>

                    <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                      <div className="text-slate-500 font-medium">
                        Franquia de Visitas
                      </div>
                      <div className="font-bold text-slate-900 mt-0.5">
                        {c.franquia_corretivas_mes != null
                          ? `${c.franquia_corretivas_mes} corretivas / mês`
                          : 'Ilimitada (Anexo)'}
                      </div>
                      {c.taxa_visita_excedente_rs > 0 && (
                        <div className="text-slate-600 mt-0.5 tabular-nums">
                          Excedente: {formatBRLFull(c.taxa_visita_excedente_rs)}
                        </div>
                      )}
                    </div>

                    <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                      <div className="text-slate-500 font-medium">
                        Dano de Terceiro
                      </div>
                      <div
                        className={`font-bold mt-0.5 ${
                          cov.dano_terceiro_excluido
                            ? 'text-rose-700'
                            : 'text-slate-900'
                        }`}
                      >
                        {cov.dano_terceiro_excluido
                          ? 'Excluído da Cobertura'
                          : 'Verificar Cláusula'}
                      </div>
                      {cov.clausula_dano_terceiro && (
                        <div className="text-slate-600 mt-0.5">
                          {cov.clausula_dano_terceiro}
                        </div>
                      )}
                    </div>

                    <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                      <div className="text-slate-500 font-medium">
                        SLA & Multa
                      </div>
                      <div className="font-bold text-slate-900 mt-0.5">
                        {c.sla_horas_critico}h crítico
                        {c.sla_suspende_sem_aprovacao
                          ? ' (pausa s/ aprov.)'
                          : ''}
                      </div>
                      <div className="text-slate-600 mt-0.5 truncate">
                        {c.tem_multa_financeira
                          ? c.descricao_multa || 'Multa contratual'
                          : 'Sem multa'}
                      </div>
                    </div>
                  </div>

                  {/* Excluded Parts */}
                  {cov.pecas_excluidas && cov.pecas_excluidas.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-xs font-semibold text-slate-500 mr-1">
                        Peças excluídas:
                      </span>
                      {cov.pecas_excluidas.map((p) => (
                        <span
                          key={p}
                          className="px-2 py-0.5 rounded-md text-xs font-bold bg-rose-50 text-rose-700 border border-rose-200"
                        >
                          {p}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Highlighted PDF Citations */}
                  {c.citacoes_pdf && c.citacoes_pdf.length > 0 && (
                    <div className="rounded-xl border border-indigo-200/80 bg-indigo-50/40 p-3.5 space-y-2">
                      <div className="flex items-center gap-1.5 text-xs font-bold text-indigo-950">
                        <BookOpen className="w-4 h-4 text-indigo-600" />
                        <span>Citações Originais do Contrato (PDF)</span>
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                        {c.citacoes_pdf.map((cit, idx) => (
                          <div
                            key={`${cit.campo}-${idx}`}
                            className="bg-white rounded-lg p-2.5 border border-indigo-100 text-xs space-y-1"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-bold text-indigo-900">
                                {cit.clausula || cit.campo}
                              </span>
                              <span className="px-1.5 py-0.5 rounded bg-indigo-100 text-indigo-800 font-bold text-[11px] shrink-0">
                                Pág. {cit.pagina}
                              </span>
                            </div>
                            <p className="text-slate-700 italic leading-relaxed">
                              &ldquo;{cit.trecho}&rdquo;
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {c.observacoes_juridico && (
                    <div className="text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
                      <strong className="text-slate-800">
                        Obs. Jurídico:{' '}
                      </strong>
                      {c.observacoes_juridico}
                    </div>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}

      {/* Adjust Rules Drawer / Modal */}
      {editingContract && editForm && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div
            className="fixed inset-0 bg-slate-950/50 backdrop-blur-sm"
            onClick={() => setEditingContract(null)}
          />
          <div className="relative z-10 w-full max-w-xl bg-white h-full shadow-2xl flex flex-col">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-navy-900 text-white">
              <div>
                <div className="text-xs text-slate-300 font-mono">
                  {editingContract.contrato_id}
                </div>
                <h3 className="text-base font-bold">
                  Ajustar Regras — {editingContract.cliente_nome}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setEditingContract(null)}
                className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10"
                aria-label="Fechar"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form
              onSubmit={handleSaveEdit}
              className="flex-1 overflow-y-auto p-6 space-y-4 text-sm"
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Mensalidade Atual (R$)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={editForm.mensalidade_atual_rs}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        mensalidade_atual_rs: e.target.value,
                      })
                    }
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 focus:outline-none focus:border-navy-900 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Modalidade de Cobertura
                  </label>
                  <select
                    value={editForm.tipo_cobertura}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        tipo_cobertura: e.target.value,
                      })
                    }
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 focus:outline-none focus:border-navy-900"
                  >
                    {COVERAGE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Teto de Peças (R$ — deixe vazio se não houver)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={editForm.teto_peca_rs}
                    onChange={(e) =>
                      setEditForm({ ...editForm, teto_peca_rs: e.target.value })
                    }
                    placeholder="Ex.: 400 ou 1500"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 focus:outline-none focus:border-navy-900 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Gás Incluso/Ano (kg)
                  </label>
                  <input
                    type="number"
                    step="0.5"
                    min="0"
                    value={editForm.gas_kg_ano_incluido}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        gas_kg_ano_incluido: e.target.value,
                      })
                    }
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 focus:outline-none focus:border-navy-900 tabular-nums"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  Peças Excluídas (separadas por vírgula)
                </label>
                <input
                  type="text"
                  value={editForm.pecas_excluidas_text}
                  onChange={(e) =>
                    setEditForm({
                      ...editForm,
                      pecas_excluidas_text: e.target.value,
                    })
                  }
                  placeholder="Ex.: compressor, placa eletrônica, inversora, serpentina"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 focus:outline-none focus:border-navy-900"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Franquia Corretivas/Mês (vazio = ilimitada)
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={editForm.franquia_corretivas_mes}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        franquia_corretivas_mes: e.target.value,
                      })
                    }
                    placeholder="Ex.: 3"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 focus:outline-none focus:border-navy-900 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Taxa Visita Excedente (R$)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={editForm.taxa_visita_excedente_rs}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        taxa_visita_excedente_rs: e.target.value,
                      })
                    }
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 focus:outline-none focus:border-navy-900 tabular-nums"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Mês Reajuste (1-12)
                  </label>
                  <input
                    type="number"
                    min="1"
                    max="12"
                    value={editForm.mes_aniversario_reajuste}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        mes_aniversario_reajuste: e.target.value,
                      })
                    }
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Ano Último Reajuste
                  </label>
                  <input
                    type="number"
                    min="2020"
                    max="2030"
                    value={editForm.ano_ultimo_reajuste}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        ano_ultimo_reajuste: e.target.value,
                      })
                    }
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    SLA Crítico (h)
                  </label>
                  <input
                    type="number"
                    min="1"
                    value={editForm.sla_horas_critico}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        sla_horas_critico: e.target.value,
                      })
                    }
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 tabular-nums"
                  />
                </div>
              </div>

              <div className="flex flex-col gap-2 pt-1">
                <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={editForm.dano_terceiro_excluido}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        dano_terceiro_excluido: e.target.checked,
                      })
                    }
                    className="rounded border-slate-300 text-navy-900"
                  />
                  Excluir danos causados por terceiros / obras / mau uso
                </label>
                <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={editForm.sla_suspende_sem_aprovacao}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        sla_suspende_sem_aprovacao: e.target.checked,
                      })
                    }
                    className="rounded border-slate-300 text-navy-900"
                  />
                  Prazo de SLA fica suspenso enquanto aguarda aprovação de
                  orçamento
                </label>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  Resumo da Cobertura para Atendimento
                </label>
                <textarea
                  rows={2}
                  value={editForm.resumo_texto}
                  onChange={(e) =>
                    setEditForm({ ...editForm, resumo_texto: e.target.value })
                  }
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 focus:outline-none focus:border-navy-900"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  Observações do Jurídico (Dra. Helena)
                </label>
                <textarea
                  rows={2}
                  value={editForm.observacoes_juridico}
                  onChange={(e) =>
                    setEditForm({
                      ...editForm,
                      observacoes_juridico: e.target.value,
                    })
                  }
                  placeholder="Anotações de revisão ou pontos de atenção..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 focus:outline-none focus:border-navy-900"
                />
              </div>

              <div className="pt-4 border-t border-slate-200 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setEditingContract(null)}
                  className="px-4 py-2 rounded-xl border border-slate-300 text-slate-700 font-bold text-xs sm:text-sm hover:bg-slate-50"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={savingEdit}
                  className="inline-flex items-center gap-2 px-5 py-2 rounded-xl bg-navy-900 hover:bg-navy-800 text-white font-bold text-xs sm:text-sm disabled:opacity-60"
                >
                  {savingEdit ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Save className="w-4 h-4" />
                  )}
                  <span>Salvar Regras</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
