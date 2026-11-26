const BASE = ''

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, options)
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `Request failed (${res.status})`)
  }
  return res.json()
}

export const api = {
  getHealth: () => request('/api/health'),
  getShipments: () => request('/api/shipments'),
  uploadDocument: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return request('/api/shipments/upload', { method: 'POST', body: fd })
  },
  testRealPdf: (filename) =>
    request(`/api/shipments/test-real-pdf/${encodeURIComponent(filename)}`, { method: 'POST' }),
  resolveShipment: (id) =>
    request(`/api/shipments/${encodeURIComponent(id)}/resolve`, { method: 'PATCH' }),
  deleteShipment: (id) =>
    request(`/api/shipments/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  getDisputePacket: (id) =>
    request(`/api/shipments/${encodeURIComponent(id)}/dispute-packet`, { method: 'POST' }),
  getWhatsappChase: (id) =>
    request(`/api/shipments/${encodeURIComponent(id)}/whatsapp-chase`, { method: 'POST' }),
  getLeads: () => request('/api/leads'),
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
}
