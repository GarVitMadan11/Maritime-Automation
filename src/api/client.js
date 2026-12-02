const BASE = ''
let currentWorkspace = 'default'

export function setApiWorkspace(ws) {
  currentWorkspace = (ws || 'default').trim().toLowerCase() || 'default'
}

async function request(path, options = {}) {
  const headers = {
    'X-Workspace-Id': currentWorkspace,
    ...(options.headers || {}),
  }
  const res = await fetch(`${BASE}${path}`, { ...options, headers })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `Request failed (${res.status})`)
  }
  return res.json()
}

export const api = {
  getHealth: () => request('/api/health'),
  getShipments: () => request('/api/shipments'),
  getRoutes: () => request('/api/routes'),
  getDisputePdfUrl: (id) => `${BASE}/api/shipments/${encodeURIComponent(id)}/dispute-pdf`,
  getExportCsvUrl: () => `${BASE}/api/shipments/export.csv`,
  getExportXlsxUrl: () => `${BASE}/api/shipments/export.xlsx`,
  getDemoAuditPdfUrl: (clientName) =>
    `${BASE}/api/audit/demo-pdf?client_name=${encodeURIComponent(clientName || 'Prospective Maritime Client')}`,
  getSampleInvoicesCsvUrl: () => `${BASE}/api/audit/sample-invoices.csv`,
  uploadBatchInvoicesAudit: async (file, clientName) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('client_name', clientName || 'Prospective Maritime Client')
    return request('/api/audit/invoices-batch', { method: 'POST', body: fd })
  },
  downloadBatchInvoicesAuditPdf: async (file, clientName) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('client_name', clientName || 'Prospective Maritime Client')
    const res = await fetch(`${BASE}/api/audit/invoices-batch-pdf`, {
      method: 'POST',
      headers: { 'X-Workspace-Id': currentWorkspace },
      body: fd,
    })
    if (!res.ok) throw new Error(await res.text())
    return res.blob()
  },
  uploadDocument: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return request('/api/shipments/upload', { method: 'POST', body: fd })
  },
  uploadBatchAuditZip: async (file, clientName) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('client_name', clientName || 'Prospective Maritime Client')
    const res = await fetch(`${BASE}/api/audit/batch-pdf`, {
      method: 'POST',
      headers: { 'X-Workspace-Id': currentWorkspace },
      body: fd,
    })
    if (!res.ok) throw new Error(await res.text())
    return res.blob()
  },
  syncInbox: () => request('/api/inbox/sync', { method: 'POST' }),
  testRealPdf: (filename) =>
    request(`/api/shipments/test-real-pdf/${encodeURIComponent(filename)}`, { method: 'POST' }),
  resolveShipment: (id) =>
    request(`/api/shipments/${encodeURIComponent(id)}/resolve`, { method: 'PATCH' }),
  updateShipment: (id, patch) =>
    request(`/api/shipments/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    }),
  syncTracking: (id) =>
    request(`/api/shipments/${encodeURIComponent(id)}/sync-tracking`, { method: 'POST' }),
  deleteShipment: (id) =>
    request(`/api/shipments/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  getDisputePacket: (id) =>
    request(`/api/shipments/${encodeURIComponent(id)}/dispute-packet`, { method: 'POST' }),
  getWhatsappChase: (id) =>
    request(`/api/shipments/${encodeURIComponent(id)}/whatsapp-chase`, { method: 'POST' }),
  getLeads: () => request('/api/leads'),
  getLeadsExportCsvUrl: () => `${BASE}/api/leads/export.csv`,
  enrichLead: (id) => request(`/api/leads/${encodeURIComponent(id)}/enrich`, { method: 'POST' }),
  enrichLeadsBatch: (region = 'All', limit = 15) =>
    request('/api/leads/enrich-batch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ region, limit }),
    }),
  reverifyLeads: (limit = 100) =>
    request(`/api/leads/reverify-all?limit=${encodeURIComponent(limit)}`, { method: 'POST' }),
  getOutreachStatus: () => request('/api/outreach/status'),
  startOutreach: (payload) =>
    request('/api/outreach/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  stopOutreach: () => request('/api/outreach/stop', { method: 'POST' }),
  generateDailyLeads: (regions = ['All'], count = 15) =>
    request('/api/leads/generate-daily', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ regions, count }),
    }),
  updateLeadStatus: (id, status) =>
    request(`/api/leads/${encodeURIComponent(id)}/status`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status }),
    }),
  getAuditLogs: () => request('/api/audit-logs?limit=100'),
  getHitlActions: () => request('/api/hitl/actions'),
  approveHitlAction: (id) =>
    request(`/api/hitl/actions/${encodeURIComponent(id)}/approve`, { method: 'POST' }),
  dismissHitlAction: (id) =>
    request(`/api/hitl/actions/${encodeURIComponent(id)}/dismiss`, { method: 'POST' }),
  auditInvoice: (payload) =>
    request('/api/shipments/audit-invoice', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
}
