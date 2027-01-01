import React, { useState } from 'react'
import {
  BarChart3,
  SearchCheck,
  Scale,
  ClipboardCheck,
  ShieldCheck,
  Menu,
  X,
  Cpu,
  HardDrive,
  RefreshCw,
} from 'lucide-react'

const NAV_ITEMS = [
  {
    id: 'executive',
    label: 'Visão Executiva',
    shortLabel: 'Executivo',
    persona: 'Diretoria • Beto',
    icon: BarChart3,
  },
  {
    id: 'lookup',
    label: 'Consulta Rápida PMOC',
    shortLabel: 'Consulta',
    persona: 'Atendimento • Vanessa',
    icon: SearchCheck,
  },
  {
    id: 'legal',
    label: 'Aprovação Jurídica',
    shortLabel: 'Jurídico',
    persona: 'Jurídico • Dra. Helena',
    icon: Scale,
  },
  {
    id: 'audit',
    label: 'Auditor OS & IPCA',
    shortLabel: 'Auditoria',
    persona: 'Financeiro • Lucas & Cláudia',
    icon: ClipboardCheck,
  },
]

export default function Layout({
  activeTab,
  onSelectTab,
  health,
  pendingLegalCount,
  billableOsCount,
  onRefresh,
  refreshing,
  children,
}) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const currentNav = NAV_ITEMS.find((n) => n.id === activeTab) || NAV_ITEMS[0]
  const isMock = health ? health.modo_ia !== 'ia_conectada' : true

  const renderBadge = (id) => {
    if (id === 'legal' && pendingLegalCount > 0) {
      return (
        <span className="ml-auto inline-flex items-center justify-center px-2 py-0.5 text-xs font-bold rounded-full bg-amber-400/20 text-amber-300 border border-amber-400/30 tabular-nums">
          {pendingLegalCount}
        </span>
      )
    }
    if (id === 'audit' && billableOsCount > 0) {
      return (
        <span className="ml-auto inline-flex items-center justify-center px-2 py-0.5 text-xs font-bold rounded-full bg-rose-400/20 text-rose-200 border border-rose-400/30 tabular-nums">
          {billableOsCount}
        </span>
      )
    }
    return null
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:flex-col lg:w-72 bg-navy-900 text-slate-100 border-r border-slate-800 shrink-0 sticky top-0 h-screen">
        {/* Brand Header */}
        <div className="px-6 py-5 border-b border-slate-800/90">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center shadow-lg shadow-emerald-950/50 shrink-0">
              <ShieldCheck className="w-6 h-6 text-white" />
            </div>
            <div className="min-w-0">
              <div className="text-sm font-bold tracking-tight text-white truncate">
                Guardião PMOC
              </div>
              <div className="text-xs text-slate-400 truncate">
                ClimaForte Engenharia
              </div>
            </div>
          </div>
        </div>

        {/* Nav Links */}
        <nav className="flex-1 px-3 py-5 space-y-1.5 overflow-y-auto">
          <div className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Painéis Operacionais
          </div>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            const active = activeTab === item.id
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectTab(item.id)}
                className={`w-full flex items-center gap-3 px-3.5 py-3 rounded-xl text-left transition-all ${
                  active
                    ? 'bg-white/10 text-white shadow-sm ring-1 ring-white/15'
                    : 'text-slate-300 hover:bg-white/5 hover:text-white'
                }`}
              >
                <Icon
                  className={`w-5 h-5 shrink-0 ${
                    active ? 'text-emerald-400' : 'text-slate-400'
                  }`}
                />
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-semibold leading-tight truncate">
                    {item.label}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-0.5 truncate">
                    {item.persona}
                  </div>
                </div>
                {renderBadge(item.id)}
              </button>
            )
          })}
        </nav>

        {/* Footer / Mode indicator */}
        <div className="p-4 border-t border-slate-800/90 space-y-3">
          <div
            className={`flex items-center gap-2.5 px-3 py-2.5 rounded-xl border text-xs font-medium ${
              isMock
                ? 'bg-amber-500/10 border-amber-400/25 text-amber-200'
                : 'bg-emerald-500/10 border-emerald-400/25 text-emerald-200'
            }`}
          >
            {isMock ? (
              <HardDrive className="w-4 h-4 shrink-0 text-amber-300" />
            ) : (
              <Cpu className="w-4 h-4 shrink-0 text-emerald-300" />
            )}
            <div className="min-w-0">
              <div className="font-semibold">
                {isMock ? 'Modo Local (Mock)' : 'IA Conectada'}
              </div>
              <div className="text-[11px] opacity-75 truncate">
                {isMock
                  ? 'Análise contratual local ativa'
                  : 'Privacidade corporativa ativa'}
              </div>
            </div>
          </div>
          <div className="text-[11px] text-slate-500 px-1 flex items-center justify-between">
            <span>Protheus somente leitura</span>
            <span>LGPD OK</span>
          </div>
        </div>
      </aside>

      {/* Mobile Drawer Overlay */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-sm"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative w-72 max-w-[85vw] bg-navy-900 text-slate-100 flex flex-col h-full shadow-2xl z-10">
            <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-lg bg-emerald-500 flex items-center justify-center">
                  <ShieldCheck className="w-5 h-5 text-white" />
                </div>
                <div>
                  <div className="text-sm font-bold text-white">Guardião PMOC</div>
                  <div className="text-xs text-slate-400">ClimaForte</div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10"
                aria-label="Fechar menu"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <nav className="flex-1 p-3 space-y-1.5 overflow-y-auto">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon
                const active = activeTab === item.id
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      onSelectTab(item.id)
                      setMobileMenuOpen(false)
                    }}
                    className={`w-full flex items-center gap-3 px-3.5 py-3 rounded-xl text-left ${
                      active
                        ? 'bg-white/10 text-white ring-1 ring-white/15'
                        : 'text-slate-300 hover:bg-white/5'
                    }`}
                  >
                    <Icon
                      className={`w-5 h-5 shrink-0 ${
                        active ? 'text-emerald-400' : 'text-slate-400'
                      }`}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-semibold">{item.label}</div>
                      <div className="text-[11px] text-slate-400">{item.persona}</div>
                    </div>
                    {renderBadge(item.id)}
                  </button>
                )
              })}
            </nav>

            <div className="p-4 border-t border-slate-800">
              <div
                className={`flex items-center gap-2 px-3 py-2 rounded-lg border text-xs font-medium ${
                  isMock
                    ? 'bg-amber-500/10 border-amber-400/30 text-amber-200'
                    : 'bg-emerald-500/10 border-emerald-400/30 text-emerald-200'
                }`}
              >
                {isMock ? (
                  <HardDrive className="w-4 h-4 text-amber-300" />
                ) : (
                  <Cpu className="w-4 h-4 text-emerald-300" />
                )}
                <span>{isMock ? 'Modo Local (Mock)' : 'IA Conectada'}</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-slate-200 px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-2 -ml-2 rounded-lg text-slate-600 hover:bg-slate-100"
              aria-label="Abrir menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <h1 className="text-base sm:text-lg font-bold text-slate-900 truncate">
                {currentNav.label}
              </h1>
              <p className="text-xs text-slate-500 truncate hidden sm:block">
                {currentNav.persona} • Proteção de Receita PMOC ClimaForte
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <span
              className={`hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${
                isMock
                  ? 'bg-amber-50 text-amber-800 border-amber-200'
                  : 'bg-emerald-50 text-emerald-800 border-emerald-200'
              }`}
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  isMock ? 'bg-amber-500' : 'bg-emerald-500'
                }`}
              />
              {isMock ? 'Modo Local (Mock)' : 'IA Conectada'}
            </span>

            {onRefresh && (
              <button
                type="button"
                onClick={onRefresh}
                disabled={refreshing}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 text-xs font-semibold shadow-sm transition-colors disabled:opacity-60"
                title="Atualizar dados"
              >
                <RefreshCw
                  className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`}
                />
                <span className="hidden sm:inline">Atualizar</span>
              </button>
            )}
          </div>
        </header>

        {/* Page Content */}
        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 pb-24 lg:pb-10 max-w-[1440px] w-full mx-auto">
          {children}
        </main>

        {/* Mobile Bottom Navigation */}
        <nav
          aria-label="Navegação rápida"
          className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-white border-t border-slate-200 px-1 py-1.5 grid grid-cols-4 gap-1 shadow-[0_-4px_16px_rgba(15,23,42,0.06)]"
        >
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            const active = activeTab === item.id
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectTab(item.id)}
                className={`relative flex flex-col items-center justify-center py-1.5 px-1 rounded-lg transition-colors ${
                  active
                    ? 'text-navy-900 bg-slate-100 font-semibold'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <Icon
                  className={`w-5 h-5 ${
                    active ? 'text-emerald-600' : 'text-slate-400'
                  }`}
                />
                <span className="text-[11px] mt-0.5 truncate max-w-full">
                  {item.shortLabel}
                </span>
                {item.id === 'legal' && pendingLegalCount > 0 && (
                  <span className="absolute top-1 right-2.5 w-2 h-2 rounded-full bg-amber-500" />
                )}
                {item.id === 'audit' && billableOsCount > 0 && (
                  <span className="absolute top-1 right-2.5 w-2 h-2 rounded-full bg-rose-500" />
                )}
              </button>
            )
          })}
        </nav>
      </div>
    </div>
  )
}
