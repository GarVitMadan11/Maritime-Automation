import { useRef, useState } from 'react'
import { api } from '../api/client.js'

const TIERS = [
  {
    name: 'Tier 1 — US, UK, Western Europe & Australia',
    ports: 'NY/NJ, Savannah, Houston, LA/LB, Felixstowe, Rotterdam, Antwerp, Hamburg, Sydney, Melbourne',
    audit: '$490 – $950 (100% credited to setup; $0 for Pioneer clients 1-3)',
    setup: '$2,500 – $5,000 (Pioneer rate: $1,500)',
    mrr: '$990 / $1,750 / $2,800 per month',
    upsell: '+15-20% contingency fee on refunded FMC / carrier demurrage disputes',
  },
  {
    name: 'Tier 2 — Gulf (GCC) & South America',
    ports: 'Jebel Ali (Dubai), Dammam, Jeddah, Sohar, Santos, Cartagena, Callao, San Antonio',
    audit: '$300 – $500 (100% credited to setup)',
    setup: '$1,500 – $3,000',
    mrr: '$650 – $1,400 per month',
    upsell: 'WhatsApp-first trucker & customs clearance dispatch automation',
  },
  {
    name: 'Tier 3 — India',
    ports: 'Nhava Sheva / JNPT, Mundra, Chennai, Cochin, Pipavav, ICD Tughlakabad',
    audit: 'INR 15,000 – 25,000 (credited to setup)',
    setup: 'INR 65,000 – 1,25,000',
    mrr: 'INR 30,000 – 65,000 per month',
    upsell: 'CFS/ICD storage + Shipping Line Detention + CHA WhatsApp alert suite',
  },
]

