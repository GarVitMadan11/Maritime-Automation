import { useState } from 'react'

function fmt(iso) {
  if (!iso) return 'Just now'
  return new Date(iso).toLocaleString('en-US', { 
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' 
  })
}

export function Logs({ records = [], onLoadDemo, onSimulateIngest }) {
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [copied, setCopied] = useState(false)

  const COL = '180px 140px 1fr 120px 140px'
  const headers = ['Timestamp', 'Record ID', 'Container & Vessel Info', 'Status', 'Audit Gate']

  const filtered = records.filter(r => {
    if (filter === 'clean' && r.status !== 'clean') return false
    if (filter === 'exception' && r.status !== 'exception') return false
    if (filter === 'urgent' && !['urgent', 'critical'].includes(r.status)) return false

    if (search.trim()) {
      const q = search.toLowerCase()
      return (
        (r.container && r.container.toLowerCase().includes(q)) ||
        (r.vessel && r.vessel.toLowerCase().includes(q)) ||
        (r.id && r.id.toLowerCase().includes(q)) ||
        (r.pod && r.pod.toLowerCase().includes(q)) ||
        (r.mbl && r.mbl.toLowerCase().includes(q)) ||
        (r.carrier && r.carrier.toLowerCase().includes(q))
      );
    }
    return true
  })

  const exportCsv = () => {
    if (records.length === 0) return
    const headersStr = "Record ID,Timestamp,Container ID,Carrier,Vessel,Port,MBL,Status,Accuracy,Failures\n"
    const rowsStr = records.map(r => 
      `"${r.id}","${r.ts}","${r.container || ''}","${r.carrier || ''}","${r.vessel || ''}","${r.pod || ''}","${r.mbl || ''}","${r.status || ''}","${r.accuracy || 100}%","${(r.failures || []).join('; ')}"`
    ).join("\n")

    const blob = new Blob([headersStr + rowsStr], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `pyTan_Audit_Log_${Date.now()}.csv`
    a.click()
    URL.revokeObjectURL(url)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div style={{ overflowY: 'auto', padding: 24, height: '100%', display: 'flex', flexDirection: 'column', gap: 20 }}>
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16 }}>
        <div>
          <h1 style={{ fontSize: 22, fontWeight: 700, color: 'var(--on-surface)', marginBottom: 4, letterSpacing: '-0.01em' }}>
            System Audit Trail &amp; Compliance Logs
          </h1>
          <p style={{ fontSize: 13, color: 'var(--on-surface-muted)', margin: 0 }}>
            Immutable event history of container arrivals, ISO 6346 checksum audits, and LFD verification gates.
          </p>
        </div>

        {/* Actions & Filters */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          {/* Export CSV button */}
          {records.length > 0 && (
            <button
              onClick={exportCsv}
              style={{
                fontSize: 11, fontWeight: 600, padding: '6px 14px',
                borderRadius: 'var(--radius-sm)', background: 'var(--surface-container-high)',
                color: 'var(--primary)', border: '1px solid rgba(0, 245, 255, 0.3)',
                cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 6
              }}
            >
              <i className={`ti ti-${copied ? 'check' : 'download'}`} />
              {copied ? 'Exported CSV!' : 'Export Audit CSV'}
            </button>
          )}

          {/* Search box */}
          <div style={{ position: 'relative' }}>
            <i className="ti ti-search" style={{
              position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)',
              fontSize: 13, color: 'var(--on-surface-muted)'
            }} />
            <input
              type="text"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Search container, MBL, vessel, ID..."
              style={{
                fontSize: 12,
                padding: '6px 12px 6px 30px',
                background: 'var(--surface-container-low)',
                border: '1px solid var(--outline-dim)',
                borderRadius: 'var(--radius-sm)',
                color: 'var(--on-surface)',
                outline: 'none',
                width: 220,
              }}
            />
          </div>

          {/* Status Filter buttons */}
          {['all', 'clean', 'exception', 'urgent'].map(f => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              style={{
                fontSize: 11,
                fontWeight: 600,
                padding: '5px 12px',
                borderRadius: 'var(--radius-sm)',
                textTransform: 'capitalize',
                background: filter === f ? 'var(--surface-container-high)' : 'transparent',
                color: filter === f ? 'var(--primary)' : 'var(--on-surface-muted)',
                border: `1px solid ${filter === f ? 'var(--outline)' : 'var(--outline-dim)'}`,
                cursor: 'pointer',
              }}
            >
              {f}
            </button>
          ))}
        </div>
      </div>

      {/* Log Table Container */}
      <div style={{
        background: 'var(--surface-container-low)',
        border: '1px solid var(--outline-variant)',
        borderRadius: 'var(--radius-lg)',
        overflow: 'hidden',
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
      }}>
        {/* Table Header */}
        <div style={{
          display: 'grid', gridTemplateColumns: COL, gap: 12,
          padding: '12px 20px', background: 'var(--surface-container)',
          borderBottom: '1px solid var(--outline-dim)',
        }}>
          {headers.map(h => (
            <span key={h} style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.08em', color: 'var(--on-surface-muted)', textTransform: 'uppercase' }}>
              {h}
            </span>
          ))}
        </div>

        {/* Entries List or Empty State */}
        <div style={{ overflowY: 'auto', flex: 1 }}>
          {records.length === 0 ? (
            /* Rich Empty State for Test-Safe Baseline mode */
            <div style={{
              padding: '60px 24px', textAlign: 'center',
              display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16,
              maxWidth: 520, margin: '0 auto'
            }}>
              <div style={{
                width: 56, height: 56, borderRadius: 'var(--radius-md)',
                background: 'rgba(0, 245, 255, 0.08)', border: '1px solid rgba(0, 245, 255, 0.3)',
                display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--primary)'
              }}>
                <i className="ti ti-file-description" style={{ fontSize: 28 }} />
              </div>

              <div>
                <h3 style={{ fontSize: 16, fontWeight: 700, color: 'var(--on-surface)', margin: '0 0 6px' }}>
                  No Container Audit Logs Yet
                </h3>
                <p style={{ fontSize: 13, color: 'var(--on-surface-muted)', lineHeight: 1.5, margin: 0 }}>
                  You are currently in <strong>Test-Safe Baseline Mode</strong>. Drop a carrier notice, trigger a simulation, or load the preloaded demo dataset to populate the audit log.
                </p>
              </div>

              <div style={{ display: 'flex', gap: 12, marginTop: 8 }}>
                {onLoadDemo && (
                  <button
                    onClick={onLoadDemo}
                    style={{
                      fontSize: 12, fontWeight: 700, padding: '10px 18px',
                      borderRadius: 'var(--radius-md)', background: 'var(--primary)',
                      color: 'var(--on-primary)', border: 'none', cursor: 'pointer',
                      display: 'flex', alignItems: 'center', gap: 6
                    }}
                  >
                    <i className="ti ti-presentation" />
                    Load Demo Dataset &amp; Audit Logs
                  </button>
                )}

                {onSimulateIngest && (
                  <button
                    onClick={onSimulateIngest}
                    style={{
                      fontSize: 12, fontWeight: 600, padding: '10px 18px',
                      borderRadius: 'var(--radius-md)', background: 'var(--surface-container-high)',
                      color: 'var(--on-surface)', border: '1px solid var(--outline-dim)', cursor: 'pointer',
                      display: 'flex', alignItems: 'center', gap: 6
                    }}
                  >
                    <i className="ti ti-plus" />
                    Simulate Single Ingest
                  </button>
                )}
              </div>
            </div>
          ) : filtered.length === 0 ? (
            <div style={{ padding: 40, textAlign: 'center', color: 'var(--on-surface-muted)', fontSize: 13 }}>
              No container audit logs match search query "{search}".
            </div>
          ) : (
            filtered.map((r, i) => (
              <div key={r.id} style={{
                display: 'grid', gridTemplateColumns: COL, gap: 12,
                padding: '12px 20px', alignItems: 'center',
                borderBottom: i < filtered.length - 1 ? '1px solid var(--outline-dim)' : 'none',
              }}>
                {/* Timestamp */}
                <span style={{ fontSize: 11, color: 'var(--on-surface-muted)', fontFamily: 'var(--font-mono)' }}>
                  {fmt(r.ts)}
                </span>

                {/* Record ID */}
                <span style={{ fontSize: 12, color: 'var(--primary)', fontFamily: 'var(--font-mono)', fontWeight: 600 }}>
                  {r.id}
                </span>

                {/* Container, MBL, Vessel & Port */}
                <div style={{ display: 'flex', flexDirection: 'column' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{ fontSize: 13, color: 'var(--on-surface)', fontWeight: 700, fontFamily: 'var(--font-mono)' }}>
                      {r.container || 'MISSING_ID'}
                    </span>
                    <span style={{ fontSize: 9, fontWeight: 700, padding: '1px 5px', borderRadius: 4, background: 'var(--surface-container-highest)', color: 'var(--on-surface-muted)' }}>
                      {r.carrier}
                    </span>
                  </div>
                  <span style={{ fontSize: 11, color: 'var(--on-surface-muted)' }}>
                    {r.mbl || 'MBL: N/A'} · {r.vessel} · {r.pod}
                  </span>
                </div>

                {/* Status Pill */}
                <span style={{
                  fontSize: 10, fontWeight: 700, padding: '3px 8px', borderRadius: 'var(--radius-full)',
                  background: r.status === 'exception' ? 'var(--color-exception-bg)' : r.status === 'clean' ? 'var(--color-success-bg)' : 'var(--color-warning-bg)',
                  color: r.status === 'exception' ? 'var(--color-exception)' : r.status === 'clean' ? 'var(--color-success)' : 'var(--color-warning)',
                  border: `1px solid ${r.status === 'exception' ? 'var(--color-exception-border)' : r.status === 'clean' ? 'var(--color-success-border)' : 'var(--color-warning-border)'}`,
                  width: 'fit-content',
                  textTransform: 'uppercase',
                }}>
                  {r.status}
                </span>

                {/* Audit Gate Logic */}
                <span style={{ fontSize: 11, fontFamily: 'var(--font-mono)', color: 'var(--on-surface-muted)' }}>
                  {r.status === 'exception' ? 'HUMAN_TRIAGE_GATE' : 'AUTO_ROUTED_OPS'}
                </span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
