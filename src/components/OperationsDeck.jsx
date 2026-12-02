import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client.js'
import {
  CarrierBrassBars,
  ContainerShipBlueprint,
  NauticalCompassGauge,
} from './MaritimeGraphics.jsx'

function fmtUsd(n) {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(n || 0)
}

function fmtLocalRate(shipment) {
  const t = shipment?.tariff_info
  if (t && t.symbol && t.daily_rate_local) {
    return `${t.symbol}${t.daily_rate_local}/day`
  }
  return `${fmtUsd(shipment?.daily_tariff_usd)}/day`
}

function statusLabel(st) {
  if (st === 'clean') return 'On Track'
  if (st === 'urgent') return 'Due Soon'
  if (st === 'critical') return 'Urgent'
  if (st === 'exception') return 'Needs Review'
  return st
}

export function OperationsDeck({
  shipments,
  analytics,
  realPdfs,
  selected,
  onSelect,
  onUploadFile,
  onRunRealPdf,
  onUpdateShipment,
  onSyncTracking,
  onDelete,
  onOpenDispute,
  onOpenWhatsapp,
  uploading,
  lastExtraction,
  hitlActions = [],
  onRefresh,
}) {
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [editContainer, setEditContainer] = useState('')
  const [editDeadline, setEditDeadline] = useState('')
  const [editCustoms, setEditCustoms] = useState('cleared')
  const [editHold, setEditHold] = useState('released')
  const [savingEdit, setSavingEdit] = useState(false)
  const [trackingMsg, setTrackingMsg] = useState('')
  const [invDischarge, setInvDischarge] = useState('')
  const [invGateOut, setInvGateOut] = useState('')
  const [invFreeDays, setInvFreeDays] = useState(4)
  const [invBilledUsd, setInvBilledUsd] = useState(1960)
  const [invHoldDays, setInvHoldDays] = useState(1)
  const [invClosedDays, setInvClosedDays] = useState(1)
  const [invAuditResult, setInvAuditResult] = useState(null)
  const [auditingInv, setAuditingInv] = useState(false)
  const [hitlBusyId, setHitlBusyId] = useState(null)
  const fileInputRef = useRef(null)

  useEffect(() => {
    if (!selected) return
    setEditContainer(selected.container || '')
    setEditDeadline(selected.deadline || '')
    setEditCustoms(selected.customs_status || 'cleared')
    setEditHold(selected.freight_hold || 'released')
    setTrackingMsg('')
    const eta = selected.eta || new Date(Date.now() - 10 * 86400000).toISOString().slice(0, 10)
    setInvDischarge(eta)
    setInvGateOut(new Date().toISOString().slice(0, 10))
    setInvFreeDays(selected.free_days || 4)
    setInvAuditResult(null)
  }, [selected])

  const handleRunInvoiceAudit = async () => {
    if (!selected) return
    setAuditingInv(true)
    try {
      const res = await api.auditInvoice({
        container: selected.container,
        pod: selected.pod,
        equipment_type: selected.equipment_type || '40HC',
        discharge_or_avail_date: invDischarge,
        gate_out_or_return_date: invGateOut,
        contracted_free_days: Number(invFreeDays) || 4,
        carrier_billed_usd: Number(invBilledUsd) || 0,
        exclude_weekends: true,
        carrier_hold_days: Number(invHoldDays) || 0,
        terminal_closed_days: Number(invClosedDays) || 0,
        carrier: selected.carrier || 'MAERSK',
        mbl: selected.mbl || '',
        shipment_id: selected.id,
      })
      setInvAuditResult(res)
      if (onRefresh) await onRefresh()
    } finally {
      setAuditingInv(false)
    }
  }

  const handleApproveHitl = async (action) => {
    setHitlBusyId(action.id)
    try {
      await api.approveHitlAction(action.id)
      if (action.channel_url) {
        window.open(action.channel_url, '_blank', 'noopener,noreferrer')
      } else if (action.draft_body) {
        await navigator.clipboard?.writeText(action.draft_body)
      }
      if (onRefresh) await onRefresh()
    } finally {
      setHitlBusyId(null)
    }
  }

  const handleDismissHitl = async (actionId) => {
    setHitlBusyId(actionId)
    try {
      await api.dismissHitlAction(actionId)
      if (onRefresh) await onRefresh()
    } finally {
      setHitlBusyId(null)
    }
  }

  const filtered = shipments.filter((s) => {
    if (filter !== 'all' && s.status !== filter) return false
    if (search.trim()) {
      const q = search.toLowerCase()
      return (
        (s.container || '').toLowerCase().includes(q) ||
        (s.vessel || '').toLowerCase().includes(q) ||
        (s.pod || '').toLowerCase().includes(q) ||
        (s.carrier || '').toLowerCase().includes(q) ||
        (s.mbl || '').toLowerCase().includes(q)
      )
    }
    return true
  })

  const handleSaveFix = async (clearExceptions = false) => {
    if (!selected) return
    setSavingEdit(true)
    try {
      await onUpdateShipment(selected.id, {
        container: editContainer,
        deadline: editDeadline,
        customs_status: editCustoms,
        freight_hold: editHold,
        clear_exceptions: clearExceptions,
      })
    } finally {
      setSavingEdit(false)
    }
  }

  const handleSyncLive = async () => {
    if (!selected) return
    setTrackingMsg('Checking live carrier status...')
    const res = await onSyncTracking(selected.id)
    setTrackingMsg(res?.message || 'Status checked.')
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* ── Row 1: 4 Clean, Plain-English Summary Cards ── */}
      <div className="kpi-strip">
        <div className="panel" style={{ padding: '14px 18px' }}>
          <div className="panel-title">Active Containers</div>
          <div className="mono" style={{ fontSize: 26, fontWeight: 600, marginTop: 6 }}>
            {analytics.total_tracked ?? 0}
          </div>
          <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginTop: 2 }}>
            {analytics.clean_count ?? 0} on track
          </div>
        </div>

        <div className="panel" style={{ padding: '14px 18px' }}>
          <div className="panel-title">Needs Review</div>
          <div className="mono" style={{ fontSize: 26, fontWeight: 600, marginTop: 6, color: (analytics.exception_count ?? 0) > 0 ? 'var(--status-alert)' : 'var(--status-ok)' }}>
            {analytics.exception_count ?? 0}
          </div>
          <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginTop: 2 }}>
            Missing date or ID check
          </div>
        </div>

        <div className="panel" style={{ padding: '14px 18px' }}>
          <div className="panel-title">Due Soon (≤ 4 Days)</div>
          <div className="mono" style={{ fontSize: 26, fontWeight: 600, marginTop: 6, color: 'var(--brass-bright)' }}>
            {analytics.urgent_count ?? 0}
          </div>
          <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginTop: 2 }}>
            Prioritize truck pickup
          </div>
        </div>

        <div className="panel" style={{ padding: '14px 18px' }}>
          <div className="panel-title">At-Risk Port Fees</div>
          <div className="mono" style={{ fontSize: 26, fontWeight: 600, marginTop: 6, color: 'var(--status-alert)' }}>
            {fmtUsd(analytics.at_risk_usd)}
          </div>
          <div style={{ fontSize: 12, color: 'var(--status-ok)', marginTop: 2 }}>
            {fmtUsd(analytics.protected_usd)} avoided so far
          </div>
        </div>
      </div>

      {/* ── Row 2: Simple Action Bar (Upload + Test Real PDF + Export) ── */}
      <section
        className="panel"
        style={{
          padding: '12px 18px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 12,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn-primary"
            disabled={uploading}
            onClick={() => fileInputRef.current?.click()}
          >
            <i className="ti ti-upload" aria-hidden="true" />
            {uploading ? 'Reading Document...' : 'Upload Arrival Notice / B/L (PDF, Email)'}
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.eml,.txt,.csv,.png,.jpg,.jpeg,.webp"
            style={{ display: 'none' }}
            onChange={(e) => {
              if (e.target.files?.[0]) onUploadFile(e.target.files[0])
              e.target.value = ''
            }}
          />

          {realPdfs.length > 0 && (
            <select
              aria-label="Test with a real carrier PDF"
              defaultValue=""
              disabled={uploading}
              onChange={(e) => {
                if (e.target.value) {
                  onRunRealPdf(e.target.value)
                  e.target.value = ''
                }
              }}
              style={{ fontSize: 12.5, padding: '7px 11px' }}
            >
              <option value="" disabled>Test with real carrier PDF...</option>
              {realPdfs.map((name) => (
                <option key={name} value={name}>{name}</option>
              ))}
            </select>
          )}
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <a href={api.getExportXlsxUrl()} className="btn-secondary" style={{ textDecoration: 'none' }}>
            <i className="ti ti-file-spreadsheet" style={{ color: 'var(--status-ok)' }} aria-hidden="true" />
            Export Excel
          </a>
          <a href={api.getExportCsvUrl()} className="btn-ghost" style={{ textDecoration: 'none' }}>
            Export CSV
          </a>
        </div>
      </section>

      {lastExtraction && (
        <div
          className="panel"
          style={{
            padding: '11px 16px',
            borderColor: 'var(--brass-border)',
            background: 'rgba(222,163,92,0.06)',
            fontSize: 12.5,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 8,
          }}
        >
          <div>
            <strong style={{ color: 'var(--brass-bright)' }}>Uploaded {lastExtraction.filename}:</strong>{' '}
            Found <strong>{lastExtraction.containers_detected} container(s)</strong> · Ship:{' '}
            <span className="mono">{lastExtraction.vessel || 'Not listed'}</span> · Port:{' '}
            <span className="mono">{lastExtraction.pod || 'Not listed'}</span> · Free Storage Ends:{' '}
            <span className="mono">{lastExtraction.free_time_deadline || 'Missing — please enter on right'}</span>
          </div>
          <span className="badge badge-clean">
            {lastExtraction.extraction_mode === 'hybrid_gemini_iso6346'
              ? 'Hybrid Gemini Vision + ISO 6346'
              : 'Deterministic ISO 6346'}
          </span>
        </div>
      )}

      {/* ── Row 3: Main 2-Column Workspace (Shipments List + Easy Container Editor) ── */}
      <div className="bento-bottom">
        <section className="panel" aria-label="Active shipments table">
          <div className="panel-header" style={{ flexWrap: 'wrap' }}>
            <span className="panel-title">Active Shipments</span>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search container, ship, port..."
                aria-label="Search shipments"
                style={{ width: 210 }}
              />
              {[
                { id: 'all', label: 'All' },
                { id: 'exception', label: 'Needs Review' },
                { id: 'critical', label: 'Urgent' },
                { id: 'clean', label: 'On Track' },
              ].map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setFilter(f.id)}
                  className={filter === f.id ? 'btn-primary' : 'btn-ghost'}
                  style={{ padding: '5px 10px', fontSize: 11.5 }}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>

          <div tabindex="0" role="region" aria-label="Shipments table" className="table-wrapper">
            <table className="maritime-table">
              <thead>
                <tr>
                  <th>Container</th>
                  <th>Ship &amp; Carrier</th>
                  <th>Destination Port</th>
                  <th>Free Storage Ends</th>
                  <th>Daily Penalty</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((s) => (
                  <tr
                    key={s.id}
                    className={selected?.id === s.id ? 'is-selected' : ''}
                    onClick={() => onSelect(s)}
                  >
                    <td data-label="Container">
                      <div className="mono" style={{ fontWeight: 600 }}>{s.container}</div>
                      <div style={{ fontSize: 11, color: 'var(--ink-muted)' }}>{s.equipment_type || '40HC'} · B/L {s.mbl || '—'}</div>
                    </td>
                    <td data-label="Ship & Carrier">
                      <div style={{ fontWeight: 500 }}>{s.vessel}</div>
                      <div style={{ fontSize: 11, color: 'var(--ink-muted)' }}>{s.carrier}</div>
                    </td>
                    <td data-label="Destination Port">{s.pod}</td>
                    <td data-label="Free Storage Ends" className="mono">
                      <div>{s.deadline || 'Missing'}</div>
                      <div style={{ fontSize: 11, color: s.days_left !== null && s.days_left <= 2 ? 'var(--status-alert)' : 'var(--ink-muted)' }}>
                        {s.days_left === null ? 'Action needed' : s.days_left < 0 ? `${Math.abs(s.days_left)}d overdue` : `${s.days_left}d left`}
                      </div>
                    </td>
                    <td data-label="Daily Penalty" className="mono">
                      <div>{fmtLocalRate(s)}</div>
                      <div style={{ fontSize: 10.5, color: 'var(--ink-muted)' }}>
                        {s.tariff_info?.region_label || 'Standard'}
                      </div>
                    </td>
                    <td data-label="Status">
                      <span className={`badge badge-${s.status}`}>{statusLabel(s.status)}</span>
                    </td>
                  </tr>
                ))}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={6} style={{ textAlign: 'center', padding: 28, color: 'var(--ink-muted)' }}>
                      No containers match your filter.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        {/* Right: Plain-English Human-in-the-Loop Container Inspector & Editor */}
        <aside className="panel" aria-label="Container details and quick actions" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="panel-header" style={{ marginBottom: 0 }}>
            <span className="panel-title">Container Details &amp; Quick Fix</span>
            {selected && <span className={`badge badge-${selected.status}`}>{statusLabel(selected.status)}</span>}
          </div>

          {!selected ? (
            <div style={{ color: 'var(--ink-muted)', fontSize: 13, padding: '20px 0' }}>
              Click any container on the left to review details, fix missing dates, message the driver on WhatsApp, or download a carrier dispute PDF.
            </div>
          ) : (
            <>
              <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-md)', padding: 13 }}>
                <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
                  {selected.vessel} · <strong>{selected.carrier}</strong>
                </div>
                <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginTop: 2 }}>
                  {selected.pol || 'Origin'} → {selected.pod}
                </div>
                {selected.tariff_info?.slab_summary && (
                  <div style={{ fontSize: 11, color: 'var(--brass)', marginTop: 8, paddingTop: 8, borderTop: '1px solid var(--border-subtle)' }}>
                    <strong>{selected.tariff_info.region_label} Rates:</strong> {selected.tariff_info.slab_summary}
                  </div>
                )}
              </div>

              {selected.failures?.length > 0 && (
                <div style={{ background: 'var(--status-alert-bg)', border: '1px solid rgba(207,110,92,0.3)', borderRadius: 'var(--radius-md)', padding: 11 }}>
                  <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--status-alert)', marginBottom: 4 }}>
                    Needs Human Verification ({selected.failures.length})
                  </div>
                  <ul style={{ paddingLeft: 16, fontSize: 12, color: 'var(--ink-primary)', display: 'flex', flexDirection: 'column', gap: 3 }}>
                    {selected.failures.map((f, i) => <li key={i}>{f}</li>)}
                  </ul>
                </div>
              )}

              {/* Inline Human-in-the-Loop Fix Form */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, color: 'var(--ink-secondary)' }}>
                  Container Number
                  <input
                    type="text"
                    className="mono"
                    value={editContainer}
                    onChange={(e) => setEditContainer(e.target.value)}
                  />
                </label>

                <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, color: 'var(--ink-secondary)' }}>
                  Free Storage Ends (Last Free Day)
                  <input
                    type="date"
                    className="mono"
                    value={editDeadline}
                    onChange={(e) => setEditDeadline(e.target.value)}
                  />
                </label>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                  <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, color: 'var(--ink-secondary)' }}>
                    Customs
                    <select value={editCustoms} onChange={(e) => setEditCustoms(e.target.value)}>
                      <option value="cleared">Cleared</option>
                      <option value="cbp_hold">Customs Hold</option>
                      <option value="exam_pending">Inspection</option>
                    </select>
                  </label>
                  <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, color: 'var(--ink-secondary)' }}>
                    Carrier Release
                    <select value={editHold} onChange={(e) => setEditHold(e.target.value)}>
                      <option value="released">Released (DO Ready)</option>
                      <option value="review_required">Payment / Hold</option>
                    </select>
                  </label>
                </div>

                <button
                  type="button"
                  className="btn-primary"
                  disabled={savingEdit}
                  onClick={() => handleSaveFix(selected.status === 'exception')}
                  style={{ justifyContent: 'center' }}
                >
                  <i className="ti ti-check" aria-hidden="true" />
                  {savingEdit ? 'Saving...' : 'Save Changes & Recalculate'}
                </button>
              </div>

              {/* Operational Actions */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 7, paddingTop: 10, borderTop: '1px solid var(--border-subtle)' }}>
                <button type="button" className="btn-secondary" onClick={handleSyncLive} style={{ justifyContent: 'center' }}>
                  <i className="ti ti-radar" style={{ color: 'var(--brass)' }} aria-hidden="true" />
                  Sync Live Port Status
                </button>
                {trackingMsg && (
                  <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)', padding: '6px 8px', background: 'var(--bg-inset)', borderRadius: 'var(--radius-sm)' }}>
                    {trackingMsg}
                  </div>
                )}

                <button type="button" className="btn-secondary" onClick={() => onOpenWhatsapp(selected.id)} style={{ justifyContent: 'center' }}>
                  <i className="ti ti-brand-whatsapp" style={{ color: 'var(--status-ok)' }} aria-hidden="true" />
                  Message Driver / Broker on WhatsApp
                </button>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 7 }}>
                  <button type="button" className="btn-ghost" onClick={() => onOpenDispute(selected.id)} style={{ justifyContent: 'center' }}>
                    Preview Dispute
                  </button>
                  <a
                    href={api.getDisputePdfUrl(selected.id)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn-secondary"
                    style={{ justifyContent: 'center', textDecoration: 'none' }}
                  >
                    Dispute PDF
                  </a>
                </div>

                <button type="button" className="btn-ghost" onClick={() => onDelete(selected.id)} style={{ justifyContent: 'center', color: 'var(--status-alert)' }}>
                  Remove Container
                </button>
              </div>
            </>
          )}
        </aside>
      </div>

      {/* ── Row 4: 72-Hour Priority Action Queue + Readiness & Carrier Breakdown ── */}
      <div style={{ display: 'grid', gridTemplateColumns: '1.35fr 1fr', gap: 16 }}>
        <section className="panel" aria-label="72-hour priority action queue">
          <div className="panel-header">
            <span className="panel-title">Priority Action Queue (Next 72 Hours &amp; Exceptions)</span>
            <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>Sorted by highest daily penalty</span>
          </div>

          {(() => {
            const urgentItems = [...shipments]
              .filter((s) => s.status === 'exception' || s.status === 'critical' || (s.days_left !== null && s.days_left <= 3))
              .sort((a, b) => (b.daily_tariff_usd || 0) - (a.daily_tariff_usd || 0))

            if (urgentItems.length === 0) {
              return (
                <div style={{ padding: '22px 12px', color: 'var(--status-ok)', fontSize: 13 }}>
                  All containers are currently on track with more than 3 free days remaining.
                </div>
              )
            }

            return (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {urgentItems.slice(0, 6).map((item) => (
                  <div
                    key={item.id}
                    onClick={() => onSelect(item)}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 12,
                      padding: '10px 12px',
                      background: 'var(--bg-inset)',
                      border: `1px solid ${selected?.id === item.id ? 'var(--brass)' : 'var(--border-subtle)'}`,
                      borderRadius: 'var(--radius-sm)',
                      cursor: 'pointer',
                    }}
                  >
                    <div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <span className="mono" style={{ fontWeight: 600 }}>{item.container}</span>
                        <span className={`badge badge-${item.status}`}>{statusLabel(item.status)}</span>
                      </div>
                      <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)', marginTop: 2 }}>
                        {item.pod} · {item.days_left === null ? 'Free storage date missing' : item.days_left < 0 ? `${Math.abs(item.days_left)}d overdue` : `${item.days_left}d left`} · <span className="mono" style={{ color: 'var(--brass-bright)' }}>{fmtLocalRate(item)}</span>
                      </div>
                    </div>

                    <div style={{ display: 'flex', gap: 6, flexShrink: 0 }} onClick={(e) => e.stopPropagation()}>
                      <button
                        type="button"
                        className="btn-secondary"
                        style={{ padding: '5px 9px', fontSize: 11.5 }}
                        onClick={() => onOpenWhatsapp(item.id)}
                      >
                        <i className="ti ti-brand-whatsapp" style={{ color: 'var(--status-ok)' }} aria-hidden="true" />
                        Chase
                      </button>
                      <a
                        href={api.getDisputePdfUrl(item.id)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn-ghost"
                        style={{ padding: '5px 9px', fontSize: 11.5, textDecoration: 'none' }}
                      >
                        Dispute PDF
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            )
          })()}
        </section>

        <section className="panel" style={{ display: 'grid', gridTemplateColumns: '185px 1fr', gap: 16, alignItems: 'center' }}>
          <NauticalCompassGauge
            score={analytics.compliance_score ?? 100}
            label="ON-TIME RATE"
            sublabel={`${analytics.exception_count ?? 0} awaiting review`}
          />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div>
              <div className="panel-title" style={{ marginBottom: 4 }}>Containers by Shipping Line</div>
              <CarrierBrassBars items={analytics.by_carrier || []} />
            </div>
            <ContainerShipBlueprint />
          </div>
        </section>
      </div>

      {/* ── Row 5: Human-in-the-Loop Approvals Desk + Carrier D&D Invoice Overcharge Auditor ── */}
      <div style={{ display: 'grid', gridTemplateColumns: '1.15fr 1fr', gap: 16 }}>
        <section className="panel" aria-label="Human-in-the-Loop Approvals Queue" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div className="panel-header" style={{ marginBottom: 0 }}>
            <div>
              <span className="panel-title">Human-in-the-Loop Approvals Desk</span>
              <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)', marginTop: 2 }}>
                AI prepares dispatch alerts, hold escalations &amp; credit disputes — nothing sends until you click Approve.
              </div>
            </div>
            <span className="badge badge-urgent">
              {hitlActions.filter((a) => a.status === 'pending').length} Pending
            </span>
          </div>

          {hitlActions.length === 0 ? (
            <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', padding: '16px 0' }}>
              No pending exception actions right now.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 340, overflowY: 'auto' }}>
              {hitlActions.slice(0, 6).map((act) => (
                <div
                  key={act.id}
                  style={{
                    background: 'var(--bg-inset)',
                    border: `1px solid ${act.status === 'approved' ? 'rgba(92,184,132,0.35)' : 'var(--border-subtle)'}`,
                    borderRadius: 'var(--radius-sm)',
                    padding: '10px 12px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 6,
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                    <div style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--ink-primary)' }}>
                      {act.title}
                    </div>
                    <span className={act.status === 'approved' ? 'badge badge-clean' : 'badge badge-urgent'}>
                      {act.status === 'approved' ? 'Approved' : act.action_type.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <div style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                    To: <strong style={{ color: 'var(--brass-bright)' }}>{act.recipient}</strong> · Exposure: {fmtUsd(act.exposure_usd)}
                  </div>
                  <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)', whiteSpace: 'pre-wrap', maxHeight: 74, overflow: 'hidden' }}>
                    {act.draft_body}
                  </div>
                  {act.status === 'pending' && (
                    <div style={{ display: 'flex', gap: 8, marginTop: 2 }}>
                      <button
                        type="button"
                        className="btn-primary"
                        disabled={hitlBusyId === act.id}
                        onClick={() => handleApproveHitl(act)}
                        style={{ padding: '4px 10px', fontSize: 11.5 }}
                      >
                        <i className="ti ti-check" aria-hidden="true" />
                        Approve &amp; Launch
                      </button>
                      <button
                        type="button"
                        className="btn-ghost"
                        disabled={hitlBusyId === act.id}
                        onClick={() => handleDismissHitl(act.id)}
                        style={{ padding: '4px 9px', fontSize: 11.5, color: 'var(--ink-muted)' }}
                      >
                        Dismiss
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="panel" aria-label="Carrier D&D Invoice Overcharge Auditor" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div className="panel-header" style={{ marginBottom: 0 }}>
            <div>
              <span className="panel-title">Carrier D&amp;D Invoice Overcharge Auditor</span>
              <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)', marginTop: 2 }}>
                Audits billed days against free time, weekends &amp; hold waivers (OSRA 2022 / Tariff).
              </div>
            </div>
            {selected && <span className="mono" style={{ fontSize: 11.5, color: 'var(--brass-bright)' }}>{selected.container}</span>}
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11, color: 'var(--ink-secondary)' }}>
              Discharge / Available
              <input type="date" className="mono" value={invDischarge} onChange={(e) => setInvDischarge(e.target.value)} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11, color: 'var(--ink-secondary)' }}>
              Gate-Out / Empty Return
              <input type="date" className="mono" value={invGateOut} onChange={(e) => setInvGateOut(e.target.value)} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11, color: 'var(--ink-secondary)' }}>
              Contract Free Days
              <input type="number" min={0} max={30} value={invFreeDays} onChange={(e) => setInvFreeDays(e.target.value)} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11, color: 'var(--ink-secondary)' }}>
              Carrier Billed (USD)
              <input type="number" min={0} step="10" value={invBilledUsd} onChange={(e) => setInvBilledUsd(e.target.value)} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11, color: 'var(--ink-secondary)' }}>
              Carrier / DO Hold Days
              <input type="number" min={0} max={30} value={invHoldDays} onChange={(e) => setInvHoldDays(e.target.value)} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11, color: 'var(--ink-secondary)' }}>
              Gate / Appt Closed Days
              <input type="number" min={0} max={30} value={invClosedDays} onChange={(e) => setInvClosedDays(e.target.value)} />
            </label>
          </div>

          <button
            type="button"
            className="btn-primary"
            disabled={!selected || auditingInv}
            onClick={handleRunInvoiceAudit}
            style={{ justifyContent: 'center' }}
          >
            <i className="ti ti-calculator" aria-hidden="true" />
            {auditingInv ? 'Auditing Invoice...' : 'Run Overcharge Audit'}
          </button>

          {invAuditResult && (
            <div
              style={{
                background: 'var(--bg-inset)',
                border: `1px solid ${invAuditResult.overcharge_usd > 0 ? 'rgba(207,110,92,0.45)' : 'rgba(92,184,132,0.4)'}`,
                borderRadius: 'var(--radius-sm)',
                padding: '10px 12px',
                fontSize: 12,
                display: 'flex',
                flexDirection: 'column',
                gap: 4,
              }}
            >
              <div style={{ fontWeight: 600, color: invAuditResult.overcharge_usd > 0 ? 'var(--status-alert)' : 'var(--status-ok)' }}>
                {invAuditResult.verdict === 'OVERCHARGE_DETECTED'
                  ? `OVERCHARGE DETECTED: ${fmtUsd(invAuditResult.overcharge_usd)} (${invAuditResult.overcharged_days}d extra billed)`
                  : 'BILL VERIFIED ACCURATE'}
              </div>
              <div style={{ color: 'var(--ink-secondary)' }}>
                Rightful bill: <strong className="mono">{fmtUsd(invAuditResult.rightful_usd)}</strong> ({invAuditResult.rightful_billable_days} billable days · {invAuditResult.weekend_days_excluded} weekend days excluded)
              </div>
              {invAuditResult.dispute_grounds?.length > 0 && (
                <div style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                  {invAuditResult.dispute_grounds.join(' ')}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
