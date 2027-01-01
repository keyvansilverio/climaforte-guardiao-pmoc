const API_BASE = '/api'

async function request(path, options = {}) {
  const { headers = {}, ...rest } = options
  const isFormData = rest.body instanceof FormData

  const response = await fetch(`${API_BASE}${path}`, {
    headers: isFormData
      ? headers
      : { 'Content-Type': 'application/json', ...headers },
    ...rest,
  })

  if (!response.ok) {
    let detail = `Erro HTTP ${response.status}`
    try {
      const data = await response.json()
      if (data?.detail) {
        detail =
          typeof data.detail === 'string'
            ? data.detail
            : JSON.stringify(data.detail)
      }
    } catch {
      // ignore parse failure
    }
    throw new Error(detail)
  }

  if (response.status === 204) return null
  return response.json()
}

function buildQuery(params = {}) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, val]) => {
    if (val !== undefined && val !== null && val !== '') {
      search.set(key, String(val))
    }
  })
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

export const api = {
  getHealth: () => request('/health'),

  getExecutiveDashboard: () => request('/dashboard/executive'),

  listContracts: ({ q, status } = {}) =>
    request(`/contracts${buildQuery({ q, status })}`),

  getContract: (contractId) =>
    request(`/contracts/${encodeURIComponent(contractId)}`),

  updateContract: (contractId, payload) =>
    request(`/contracts/${encodeURIComponent(contractId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  approveContract: (contractId, observacoes_juridico = null) =>
    request(`/contracts/${encodeURIComponent(contractId)}/approve`, {
      method: 'POST',
      body: JSON.stringify(
        observacoes_juridico ? { observacoes_juridico } : {},
      ),
    }),

  extractContractPdf: (file) => {
    const formData = new FormData()
    formData.append('file', file)
    return request('/contracts/extract-pdf', {
      method: 'POST',
      body: formData,
    })
  },

  lookupContracts: (q = '') => request(`/lookup${buildQuery({ q })}`),

  listWorkOrders: ({ only_billable, status, q } = {}) =>
    request(`/work-orders${buildQuery({ only_billable, status, q })}`),

  createWorkOrder: (payload) =>
    request('/work-orders', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runWorkOrderAudit: () =>
    request('/work-orders/audit', {
      method: 'POST',
    }),

  updateWorkOrderStatus: (osNum, payload) =>
    request(`/work-orders/${encodeURIComponent(osNum)}/status`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  listIpcaOverdue: () => request('/ipca/overdue'),

  markIpcaNotified: (contractId) =>
    request(`/ipca/${encodeURIComponent(contractId)}/mark-notified`, {
      method: 'POST',
    }),

  exportUrls: {
    executiveHtml: `${API_BASE}/exports/executive-report.html`,
    executiveCsv: `${API_BASE}/exports/executive-report.csv`,
    offlineCsv: `${API_BASE}/exports/offline-fallback.csv`,
    offlineXlsx: `${API_BASE}/exports/offline-fallback.xlsx`,
  },
}
