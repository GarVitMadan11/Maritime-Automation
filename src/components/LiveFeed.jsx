import { useState, useEffect } from 'react'

const STATUS_META = {
  clean:    { label: 'Auto-Approved',  dot: 'var(--primary-dim)',    text: 'var(--primary-dim)',    bg: 'rgba(0,245,255,0.08)' },
  urgent:   { label: 'Urgent (<4d)',   dot: 'var(--color-warning)',  text: 'var(--color-warning)',  bg: 'rgba(251,191,36,0.08)' },
  critical: { label: 'At Risk (<2d)',  dot: 'var(--color-error)',    text: 'var(--color-error)',    bg: 'rgba(248,113,113,0.08)' },
  exception:{ label: 'Exception',      dot: 'var(--color-exception)',text: 'var(--color-exception)',bg: 'rgba(167,139,250,0.08)' },
}

function fmtTime(iso) {
  if (!iso) return '--:--'
  try {
    return new Date(iso).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: false })
  } catch {
    return '--:--'
  }
}

function StatusPill({ status, daysLeft }) {
  const m = STATUS_META[status] ?? STATUS_META.clean
  const isCritical = status === 'critical' || (daysLeft !== null && daysLeft <= 1)
  
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 6,
      padding: '3px 10px', borderRadius: 'var(--radius-full)',
      background: isCritical ? 'rgba(248,113,113,0.12)' : m.bg,
      border: `1px solid ${isCritical ? 'rgba(248,113,113,0.3)' : m.dot}40`,
    }}>
      <span style={{
        width: 6, height: 6, borderRadius: '50%', flexShrink: 0,
        background: isCritical ? 'var(--color-error)' : m.dot,
        boxShadow: isCritical ? '0 0 8px var(--color-error)' : `0 0 6px ${m.dot}`,
        animation: status === 'clean' ? 'none' : 'dot-blink 1.8s ease infinite',
      }} />
      <span style={{ fontSize: 11, color: isCritical ? 'var(--color-error)' : m.text, fontWeight: 600 }}>
        {isCritical ? `🔥 ${daysLeft ?? 0}d Left` : m.label}
      </span>
    </span>
  )
}

function CustomsBadge({ customsStatus }) {
  const isCleared = customsStatus === 'cleared'
  return (
    <span style={{
      fontSize: 9, fontWeight: 700, padding: '2px 6px', borderRadius: 4,
      background: isCleared ? 'rgba(74, 222, 128, 0.12)' : 'rgba(167, 139, 250, 0.15)',
      color: isCleared ? '#4ADE80' : '#A78BFA',
      border: `1px solid ${isCleared ? 'rgba(74, 222, 128, 0.25)' : 'rgba(167, 139, 250, 0.3)'}`,
      letterSpacing: '0.04em', textTransform: 'uppercase'
    }}>
      {isCleared ? '✓ CBP CLEARED' : '⚠ CBP HOLD'}
    </span>
  )
}

function FreightHoldBadge({ freightHold }) {
  const isReleased = freightHold === 'released'
  return (
    <span style={{
      fontSize: 9, fontWeight: 700, padding: '2px 6px', borderRadius: 4,
      background: isReleased ? 'rgba(0, 245, 255, 0.1)' : 'rgba(248, 113, 113, 0.15)',
      color: isReleased ? 'var(--primary)' : '#F87171',
      border: `1px solid ${isReleased ? 'rgba(0, 245, 255, 0.25)' : 'rgba(248, 113, 113, 0.3)'}`,
      letterSpacing: '0.04em', textTransform: 'uppercase'
    }}>
      {isReleased ? 'FREIGHT RELEASED' : 'FINANCIAL HOLD'}
    </span>
  )
}

function LfdProgressBar({ daysLeft }) {
  if (daysLeft === null || daysLeft === undefined) return null
  const percent = Math.min(100, Math.max(10, (daysLeft / 7) * 100))
  const color = daysLeft <= 2 ? 'var(--color-error)' : daysLeft <= 4 ? 'var(--color-warning)' : 'var(--color-success)'
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 3, width: '100%', maxWidth: 90 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10, color: 'var(--on-surface-muted)', fontFamily: 'var(--font-mono)' }}>
        <span>LFD:</span>
        <span style={{ color: color, fontWeight: 700 }}>{daysLeft}d</span>
      </div>
      <div style={{ height: 4, width: '100%', background: 'var(--surface-container-highest)', borderRadius: 99, overflow: 'hidden' }}>
        <div style={{ height: '100%', width: `${percent}%`, background: color, borderRadius: 99, transition: 'width 0.3s' }} />
      </div>
    </div>
  )
}

