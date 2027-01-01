import React, { useEffect, useState, useCallback, useRef } from 'react'
import { api } from './api'
import Layout from './components/Layout'
import Toast from './components/Toast'
import ExecutiveDashboard from './components/ExecutiveDashboard'
import QuickLookup from './components/QuickLookup'
import LegalQueue from './components/LegalQueue'
import AuditAndIpca from './components/AuditAndIpca'

export default function App() {
  const [activeTab, setActiveTab] = useState('executive')
  const [auditSubTab, setAuditSubTab] = useState('os')

  const [health, setHealth] = useState(null)
  const [dashboard, setDashboard] = useState(null)
  const [contracts, setContracts] = useState([])
  const [workOrders, setWorkOrders] = useState([])
  const [ipcaList, setIpcaList] = useState([])

  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [toast, setToast] = useState(null)
  const toastTimerRef = useRef(null)

  const showToast = useCallback((message, type = 'success') => {
    setToast({ message, type })
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current)
    toastTimerRef.current = setTimeout(() => {
      setToast(null)
    }, 3500)
  }, [])

  const loadAllData = useCallback(
    async ({ silent = false } = {}) => {
      if (!silent) setLoading(true)
      setRefreshing(true)
      try {
        const [healthRes, dashRes, contractsRes, osRes, ipcaRes] =
          await Promise.all([
            api.getHealth(),
            api.getExecutiveDashboard(),
            api.listContracts(),
            api.listWorkOrders(),
            api.listIpcaOverdue(),
          ])
        setHealth(healthRes)
        setDashboard(dashRes)
        setContracts(Array.isArray(contractsRes) ? contractsRes : [])
        setWorkOrders(Array.isArray(osRes) ? osRes : [])
        setIpcaList(Array.isArray(ipcaRes) ? ipcaRes : [])
      } catch (err) {
        showToast(
          err.message || 'Erro ao conectar com o servidor Guardião PMOC.',
          'error',
        )
      } finally {
        setLoading(false)
        setRefreshing(false)
      }
    },
    [showToast],
  )

  useEffect(() => {
    loadAllData()
  }, [loadAllData])

  const handleNavigate = (tab, subTab = null) => {
    setActiveTab(tab)
    if (tab === 'audit' && subTab) {
      setAuditSubTab(subTab)
    }
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const pendingLegalCount = contracts.filter(
    (c) => c.status_revisao !== 'APROVADO_JURIDICO',
  ).length
  const billableOsCount = workOrders.filter((w) => w.faturavel_extra).length

  return (
    <Layout
      activeTab={activeTab}
      onSelectTab={(tab) => handleNavigate(tab)}
      health={health}
      pendingLegalCount={pendingLegalCount}
      billableOsCount={billableOsCount}
      onRefresh={() => loadAllData({ silent: true })}
      refreshing={refreshing}
    >
      {activeTab === 'executive' && (
        <ExecutiveDashboard
          dashboard={dashboard}
          loading={loading}
          onNavigate={handleNavigate}
        />
      )}

      {activeTab === 'lookup' && <QuickLookup onToast={showToast} />}

      {activeTab === 'legal' && (
        <LegalQueue
          contracts={contracts}
          loading={loading}
          onDataChanged={() => loadAllData({ silent: true })}
          onToast={showToast}
        />
      )}

      {activeTab === 'audit' && (
        <AuditAndIpca
          subTab={auditSubTab}
          onSubTabChange={setAuditSubTab}
          workOrders={workOrders}
          ipcaList={ipcaList}
          contracts={contracts}
          loading={loading}
          onDataChanged={() => loadAllData({ silent: true })}
          onToast={showToast}
        />
      )}

      <Toast toast={toast} onClose={() => setToast(null)} />
    </Layout>
  )
}
