import { useEffect, useState } from 'react'

function AnimatedCurrency({ target }) {
  const [val, setVal] = useState(0)
  useEffect(() => {
    let start = 0
    const step = Math.ceil((target - start) / 20) || 1
    const t = setInterval(() => {
      start = Math.min(start + step, target)
      setVal(start)
      if (start >= target) clearInterval(t)
    }, 25)
    return () => clearInterval(t)
  }, [target])

  return (
    <>
      {new Intl.NumberFormat('en-US', {
        style: 'currency', currency: 'USD', maximumFractionDigits: 0
      }).format(val)}
    </>
  )
}

export function KpiHero({ stats, clientName }) {
  const chips = [
    { label: 'Total Notices Audited', value: stats.totalTracked ?? 0, color: 'var(--on-surface)',      icon: 'ti-file-invoice' },
    { label: 'Auto-Approved',         value: stats.clearedCount  ?? 0, color: 'var(--color-success)',   icon: 'ti-circle-check' },
    { label: 'Pending Exceptions',    value: stats.exceptionCount?? 0, color: 'var(--color-exception)', icon: 'ti-alert-triangle' },
    { label: 'At-Risk Containers',    value: stats.urgentCount   ?? 0, color: 'var(--color-error)',      icon: 'ti-flame' },
  ]

  const saved = stats.demurrageSaved ?? 0

  return (
    <div className="fade-up" style={{
      background: 'var(--surface-container-low)',
      border: '1px solid var(--outline-variant)',
      borderRadius: 'var(--radius-lg)',
      padding: '24px 32px',
      position: 'relative',
      overflow: 'hidden',
      flexShrink: 0,
    }}>
      {/* Top accent bar */}
      <div style={{
        position: 'absolute', top: 0, left: 0, right: 0, height: 2,
        background: 'linear-gradient(90deg, var(--primary) 0%, transparent 60%)',
      }} />

      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 24, flexWrap: 'wrap' }}>
        {/* Left — Business headline & value saved */}
        <div style={{ flex: 1, minWidth: 320 }}>
          <div style={{
            fontSize: 10, fontWeight: 700, letterSpacing: '0.12em',
            color: 'var(--primary-dim)', textTransform: 'uppercase', marginBottom: 8,
            display: 'flex', alignItems: 'center', gap: 6,
          }}>
            <i className="ti ti-shield-check" style={{ fontSize: 13 }} />
            Demurrage Shield Intelligence
          </div>

          <h1 style={{
            fontSize: 'clamp(32px, 4vw, 48px)', fontWeight: 700,
            color: 'var(--primary)', letterSpacing: '-0.03em', lineHeight: 1.1,
            marginBottom: 10,
          }}>
            0 Missed Deadlines
          </h1>

          <p style={{ fontSize: 14, color: 'var(--on-surface-variant)', lineHeight: 1.6, maxWidth: 580, margin: 0 }}>
            Estimated <span style={{ color: '#4ADE80', fontWeight: 700 }}><AnimatedCurrency target={saved} /></span> saved in avoidable port demurrage penalties
            {clientName ? (
              <> for <span style={{ color: 'var(--color-warning)', fontWeight: 700 }}>{clientName}</span></>
            ) : ' across US ports'}.
          </p>

          {/* Stat chips */}
          <div style={{ display: 'flex', gap: 10, marginTop: 20, flexWrap: 'wrap' }}>
            {chips.map((c, i) => (
              <div key={c.label} className={`fade-up-delay-${i}`} style={{
                display: 'flex', alignItems: 'center', gap: 8,
                background: 'var(--surface-container)',
                border: '1px solid var(--outline-dim)',
                borderRadius: 'var(--radius-md)',
                padding: '6px 12px',
              }}>
                <i className={`ti ${c.icon}`} style={{ fontSize: 13, color: c.color }} />
                <span style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>{c.label}</span>
                <span style={{ fontSize: 14, fontWeight: 700, color: c.color, minWidth: 18, textAlign: 'right' }}>
                  {c.value}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Right — Shield badge & At-risk summary */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 16, flexShrink: 0 }}>
          <div style={{
            background: 'var(--surface-container)',
            border: '1px solid var(--outline-dim)',
            borderRadius: 'var(--radius-md)',
            padding: '12px 16px',
            textAlign: 'right'
          }}>
            <div style={{ fontSize: 10, fontWeight: 600, color: 'var(--on-surface-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              At-Risk Exposure
            </div>
            <div style={{ fontSize: 18, fontWeight: 700, color: 'var(--color-error)', fontFamily: 'var(--font-mono)', marginTop: 2 }}>
              {new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(stats.atRiskValue ?? 0)}
            </div>
          </div>

          <div style={{
            width: 64, height: 64,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            borderRadius: '50%',
            background: 'var(--primary-glow)',
            border: '1px solid rgba(0,245,255,0.2)',
            animation: 'shield-pulse 3s ease-in-out infinite',
          }}>
            <i className="ti ti-shield-bolt" style={{ fontSize: 32, color: 'var(--primary)' }} />
          </div>
        </div>
      </div>
    </div>
  )
}