function useIsMobile(breakpoint = 768) {
  const [isMobile, setIsMobile] = useState(() => window.innerWidth < breakpoint)
  useEffect(() => {
    const handler = () => setIsMobile(window.innerWidth < breakpoint)
    window.addEventListener('resize', handler)
    return () => window.removeEventListener('resize', handler)
  }, [breakpoint])
  return isMobile
}

export function LiveFeed({ records, selected, onSelect, filter, onFilterChange, search, onSearchChange, isReplaying }) {
  const isMobile = useIsMobile(768)
  const [hoveredRowId, setHoveredRowId] = useState(null)

  const counts = {
    all: records.length,
    clean: records.filter(r => r.status === 'clean').length,
    urgent: records.filter(r => ['urgent', 'critical'].includes(r.status)).length,
    exception: records.filter(r => r.status === 'exception').length,
  }

  const filtered = records.filter(r => {
    const matchFilter = filter === 'all' || r.status === filter || (filter === 'urgent' && ['urgent', 'critical'].includes(r.status))
    const term = search.toLowerCase()
    const matchSearch = !term ||
      (r.vessel ?? '').toLowerCase().includes(term) ||
      (r.container ?? '').toLowerCase().includes(term) ||
      (r.pod ?? '').toLowerCase().includes(term) ||
      (r.carrier ?? '').toLowerCase().includes(term) ||
      (r.mbl ?? '').toLowerCase().includes(term) ||
      (r.hbl ?? '').toLowerCase().includes(term) ||
      (r.id ?? '').toLowerCase().includes(term)
    return matchFilter && matchSearch
  })

  const COL = '85px 160px 1fr 140px 130px 110px'

  return (
    <div style={{
      flex: 1, display: 'flex', flexDirection: 'column',
      background: 'var(--surface-container-low)',
      border: '1px solid var(--outline-variant)',
      borderRadius: 'var(--radius-lg)', overflow: 'hidden',
    }}>
      {/* ── Filter & Search Header ── */}
      <div style={{
        padding: '12px 16px', borderBottom: '1px solid var(--outline-dim)',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap',
      }}>
        <div style={{ display: 'flex', gap: 10, flex: 1, minWidth: 0, flexWrap: 'wrap', alignItems: 'center' }}>
          {/* Search Bar */}
          <div style={{ position: 'relative', flex: 1, minWidth: 180 }}>
            <i className="ti ti-search" style={{
              position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)',
              fontSize: 13, color: 'var(--on-surface-muted)', pointerEvents: 'none',
            }} />
            <input
              type="text"
              placeholder="Search container ID, MBL, HBL, vessel, port..."
              value={search}
              onChange={e => onSearchChange(e.target.value)}
              style={{ width: '100%', paddingLeft: 30, paddingRight: 12, height: 32, fontSize: 12 }}
            />
          </div>

          {/* Segmented Filter Pills */}
          <div style={{ display: 'flex', gap: 4, background: 'var(--surface-container)', padding: 3, borderRadius: 'var(--radius-md)', border: '1px solid var(--outline-dim)' }}>
            {[
              { id: 'all', label: `All (${counts.all})` },
              { id: 'clean', label: `Clean (${counts.clean})` },
              { id: 'urgent', label: `Urgent (${counts.urgent})` },
              { id: 'exception', label: `Exceptions (${counts.exception})` },
            ].map(tab => (
              <button
                key={tab.id}
                onClick={() => onFilterChange(tab.id)}
                style={{
                  padding: '4px 10px', fontSize: 11, fontWeight: 600,
                  borderRadius: 'var(--radius-sm)',
                  background: filter === tab.id ? 'var(--primary)' : 'transparent',
                  color: filter === tab.id ? 'var(--on-primary)' : 'var(--on-surface-muted)',
                  border: 'none', cursor: 'pointer', transition: 'all 0.15s ease'
                }}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {/* Live indicator */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
          <span style={{
            width: 7, height: 7, borderRadius: '50%',
            background: isReplaying ? 'var(--color-warning)' : 'var(--primary)',
            animation: 'dot-blink 1.5s ease infinite',
            boxShadow: isReplaying ? '0 0 6px var(--color-warning)' : '0 0 6px var(--primary)',
          }} />
          <span style={{
            fontSize: 10, fontWeight: 700, letterSpacing: '0.08em',
            color: isReplaying ? 'var(--color-warning)' : 'var(--on-surface-variant)',
            textTransform: 'uppercase',
          }}>
            {isReplaying ? 'Replay Active' : 'Live Stream'}
          </span>
        </div>
      </div>

      {/* ── Table Header ── */}
      {!isMobile && (
        <div style={{
          display: 'grid', gridTemplateColumns: COL, gap: 12,
          padding: '10px 20px', background: 'var(--surface-container)',
          borderBottom: '1px solid var(--outline-dim)',
        }}>
          {['Time', 'Container / B/L', 'Vessel & Terminal', 'Customs & Holds', 'Status & LFD', 'Action / Score'].map(h => (
            <span key={h} style={{
              fontSize: 10, fontWeight: 700, letterSpacing: '0.08em',
              color: 'var(--on-surface-muted)', textTransform: 'uppercase',
            }}>{h}</span>
          ))}
        </div>
      )}

      {/* ── Row List ── */}
      <div style={{ flex: 1, overflowY: 'auto' }}>
        {filtered.length === 0 ? (
          <div style={{ padding: 40, textAlign: 'center', color: 'var(--on-surface-muted)', fontSize: 13 }}>
            No container records match the selected filter.
          </div>
        ) : (
          filtered.map(r => {
            const isSelected = selected?.id === r.id
            const isHovered = hoveredRowId === r.id
            const acc = r.accuracy ?? 100
            const accColor = r.status === 'exception' ? 'var(--color-exception)' : 'var(--color-success)'

            return (
              <div
                key={r.id}
                onClick={() => onSelect(isSelected ? null : r)}
                onMouseEnter={() => setHoveredRowId(r.id)}
                onMouseLeave={() => setHoveredRowId(null)}
                style={{
                  display: isMobile ? 'flex' : 'grid',
                  gridTemplateColumns: isMobile ? 'none' : COL,
                  flexDirection: isMobile ? 'column' : 'row',
                  gap: 12,
                  padding: '12px 20px',
                  alignItems: 'center',
                  background: isSelected ? 'var(--surface-container-high)' : isHovered ? 'var(--surface-container)' : 'transparent',
                  borderBottom: '1px solid var(--outline-dim)',
                  borderLeft: isSelected ? '3px solid var(--primary)' : '3px solid transparent',
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                }}
              >
                {/* Timestamp */}
                <span style={{ fontSize: 11, color: 'var(--on-surface-muted)', fontFamily: 'var(--font-mono)' }}>
                  {fmtTime(r.ts)}
                </span>

                {/* Container ID, Carrier & B/L */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2, minWidth: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{ 
                      fontSize: 13, 
                      fontWeight: 700, 
                      color: r.status === 'exception' ? 'var(--color-exception)' : 'var(--primary)', 
                      fontFamily: 'var(--font-mono)' 
                    }}>
                      {r.container || 'MISSING_ID'}
                    </span>
                    <span style={{
                      fontSize: 9, fontWeight: 700, padding: '1px 5px', borderRadius: 4,
                      background: 'var(--surface-container-highest)', color: 'var(--on-surface-muted)',
                    }}>{r.carrier}</span>
                  </div>

                  <span style={{ fontSize: 10, color: 'var(--on-surface-muted)', fontFamily: 'var(--font-mono)' }}>
                    {r.mbl || 'MBL: Pending'}
                  </span>
                </div>

                {/* Vessel, Terminal & Port */}
                <div style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
                  <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--on-surface)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {r.vessel || 'Unassigned Vessel'}
                  </span>
                  <span style={{ fontSize: 11, color: 'var(--on-surface-muted)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {r.terminal || 'APM Terminal'} · {r.pod || 'POD Unknown'}
                  </span>
                </div>

                {/* Customs & Holds Badges */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4, alignItems: 'flex-start' }}>
                  <CustomsBadge customsStatus={r.customsStatus} />
                  <FreightHoldBadge freightHold={r.freightHold} />
                </div>

                {/* Status Pill & LFD Progress */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, alignItems: 'flex-start' }}>
                  <StatusPill status={r.status} daysLeft={r.daysLeft} />
                  <LfdProgressBar daysLeft={r.daysLeft} />
                </div>

                {/* Inline Action on Hover / Accuracy */}
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
                  {isHovered ? (
                    <button
                      onClick={(e) => { e.stopPropagation(); onSelect(r) }}
                      style={{
                        fontSize: 10, fontWeight: 700, padding: '4px 8px', borderRadius: 'var(--radius-sm)',
                        background: 'var(--primary)', color: 'var(--on-primary)', border: 'none',
                        letterSpacing: '0.04em', textTransform: 'uppercase'
                      }}
                    >
                      Inspect →
                    </button>
                  ) : (
                    <span style={{ fontSize: 12, fontWeight: 700, color: accColor, fontFamily: 'var(--font-mono)' }}>
                      {acc}%
                    </span>
                  )}
                </div>
              </div>
            )
          })
        )}
      </div>

      {/* ── Footer Stats ── */}
      <div style={{
        padding: '10px 16px', borderTop: '1px solid var(--outline-dim)',
        fontSize: 11, color: 'var(--on-surface-muted)',
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        background: 'var(--surface-container-low)'
      }}>
        <span>Showing <strong>{filtered.length}</strong> of {records.length} arrival notices</span>
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10 }}>USEC Port Dispatch Engine</span>
      </div>
    </div>
  )
}
