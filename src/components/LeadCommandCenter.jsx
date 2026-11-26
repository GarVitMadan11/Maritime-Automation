import { useState } from 'react'
import { api } from '../api/client.js'

const REGIONS = ['All', 'US', 'UK', 'Europe', 'Australia', 'Gulf', 'South America', 'India']
const STATUS_OPTIONS = ['new', 'contacted', 'replied', 'audit_booked', 'archived']

export function LeadCommandCenter({ leads, generating, serperLive, onGenerateDaily, onUpdateStatus, onRefresh }) {
  const [selectedRegion, setSelectedRegion] = useState('All')
  const [showArchived, setShowArchived] = useState(false)
  const [copiedId, setCopiedId] = useState(null)
  const [enrichingId, setEnrichingId] = useState(null)
  const [enrichNotice, setEnrichNotice] = useState({})

  const visibleLeads = leads.filter((l) => {
    if (!showArchived && l.status === 'archived') return false
    if (selectedRegion !== 'All' && l.region !== selectedRegion) return false
    return true
  })

  const copyText = async (key, text) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedId(key)
      setTimeout(() => setCopiedId(null), 1800)
    } catch {
      // Ignore clipboard failure
    }
  }

  const handleEnrich = async (leadId) => {
    setEnrichingId(leadId)
    try {
      const res = await api.enrichLead(leadId)
      setEnrichNotice((prev) => ({ ...prev, [leadId]: res.message }))
      if (onRefresh) await onRefresh()
    } catch (err) {
      setEnrichNotice((prev) => ({ ...prev, [leadId]: err.message }))
    } finally {
      setEnrichingId(null)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* Header & Controls */}
      <section className="panel" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16 }}>
        <div>
          <div className="panel-title">Private Daily Maritime Lead Engine</div>
          <h2 style={{ fontSize: 18, fontWeight: 600, marginTop: 4, color: 'var(--ink-primary)' }}>
            15 Fresh Mid-Market Maritime Decision-Makers Daily
          </h2>
          <p style={{ fontSize: 12.5, color: 'var(--ink-secondary)', marginTop: 4, maxWidth: 680 }}>
            Auto-deduplicates across days, balances leads across selected port regions, excludes Tier-1 enterprise giants,
            and writes first-name LinkedIn &amp; WhatsApp messages without touching your LinkedIn cookies.
          </p>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span className="badge badge-clean">Zero LinkedIn Cookies</span>
            <span className="badge badge-urgent">
              {serperLive ? 'Live Google Index Active' : 'Registry Mode'}
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <a href={api.getLeadsExportCsvUrl()} className="btn-secondary" style={{ textDecoration: 'none' }}>
              <i className="ti ti-download" aria-hidden="true" />
              Export CSV
            </a>
            <button
              type="button"
              className="btn-primary"
              disabled={generating}
              onClick={() => onGenerateDaily([selectedRegion], 15)}
            >
              <i className="ti ti-radar-2" aria-hidden="true" />
              {generating ? 'Finding 15 Fresh Prospects...' : `Generate 15 Fresh Prospects (${selectedRegion})`}
            </button>
          </div>
        </div>
      </section>

      {/* Region Filter Rail */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        {REGIONS.map((region) => (
          <button
            key={region}
            type="button"
            onClick={() => setSelectedRegion(region)}
            className={selectedRegion === region ? 'btn-primary' : 'btn-secondary'}
            style={{ padding: '6px 12px', fontSize: 12 }}
          >
            {region}
          </button>
        ))}

        <label style={{ marginLeft: 'auto', display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: 'var(--ink-secondary)', cursor: 'pointer' }}>
          <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
          Show skipped
        </label>
        <span className="mono" style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
          {visibleLeads.length} active
        </span>
      </div>

      {/* Prospect Cards Grid */}
      {visibleLeads.length === 0 ? (
        <div className="panel" style={{ textAlign: 'center', padding: '42px 24px', color: 'var(--ink-secondary)' }}>
          No active prospects for this filter. Click <strong>Generate 15 Fresh Prospects</strong> above to pull today&apos;s batch.
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(390px, 1fr))', gap: 14 }}>
          {visibleLeads.map((lead) => (
            <article key={lead.id} className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
                <div>
                  <h3 style={{ fontSize: 15, fontWeight: 600, color: 'var(--ink-primary)' }}>{lead.decision_maker_name}</h3>
                  <div style={{ fontSize: 12.5, color: 'var(--brass-bright)', marginTop: 2 }}>
                    {lead.decision_maker_role} · <strong>{lead.company_name}</strong>
                  </div>
                  <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginTop: 2 }}>
                    {lead.port_hub} · {lead.country} · {lead.batch_date}
                  </div>
                </div>
                <div style={{ textAlign: 'right', flexShrink: 0 }}>
                  <div className="mono" style={{ fontSize: 18, fontWeight: 600, color: 'var(--brass)' }}>
                    {lead.icp_score}
                  </div>
                  <div style={{ fontSize: 9.5, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>Fit</div>
                </div>
              </div>

              {/* Public Contact Details (populated via 1-click Enrich) */}
              {(lead.website || lead.whatsapp_number || lead.email) && (
                <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)', padding: '8px 10px', fontSize: 12, display: 'flex', flexWrap: 'wrap', gap: 12 }}>
                  {lead.website && (
                    <a href={lead.website} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--brass-bright)' }}>
                      Website
                    </a>
                  )}
                  {lead.whatsapp_number && <span className="mono">Phone: {lead.whatsapp_number}</span>}
                  {lead.email && <span className="mono">{lead.email}</span>}
                </div>
              )}

              {enrichNotice[lead.id] && (
                <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)' }}>{enrichNotice[lead.id]}</div>
              )}

              {/* Outreach Message Preview */}
              <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)', padding: '9px 11px', fontSize: 12, color: 'var(--ink-secondary)', lineHeight: 1.45 }}>
                {lead.outreach_linkedin_dm}
              </div>

              {/* Action Row */}
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7, alignItems: 'center' }}>
                <a
                  href={lead.linkedin_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-primary"
                  style={{ textDecoration: 'none', padding: '5px 10px', fontSize: 11.5 }}
                >
                  <i className="ti ti-brand-linkedin" aria-hidden="true" />
                  Open LinkedIn
                </a>

                <a
                  href={lead.whatsapp_link}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-secondary"
                  style={{ textDecoration: 'none', padding: '5px 10px', fontSize: 11.5 }}
                >
                  <i className="ti ti-brand-whatsapp" style={{ color: 'var(--status-ok)' }} aria-hidden="true" />
                  WhatsApp
                </a>

                <button
                  type="button"
                  className="btn-secondary"
                  disabled={enrichingId === lead.id}
                  onClick={() => handleEnrich(lead.id)}
                  style={{ padding: '5px 9px', fontSize: 11.5 }}
                >
                  {enrichingId === lead.id ? 'Finding...' : 'Find Site & Phone'}
                </button>

                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => copyText(`li-${lead.id}`, lead.outreach_linkedin_dm)}
                  style={{ fontSize: 11.5 }}
                >
                  {copiedId === `li-${lead.id}` ? 'Copied DM' : 'Copy DM'}
                </button>

                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => onUpdateStatus(lead.id, 'archived')}
                  style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}
                >
                  Skip
                </button>

                <select
                  aria-label={`Pipeline status for ${lead.company_name}`}
                  value={lead.status}
                  onChange={(e) => onUpdateStatus(lead.id, e.target.value)}
                  style={{ marginLeft: 'auto', padding: '4px 8px', fontSize: 11.5 }}
                >
                  {STATUS_OPTIONS.map((st) => (
                    <option key={st} value={st}>{st.replace('_', ' ')}</option>
                  ))}
                </select>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