export function PricingAndSystem({ health, auditEvents, onSyncInbox, inboxSyncMsg }) {
  const [monthlyContainers, setMonthlyContainers] = useState(250)
  const [avgPenalty, setAvgPenalty] = useState(780)
  const [auditClient, setAuditClient] = useState('')
  const [auditBusy, setAuditBusy] = useState(false)
  const [invAuditBusy, setInvAuditBusy] = useState(false)
  const [invAuditRes, setInvAuditRes] = useState(null)
  const [invFile, setInvFile] = useState(null)
  const [invErr, setInvErr] = useState('')
  const zipRef = useRef(null)
  const invRef = useRef(null)
  const annualExposure = monthlyContainers * avgPenalty * 12 * 0.14
  const estSavings = Math.round(annualExposure * 0.72)

  const handleInvoiceSpreadsheet = async (file) => {
    if (!file) return
    setInvFile(file)
    setInvAuditBusy(true)
    setInvErr('')
    try {
      const res = await api.uploadBatchInvoicesAudit(file, auditClient || 'Prospective Maritime Client')
      setInvAuditRes(res)
    } catch (err) {
      setInvErr(err.message)
    } finally {
      setInvAuditBusy(false)
    }
  }

  const handleDownloadRecoveryPdf = async () => {
    if (!invFile) return
    setInvAuditBusy(true)
    try {
      const blob = await api.downloadBatchInvoicesAuditPdf(invFile, auditClient || 'Prospective Maritime Client')
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `Cash_Recovery_Audit_${(auditClient || 'Client').replace(/\s+/g, '_')}.pdf`
      a.click()
      URL.revokeObjectURL(url)
    } finally {
      setInvAuditBusy(false)
    }
  }

  const handleZipUpload = async (file) => {
    if (!file) return
    setAuditBusy(true)
    try {
      const blob = await api.uploadBatchAuditZip(file, auditClient || 'Prospective Maritime Client')
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `Leakage_Audit_${(auditClient || 'Client').replace(/\s+/g, '_')}.pdf`
      a.click()
      URL.revokeObjectURL(url)
    } finally {
      setAuditBusy(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* Commercial Pricing Matrix */}
      <section className="panel">
        <div className="panel-header">
          <span className="panel-title">Commercial Fee Architecture — Audit, Setup &amp; Recurring Retainer</span>
          <span className="mono" style={{ fontSize: 11, color: 'var(--brass)' }}>GLOBAL TIERS</span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: 14 }}>
          {TIERS.map((t) => (
            <div key={t.name} style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-md)', padding: 16 }}>
              <h3 style={{ fontSize: 14, fontWeight: 600, color: 'var(--brass-bright)' }}>{t.name}</h3>
              <p style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginTop: 4 }}>{t.ports}</p>

              <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 8, fontSize: 12.5 }}>
                <div>
                  <span style={{ color: 'var(--ink-muted)', display: 'block', fontSize: 10.5, textTransform: 'uppercase' }}>7-Day Leakage Audit</span>
                  <span className="mono">{t.audit}</span>
                </div>
                <div>
                  <span style={{ color: 'var(--ink-muted)', display: 'block', fontSize: 10.5, textTransform: 'uppercase' }}>One-Time Setup Fee</span>
                  <span className="mono">{t.setup}</span>
                </div>
                <div>
                  <span style={{ color: 'var(--ink-muted)', display: 'block', fontSize: 10.5, textTransform: 'uppercase' }}>Monthly Recurring Fee</span>
                  <span className="mono" style={{ color: 'var(--status-ok)', fontWeight: 600 }}>{t.mrr}</span>
                </div>
                <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)', paddingTop: 6, borderTop: '1px solid var(--border-subtle)' }}>
                  {t.upsell}
                </div>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Batch ZIP Leakage Audit Generator + Live Inbox Auto-Ingestion */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        <section className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="panel-title">7-Day Historical Leakage Audit Generator (Batch ZIP → PDF)</div>
          <p style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
            Drop a prospect&apos;s `.zip` archive of carrier Arrival Notice PDFs to generate an executive Demurrage &amp; Detention Leakage Audit PDF ready for sales calls.
          </p>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <input
              type="text"
              value={auditClient}
              onChange={(e) => setAuditClient(e.target.value)}
              placeholder="Prospect company name..."
              aria-label="Prospect company name for audit report"
              style={{ flex: 1, minWidth: 180 }}
            />
            <button
              type="button"
              className="btn-primary"
              disabled={auditBusy}
              onClick={() => zipRef.current?.click()}
            >
              <i className="ti ti-file-zip" aria-hidden="true" />
              {auditBusy ? 'Auditing ZIP...' : 'Upload ZIP → Audit PDF'}
            </button>
            <a
              href={api.getDemoAuditPdfUrl(auditClient || 'Demo Maritime Operator')}
              target="_blank"
              rel="noopener noreferrer"
              className="btn-secondary"
              style={{ textDecoration: 'none' }}
            >
              Sample Audit PDF
            </a>
            <input
              ref={zipRef}
              type="file"
              accept=".zip"
              style={{ display: 'none' }}
              onChange={(e) => {
                if (e.target.files?.[0]) handleZipUpload(e.target.files[0])
                e.target.value = ''
              }}
            />
          </div>
        </section>

        <section className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="panel-title">Client D&amp;D Cash-Recovery Auditor (CSV / Excel → Recovery PDF)</div>
          <p style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
            Upload a prospect&apos;s closed container D&amp;D bills (`.csv` or `.xlsx`) to calculate exact overcharges across weekends, port holidays, holds &amp; closed terminal gates.
          </p>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <button
              type="button"
              className="btn-primary"
              disabled={invAuditBusy}
              onClick={() => invRef.current?.click()}
            >
              <i className="ti ti-file-spreadsheet" aria-hidden="true" />
              {invAuditBusy ? 'Auditing Bills...' : 'Upload Bills (CSV / XLSX)'}
            </button>
            <a href={api.getSampleInvoicesCsvUrl()} className="btn-secondary" style={{ textDecoration: 'none' }}>
              Sample CSV
            </a>
            {invFile && invAuditRes && (
              <button type="button" className="btn-secondary" disabled={invAuditBusy} onClick={handleDownloadRecoveryPdf}>
                Download Recovery PDF
              </button>
            )}
            <input
              ref={invRef}
              type="file"
              accept=".csv,.xlsx"
              style={{ display: 'none' }}
              onChange={(e) => {
                if (e.target.files?.[0]) handleInvoiceSpreadsheet(e.target.files[0])
                e.target.value = ''
              }}
            />
          </div>
          {invErr && <div style={{ fontSize: 12, color: 'var(--status-alert)' }}>{invErr}</div>}
          {invAuditRes && (
            <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--brass-border)', borderRadius: 'var(--radius-sm)', padding: '10px 12px', fontSize: 12 }}>
              <div>
                Audited <strong className="mono">{invAuditRes.invoices_audited}</strong> bills · Overcharged:{' '}
                <strong className="mono" style={{ color: 'var(--status-alert)' }}>{invAuditRes.overcharged_count}</strong> · Recoverable:{' '}
                <strong className="mono" style={{ color: 'var(--status-ok)' }}>${invAuditRes.total_overcharge_usd?.toLocaleString()}</strong>{' '}
                ({invAuditRes.overcharge_pct}% of ${invAuditRes.total_billed_usd?.toLocaleString()} billed)
              </div>
            </div>
          )}
        </section>

        <section className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="panel-title">Shared Inbox Auto-Ingestion (IMAP SSL &amp; Microsoft 365 Graph)</div>
          <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
            Provider:{' '}
            <span className="mono" style={{ color: health?.inbox?.configured ? 'var(--status-ok)' : 'var(--brass-bright)' }}>
              {health?.inbox?.provider || 'unconfigured'}
            </span>
            {health?.inbox?.mailbox ? ` · ${health.inbox.mailbox}` : ' · Configure MARITIME_EMAIL or MS_GRAPH_ACCESS_TOKEN in .env'}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <button type="button" className="btn-secondary" onClick={onSyncInbox}>
              <i className="ti ti-mail-forward" style={{ color: 'var(--brass)' }} aria-hidden="true" />
              Run Inbox Attachment Sync Now
            </button>
            {inboxSyncMsg && <span style={{ fontSize: 11.5, color: 'var(--ink-secondary)' }}>{inboxSyncMsg}</span>}
          </div>
        </section>
      </div>

      {/* ROI Simulator + System Health */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        <section className="panel">
          <div className="panel-title" style={{ marginBottom: 12 }}>Client Demurrage Recovery Calculator</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: 12.5 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Monthly Import Containers</span>
                <span className="mono" style={{ color: 'var(--brass-bright)' }}>{monthlyContainers} boxes/mo</span>
              </div>
              <input
                type="range"
                min={30}
                max={1500}
                step={10}
                value={monthlyContainers}
                onChange={(e) => setMonthlyContainers(Number(e.target.value))}
              />
            </label>

            <label style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: 12.5 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Avg. Penalty per Delayed Container</span>
                <span className="mono" style={{ color: 'var(--brass-bright)' }}>${avgPenalty}</span>
              </div>
              <input
                type="range"
                min={200}
                max={2500}
                step={20}
                value={avgPenalty}
                onChange={(e) => setAvgPenalty(Number(e.target.value))}
              />
            </label>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginTop: 6 }}>
              <div style={{ background: 'var(--bg-inset)', padding: 12, borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)' }}>
                <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>Est. Annual Leakage (14% delay rate)</div>
                <div className="mono" style={{ fontSize: 19, color: 'var(--status-alert)', marginTop: 4 }}>
                  ${Math.round(annualExposure).toLocaleString()}
                </div>
              </div>
              <div style={{ background: 'var(--bg-inset)', padding: 12, borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-subtle)' }}>
                <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>Est. Annual Savings (72% reduction)</div>
                <div className="mono" style={{ fontSize: 19, color: 'var(--status-ok)', marginTop: 4 }}>
                  ${estSavings.toLocaleString()}
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="panel">
          <div className="panel-title" style={{ marginBottom: 12 }}>Backend &amp; Compliance Diagnostics</div>
          {health ? (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, fontSize: 12.5 }}>
              <div style={{ background: 'var(--bg-inset)', padding: 11, borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>API Runtime</div>
                <div className="mono" style={{ color: 'var(--status-ok)', marginTop: 3 }}>FastAPI v{health.version} ({health.status})</div>
              </div>
              <div style={{ background: 'var(--bg-inset)', padding: 11, borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>LinkedIn Account Safety</div>
                <div className="mono" style={{ color: 'var(--status-ok)', marginTop: 3 }}>
                  Cookies Used: {String(health.linkedin_cookies_used)}
                </div>
              </div>
              <div style={{ background: 'var(--bg-inset)', padding: 11, borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>Database Store</div>
                <div className="mono" style={{ marginTop: 3 }}>{health.database} ({health.shipments_count} boxes / {health.leads_count} leads)</div>
              </div>
              <div style={{ background: 'var(--bg-inset)', padding: 11, borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>Verified Real PDFs</div>
                <div className="mono" style={{ marginTop: 3 }}>{(health.real_test_pdfs || []).length} loaded on disk</div>
              </div>
            </div>
          ) : (
            <div style={{ color: 'var(--ink-muted)', fontSize: 12.5 }}>Connecting to FastAPI backend...</div>
          )}
        </section>
      </div>

      {/* Immutable Audit Ledger */}
      <section className="panel">
        <div className="panel-title" style={{ marginBottom: 10 }}>Operational Audit Stream</div>
        <div tabindex="0" role="region" aria-label="Operational audit log" className="table-wrapper" style={{ maxBlockSize: 280 }}>
          <table className="maritime-table">
            <thead>
              <tr>
                <th>Timestamp (UTC)</th>
                <th>Event</th>
                <th>Entity</th>
                <th>Summary</th>
              </tr>
            </thead>
            <tbody>
              {auditEvents.map((ev) => (
                <tr key={ev.id}>
                  <td data-label="Time" className="mono" style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>{ev.timestamp}</td>
                  <td data-label="Event"><span className="badge badge-urgent">{ev.event_type}</span></td>
                  <td data-label="Entity" className="mono">{ev.entity_id || '—'}</td>
                  <td data-label="Summary">{ev.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
