import { useState } from 'react'

function fmt(iso) {
  if (!iso) return 'Just now'
  return new Date(iso).toLocaleString('en-US', { 
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' 
  })
}

export function Logs({ records = [] }) {
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')

  const COL = '190px 140px 1fr 100px 140px'
  const headers = ['Timestamp', 'Record ID', 'Vessel / Container', 'Status', 'Audit Trail']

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
        (r.pod && r.pod.toLowerCase().includes(q))
      );
    }
    return true
  })

  return (
    <div style={{ overflowY: 'auto', padding: 24, height: '100%', display: 'flex', flexDirection: 'column', gap: 20 }}>
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16 }}>
        <div>
          <h1 style={{ fontSize: 22, fontWeight: 700, color: 'var(--on-surface)', marginBottom: 4, letterSpacing: '-0.01em' }}>
            System Audit Trail
          </h1>
          <p style={{ fontSize: 13, color: 'var(--on-surface-muted)', margin: 0 }}>
            Immutable historical log of container arrivals, document extractions, and triage decisions.
          </p>
        </div>

        {/* Filters */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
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
              placeholder="Search container, vessel, ID..."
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

      {/* Log Table */}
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

        {/* Entries */}
        <div style={{ overflowY: 'auto', flex: 1 }}>
          {filtered.length === 0 ? (
            <div style={{ padding: 40, textAlign: 'center', color: 'var(--on-surface-muted)', fontSize: 13 }}>
              No audit logs found matching current filter.
            </div>
          ) : (
            filtered.map((r, i) => (
              <div key={r.id} style={{
                display: 'grid', gridTemplateColumns: COL, gap: 12,
                padding: '12px 20px', alignItems: 'center',
                borderBottom: i < filtered.length - 1 ? '1px solid var(--outline-dim)' : 'none',
              }}>
                <span style={{ fontSize: 11, color: 'var(--on-surface-muted)', fontFamily: 'var(--font-mono)' }}>
                  {fmt(r.ts)}
                </span>
                <span style={{ fontSize: 12, color: 'var(--primary)', fontFamily: 'var(--font-mono)', fontWeight: 600 }}>
                  {r.id}
                </span>
                <div style={{ display: 'flex', flexDirection: 'column' }}>
                  <span style={{ fontSize: 13, color: 'var(--on-surface)', fontWeight: 600 }}>
                    {r.container}
                  </span>
                  <span style={{ fontSize: 11, color: 'var(--on-surface-muted)' }}>
                    {r.vessel} ({r.carrier}) — {r.pod}
                  </span>
                </div>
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
