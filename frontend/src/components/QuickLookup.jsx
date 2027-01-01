import React, { useEffect, useState, useCallback } from 'react'
import {
  Search,
  Copy,
  Check,
  ShieldCheck,
  AlertTriangle,
  OctagonAlert,
  Wrench,
  Clock,
  Building2,
  Tag,
  MessageSquare,
  X,
  FileWarning,
} from 'lucide-react'
import { api } from '../api'
import {
  formatBRL,
  formatBRLFull,
  formatMonthShort,
  copyToClipboard,
} from '../utils/format'

const QUICK_CHIPS = [
  { label: 'MedPlus', query: 'MedPlus' },
  { label: 'SuperMix', query: 'SuperMix' },
  { label: 'Hotel Imperial', query: 'Hotel Imperial' },
  { label: 'Clínica Vida', query: 'Clínica Vida' },
  { label: 'Alpha Tower', query: 'Alpha Tower' },
  { label: 'BioAnálise', query: 'BioAnálise' },
]

const COVERAGE_TYPE_LABELS = {
  SEM_PECAS: 'Somente Mão de Obra (Peças Excluídas)',
  DESGASTE_LEVE: 'Desgaste Leve (com Exclusões)',
  COM_TETO: 'Cobertura com Teto por Peça',
  INTEGRAL_COM_EXCLUSOES: 'Integral com Exclusões Específicas',
}

function getTrafficLightStyle(semaforo) {
  switch (semaforo) {
    case 'VERDE':
      return {
        bg: 'bg-emerald-50 border-emerald-300 text-emerald-950',
        badge: 'bg-emerald-600 text-white',
        dot: 'bg-emerald-500',
        label: 'Coberto (com ressalvas claras)',
        icon: ShieldCheck,
        iconCls: 'text-emerald-600',
      }
    case 'VERMELHO':
      return {
        bg: 'bg-rose-50 border-rose-300 text-rose-950',
        badge: 'bg-rose-600 text-white',
        dot: 'bg-rose-500',
        label: 'Atenção Crítica — Fora de Cobertura / Franquia / Pendência',
        icon: OctagonAlert,
        iconCls: 'text-rose-600',
      }
    case 'AMARELO':
    default:
      return {
        bg: 'bg-amber-50 border-amber-300 text-amber-950',
        badge: 'bg-amber-500 text-white',
        dot: 'bg-amber-500',
        label: 'Atenção — Conferir Peças Excluídas ou Franquia',
        icon: AlertTriangle,
        iconCls: 'text-amber-600',
      }
  }
}

