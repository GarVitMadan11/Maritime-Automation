import { useCallback, useEffect, useRef, useState } from 'react'
import { api, setApiWorkspace } from './api/client.js'
import { VesselCrestMark } from './components/MaritimeGraphics.jsx'
import { OperationsDeck } from './components/OperationsDeck.jsx'
import { LeadCommandCenter } from './components/LeadCommandCenter.jsx'
import { PricingAndSystem } from './components/PricingAndSystem.jsx'

const CLIENT_NAV_ITEMS = [
  { id: 'ops', label: 'Shipments', icon: 'ti-ship' },
  { id: 'commercial', label: 'Audits & Tools', icon: 'ti-file-analytics' },
]

const OWNER_ONLY_TAB = { id: 'leads', label: 'Daily Leads', icon: 'ti-users' }

export default function App() {
  const isStandaloneLeads = new URLSearchParams(window.location.search).get('mode') === 'leads-only'
  const [tab, setTab] = useState(isStandaloneLeads ? 'leads' : 'ops')
  const [ownerMode, setOwnerMode] = useState(() => {
    const params = new URLSearchParams(window.location.search)
    if (params.get('owner') === '1' || params.get('mode') === 'leads-only') {
      sessionStorage.setItem('pytan_owner_mode', '1')
      return true
    }
    return sessionStorage.getItem('pytan_owner_mode') === '1'
  })
  const [workspaceId, setWorkspaceId] = useState('default')
  const [prospectName, setProspectName] = useState('')
  const [inboxSyncMsg, setInboxSyncMsg] = useState('')
  const [shipments, setShipments] = useState([])
  const [analytics, setAnalytics] = useState({})
  const [leads, setLeads] = useState([])
  const [hitlActions, setHitlActions] = useState([])
  const [auditEvents, setAuditEvents] = useState([])
  const [health, setHealth] = useState(null)
  const [selected, setSelected] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [generatingLeads, setGeneratingLeads] = useState(false)
  const [lastExtraction, setLastExtraction] = useState(null)
  const [modalContent, setModalContent] = useState(null)
  const [errorMsg, setErrorMsg] = useState(null)

  const dialogRef = useRef(null)

  const refreshAll = useCallback(async () => {
    try {
      const [sRes, lRes, hRes, aRes, hitlRes] = await Promise.all([
        api.getShipments(),
        api.getLeads(),
        api.getHealth(),
        api.getAuditLogs(),
        api.getHitlActions(),
      ])
      setShipments(sRes.shipments || [])
      setAnalytics(sRes.analytics || {})
      setLeads(lRes.leads || [])
      setHealth(hRes)
      setAuditEvents(aRes.events || [])
      setHitlActions(hitlRes.actions || [])
      setSelected((prev) =>
        prev ? (sRes.shipments || []).find((x) => x.id === prev.id) || null : (sRes.shipments?.[0] || null)
      )
      setErrorMsg(null)
    } catch (err) {
      setErrorMsg(`Backend unreachable: ${err.message}`)
    }
  }, [])

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const p = params.get('prospect')
    if (p) setProspectName(p)
    refreshAll()
  }, [refreshAll])

  // Private owner shortcut: Ctrl+Shift+L toggles the hidden Daily Leads tab
  useEffect(() => {
    const onKey = (e) => {
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'l') {
        e.preventDefault()
        setOwnerMode((prev) => {
          const next = !prev
          sessionStorage.setItem('pytan_owner_mode', next ? '1' : '0')
          if (!next) setTab((t) => (t === 'leads' ? 'ops' : t))
          return next
        })
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  // Fallback for browsers without <dialog closedby="any"> support (modern-web-guidance)
  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if ('closedBy' in HTMLDialogElement.prototype) return
    const handleBackdrop = (event) => {
      if (event.target !== dialog) return
      const rect = dialog.getBoundingClientRect()
      const inside =
        rect.top <= event.clientY &&
        event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX &&
        event.clientX <= rect.left + rect.width
      if (!inside) dialog.close()
    }
    dialog.addEventListener('click', handleBackdrop)
    return () => dialog.removeEventListener('click', handleBackdrop)
  }, [])

  const openModal = (content) => {
    setModalContent(content)
    requestAnimationFrame(() => {
      if (dialogRef.current && !dialogRef.current.open) {
        dialogRef.current.showModal()
      }
    })
  }

  const handleUploadFile = async (file) => {
    setUploading(true)
    try {
      const res = await api.uploadDocument(file)
      setLastExtraction(res.extraction)
      await refreshAll()
      if (res.saved_records?.[0]) setSelected(res.saved_records[0])
    } catch (err) {
      setErrorMsg(err.message)
    } finally {
      setUploading(false)
    }
  }

  const handleRunRealPdf = async (filename) => {
    setUploading(true)
    try {
      const res = await api.testRealPdf(filename)
      setLastExtraction(res.extraction)
      await refreshAll()
      if (res.saved_records?.[0]) setSelected(res.saved_records[0])
    } catch (err) {
      setErrorMsg(err.message)
    } finally {
      setUploading(false)
    }
  }

  const handleResolve = async (id) => {
    await api.resolveShipment(id)
    await refreshAll()
  }

  const handleUpdateShipment = async (id, patch) => {
    await api.updateShipment(id, patch)
    await refreshAll()
  }

  const handleSyncTracking = async (id) => {
    const res = await api.syncTracking(id)
    await refreshAll()
    return res
  }

  const handleDelete = async (id) => {
    await api.deleteShipment(id)
    setSelected(null)
    await refreshAll()
  }

  const handleOpenDispute = async (id) => {
    const packet = await api.getDisputePacket(id)
    openModal({
      title: `Carrier Dispute Packet — ${packet.container}`,
      subtitle: packet.subject,
      body: packet.body,
      actionUrl: `mailto:?subject=${encodeURIComponent(packet.subject)}&body=${encodeURIComponent(packet.body)}`,
      actionLabel: 'Open in Email Client',
    })
    await refreshAll()
  }

  const handleOpenWhatsapp = async (id) => {
    const payload = await api.getWhatsappChase(id)
    openModal({
      title: `WhatsApp Drayage Dispatch — ${payload.container}`,
      subtitle: 'Ready to send directly to trucker or Customs House Agent',
      body: payload.message,
      actionUrl: payload.whatsapp_url,
      actionLabel: 'Send via WhatsApp',
    })
    await refreshAll()
  }

  const handleGenerateDailyLeads = async (regions, count) => {
    setGeneratingLeads(true)
    try {
      await api.generateDailyLeads(regions, count)
      await refreshAll()
    } catch (err) {
      setErrorMsg(err.message)
    } finally {
      setGeneratingLeads(false)
    }
  }

  const handleUpdateLeadStatus = async (id, status) => {
    await api.updateLeadStatus(id, status)
    await refreshAll()
  }

  const handleWorkspaceChange = (nextWs) => {
    setWorkspaceId(nextWs)
    setApiWorkspace(nextWs)
    setSelected(null)
    setTimeout(() => refreshAll(), 0)
  }

  const handleSyncInbox = async () => {
    try {
      const res = await api.syncInbox()
      setInboxSyncMsg(res.message || `${res.status}: ${res.containers_saved} saved`)
      await refreshAll()
    } catch (err) {
      setInboxSyncMsg(err.message)
    }
  }

  if (isStandaloneLeads) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', height: '100dvh', background: 'var(--bg-canvas)' }}>
        <header className="topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div className="rail-brand-mark" style={{ width: 30, height: 30 }}>
              <VesselCrestMark size={17} />
            </div>
            <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--ink-primary)' }}>
              pyTan Maritime <span style={{ color: 'var(--ink-muted)', fontWeight: 400 }}>/ Private Lead Engine Desktop</span>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span className="badge badge-clean">Cookie-Free Discovery</span>
            <button type="button" className="btn-secondary" onClick={refreshAll} style={{ padding: '6px 11px', fontSize: 12 }}>
              <i className="ti ti-refresh" aria-hidden="true" />
              Refresh
            </button>
          </div>
        </header>
        <main className="main-scroll">
          {errorMsg && (
            <div className="panel" style={{ marginBottom: 14, borderColor: 'rgba(207,110,92,0.4)', color: 'var(--status-alert)', fontSize: 12.5 }}>
              {errorMsg}
            </div>
          )}
          <LeadCommandCenter
            leads={leads}
            generating={generatingLeads}
            serperLive={Boolean(health?.serper_live_enabled)}
            geminiEnabled={Boolean(health?.gemini?.enabled)}
            geminiModel={health?.gemini?.model || ''}
            onGenerateDaily={handleGenerateDailyLeads}
            onUpdateStatus={handleUpdateLeadStatus}
            onRefresh={refreshAll}
          />
        </main>
      </div>
    )
  }

  return (
    <div className="app-shell">
      {/* Left Labeled Navigation Sidebar */}
      <nav className="left-rail" aria-label="Primary workspace">
        <div className="rail-brand">
          <div className="rail-brand-mark">
            <VesselCrestMark size={20} />
          </div>
          <div>
            <div style={{ fontSize: 13.5, fontWeight: 600, lineHeight: 1.2 }}>pyTan Maritime</div>
            <div style={{ fontSize: 10.5, color: 'var(--ink-muted)' }}>Port Fee Shield</div>
          </div>
        </div>
        {(ownerMode ? [...CLIENT_NAV_ITEMS, OWNER_ONLY_TAB] : CLIENT_NAV_ITEMS).map((item) => (
          <button
            key={item.id}
            type="button"
            className="rail-btn"
            aria-current={tab === item.id ? 'page' : undefined}
            onClick={() => setTab(item.id)}
          >
            <i className={`ti ${item.icon}`} style={{ fontSize: 18 }} aria-hidden="true" />
            <span>{item.label}</span>
          </button>
        ))}
      </nav>

      {/* Main Workspace Column */}
      <div className="workspace-col">
        <header className="topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <div>
              <div style={{ fontSize: 14, fontWeight: 600, letterSpacing: '-0.01em', color: 'var(--ink-primary)' }}>
                pyTan Maritime <span style={{ color: 'var(--ink-muted)', fontWeight: 400 }}>/ Demurrage &amp; Detention Bridge</span>
              </div>
            </div>
            {prospectName && (
              <span className="badge badge-urgent">Tailored View: {prospectName}</span>
            )}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <select
              aria-label="Active client workspace"
              value={workspaceId}
              onChange={(e) => handleWorkspaceChange(e.target.value)}
              style={{ fontSize: 12, padding: '5px 9px' }}
            >
              {(health?.workspaces || ['default']).map((ws) => (
                <option key={ws} value={ws}>Workspace: {ws}</option>
              ))}
              <option value="pioneer-client-1">Workspace: pioneer-client-1</option>
              <option value="jebel-ali-ops">Workspace: jebel-ali-ops</option>
            </select>
            <input
              type="text"
              value={prospectName}
              onChange={(e) => setProspectName(e.target.value)}
              placeholder="Personalize for client..."
              aria-label="Personalize view for client"
              style={{ width: 170, fontSize: 12, padding: '5px 10px' }}
            />
            <button type="button" className="btn-secondary" onClick={refreshAll} style={{ padding: '6px 11px', fontSize: 12 }}>
              <i className="ti ti-refresh" aria-hidden="true" />
              Sync
            </button>
          </div>
        </header>

        <main className="main-scroll">
          {errorMsg && (
            <div className="panel" style={{ marginBottom: 14, borderColor: 'rgba(207,110,92,0.4)', color: 'var(--status-alert)', fontSize: 12.5 }}>
              {errorMsg}
            </div>
          )}

          {tab === 'ops' && (
            <OperationsDeck
              shipments={shipments}
              analytics={analytics}
              realPdfs={health?.real_test_pdfs || []}
              selected={selected}
              onSelect={setSelected}
              onUploadFile={handleUploadFile}
              onRunRealPdf={handleRunRealPdf}
              onUpdateShipment={handleUpdateShipment}
              onSyncTracking={handleSyncTracking}
              onDelete={handleDelete}
              onOpenDispute={handleOpenDispute}
              onOpenWhatsapp={handleOpenWhatsapp}
              uploading={uploading}
              lastExtraction={lastExtraction}
              hitlActions={hitlActions}
              onRefresh={refreshAll}
            />
          )}

          {tab === 'leads' && (
            <LeadCommandCenter
              leads={leads}
              generating={generatingLeads}
              serperLive={Boolean(health?.serper_live_enabled)}
              geminiEnabled={Boolean(health?.gemini?.enabled)}
              geminiModel={health?.gemini?.model || ''}
              onGenerateDaily={handleGenerateDailyLeads}
              onUpdateStatus={handleUpdateLeadStatus}
              onRefresh={refreshAll}
            />
          )}

          {tab === 'commercial' && (
            <PricingAndSystem
              health={health}
              auditEvents={auditEvents}
              onSyncInbox={handleSyncInbox}
              inboxSyncMsg={inboxSyncMsg}
            />
          )}
        </main>
      </div>

      {/* Native Top-Layer Light-Dismiss Dialog (modern-web-guidance) */}
      <dialog
        ref={dialogRef}
        className="maritime-dialog"
        closedby="any"
        aria-labelledby="maritime-dialog-title"
      >
        {modalContent && (
          <div style={{ padding: 22, display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
              <div>
                <h2 id="maritime-dialog-title" style={{ fontSize: 16, fontWeight: 600 }}>
                  {modalContent.title}
                </h2>
                <p style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 2 }}>
                  {modalContent.subtitle}
                </p>
              </div>
              <form method="dialog">
                <button type="submit" className="btn-ghost" aria-label="Close dialog">
                  Close
                </button>
              </form>
            </div>

            <pre
              className="mono"
              style={{
                background: 'var(--bg-inset)',
                border: '1px solid var(--border-subtle)',
                borderRadius: 'var(--radius-md)',
                padding: 14,
                fontSize: 12,
                whiteSpace: 'pre-wrap',
                lineHeight: 1.55,
                color: 'var(--ink-primary)',
                maxHeight: 360,
                overflowY: 'auto',
              }}
            >
              {modalContent.body}
            </pre>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => navigator.clipboard?.writeText(modalContent.body)}
              >
                Copy Text
              </button>
              <a
                href={modalContent.actionUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-primary"
                style={{ textDecoration: 'none' }}
              >
                {modalContent.actionLabel}
              </a>
            </div>
          </div>
        )}
      </dialog>
    </div>
  )
}
