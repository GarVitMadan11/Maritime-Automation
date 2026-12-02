import { useEffect, useState } from 'react'
import { api } from '../api/client.js'

const REGIONS = ['All', 'US', 'UK', 'Europe', 'Australia', 'Gulf', 'South America', 'India']
const STATUS_OPTIONS = ['new', 'connect_sent', 'accepted', 'contacted', 'replied', 'audit_booked', 'archived']
const VERDICT_TABS = [
  { id: 'ready', label: 'Ready to Message' },
  { id: 'email_ready', label: 'Email Ready (MX)' },
  { id: 'whatsapp_ready', label: 'WhatsApp Ready' },
  { id: 'needs_review', label: 'Needs Review' },
  { id: 'rejected', label: 'Rejected / Skipped' },
]

function leadMatchesVerdictTab(lead, tabId) {
  const verdict = lead.verdict || 'NEEDS_REVIEW'
  const isArchived = lead.status === 'archived'
  if (tabId === 'rejected') return isArchived || verdict === 'REJECTED'
  if (isArchived || verdict === 'REJECTED') return false
  if (tabId === 'ready') return verdict === 'AUTO_SEND_READY' || verdict === 'LINKEDIN_READY'
  if (tabId === 'email_ready') return verdict === 'AUTO_SEND_READY'
  if (tabId === 'whatsapp_ready') return (lead.whatsapp_number || '').replace(/\D/g, '').length >= 9
  if (tabId === 'needs_review') return verdict === 'NEEDS_REVIEW' || !verdict
  return true
}

function leadMatchesSearch(lead, rawQuery) {
  const q = (rawQuery || '').trim().toLowerCase()
  if (!q) return true
  const haystack = [
    lead.decision_maker_name,
    lead.decision_maker_role,
    lead.company_name,
    lead.port_hub,
    lead.country,
    lead.region,
    lead.email,
    lead.whatsapp_number,
    lead.website,
    lead.operator_type,
    lead.pain_thesis,
    lead.status,
    ...(Array.isArray(lead.buying_signals) ? lead.buying_signals : []),
  ]
    .filter(Boolean)
    .join(' ')
    .toLowerCase()
  return q.split(/\s+/).every((term) => haystack.includes(term))
}

