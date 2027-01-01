import React from 'react'
import {
  TrendingUp,
  Wrench,
  CalendarClock,
  Scale,
  Rocket,
  FileText,
  Download,
  FileSpreadsheet,
  ArrowRight,
  ShieldAlert,
  CheckCircle2,
  Cpu,
  HardDrive,
} from 'lucide-react'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  Cell,
} from 'recharts'
import { api } from '../api'
import { formatBRL, formatPercent, formatDateBR } from '../utils/format'

const CATEGORY_COLORS = [
  '#e11d48', // rose-600
  '#d97706', // amber-600
  '#2563eb', // blue-600
  '#7c3aed', // violet-600
  '#0891b2', // cyan-600
  '#059669', // emerald-600
]

function CustomProjectionTooltip({ active, payload, label }) {
  if (!active || !payload || !payload.length) return null
  return (
    <div className="bg-navy-900 text-white px-3.5 py-2.5 rounded-xl shadow-xl border border-slate-700 text-xs space-y-1.5">
      <div className="font-bold text-slate-100 border-b border-slate-700 pb-1">
        {label}
      </div>
      {payload.map((entry) => (
        <div
          key={entry.dataKey}
          className="flex items-center justify-between gap-4"
        >
          <span className="flex items-center gap-1.5 text-slate-300">
            <span
              className="w-2.5 h-2.5 rounded-sm"
              style={{ backgroundColor: entry.color }}
            />
            {entry.name}
          </span>
          <span className="font-bold tabular-nums text-white">
            {formatBRL(entry.value)}
          </span>
        </div>
      ))}
    </div>
  )
}

function CustomCategoryTooltip({ active, payload }) {
  if (!active || !payload || !payload.length) return null
  const item = payload[0].payload
  return (
    <div className="bg-navy-900 text-white px-3.5 py-2.5 rounded-xl shadow-xl border border-slate-700 text-xs space-y-1">
      <div className="font-bold text-white">{item.label_pt}</div>
      <div className="text-emerald-300 font-bold tabular-nums text-sm">
        {formatBRL(item.valor_mensal_rs)} / mês
      </div>
      <div className="text-slate-300">
        {item.quantidade} {item.quantidade === 1 ? 'ocorrência' : 'ocorrências'}
      </div>
    </div>
  )
}

