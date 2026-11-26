import { useRef, useState } from 'react'
import { api } from '../api/client.js'
import {
  CarrierBrassBars,
  ContainerShipBlueprint,
  NauticalCompassGauge,
} from './MaritimeGraphics.jsx'
import { InteractiveNauticalMap } from './InteractiveNauticalMap.jsx'

function fmtMoney(n) {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(n || 0)
}

export function OperationsDeck({
  shipments,
  analytics,
  routesGeoJson,
  realPdfs,
  selected,
  onSelect,
  onUploadFile,
  onRunRealPdf,
  onResolve,
  onDelete,
  onOpenDispute,
  onOpenWhatsapp,
  uploading,
  lastExtraction,
}) {
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [dragActive, setDragActive] = useState(false)
  const fileInputRef = useRef(null)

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

  const activePorts = shipments.map((s) => s.pod || '')

  const handleDrop = (e) => {
    e.preventDefault()
    setDragActive(false)
    const file = e.dataTransfer.files?.[0]
    if (file) onUploadFile(file)
  }

  return (
    <div>
      {/* ── Top 3-Column Instrument Row (Reference-Inspired Layout) ── */}
      <div className="bento-top">
        {/* Left: Nautical Compliance Compass Dial */}
        <section className="panel" aria-label="Fleet clearance telemetry">
          <div className="panel-header">
            <span className="panel-title">Port Readiness Index</span>
            <span className="mono" style={{ fontSize: 11, color: 'var(--brass)' }}>
              LIVE DB
            </span>
          </div>
          <NauticalCompassGauge
            score={analytics.compliance_score ?? 100}
            label="COMPLIANCE RATE"
            sublabel={`${analytics.exception_count ?? 0} exception(s) awaiting review`}
          />
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: '1fr 1fr',
              gap: 8,
              marginTop: 12,
              paddingTop: 12,
              borderTop: '1px solid var(--border-subtle)',
            }}
          >
            <div>
              <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>
                Urgent LFD
              </div>
              <div className="mono" style={{ fontSize: 18, fontWeight: 600, color: 'var(--brass-bright)' }}>
                {analytics.urgent_count ?? 0}
              </div>
            </div>
            <div>
              <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>
                Cleared Boxes
              </div>
              <div className="mono" style={{ fontSize: 18, fontWeight: 600, color: 'var(--status-ok)' }}>
                {analytics.clean_count ?? 0}
              </div>
            </div>
          </div>
        </section>

        {/* Center: Exposure KPIs + Carrier Brass Histogram + Vessel Blueprint */}
        <section className="panel" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 14 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 12 }}>
            <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-md)', padding: '12px 14px' }}>
              <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase', letterSpacing: '0.07em' }}>
                Protected Margin
              </div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 600, color: 'var(--ink-primary)', marginTop: 4 }}>
                {fmtMoney(analytics.protected_usd)}
              </div>
              <div style={{ fontSize: 11, color: 'var(--status-ok)', marginTop: 2 }}>
                Cleared prior to LFD
              </div>
            </div>

            <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-md)', padding: '12px 14px' }}>
              <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase', letterSpacing: '0.07em' }}>
                Active Risk Exposure
              </div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 600, color: 'var(--status-alert)', marginTop: 4 }}>
                {fmtMoney(analytics.at_risk_usd)}
              </div>
              <div style={{ fontSize: 11, color: 'var(--ink-muted)', marginTop: 2 }}>
                4-day demurrage forecast
              </div>
            </div>

            <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-md)', padding: '12px 14px' }}>
              <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase', letterSpacing: '0.07em' }}>
                Tracked Units
              </div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 600, color: 'var(--brass-bright)', marginTop: 4 }}>
                {analytics.total_tracked ?? 0}
              </div>
              <div style={{ fontSize: 11, color: 'var(--ink-muted)', marginTop: 2 }}>
                ISO 6346 audited
              </div>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, alignItems: 'end' }}>
            <div>
              <div className="panel-title" style={{ marginBottom: 4 }}>Carrier Volume Split</div>
              <CarrierBrassBars items={analytics.by_carrier || []} />
            </div>
            <div>
              <div className="panel-title" style={{ marginBottom: 6 }}>Vessel Intake Profile</div>
              <ContainerShipBlueprint />
              <div style={{ fontSize: 11, color: 'var(--ink-muted)', marginTop: 6 }}>
                Multi-container PDF table extraction with automatic watermark-noise repair.
              </div>
            </div>
          </div>
        </section>

        {/* Right: Global Shipping Corridor Map + Real PDF Document Intake */}
        <section className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="panel-header" style={{ marginBottom: 0 }}>
            <span className="panel-title">Live Ocean Corridors (MapLibre + OpenSeaMap)</span>
            <span className="mono" style={{ fontSize: 10.5, color: 'var(--brass)' }}>SEAROUTE</span>
          </div>
          <InteractiveNauticalMap
            routesGeoJson={routesGeoJson}
            selectedContainer={selected?.container}
          />

          {/* Live Upload Dropzone */}
          <div
            onDragOver={(e) => { e.preventDefault(); setDragActive(true) }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => e.key === 'Enter' && fileInputRef.current?.click()}
            style={{
              border: `1px dashed ${dragActive ? 'var(--brass)' : 'var(--border-strong)'}`,
              background: dragActive ? 'var(--brass-tint)' : 'var(--bg-inset)',
              borderRadius: 'var(--radius-md)',
              padding: '12px 14px',
              cursor: 'pointer',
              textAlign: 'center',
            }}
          >
            <div style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--ink-primary)' }}>
              {uploading ? 'Parsing carrier document...' : 'Drop Arrival Notice or Bill of Lading'}
            </div>
            <div style={{ fontSize: 11, color: 'var(--ink-muted)', marginTop: 2 }}>
              Supports PDF, EML (with attachments), TXT — extracts 1-to-N containers
            </div>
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
          </div>

          {/* 1-Click Test on Actual Downloaded Online Maritime PDFs */}
          {realPdfs.length > 0 && (
            <div>
              <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 6 }}>
                Verify Against Real Online Carrier PDFs
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {realPdfs.map((name) => (
                  <button
                    key={name}
                    type="button"
                    className="btn-ghost"
                    disabled={uploading}
                    onClick={() => onRunRealPdf(name)}
                    style={{ fontSize: 11, padding: '4px 8px' }}
                  >
                    <i className="ti ti-file-type-pdf" style={{ color: 'var(--brass)' }} aria-hidden="true" />
                    {name}
                  </button>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>

      {/* Extraction Feedback Banner */}
      {lastExtraction && (
        <div
          className="panel"
          style={{
            marginBottom: 16,
            padding: '12px 16px',
            borderColor: 'var(--brass-border)',
            background: 'rgba(222,163,92,0.06)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 12,
          }}
        >
          <div style={{ fontSize: 12.5 }}>
            <strong style={{ color: 'var(--brass-bright)' }}>Parsed {lastExtraction.filename}</strong>
            {' — '}
            {lastExtraction.page_count} page(s), {lastExtraction.containers_detected} container(s) detected | Vessel:{' '}
            <span className="mono">{lastExtraction.vessel || 'Unresolved'}</span> | POD:{' '}
            <span className="mono">{lastExtraction.pod || 'Unresolved'}</span> | LFD:{' '}
            <span className="mono">{lastExtraction.free_time_deadline || 'Missing'}</span>{' '}
            <span style={{ color: 'var(--ink-muted)' }}>({lastExtraction.deadline_source})</span>
          </div>
        </div>
      )}

      {/* ── Bottom Row: Responsive Container Ledger + Selected Unit Inspector ── */}
      <div className="bento-bottom">
        <section className="panel" aria-label="Active container ledger">
          <div className="panel-header" style={{ flexWrap: 'wrap' }}>
            <div>
              <span className="panel-title">Active Container Demurrage &amp; Detention Ledger</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter container, vessel, port, MBL..."
                aria-label="Filter containers"
                style={{ width: 200 }}
              />
              {['all', 'exception', 'critical', 'urgent', 'clean'].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setFilter(st)}
                  className={filter === st ? 'btn-primary' : 'btn-ghost'}
                  style={{ padding: '5px 10px', fontSize: 11, textTransform: 'uppercase' }}
                >
                  {st}
                </button>
              ))}
              <a
                href={api.getExportXlsxUrl()}
                className="btn-secondary"
                style={{ textDecoration: 'none', padding: '5px 10px', fontSize: 11 }}
              >
                <i className="ti ti-file-spreadsheet" style={{ color: 'var(--status-ok)' }} aria-hidden="true" />
                Excel
              </a>
              <a
                href={api.getExportCsvUrl()}
                className="btn-ghost"
                style={{ textDecoration: 'none', padding: '5px 10px', fontSize: 11 }}
              >
                CSV
              </a>
            </div>
          </div>

          <div tabindex="0" role="region" aria-label="Container tracking ledger" className="table-wrapper">
            <table className="maritime-table">
              <thead>
                <tr>
                  <th>Container</th>
                  <th>Vessel / Carrier</th>
                  <th>Port of Discharge</th>
                  <th>Demurrage LFD</th>
                  <th>Detention</th>
                  <th>Rate / Day</th>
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
                      <div className="mono" style={{ fontWeight: 600, color: 'var(--ink-primary)' }}>{s.container}</div>
                      <div className="mono" style={{ fontSize: 10.5, color: 'var(--ink-muted)' }}>{s.equipment_type || '40HC'} · {s.mbl || 'No MBL'}</div>
                    </td>
                    <td data-label="Vessel">
                      <div style={{ fontWeight: 500 }}>{s.vessel}</div>
                      <div style={{ fontSize: 11, color: 'var(--ink-muted)' }}>{s.carrier}</div>
                    </td>
                    <td data-label="POD">{s.pod}</td>
                    <td data-label="Demurrage LFD" className="mono">
                      <div>{s.deadline || 'MISSING'}</div>
                      <div style={{ fontSize: 10.5, color: s.days_left !== null && s.days_left <= 2 ? 'var(--status-alert)' : 'var(--ink-muted)' }}>
                        {s.days_left === null ? 'Unverified' : s.days_left < 0 ? `${Math.abs(s.days_left)}d overdue` : `${s.days_left}d left`}
                      </div>
                    </td>
                    <td data-label="Detention" className="mono" style={{ color: 'var(--ink-secondary)' }}>
                      {s.detention_days_left}d empty
                    </td>
                    <td data-label="Rate" className="mono">
                      {fmtMoney(s.daily_tariff_usd)}
                    </td>
                    <td data-label="Status">
                      <span className={`badge badge-${s.status}`}>{s.status}</span>
                    </td>
                  </tr>
                ))}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={7} style={{ textAlign: 'center', padding: 28, color: 'var(--ink-muted)' }}>
                      No container records match the current filter.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        {/* Right: Container Detail & Autonomous Execution Inspector */}
        <aside className="panel" aria-label="Container inspection drawer" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="panel-header" style={{ marginBottom: 0 }}>
            <span className="panel-title">Unit Inspection &amp; Actions</span>
            {selected && <span className={`badge badge-${selected.status}`}>{selected.status}</span>}
          </div>

          {!selected ? (
            <div style={{ color: 'var(--ink-muted)', fontSize: 12.5, padding: '24px 0' }}>
              Select any container row from the ledger to inspect ISO 6346 validation, dual-clock exposure, WhatsApp drayage dispatch, or generate a carrier dispute dossier.
            </div>
          ) : (
            <>
              <div style={{ background: 'var(--bg-inset)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-md)', padding: 14 }}>
                <div className="mono" style={{ fontSize: 18, fontWeight: 600, color: 'var(--brass-bright)' }}>
                  {selected.container}
                </div>
                <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 2 }}>
                  {selected.vessel} {selected.voyage ? `· Voy ${selected.voyage}` : ''} · {selected.carrier}
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginTop: 12, fontSize: 12 }}>
                  <div>
                    <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>POL / POD</div>
                    <div>{selected.pol || '—'} → {selected.pod}</div>
                  </div>
                  <div>
                    <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>MBL / HBL</div>
                    <div className="mono">{selected.mbl || '—'} / {selected.hbl || '—'}</div>
                  </div>
                  <div>
                    <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>Demurrage LFD</div>
                    <div className="mono">{selected.deadline || 'MISSING'}</div>
                  </div>
                  <div>
                    <div style={{ fontSize: 10, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>Daily Tariff</div>
                    <div className="mono">{fmtMoney(selected.daily_tariff_usd)}/day ({selected.equipment_type})</div>
                  </div>
                </div>
              </div>

              {selected.failures?.length > 0 && (
                <div style={{ background: 'var(--status-alert-bg)', border: '1px solid rgba(207,110,92,0.3)', borderRadius: 'var(--radius-md)', padding: 12 }}>
                  <div style={{ fontSize: 10.5, fontWeight: 600, textTransform: 'uppercase', color: 'var(--status-alert)', marginBottom: 6 }}>
                    Compliance Gate Findings ({selected.failures.length})
                  </div>
                  <ul style={{ paddingLeft: 16, fontSize: 12, color: 'var(--ink-primary)', display: 'flex', flexDirection: 'column', gap: 4 }}>
                    {selected.failures.map((f, i) => (
                      <li key={i}>{f}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {selected.status === 'exception' && (
                  <button type="button" className="btn-primary" onClick={() => onResolve(selected.id)} style={{ justifyContent: 'center' }}>
                    <i className="ti ti-check" aria-hidden="true" />
                    Approve &amp; Clear Exception Gate
                  </button>
                )}

                <button type="button" className="btn-secondary" onClick={() => onOpenWhatsapp(selected.id)} style={{ justifyContent: 'center' }}>
                  <i className="ti ti-brand-whatsapp" style={{ color: 'var(--status-ok)' }} aria-hidden="true" />
                  Draft WhatsApp Drayage Alert
                </button>

                <button type="button" className="btn-secondary" onClick={() => onOpenDispute(selected.id)} style={{ justifyContent: 'center' }}>
                  <i className="ti ti-file-certificate" style={{ color: 'var(--brass)' }} aria-hidden="true" />
                  Preview FMC / Carrier Dispute Notice
                </button>

                <a
                  href={api.getDisputePdfUrl(selected.id)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-secondary"
                  style={{ justifyContent: 'center', textDecoration: 'none' }}
                >
                  <i className="ti ti-download" style={{ color: 'var(--brass-bright)' }} aria-hidden="true" />
                  Download Formal Dispute PDF Dossier
                </a>

                <button type="button" className="btn-ghost" onClick={() => onDelete(selected.id)} style={{ justifyContent: 'center', color: 'var(--status-alert)' }}>
                  Archive Record
                </button>
              </div>
            </>
          )}
        </aside>
      </div>
    </div>
  )
}