export function LeadCommandCenter({ leads, serperLive, geminiEnabled, geminiModel, onUpdateStatus, onRefresh }) {
  const [selectedRegion, setSelectedRegion] = useState('All')
  const [verdictTab, setVerdictTab] = useState('ready')
  const [searchQuery, setSearchQuery] = useState('')
  const [copiedId, setCopiedId] = useState(null)
  const [enrichingId, setEnrichingId] = useState(null)
  const [enrichNotice, setEnrichNotice] = useState({})
  const [msgTabById, setMsgTabById] = useState({})
  const [streamState, setStreamState] = useState({ running: false, extracted: 0, target: 15, message: '' })
  const [batchEnriching, setBatchEnriching] = useState(false)
  const [batchEnrichMsg, setBatchEnrichMsg] = useState('')
  const [reverifying, setReverifying] = useState(false)
  const [reverifyMsg, setReverifyMsg] = useState('')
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
    setBatchEnrichMsg(`Scanning up to 15 companies (${selectedRegion}) for public emails, MX records & phones...`)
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

  const handleReverifyAll = async () => {
    setReverifying(true)
    setReverifyMsg('Running website crawler, MX DNS check & Gemini AI audit on existing prospects...')
    try {
      const res = await api.reverifyLeads(100)
      setReverifyMsg(res.message)
      if (onRefresh) await onRefresh()
      setOutreach(await api.getOutreachStatus())
    } catch (err) {
      setReverifyMsg(err.message)
    } finally {
      setReverifying(false)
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

  const filteredBaseLeads = leads.filter(
    (l) => (selectedRegion === 'All' || l.region === selectedRegion) && leadMatchesSearch(l, searchQuery)
  )
  const visibleLeads = filteredBaseLeads.filter((l) => leadMatchesVerdictTab(l, verdictTab))
  const tabCounts = Object.fromEntries(
    VERDICT_TABS.map((t) => [t.id, filteredBaseLeads.filter((l) => leadMatchesVerdictTab(l, t.id)).length])
  )

  const copyText = async (key, text) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedId(key)
      setTimeout(() => setCopiedId(null), 1800)
    } catch {
      // Ignore clipboard failure
    }
  }

  const handleCopyNoteAndOpenLinkedIn = async (lead) => {
    const note = lead.linkedin_connect_note || ''
    if (note) {
      await copyText(`oneclick-${lead.id}`, note)
    }
    window.open(lead.linkedin_url, '_blank', 'noopener,noreferrer')
    if (lead.status === 'new' && onUpdateStatus) {
      await onUpdateStatus(lead.id, 'connect_sent')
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
            AI-Verified Mid-Market Maritime Decision-Makers
          </h2>
          <p style={{ fontSize: 12.5, color: 'var(--ink-secondary)', marginTop: 4, maxWidth: 680 }}>
            Crawls company sites, checks DNS MX mail servers, filters Tier-1 logistics giants &amp; non-maritime noise,
            and uses Gemini AI to qualify fit and draft 200-char LinkedIn connect notes without cookies.
          </p>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
            <span className="badge badge-clean">Zero LinkedIn Cookies</span>
            <span className="badge badge-urgent">
              {serperLive ? 'Live Google Index Active' : 'Registry Mode'}
            </span>
            <span className={geminiEnabled ? 'badge badge-clean' : 'badge badge-urgent'}>
              {geminiEnabled ? `Gemini AI Active${geminiModel ? ` (${geminiModel})` : ''}` : 'Heuristic Fallback'}
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
            <button
              type="button"
              className="btn-secondary"
              disabled={reverifying}
              onClick={handleReverifyAll}
              title="Crawl websites, verify MX email records, and run Gemini qualification across saved leads"
            >
              <i className="ti ti-shield-check" style={{ color: 'var(--brass)' }} aria-hidden="true" />
              {reverifying ? 'Auditing Leads...' : 'Audit & Clean Leads'}
            </button>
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

      {reverifyMsg && (
        <section className="panel" style={{ padding: '10px 16px', fontSize: 12.5, color: 'var(--brass-bright)', borderColor: 'var(--brass-border)' }}>
          {reverifyMsg}
        </section>
      )}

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

      {/* Verdict, Search & Region Filter Rails */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          {VERDICT_TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setVerdictTab(tab.id)}
              className={verdictTab === tab.id ? 'btn-primary' : 'btn-secondary'}
              style={{ padding: '6px 12px', fontSize: 12 }}
            >
              {tab.label} ({tabCounts[tab.id] ?? 0})
            </button>
          ))}

          <div style={{ position: 'relative', marginLeft: 'auto', minWidth: 250, flex: '1 1 260px', maxWidth: 360 }}>
            <i
              className="ti ti-search"
              aria-hidden="true"
              style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--ink-muted)', fontSize: 14, pointerEvents: 'none' }}
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search name, company, port, email, status..."
              aria-label="Search leads"
              style={{ width: '100%', padding: '6px 28px 6px 30px', fontSize: 12 }}
            />
            {searchQuery && (
              <button
                type="button"
                aria-label="Clear lead search"
                onClick={() => setSearchQuery('')}
                style={{
                  position: 'absolute',
                  right: 6,
                  top: '50%',
                  transform: 'translateY(-50%)',
                  background: 'transparent',
                  border: 'none',
                  color: 'var(--ink-muted)',
                  cursor: 'pointer',
                  fontSize: 12,
                  padding: '2px 4px',
                }}
              >
                Clear
              </button>
            )}
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          {REGIONS.map((region) => (
            <button
              key={region}
              type="button"
              onClick={() => setSelectedRegion(region)}
              className={selectedRegion === region ? 'btn-primary' : 'btn-secondary'}
              style={{ padding: '5px 11px', fontSize: 11.5 }}
            >
              {region}
            </button>
          ))}

          <span className="mono" style={{ marginLeft: 'auto', fontSize: 12, color: 'var(--ink-muted)' }}>
            {visibleLeads.length} shown
          </span>
        </div>
      </div>

      {/* Prospect Cards Grid */}
      {visibleLeads.length === 0 ? (
        <div className="panel" style={{ textAlign: 'center', padding: '42px 24px', color: 'var(--ink-secondary)' }}>
          {verdictTab === 'ready' && (tabCounts.needs_review > 0)
            ? `No verified Ready prospects yet for ${selectedRegion}, but ${tabCounts.needs_review} lead(s) are waiting in Needs Review. Click Audit & Clean Leads above to verify them with Gemini AI.`
            : 'No prospects match this filter. Click Generate 15 Fresh Prospects above or switch tabs.'}
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(410px, 1fr))', gap: 14 }}>
          {visibleLeads.map((lead) => {
            const verdict = lead.verdict || 'NEEDS_REVIEW'
            const hasWhatsapp = Boolean(lead.whatsapp_number && lead.whatsapp_number.replace(/\D/g, '').length >= 9)
            const activeMsgTab = msgTabById[lead.id] || (lead.status === 'accepted' ? 'dm' : 'note')
            const connectNote = lead.linkedin_connect_note || ''
            const displayMsg = activeMsgTab === 'note'
              ? connectNote
              : activeMsgTab === 'email'
                ? `${lead.cold_email_subject ? `Subject: ${lead.cold_email_subject}\n\n` : ''}${lead.cold_email_body || lead.outreach_whatsapp_msg || ''}`
                : lead.outreach_linkedin_dm

            return (
              <article key={lead.id} className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 11 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
                  <div>
                    <h3 style={{ fontSize: 15, fontWeight: 600, color: 'var(--ink-primary)' }}>{lead.decision_maker_name}</h3>
                    <div style={{ fontSize: 12.5, color: 'var(--brass-bright)', marginTop: 2 }}>
                      {lead.decision_maker_role} · <strong>{lead.company_name}</strong>
                    </div>
                    <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginTop: 2 }}>
                      {lead.port_hub} · {lead.country}
                      {lead.operator_type ? ` · ${lead.operator_type}` : ''}
                      {lead.estimated_size && lead.estimated_size !== 'unknown' ? ` (${lead.estimated_size})` : ''}
                    </div>
                  </div>
                  <div style={{ textAlign: 'right', flexShrink: 0 }}>
                    <div className="mono" style={{ fontSize: 18, fontWeight: 600, color: verdict === 'REJECTED' ? 'var(--status-alert)' : 'var(--brass)' }}>
                      {lead.icp_score}
                    </div>
                    <div style={{ fontSize: 9.5, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>Fit</div>
                  </div>
                </div>

                {/* Verification & Verdict Proof Strip */}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  <span className={verdict === 'REJECTED' ? 'badge badge-urgent' : verdict === 'NEEDS_REVIEW' ? 'badge badge-urgent' : 'badge badge-clean'}>
                    {verdict === 'AUTO_SEND_READY'
                      ? 'Auto-Send Ready'
                      : verdict === 'LINKEDIN_READY'
                        ? 'LinkedIn Ready'
                        : verdict === 'REJECTED'
                          ? 'Rejected'
                          : 'Needs Review'}
                  </span>
                  {lead.ai_verified && <span className="badge badge-clean">Gemini Verified</span>}
                  {lead.maritime_verified && <span className="badge badge-clean">Maritime Site</span>}
                  {lead.mx_valid && <span className="badge badge-clean">MX Email OK</span>}
                  {hasWhatsapp && <span className="badge badge-clean">WhatsApp Direct</span>}
                </div>

                {/* Why Message Them / Reject Reason */}
                {(lead.pain_thesis || lead.reject_reason) && (
                  <div
                    style={{
                      background: 'var(--bg-inset)',
                      border: `1px solid ${lead.reject_reason ? 'rgba(207,110,92,0.35)' : 'var(--brass-border)'}`,
                      borderRadius: 'var(--radius-sm)',
                      padding: '8px 10px',
                      fontSize: 12,
                      color: lead.reject_reason ? 'var(--status-alert)' : 'var(--ink-secondary)',
                      lineHeight: 1.45,
                    }}
                  >
                    <strong style={{ color: lead.reject_reason ? 'var(--status-alert)' : 'var(--brass-bright)', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                      {lead.reject_reason ? 'Reject Reason: ' : 'Why Message Them: '}
                    </strong>
                    {lead.reject_reason || lead.pain_thesis}
                  </div>
                )}

                {/* Recommended Quote Guidance (Audit, Setup & MRR) */}
                {lead.suggested_quote && verdict !== 'REJECTED' && (
                  <div
                    style={{
                      background: 'var(--bg-inset)',
                      border: '1px solid var(--border-subtle)',
                      borderRadius: 'var(--radius-sm)',
                      padding: '7px 10px',
                      fontSize: 11.5,
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: 10,
                    }}
                  >
                    <div style={{ color: 'var(--ink-secondary)', lineHeight: 1.4 }}>
                      <strong style={{ color: 'var(--brass-bright)' }}>{lead.suggested_quote.tier_label}:</strong>{' '}
                      Audit <span className="mono">{lead.suggested_quote.audit_fee.split('(')[0].trim()}</span> · Setup{' '}
                      <span className="mono">{lead.suggested_quote.setup_fee}</span> · MRR{' '}
                      <span className="mono" style={{ color: 'var(--status-ok)', fontWeight: 600 }}>{lead.suggested_quote.recommended_mrr}</span>
                    </div>
                    <button
                      type="button"
                      className="btn-ghost"
                      onClick={() => copyText(`quote-${lead.id}`, lead.suggested_quote.quote_summary)}
                      style={{ padding: '2px 7px', fontSize: 10.5, flexShrink: 0 }}
                    >
                      {copiedId === `quote-${lead.id}` ? 'Copied!' : 'Copy Quote'}
                    </button>
                  </div>
                )}

                {/* Verified Buying Signals */}
                {Array.isArray(lead.buying_signals) && lead.buying_signals.length > 0 && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {lead.buying_signals.slice(0, 3).map((sig, idx) => (
                      <span
                        key={idx}
                        style={{
                          fontSize: 11,
                          padding: '2px 7px',
                          borderRadius: 4,
                          background: 'rgba(255,255,255,0.03)',
                          border: '1px solid var(--border-subtle)',
                          color: 'var(--ink-muted)',
                        }}
                      >
                        {sig}
                      </span>
                    ))}
                  </div>
                )}

                {/* Public Contact Details */}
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

                {/* Outreach Preview Tabs: 1. Connect Note (<=200 chars) | 2. After-Accept DM | 3. Cold Email */}
                <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)', padding: '9px 11px', display: 'flex', flexDirection: 'column', gap: 7 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, flexWrap: 'wrap' }}>
                    <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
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
                      {(lead.cold_email_body || lead.email) && (
                        <button
                          type="button"
                          onClick={() => setMsgTabById((p) => ({ ...p, [lead.id]: 'email' }))}
                          className={activeMsgTab === 'email' ? 'btn-secondary' : 'btn-ghost'}
                          style={{ padding: '3px 8px', fontSize: 10.5, borderColor: activeMsgTab === 'email' ? 'var(--brass-border)' : 'transparent' }}
                        >
                          3. Cold Email
                        </button>
                      )}
                    </div>
                    <span style={{ fontSize: 10, color: connectNote.length <= 200 ? 'var(--status-ok)' : 'var(--status-alert)' }}>
                      {activeMsgTab === 'note' ? 'Fits Add a Note' : activeMsgTab === 'email' ? 'Direct Email' : 'After Accept'}
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--ink-secondary)', lineHeight: 1.45, whiteSpace: 'pre-wrap' }}>
                    {displayMsg}
                  </div>
                </div>

                {/* Action Row */}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7, alignItems: 'center' }}>
                  <button
                    type="button"
                    onClick={() => handleCopyNoteAndOpenLinkedIn(lead)}
                    className="btn-primary"
                    style={{ padding: '5px 10px', fontSize: 11.5 }}
                  >
                    <i className="ti ti-brand-linkedin" aria-hidden="true" />
                    {copiedId === `oneclick-${lead.id}` ? 'Note Copied & Opened!' : 'Copy Note & Open LinkedIn'}
                  </button>

                  <button
                    type="button"
                    className="btn-ghost"
                    onClick={() => copyText(`li-${lead.id}`, lead.outreach_linkedin_dm)}
                    style={{ fontSize: 11.5 }}
                  >
                    {copiedId === `li-${lead.id}` ? 'Copied DM!' : 'Copy After-Accept DM'}
                  </button>

                  {hasWhatsapp && (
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
                    {enrichingId === lead.id ? 'Verifying...' : 'Verify Site & MX'}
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
            )
          })}
        </div>
      )}
    </div>
  )
}