export default function ExecutiveDashboard({
  dashboard,
  loading,
  onNavigate,
}) {
  if (loading && !dashboard) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="h-32 bg-slate-200 rounded-2xl" />
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="h-36 bg-slate-200 rounded-2xl" />
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="h-80 bg-slate-200 rounded-2xl" />
          <div className="h-80 bg-slate-200 rounded-2xl" />
        </div>
      </div>
    )
  }

  if (!dashboard) {
    return (
      <div className="bg-white border border-slate-200 rounded-2xl p-8 text-center">
        <ShieldAlert className="w-10 h-10 text-amber-500 mx-auto mb-3" />
        <h2 className="text-lg font-bold text-slate-900">
          Não foi possível carregar o painel executivo
        </h2>
        <p className="text-sm text-slate-500 mt-1">
          Verifique se o serviço de dados está ativo e tente atualizar.
        </p>
      </div>
    )
  }

  const isMock = dashboard.modo_ia !== 'ia_conectada'
  const annualImpact = (dashboard.vazamento_mensal_total_rs || 0) * 12

  return (
    <div className="space-y-6">
      {/* Executive Header Banner + Export Actions */}
      <section className="bg-gradient-to-br from-navy-900 via-navy-800 to-slate-900 text-white rounded-2xl p-5 sm:p-6 shadow-lg border border-slate-800">
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-5">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-400/30">
                <TrendingUp className="w-3.5 h-3.5" />
                Proteção de Margem PMOC
              </span>
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${
                  isMock
                    ? 'bg-amber-500/15 text-amber-200 border-amber-400/30'
                    : 'bg-sky-500/15 text-sky-200 border-sky-400/30'
                }`}
              >
                {isMock ? (
                  <HardDrive className="w-3.5 h-3.5" />
                ) : (
                  <Cpu className="w-3.5 h-3.5" />
                )}
                {dashboard.modo_ia_label ||
                  (isMock ? 'Modo Local (Mock)' : 'IA Conectada')}
              </span>
              <span className="text-xs text-slate-400">
                Posição em {formatDateBR(dashboard.data_referencia)}
              </span>
            </div>

            <h2 className="text-xl sm:text-2xl font-extrabold tracking-tight">
              Resumo de Receita Recuperável — ClimaForte
            </h2>
            <p className="text-sm text-slate-300 max-w-2xl">
              Consolidado de peças e visitas fora da cobertura contratual e
              reajustes IPCA pendentes. Impacto anualizado estimado de{' '}
              <strong className="text-emerald-300 tabular-nums">
                {formatBRL(annualImpact)}/ano
              </strong>{' '}
              na carteira de {dashboard.total_contratos} contratos ativos.
            </p>
          </div>

          {/* Action Buttons */}
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <a
              href={api.exportUrls.executiveHtml}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs sm:text-sm shadow-md transition-colors"
            >
              <FileText className="w-4 h-4 shrink-0" />
              <span>Baixar Relatório Executivo (HTML/PDF)</span>
            </a>
            <a
              href={api.exportUrls.executiveCsv}
              download
              className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-xl bg-white/10 hover:bg-white/15 text-white border border-white/15 font-semibold text-xs sm:text-sm transition-colors"
            >
              <Download className="w-4 h-4 shrink-0" />
              <span>Exportar CSV</span>
            </a>
            <a
              href={api.exportUrls.offlineXlsx}
              download
              className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-xl bg-white/10 hover:bg-white/15 text-white border border-white/15 font-semibold text-xs sm:text-sm transition-colors"
            >
              <FileSpreadsheet className="w-4 h-4 shrink-0 text-emerald-300" />
              <span>Planilha Offline (Plano B .xlsx)</span>
            </a>
          </div>
        </div>
      </section>

      {/* Primary KPI Cards */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        {/* KPI 1: Vazamento Mensal Identificado */}
        <div className="bg-white rounded-2xl p-5 border-2 border-rose-200 shadow-sm flex flex-col justify-between">
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs font-semibold text-slate-500 uppercase tracking-wide">
              Vazamento Mensal Identificado
            </span>
            <div className="w-9 h-9 rounded-xl bg-rose-50 text-rose-600 flex items-center justify-center shrink-0">
              <ShieldAlert className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl sm:text-3xl font-extrabold text-rose-600 tabular-nums tracking-tight">
              {formatBRL(dashboard.vazamento_mensal_total_rs)}
              <span className="text-xs font-semibold text-slate-400 ml-1">
                /mês
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-1.5">
              Peças/visitas fora de contrato + IPCA atrasado
            </p>
          </div>
        </div>

        {/* KPI 2: Peças/Serviços Fora de Contrato */}
        <button
          type="button"
          onClick={() => onNavigate('audit', 'os')}
          className="text-left bg-white rounded-2xl p-5 border border-slate-200 hover:border-slate-300 hover:shadow-md transition-all shadow-sm flex flex-col justify-between group"
        >
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs font-semibold text-slate-500 uppercase tracking-wide">
              Peças/Serviços Fora de Contrato
            </span>
            <div className="w-9 h-9 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center shrink-0">
              <Wrench className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl font-extrabold text-slate-900 tabular-nums tracking-tight">
              {formatBRL(dashboard.pecas_servicos_fora_contrato_rs)}
              <span className="text-xs font-semibold text-slate-400 ml-1">
                /mês
              </span>
            </div>
            <div className="flex items-center justify-between text-xs text-slate-500 mt-1.5">
              <span className="tabular-nums">
                {dashboard.os_faturaveis_qtd} OS faturáveis de{' '}
                {dashboard.total_os_auditadas}
              </span>
              <ArrowRight className="w-3.5 h-3.5 text-slate-400 group-hover:translate-x-0.5 transition-transform" />
            </div>
          </div>
        </button>

        {/* KPI 3: IPCA Atrasado */}
        <button
          type="button"
          onClick={() => onNavigate('audit', 'ipca')}
          className="text-left bg-white rounded-2xl p-5 border border-slate-200 hover:border-slate-300 hover:shadow-md transition-all shadow-sm flex flex-col justify-between group"
        >
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs font-semibold text-slate-500 uppercase tracking-wide">
              IPCA Atrasado
            </span>
            <div className="w-9 h-9 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center shrink-0">
              <CalendarClock className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl font-extrabold text-slate-900 tabular-nums tracking-tight">
              {formatBRL(dashboard.ipca_atrasado_total_rs)}
              <span className="text-xs font-semibold text-slate-400 ml-1">
                /mês
              </span>
            </div>
            <div className="flex items-center justify-between text-xs text-slate-500 mt-1.5">
              <span className="tabular-nums font-medium text-blue-700">
                {dashboard.ipca_contratos_atrasados_qtd} contratos atrasados
                {dashboard.ipca_contratos_vence_30d_qtd > 0
                  ? ` (+${dashboard.ipca_contratos_vence_30d_qtd} em 30d)`
                  : ''}
              </span>
              <ArrowRight className="w-3.5 h-3.5 text-slate-400 group-hover:translate-x-0.5 transition-transform" />
            </div>
          </div>
        </button>

        {/* KPI 4: Aprovação Jurídica */}
        <button
          type="button"
          onClick={() => onNavigate('legal')}
          className="text-left bg-white rounded-2xl p-5 border border-slate-200 hover:border-slate-300 hover:shadow-md transition-all shadow-sm flex flex-col justify-between group"
        >
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs font-semibold text-slate-500 uppercase tracking-wide">
              Aprovação Jurídica
            </span>
            <div className="w-9 h-9 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
              <Scale className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl font-extrabold text-slate-900 tabular-nums tracking-tight">
              {formatPercent(dashboard.aprovacao_juridica_pct, 0)}
            </div>
            <div className="w-full h-1.5 bg-slate-100 rounded-full mt-2 overflow-hidden">
              <div
                className="h-full bg-indigo-600 rounded-full transition-all"
                style={{
                  width: `${Math.min(
                    100,
                    Math.max(0, dashboard.aprovacao_juridica_pct || 0),
                  )}%`,
                }}
              />
            </div>
            <div className="flex items-center justify-between text-xs text-slate-500 mt-1.5">
              <span className="tabular-nums">
                {dashboard.contratos_aprovados_qtd}/{dashboard.total_contratos}{' '}
                aprovados ({dashboard.contratos_pendentes_qtd} pend.)
              </span>
              <ArrowRight className="w-3.5 h-3.5 text-slate-400 group-hover:translate-x-0.5 transition-transform" />
            </div>
          </div>
        </button>

        {/* KPI 5: Projeção de Recuperação 30d e 60d */}
        <div className="bg-emerald-50/70 rounded-2xl p-5 border border-emerald-200 shadow-sm flex flex-col justify-between">
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs font-semibold text-emerald-800 uppercase tracking-wide">
              Projeção de Recuperação
            </span>
            <div className="w-9 h-9 rounded-xl bg-emerald-100 text-emerald-700 flex items-center justify-center shrink-0">
              <Rocket className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3 space-y-1.5">
            <div className="flex items-baseline justify-between">
              <span className="text-xs font-semibold text-emerald-900">
                Em 30 dias
              </span>
              <span className="text-lg font-extrabold text-emerald-700 tabular-nums">
                {formatBRL(dashboard.projecao_recuperacao_30d_rs)}
              </span>
            </div>
            <div className="flex items-baseline justify-between border-t border-emerald-200/80 pt-1.5">
              <span className="text-xs font-semibold text-emerald-900">
                Em 60 dias
              </span>
              <span className="text-lg font-extrabold text-emerald-800 tabular-nums">
                {formatBRL(dashboard.projecao_recuperacao_60d_rs)}
              </span>
            </div>
            {dashboard.valor_ja_faturado_extra_rs > 0 && (
              <div className="flex items-center gap-1 text-[11px] font-semibold text-emerald-700 pt-1">
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>
                  Já faturado:{' '}
                  {formatBRL(dashboard.valor_ja_faturado_extra_rs)}
                </span>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Interactive Recharts Visualizations */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Chart A: Cash Recovery Projection */}
        <div className="bg-white rounded-2xl border border-slate-200 p-5 sm:p-6 shadow-sm flex flex-col">
          <div className="mb-4">
            <h3 className="text-base font-bold text-slate-900">
              Projeção de Recuperação de Caixa (30d e 60d)
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Comparativo entre vazamento mensal identificado e caixa recuperado
              com cobrança de extras e reajuste IPCA
            </p>
          </div>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={dashboard.projecao_timeline || []}
                margin={{ top: 10, right: 12, left: 6, bottom: 4 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  stroke="#e2e8f0"
                  vertical={false}
                />
                <XAxis
                  dataKey="periodo"
                  tick={{ fill: '#475569', fontSize: 12, fontWeight: 500 }}
                  axisLine={{ stroke: '#cbd5e1' }}
                  tickLine={false}
                />
                <YAxis
                  tickFormatter={(v) =>
                    v >= 1000 ? `R$ ${(v / 1000).toFixed(0)}k` : `R$ ${v}`
                  }
                  tick={{ fill: '#64748b', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                  width={62}
                />
                <Tooltip content={<CustomProjectionTooltip />} />
                <Legend
                  wrapperStyle={{ fontSize: '12px', paddingTop: '8px' }}
                />
                <Bar
                  dataKey="vazamento_identificado_rs"
                  name="Vazamento Identificado"
                  fill="#94a3b8"
                  radius={[6, 6, 0, 0]}
                  maxBarSize={44}
                />
                <Bar
                  dataKey="pecas_servicos_rs"
                  name="Recuperado Peças/OS"
                  stackId="rec"
                  fill="#10b981"
                  radius={[0, 0, 0, 0]}
                  maxBarSize={44}
                />
                <Bar
                  dataKey="ipca_rs"
                  name="Recuperado IPCA"
                  stackId="rec"
                  fill="#0f766e"
                  radius={[6, 6, 0, 0]}
                  maxBarSize={44}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart B: Breakdown by Leak Category */}
        <div className="bg-white rounded-2xl border border-slate-200 p-5 sm:p-6 shadow-sm flex flex-col">
          <div className="mb-4">
            <h3 className="text-base font-bold text-slate-900">
              Vazamento Mensal por Origem
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Onde a receita está escapando: peças excluídas, reajuste IPCA,
              franquia excedida, dano de terceiro e equipamentos fora do anexo
            </p>
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={dashboard.breakdown_categorias || []}
                layout="vertical"
                margin={{ top: 4, right: 18, left: 10, bottom: 4 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  stroke="#e2e8f0"
                  horizontal={false}
                />
                <XAxis
                  type="number"
                  tickFormatter={(v) =>
                    v >= 1000 ? `R$ ${(v / 1000).toFixed(0)}k` : `R$ ${v}`
                  }
                  tick={{ fill: '#64748b', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  type="category"
                  dataKey="label_pt"
                  width={138}
                  tick={{ fill: '#334155', fontSize: 12, fontWeight: 500 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip content={<CustomCategoryTooltip />} />
                <Bar
                  dataKey="valor_mensal_rs"
                  name="Valor Mensal"
                  radius={[0, 6, 6, 0]}
                  maxBarSize={28}
                >
                  {(dashboard.breakdown_categorias || []).map((entry, idx) => (
                    <Cell
                      key={entry.categoria}
                      fill={CATEGORY_COLORS[idx % CATEGORY_COLORS.length]}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Compact breakdown pills */}
          <div className="mt-4 pt-3 border-t border-slate-100 grid grid-cols-1 sm:grid-cols-2 gap-2">
            {(dashboard.breakdown_categorias || []).map((item, idx) => (
              <div
                key={item.categoria}
                className="flex items-center justify-between text-xs px-2.5 py-1.5 rounded-lg bg-slate-50"
              >
                <span className="flex items-center gap-2 text-slate-700 font-medium truncate">
                  <span
                    className="w-2.5 h-2.5 rounded-full shrink-0"
                    style={{
                      backgroundColor:
                        CATEGORY_COLORS[idx % CATEGORY_COLORS.length],
                    }}
                  />
                  <span className="truncate">{item.label_pt}</span>
                  <span className="text-slate-400">({item.quantidade})</span>
                </span>
                <span className="font-bold text-slate-900 tabular-nums ml-2 shrink-0">
                  {formatBRL(item.valor_mensal_rs)}
                </span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Quick Action Cards for Team Coordination */}
      <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <button
          type="button"
          onClick={() => onNavigate('lookup')}
          className="text-left bg-white hover:bg-slate-50 border border-slate-200 rounded-2xl p-4 transition-colors flex items-center justify-between gap-3"
        >
          <div>
            <div className="text-xs font-semibold text-emerald-700 uppercase">
              Atendimento • Vanessa
            </div>
            <div className="text-sm font-bold text-slate-900 mt-0.5">
              Consultar cobertura antes do despacho
            </div>
            <div className="text-xs text-slate-500 mt-0.5">
              Semáforo de peças, franquia do mês e texto pronto de WhatsApp
            </div>
          </div>
          <ArrowRight className="w-5 h-5 text-slate-400 shrink-0" />
        </button>

        <button
          type="button"
          onClick={() => onNavigate('legal')}
          className="text-left bg-white hover:bg-slate-50 border border-slate-200 rounded-2xl p-4 transition-colors flex items-center justify-between gap-3"
        >
          <div>
            <div className="text-xs font-semibold text-amber-700 uppercase">
              Jurídico • Dra. Helena
            </div>
            <div className="text-sm font-bold text-slate-900 mt-0.5">
              {dashboard.contratos_pendentes_qtd} contratos aguardando validação
            </div>
            <div className="text-xs text-slate-500 mt-0.5">
              Revise cláusulas citadas no PDF ou importe novos contratos
            </div>
          </div>
          <ArrowRight className="w-5 h-5 text-slate-400 shrink-0" />
        </button>

        <button
          type="button"
          onClick={() => onNavigate('audit', 'os')}
          className="text-left bg-white hover:bg-slate-50 border border-slate-200 rounded-2xl p-4 transition-colors flex items-center justify-between gap-3"
        >
          <div>
            <div className="text-xs font-semibold text-rose-700 uppercase">
              Financeiro • Lucas & Cláudia
            </div>
            <div className="text-sm font-bold text-slate-900 mt-0.5">
              {dashboard.os_faturaveis_qtd} OS extras +{' '}
              {dashboard.ipca_contratos_atrasados_qtd} reajustes IPCA
            </div>
            <div className="text-xs text-slate-500 mt-0.5">
              Acompanhe faturamento avulso e notificações de reajuste
            </div>
          </div>
          <ArrowRight className="w-5 h-5 text-slate-400 shrink-0" />
        </button>
      </section>
    </div>
  )
}
