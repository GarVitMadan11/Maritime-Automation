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
}) {
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [editContainer, setEditContainer] = useState('')
  const [editDeadline, setEditDeadline] = useState('')
  const [editCustoms, setEditCustoms] = useState('cleared')
  const [editHold, setEditHold] = useState('released')
  const [savingEdit, setSavingEdit] = useState(false)
  const [trackingMsg, setTrackingMsg] = useState('')
  const fileInputRef = useRef(null)

  useEffect(() => {
    if (!selected) return
    setEditContainer(selected.container || '')
    setEditDeadline(selected.deadline || '')
    setEditCustoms(selected.customs_status || 'cleared')
    setEditHold(selected.freight_hold || 'released')
    setTrackingMsg('')
  }, [selected])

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
            accept=".pdf,.eml,.txt,.csv"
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
          }}
        >
          <strong style={{ color: 'var(--brass-bright)' }}>Uploaded {lastExtraction.filename}:</strong>{' '}
          Found <strong>{lastExtraction.containers_detected} container(s)</strong> · Ship:{' '}
          <span className="mono">{lastExtraction.vessel || 'Not listed'}</span> · Port:{' '}
          <span className="mono">{lastExtraction.pod || 'Not listed'}</span> · Free Storage Ends:{' '}
          <span className="mono">{lastExtraction.free_time_deadline || 'Missing — please enter on right'}</span>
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
    </div>
  )
}
