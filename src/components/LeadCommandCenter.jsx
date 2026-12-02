import { useEffect, useState } from 'react'
import { api } from '../api/client.js'

const REGIONS = ['All', 'US', 'UK', 'Europe', 'Australia', 'Gulf', 'South America', 'India']
const STATUS_OPTIONS = ['new', 'connect_sent', 'accepted', 'contacted', 'replied', 'audit_booked', 'archived']

export function LeadCommandCenter({ leads, serperLive, onUpdateStatus, onRefresh }) {
  const [selectedRegion, setSelectedRegion] = useState('All')
  const [showArchived, setShowArchived] = useState(false)
  const [copiedId, setCopiedId] = useState(null)
  const [enrichingId, setEnrichingId] = useState(null)
  const [enrichNotice, setEnrichNotice] = useState({})
  const [msgTabById, setMsgTabById] = useState({})
  const [streamState, setStreamState] = useState({ running: false, extracted: 0, target: 15, message: '' })
  const [batchEnriching, setBatchEnriching] = useState(false)
  const [batchEnrichMsg, setBatchEnrichMsg] = useState('')
  const [outreach, setOutreach] = useState(null)
  const [maxEmails, setMaxEmails] = useState(50)
  const [delaySec, setDelaySec] = useState(60)
  const [dryRun, setDryRun] = useState(true)

  useEffect(() => {
    let active = true
    const poll = async () => {
      try {
        const st = await api.getOutreachStatus()
        if (active) setOutreach(st)
      } catch {
        // Ignore transient poll error
      }
    }
    poll()
    const id = setInterval(poll, 2500)
    return () => { active = false; clearInterval(id) }
  }, [])

  const handleBatchEnrich = async () => {
    setBatchEnriching(true)
    setBatchEnrichMsg(`Scanning up to 15 companies (${selectedRegion}) for public emails & phones...`)
    try {
      const res = await api.enrichLeadsBatch(selectedRegion, 15)
      setBatchEnrichMsg(res.message)
      if (onRefresh) await onRefresh()
      setOutreach(await api.getOutreachStatus())
    } catch (err) {
      setBatchEnrichMsg(err.message)
    } finally {
      setBatchEnriching(false)
    }
  }

  const handleStartCampaign = async () => {
    const res = await api.startOutreach({
      max_emails: maxEmails,
      delay_seconds: delaySec,
      dry_run: dryRun,
      region: selectedRegion,
    })
    setOutreach(res)
  }

  const handleStopCampaign = async () => {
    const res = await api.stopOutreach()
    setOutreach(res)
  }

  const handleStartStream = () => {
    if (streamState.running) return
    setStreamState({ running: true, extracted: 0, target: 15, message: `Starting live scan (${selectedRegion})...` })
    const url = `/api/leads/generate-stream?regions=${encodeURIComponent(selectedRegion)}&count=15`
    const es = new EventSource(url)

    es.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        setStreamState({
          running: data.type !== 'done',
          extracted: data.extracted ?? 0,
          target: data.target ?? 15,
          message: data.message || '',
        })
        if (data.type === 'lead' || data.type === 'done') {
          if (onRefresh) onRefresh()
        }
        if (data.type === 'done') {
          es.close()
        }
      } catch {
        // Ignore malformed event
      }
    }

    es.onerror = () => {
      es.close()
      setStreamState((prev) => ({
        ...prev,
        running: false,
        message: prev.extracted > 0 ? `Stopped after ${prev.extracted}/${prev.target} leads.` : 'Connection interrupted — please retry.',
      }))
      if (onRefresh) onRefresh()
    }
  }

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
              disabled={streamState.running}
              onClick={handleStartStream}
            >
              <i className="ti ti-radar-2" aria-hidden="true" />
              {streamState.running
                ? `Extracting ${streamState.extracted} / ${streamState.target} Leads...`
                : `Generate 15 Fresh Prospects (${selectedRegion})`}
            </button>
          </div>
        </div>
      </section>

      {/* Live Extraction Progress Banner (x / 15 leads) */}
      {(streamState.running || streamState.message) && (
        <section
          className="panel"
          aria-live="polite"
          style={{
            padding: '12px 18px',
            borderColor: streamState.running ? 'var(--brass)' : 'var(--border-strong)',
            background: streamState.running ? 'rgba(222,163,92,0.08)' : 'var(--bg-card)',
            display: 'flex',
            flexDirection: 'column',
            gap: 8,
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: streamState.running ? 'var(--brass-bright)' : 'var(--status-ok)' }}>
              {streamState.running ? 'LIVE SCAN RUNNING' : 'EXTRACTION COMPLETE'} — {streamState.message}
            </div>
            <div className="mono" style={{ fontSize: 14, fontWeight: 600, color: 'var(--ink-primary)' }}>
              {streamState.extracted} / {streamState.target} leads
            </div>
          </div>
          <progress
            value={streamState.extracted}
            max={streamState.target}
            style={{ width: '100%', height: 7, borderRadius: 999 }}
          />
        </section>
      )}

      {/* Autonomous Staggered Cold Email Campaign Bar (Up to 50 / run) */}
      <section className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="panel-title">Autonomous Cold Email Campaign (Safe Staggered Queue — Up to 50)</div>
            <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 2 }}>
              Ready to email: <strong className="mono" style={{ color: 'var(--brass-bright)' }}>{outreach?.ready_email_count ?? 0}</strong> lead(s) with emails ·{' '}
              SMTP: <strong style={{ color: outreach?.smtp?.configured ? 'var(--status-ok)' : 'var(--brass)' }}>
                {outreach?.smtp?.configured ? `${outreach.smtp.user}` : 'Not configured in .env (Dry-Run works now)'}
              </strong>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn-secondary"
              disabled={batchEnriching}
              onClick={handleBatchEnrich}
            >
              <i className="ti ti-mail-search" style={{ color: 'var(--brass)' }} aria-hidden="true" />
              {batchEnriching ? 'Finding Emails...' : '1. Find Emails (Batch 15)'}
            </button>

            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--ink-secondary)' }}>
              Cap:
              <input
                type="number"
                min={1}
                max={50}
                value={maxEmails}
                onChange={(e) => setMaxEmails(Math.max(1, Math.min(50, Number(e.target.value) || 1)))}
                style={{ width: 58, padding: '4px 7px' }}
              />
            </label>

            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--ink-secondary)' }}>
              Delay(s):
              <input
                type="number"
                min={dryRun ? 2 : 30}
                max={300}
                value={delaySec}
                onChange={(e) => setDelaySec(Number(e.target.value) || 60)}
                style={{ width: 62, padding: '4px 7px' }}
              />
            </label>

            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--ink-secondary)', cursor: 'pointer' }}>
              <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} />
              Dry-Run
            </label>

            {outreach?.running ? (
              <button type="button" className="btn-secondary" onClick={handleStopCampaign} style={{ borderColor: 'var(--status-alert)', color: 'var(--status-alert)' }}>
                Stop Campaign
              </button>
            ) : (
              <button type="button" className="btn-primary" onClick={handleStartCampaign}>
                <i className="ti ti-send" aria-hidden="true" />
                {dryRun ? `2. Test Dry-Run (${Math.min(maxEmails, outreach?.ready_email_count ?? 0)})` : `2. Send Live (Up to ${maxEmails})`}
              </button>
            )}
          </div>
        </div>

        {batchEnrichMsg && (
          <div style={{ fontSize: 12, color: 'var(--brass-bright)' }}>{batchEnrichMsg}</div>
        )}

        {(outreach?.running || (outreach?.sent ?? 0) > 0 || (outreach?.message && outreach.message !== 'Idle')) && (
          <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)', padding: '10px 12px', display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
              <span style={{ color: outreach?.running ? 'var(--brass-bright)' : 'var(--status-ok)', fontWeight: 600 }}>
                {outreach?.message}
              </span>
              <span className="mono">
                {outreach?.sent ?? 0} / {outreach?.target ?? 0} sent {outreach?.failed ? `· ${outreach.failed} failed` : ''}
              </span>
            </div>
            {(outreach?.target ?? 0) > 0 && (
              <progress value={outreach?.sent ?? 0} max={outreach?.target ?? 1} style={{ width: '100%', height: 6 }} />
            )}
            {outreach?.recent_log?.length > 0 && (
              <div className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)', display: 'flex', flexDirection: 'column', gap: 2, marginTop: 2 }}>
                {outreach.recent_log.slice(0, 4).map((ln, idx) => <div key={idx}>{ln}</div>)}
              </div>
            )}
          </div>
        )}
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

              {/* 2-Step LinkedIn Outreach Preview: Step 1 Connect Note (<=200 chars) | Step 2 Follow-up DM */}
              {(() => {
                const activeMsgTab = msgTabById[lead.id] || (lead.status === 'accepted' ? 'dm' : 'note')
                const connectNote = lead.linkedin_connect_note || ''
                const displayMsg = activeMsgTab === 'note' ? connectNote : lead.outreach_linkedin_dm
                return (
                  <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)', padding: '9px 11px', display: 'flex', flexDirection: 'column', gap: 7 }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                      <div style={{ display: 'flex', gap: 4 }}>
                        <button
                          type="button"
                          onClick={() => setMsgTabById((p) => ({ ...p, [lead.id]: 'note' }))}
                          className={activeMsgTab === 'note' ? 'btn-secondary' : 'btn-ghost'}
                          style={{ padding: '3px 8px', fontSize: 10.5, borderColor: activeMsgTab === 'note' ? 'var(--brass-border)' : 'transparent' }}
                        >
                          1. Connect Note ({connectNote.length}/200)
                        </button>
                        <button
                          type="button"
                          onClick={() => setMsgTabById((p) => ({ ...p, [lead.id]: 'dm' }))}
                          className={activeMsgTab === 'dm' ? 'btn-secondary' : 'btn-ghost'}
                          style={{ padding: '3px 8px', fontSize: 10.5, borderColor: activeMsgTab === 'dm' ? 'var(--brass-border)' : 'transparent' }}
                        >
                          2. After-Accept DM
                        </button>
                      </div>
                      <span style={{ fontSize: 10, color: connectNote.length <= 200 ? 'var(--status-ok)' : 'var(--status-alert)' }}>
                        {activeMsgTab === 'note' ? 'Fits Add a Note' : 'After Accept'}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--ink-secondary)', lineHeight: 1.45 }}>
                      {displayMsg}
                    </div>
                  </div>
                )
              })()}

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

                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => copyText(`note-${lead.id}`, lead.linkedin_connect_note || '')}
                  style={{ padding: '5px 9px', fontSize: 11.5 }}
                >
                  {copiedId === `note-${lead.id}` ? 'Copied Note!' : 'Copy Connect Note'}
                </button>

                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => copyText(`li-${lead.id}`, lead.outreach_linkedin_dm)}
                  style={{ fontSize: 11.5 }}
                >
                  {copiedId === `li-${lead.id}` ? 'Copied DM!' : 'Copy Follow-up DM'}
                </button>

                {lead.whatsapp_number && lead.whatsapp_number.replace(/\D/g, '').length >= 9 && (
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
                )}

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
