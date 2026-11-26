import { useState } from 'react'

const REGIONS = ['All', 'US', 'UK', 'Europe', 'Australia', 'Gulf', 'South America', 'India']
const STATUS_OPTIONS = ['new', 'contacted', 'replied', 'audit_booked', 'archived']

export function LeadCommandCenter({ leads, generating, serperLive, onGenerateDaily, onUpdateStatus }) {
  const [selectedRegion, setSelectedRegion] = useState('All')
  const [copiedId, setCopiedId] = useState(null)

  const visibleLeads = leads.filter(
    (l) => selectedRegion === 'All' || l.region === selectedRegion
  )

  const copyText = async (key, text) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedId(key)
      setTimeout(() => setCopiedId(null), 1800)
    } catch {
      // Clipboard fallback ignored silently
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* Header & Cookie-Free Safety Bar */}
      <section className="panel" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16 }}>
        <div>
          <div className="panel-title">Daily 15-Prospect Maritime Lead Engine</div>
          <h2 style={{ fontSize: 18, fontWeight: 600, marginTop: 4, color: 'var(--ink-primary)' }}>
            Mid-Market NVOCCs, Freight Forwarders, Customs Brokers &amp; Drayage Operators
          </h2>
          <p style={{ fontSize: 12.5, color: 'var(--ink-secondary)', marginTop: 4, maxWidth: 720 }}>
            Targets 15-150 employee operators with high container demurrage exposure and zero in-house software teams.
            Tier-1 giants (DHL, Kuehne+Nagel, DSV, Maersk, MSC) are automatically excluded.
          </p>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span className="badge badge-clean">Zero LinkedIn Cookies Used</span>
            <span className="badge badge-urgent">
              {serperLive ? 'Live Google Index Active' : 'Registry Mode (Add SERPER_API_KEY for Live Index)'}
            </span>
          </div>
          <button
            type="button"
            className="btn-primary"
            disabled={generating}
            onClick={() => onGenerateDaily([selectedRegion], 15)}
          >
            <i className="ti ti-radar-2" aria-hidden="true" />
            {generating ? 'Generating 15 Prospects...' : `Generate 15 Daily Prospects (${selectedRegion})`}
          </button>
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
        <span className="mono" style={{ marginLeft: 'auto', fontSize: 12, color: 'var(--ink-muted)' }}>
          Showing {visibleLeads.length} prospect(s)
        </span>
      </div>

      {/* Prospect Cards Grid */}
      {visibleLeads.length === 0 ? (
        <div className="panel" style={{ textAlign: 'center', padding: '42px 24px', color: 'var(--ink-secondary)' }}>
          No prospects loaded for this region yet. Click <strong>Generate 15 Daily Prospects</strong> above to build today&apos;s outreach batch.
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(380px, 1fr))', gap: 14 }}>
          {visibleLeads.map((lead) => (
            <article key={lead.id} className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <h3 style={{ fontSize: 14.5, fontWeight: 600, color: 'var(--ink-primary)' }}>{lead.company_name}</h3>
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--brass)', marginTop: 2 }}>
                    {lead.port_hub} · {lead.country}
                  </div>
                  <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginTop: 2 }}>
                    {lead.category} · {lead.headcount_est} · {lead.monthly_teu_est}
                  </div>
                </div>
                <div style={{ textAlign: 'right', flexShrink: 0 }}>
                  <div className="mono" style={{ fontSize: 18, fontWeight: 600, color: 'var(--brass-bright)' }}>
                    {lead.icp_score}
                  </div>
                  <div style={{ fontSize: 9.5, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>ICP Fit</div>
                </div>
              </div>

              <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)', padding: '9px 11px', fontSize: 12 }}>
                <div style={{ fontWeight: 600, color: 'var(--ink-primary)' }}>
                  {lead.decision_maker_name} — <span style={{ fontWeight: 400, color: 'var(--ink-secondary)' }}>{lead.decision_maker_role}</span>
                </div>
                <ul style={{ marginTop: 6, paddingLeft: 16, color: 'var(--ink-muted)', fontSize: 11.5, display: 'flex', flexDirection: 'column', gap: 2 }}>
                  {(lead.icp_reasons || []).map((r, idx) => (
                    <li key={idx}>{r}</li>
                  ))}
                </ul>
              </div>

              {/* Action Row: LinkedIn + WhatsApp + Demo + Status */}
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7, alignItems: 'center' }}>
                <a
                  href={lead.linkedin_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-secondary"
                  style={{ textDecoration: 'none', padding: '5px 10px', fontSize: 11.5 }}
                >
                  <i className="ti ti-brand-linkedin" style={{ color: 'var(--brass)' }} aria-hidden="true" />
                  LinkedIn Profile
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
                  className="btn-ghost"
                  onClick={() => copyText(`li-${lead.id}`, lead.outreach_linkedin_dm)}
                  style={{ fontSize: 11.5 }}
                >
                  {copiedId === `li-${lead.id}` ? 'Copied DM' : 'Copy LinkedIn DM'}
                </button>

                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => copyText(`wa-${lead.id}`, lead.outreach_whatsapp_msg)}
                  style={{ fontSize: 11.5 }}
                >
                  {copiedId === `wa-${lead.id}` ? 'Copied WA' : 'Copy WA Script'}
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