export default function QuickLookup({ onToast }) {
  const [query, setQuery] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(true)
  const [selectedId, setSelectedId] = useState(null)
  const [copiedId, setCopiedId] = useState(null)
  const [tagFilter, setTagFilter] = useState('')

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(query.trim())
    }, 220)
    return () => clearTimeout(timer)
  }, [query])

  const fetchLookup = useCallback(async (q) => {
    setLoading(true)
    try {
      const data = await api.lookupContracts(q)
      const list = Array.isArray(data) ? data : []
      setResults(list)
      setSelectedId((prev) => {
        if (prev && list.some((c) => c.contrato_id === prev)) return prev
        return list[0]?.contrato_id || null
      })
    } catch (err) {
      onToast?.(err.message || 'Erro ao buscar contratos', 'error')
    } finally {
      setLoading(false)
    }
  }, [onToast])

  useEffect(() => {
    fetchLookup(debouncedQuery)
  }, [debouncedQuery, fetchLookup])

  const selected =
    results.find((c) => c.contrato_id === selectedId) || results[0] || null

  const handleCopyWhatsApp = async (contract) => {
    if (!contract?.whatsapp_template_orcamento) return
    const ok = await copyToClipboard(contract.whatsapp_template_orcamento)
    if (ok) {
      setCopiedId(contract.contrato_id)
      onToast?.('Copiado! Texto pronto para colar no WhatsApp.', 'success')
      setTimeout(() => setCopiedId(null), 2200)
    } else {
      onToast?.('Não foi possível copiar automaticamente.', 'error')
    }
  }

  const filteredEquipments = (selected?.equipamentos_anexo || []).filter(
    (eq) => {
      if (!tagFilter.trim()) return true
      const q = tagFilter.trim().toLowerCase()
      return (
        eq.tag?.toLowerCase().includes(q) ||
        eq.tipo?.toLowerCase().includes(q) ||
        eq.modelo?.toLowerCase().includes(q) ||
        eq.local?.toLowerCase().includes(q)
      )
    },
  )

  return (
    <div className="space-y-5">
      {/* Search Header Card */}
      <section className="bg-white rounded-2xl border border-slate-200 p-4 sm:p-5 shadow-sm space-y-3.5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              Consulta Rápida antes de abrir OS ou aprovar peça
            </h2>
            <p className="text-xs text-slate-500">
              Busque pelo nome do cliente ou CNPJ para ver semáforo de
              cobertura, franquia do mês e equipamentos do anexo.
            </p>
          </div>
          <span className="text-xs font-semibold text-slate-500 tabular-nums shrink-0">
            {results.length}{' '}
            {results.length === 1 ? 'contrato encontrado' : 'contratos encontrados'}
          </span>
        </div>

        {/* Search Input */}
        <div className="relative">
          <Search className="w-5 h-5 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Digite o nome do cliente (ex.: MedPlus, SuperMix) ou CNPJ..."
            className="w-full pl-11 pr-10 py-3 rounded-xl border border-slate-300 bg-slate-50/70 focus:bg-white focus:border-navy-900 focus:ring-2 focus:ring-navy-900/10 outline-none text-sm font-medium transition-all"
          />
          {query && (
            <button
              type="button"
              onClick={() => setQuery('')}
              className="absolute right-3 top-1/2 -translate-y-1/2 p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/60"
              aria-label="Limpar busca"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Quick Filter Chips */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-slate-400 mr-1">
            Clientes-chave:
          </span>
          <button
            type="button"
            onClick={() => setQuery('')}
            className={`px-3 py-1 rounded-full text-xs font-semibold border transition-colors ${
              query === ''
                ? 'bg-navy-900 text-white border-navy-900'
                : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-100'
            }`}
          >
            Todos
          </button>
          {QUICK_CHIPS.map((chip) => {
            const active =
              query.trim().toLowerCase() === chip.query.toLowerCase()
            return (
              <button
                key={chip.label}
                type="button"
                onClick={() => setQuery(chip.query)}
                className={`px-3 py-1 rounded-full text-xs font-semibold border transition-colors ${
                  active
                    ? 'bg-emerald-600 text-white border-emerald-600'
                    : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                }`}
              >
                {chip.label}
              </button>
            )
          })}
        </div>
      </section>

      {/* Results Split View */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Left List */}
        <div className="lg:col-span-4 bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-100 bg-slate-50/70 flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Carteira PMOC
            </span>
            {loading && (
              <span className="text-xs text-slate-400">Buscando...</span>
            )}
          </div>

          <div className="divide-y divide-slate-100 max-h-[340px] lg:max-h-[700px] overflow-y-auto">
            {!loading && results.length === 0 && (
              <div className="p-6 text-center text-sm text-slate-500">
                Nenhum cliente encontrado para &ldquo;{query}&rdquo;.
              </div>
            )}

            {results.map((c) => {
              const tl = getTrafficLightStyle(c.semaforo_cobertura)
              const active = selected?.contrato_id === c.contrato_id
              const exceeded =
                c.franquia_corretivas_mes != null &&
                c.visitas_mes_atual > c.franquia_corretivas_mes
              return (
                <button
                  key={c.contrato_id}
                  type="button"
                  onClick={() => {
                    setSelectedId(c.contrato_id)
                    setTagFilter('')
                  }}
                  className={`w-full text-left px-4 py-3.5 transition-colors flex items-start gap-3 ${
                    active
                      ? 'bg-slate-100/90 border-l-4 border-l-navy-900'
                      : 'hover:bg-slate-50 border-l-4 border-l-transparent'
                  }`}
                >
                  <span
                    className={`w-3 h-3 rounded-full mt-1.5 shrink-0 ${tl.dot}`}
                    title={tl.label}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-bold text-slate-900 truncate">
                        {c.cliente_nome}
                      </span>
                      <span className="text-[11px] font-mono text-slate-400 shrink-0">
                        {c.contrato_id}
                      </span>
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5 truncate">
                      {c.cnpj} • {formatBRL(c.mensalidade_atual_rs)}/mês
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
                      {c.status_revisao !== 'APROVADO_JURIDICO' && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">
                          Aguardando Jurídico
                        </span>
                      )}
                      {exceeded && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-rose-100 text-rose-700">
                          Franquia Excedida ({c.visitas_mes_atual}/
                          {c.franquia_corretivas_mes})
                        </span>
                      )}
                      {c.ipca_atrasado && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-blue-100 text-blue-700">
                          IPCA Atrasado
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              )
            })}
          </div>
        </div>

        {/* Right Detail Panel */}
        <div className="lg:col-span-8 space-y-4">
          {!selected ? (
            <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-slate-500 text-sm">
              Selecione um cliente ao lado para consultar regras de cobertura.
            </div>
          ) : (
            (() => {
              const tl = getTrafficLightStyle(selected.semaforo_cobertura)
              const TlIcon = tl.icon
              const cov = selected.cobertura_pecas || {}
              const franquia = selected.franquia_corretivas_mes
              const visitas = selected.visitas_mes_atual || 0
              const franquiaExceeded = franquia != null && visitas > franquia
              const franquiaNear =
                franquia != null && !franquiaExceeded && visitas >= franquia
              const franquiaPct =
                franquia && franquia > 0
                  ? Math.min(100, Math.round((visitas / franquia) * 100))
                  : 0
              const isCopied = copiedId === selected.contrato_id

              return (
                <>
                  {/* Traffic Light Banner (Semáforo) */}
                  <div
                    className={`rounded-2xl border-2 p-4 sm:p-5 shadow-sm ${tl.bg}`}
                  >
                    <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                      <div className="flex items-start gap-3">
                        <TlIcon
                          className={`w-7 h-7 shrink-0 mt-0.5 ${tl.iconCls}`}
                        />
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span
                              className={`px-2.5 py-0.5 rounded-full text-xs font-extrabold uppercase tracking-wide ${tl.badge}`}
                            >
                              Semáforo {selected.semaforo_cobertura}
                            </span>
                            <span className="text-xs font-semibold opacity-80">
                              {selected.contrato_id} •{' '}
                              {selected.status_revisao === 'APROVADO_JURIDICO'
                                ? 'Validado pelo Jurídico'
                                : 'Pendente de Aprovação Jurídica'}
                            </span>
                          </div>
                          <h3 className="text-lg sm:text-xl font-extrabold mt-1">
                            {selected.cliente_nome}
                          </h3>
                          <p className="text-sm font-medium mt-1 leading-snug">
                            {selected.semaforo_motivo || tl.label}
                          </p>
                        </div>
                      </div>

                      <button
                        type="button"
                        onClick={() => handleCopyWhatsApp(selected)}
                        className={`inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl font-bold text-xs sm:text-sm shadow-sm transition-all shrink-0 ${
                          isCopied
                            ? 'bg-emerald-600 text-white'
                            : 'bg-navy-900 hover:bg-navy-800 text-white'
                        }`}
                      >
                        {isCopied ? (
                          <>
                            <Check className="w-4 h-4" />
                            <span>Copiado!</span>
                          </>
                        ) : (
                          <>
                            <Copy className="w-4 h-4" />
                            <span>Copiar texto de orçamento para WhatsApp</span>
                          </>
                        )}
                      </button>
                    </div>
                  </div>

                  {/* Franchise Meter + Key Contract Rules */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {/* Franquia de Visitas no Mês */}
                    <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-3">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <Clock className="w-4 h-4 text-slate-500" />
                          <h4 className="text-sm font-bold text-slate-900">
                            Franquia de Visitas no Mês
                          </h4>
                        </div>
                        {franquia != null ? (
                          <span
                            className={`text-xs font-extrabold px-2 py-0.5 rounded-full tabular-nums ${
                              franquiaExceeded
                                ? 'bg-rose-100 text-rose-700'
                                : franquiaNear
                                  ? 'bg-amber-100 text-amber-800'
                                  : 'bg-emerald-100 text-emerald-700'
                            }`}
                          >
                            {visitas} / {franquia} visitas
                            {franquiaExceeded
                              ? ' — EXCEDIDA!'
                              : franquiaNear
                                ? ' — NO LIMITE'
                                : ''}
                          </span>
                        ) : (
                          <span className="text-xs font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700">
                            Ilimitada (Anexo)
                          </span>
                        )}
                      </div>

                      {franquia != null ? (
                        <div className="space-y-2">
                          <div className="w-full h-3 bg-slate-100 rounded-full overflow-hidden">
                            <div
                              className={`h-full rounded-full transition-all ${
                                franquiaExceeded
                                  ? 'bg-rose-600'
                                  : franquiaNear
                                    ? 'bg-amber-500'
                                    : 'bg-emerald-500'
                              }`}
                              style={{ width: `${franquiaPct}%` }}
                            />
                          </div>
                          <div className="flex items-center justify-between text-xs text-slate-600">
                            <span>
                              Taxa por visita excedente:{' '}
                              <strong className="text-slate-900 tabular-nums">
                                {formatBRLFull(selected.taxa_visita_excedente_rs)}
                              </strong>
                            </span>
                            {franquiaExceeded && (
                              <span className="font-bold text-rose-600">
                                Cobrar visita avulsa!
                              </span>
                            )}
                          </div>
                        </div>
                      ) : (
                        <p className="text-xs text-slate-600">
                          Visitas corretivas ilimitadas para equipamentos
                          listados no Anexo ({visitas}{' '}
                          {visitas === 1 ? 'visita' : 'visitas'} registradas no
                          mês).
                        </p>
                      )}

                      <div className="pt-2 border-t border-slate-100 grid grid-cols-2 gap-2 text-xs">
                        <div className="bg-slate-50 rounded-lg p-2.5">
                          <div className="text-slate-500">SLA Crítico</div>
                          <div className="font-bold text-slate-900 mt-0.5">
                            {selected.sla_horas_critico}h{' '}
                            {selected.sla_suspende_sem_aprovacao
                              ? '(pausa s/ aprovação)'
                              : ''}
                          </div>
                        </div>
                        <div className="bg-slate-50 rounded-lg p-2.5">
                          <div className="text-slate-500">Multa SLA</div>
                          <div className="font-bold text-slate-900 mt-0.5 truncate">
                            {selected.tem_multa_financeira
                              ? selected.descricao_multa || 'Prevista em contrato'
                              : 'Sem multa financeira'}
                          </div>
                        </div>
                      </div>
                    </div>

                    {/* Cobertura de Peças & Dano de Terceiro */}
                    <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-3">
                      <div className="flex items-center gap-2">
                        <Wrench className="w-4 h-4 text-slate-500" />
                        <h4 className="text-sm font-bold text-slate-900">
                          Cobertura de Peças & Exclusões
                        </h4>
                      </div>

                      <div className="text-xs space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-slate-500">Modalidade:</span>
                          <span className="font-bold text-slate-900 text-right">
                            {COVERAGE_TYPE_LABELS[cov.tipo] || cov.tipo}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-slate-500">Teto de peças:</span>
                          <span className="font-bold text-slate-900 tabular-nums">
                            {cov.teto_peca_rs != null && cov.teto_peca_rs > 0
                              ? `Até ${formatBRLFull(cov.teto_peca_rs)}`
                              : cov.tipo === 'SEM_PECAS'
                                ? 'R$ 0,00 (Não cobre peças)'
                                : 'Sem teto fixo (ver exclusões)'}
                          </span>
                        </div>
                        {cov.gas_kg_ano_incluido > 0 && (
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-slate-500">
                              Gás refrigerante incluso:
                            </span>
                            <span className="font-bold text-slate-900">
                              Até {cov.gas_kg_ano_incluido} kg/ano (desgaste
                              natural)
                            </span>
                          </div>
                        )}
                      </div>

                      {/* Regra de Dano de Terceiro */}
                      <div
                        className={`rounded-xl px-3 py-2 text-xs border flex items-start gap-2 ${
                          cov.dano_terceiro_excluido
                            ? 'bg-rose-50/70 border-rose-200 text-rose-900'
                            : 'bg-slate-50 border-slate-200 text-slate-700'
                        }`}
                      >
                        <FileWarning className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
                        <div>
                          <span className="font-bold">
                            Dano de terceiro / obra / mau uso:{' '}
                          </span>
                          {cov.dano_terceiro_excluido
                            ? `EXCLUÍDO da cobertura${
                                cov.clausula_dano_terceiro
                                  ? ` (${cov.clausula_dano_terceiro})`
                                  : ''
                              }. Cobrar orçamento avulso.`
                            : 'Verificar condições especiais com o Jurídico.'}
                        </div>
                      </div>

                      {/* Peças Excluídas (Tags Vermelhas) */}
                      <div>
                        <div className="text-xs font-semibold text-slate-500 mb-1.5">
                          Peças Excluídas do Contrato:
                        </div>
                        {cov.pecas_excluidas &&
                        cov.pecas_excluidas.length > 0 ? (
                          <div className="flex flex-wrap gap-1.5">
                            {cov.pecas_excluidas.map((peca) => (
                              <span
                                key={peca}
                                className="inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-bold bg-rose-50 text-rose-700 border border-rose-200"
                              >
                                {peca}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="text-xs text-slate-500">
                            Nenhuma peça específica listada além do teto/anexo.
                          </span>
                        )}
                      </div>

                      {cov.resumo_texto && (
                        <p className="text-xs text-slate-600 bg-slate-50 rounded-lg p-2.5 border border-slate-100">
                          {cov.resumo_texto}
                        </p>
                      )}
                    </div>
                  </div>

                  {/* Equipamentos / Tags do Anexo */}
                  <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-3">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Tag className="w-4 h-4 text-slate-500" />
                        <h4 className="text-sm font-bold text-slate-900">
                          Equipamentos / Tags Cobertos no Anexo (
                          {(selected.equipamentos_anexo || []).length})
                        </h4>
                      </div>
                      {(selected.equipamentos_anexo || []).length > 3 && (
                        <input
                          type="text"
                          value={tagFilter}
                          onChange={(e) => setTagFilter(e.target.value)}
                          placeholder="Filtrar tag ou local..."
                          className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs w-full sm:w-52 focus:outline-none focus:border-navy-900"
                        />
                      )}
                    </div>

                    {filteredEquipments.length === 0 ? (
                      <div className="text-xs text-slate-500 bg-slate-50 rounded-xl p-4">
                        Nenhum equipamento encontrado neste filtro. Se a máquina
                        não possui tag no Anexo, solicitar aditivo ou orçamento
                        avulso!
                      </div>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs">
                          <thead>
                            <tr className="border-b border-slate-200 text-slate-500">
                              <th className="py-2 pr-3 font-semibold">Tag</th>
                              <th className="py-2 pr-3 font-semibold">
                                Equipamento / Modelo
                              </th>
                              <th className="py-2 pr-3 font-semibold">Local</th>
                              <th className="py-2 pr-3 font-semibold">
                                Capacidade
                              </th>
                              <th className="py-2 font-semibold">Anexo</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {filteredEquipments.map((eq) => (
                              <tr key={eq.tag} className="hover:bg-slate-50/70">
                                <td className="py-2.5 pr-3 font-mono font-bold text-navy-900 whitespace-nowrap">
                                  {eq.tag}
                                </td>
                                <td className="py-2.5 pr-3">
                                  <span className="font-semibold text-slate-800">
                                    {eq.tipo}
                                  </span>
                                  {eq.modelo && (
                                    <span className="text-slate-500">
                                      {' '}
                                      — {eq.modelo}
                                    </span>
                                  )}
                                </td>
                                <td className="py-2.5 pr-3 text-slate-600">
                                  {eq.local || '—'}
                                </td>
                                <td className="py-2.5 pr-3 text-slate-600 whitespace-nowrap">
                                  {eq.capacidade_btu_tr || '—'}
                                </td>
                                <td className="py-2.5 whitespace-nowrap">
                                  <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                                    {eq.anexo || 'Anexo I'}
                                  </span>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>

                  {/* WhatsApp Quote Preview Box + Info Strip */}
                  <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <MessageSquare className="w-4 h-4 text-emerald-600" />
                        <h4 className="text-sm font-bold text-slate-900">
                          Modelo de Mensagem para WhatsApp (envio manual pela
                          equipe)
                        </h4>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleCopyWhatsApp(selected)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold transition-colors"
                      >
                        {isCopied ? (
                          <>
                            <Check className="w-3.5 h-3.5" />
                            <span>Copiado!</span>
                          </>
                        ) : (
                          <>
                            <Copy className="w-3.5 h-3.5" />
                            <span>Copiar texto</span>
                          </>
                        )}
                      </button>
                    </div>

                    <pre className="whitespace-pre-wrap font-sans text-xs sm:text-sm text-slate-700 bg-emerald-50/50 border border-emerald-200/80 rounded-xl p-3.5 leading-relaxed">
                      {selected.whatsapp_template_orcamento}
                    </pre>

                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 pt-1">
                      <span className="flex items-center gap-1.5">
                        <Building2 className="w-3.5 h-3.5" />
                        Mensalidade: {formatBRL(selected.mensalidade_atual_rs)}{' '}
                        • Reajuste {selected.indice_reajuste} em{' '}
                        {formatMonthShort(selected.mes_aniversario_reajuste)} (
                        último: {selected.ano_ultimo_reajuste})
                      </span>
                      {selected.ipca_atrasado && (
                        <span className="font-semibold text-blue-700">
                          IPCA atrasado: +{formatBRL(selected.ipca_perda_mensal_rs)}
                          /mês
                        </span>
                      )}
                    </div>
                  </div>
                </>
              )
            })()
          )}
        </div>
      </div>
    </div>
  )
}
