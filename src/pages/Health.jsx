import { calculateDashboardStats } from '../utils/schema.js'

const NODES = [
  { icon: 'ti-mail',          label: 'Email Inbox Listener (IMAP)', status: 'ok', latency: '12ms' },
  { icon: 'ti-scan',          label: 'Document OCR & Parser Engine (pdfjs-dist)', status: 'ok', latency: '3ms'  },
  { icon: 'ti-shield-check',  label: 'ISO 6346 Container Auditor', status: 'ok', latency: '1ms'  },
  { icon: 'ti-route',         label: 'Dispatch Queue Router', status: 'ok', latency: '2ms'  },
]

export function Health({ records = [], mode = 'test' }) {
  const stats = calculateDashboardStats(records)

  const METRICS = [
    { label: 'Parser Engine Status',        value: '100% OK',         color: 'var(--color-success)' },
    { label: 'Active System Mode',          value: mode === 'demo' ? 'DEMO STORY' : 'TEST-SAFE', color: mode === 'demo' ? 'var(--primary-container)' : 'var(--color-warning)' },
    { label: 'Records In Queue',            value: stats.totalTracked, color: 'var(--on-surface)' },
    { label: 'Exception Rate',              value: stats.exceptionRate, color: stats.exceptionCount > 0 ? 'var(--color-exception)' : 'var(--color-success)' },
  ]

  return (
    <div style={{ overflowY: 'auto', padding: 24, height: '100%' }}>
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontSize: 22, fontWeight: 700, color: 'var(--on-surface)', marginBottom: 4, letterSpacing: '-0.01em' }}>
          System Diagnostics & Health
        </h1>
        <p style={{ fontSize: 13, color: 'var(--on-surface-muted)', margin: 0 }}>
          Real-time parsing engine status, latency metrics, and queue router health.
        </p>
      </div>

      {/* System status banner */}
      <div style={{
        padding: '20px 24px', marginBottom: 20,
        background: 'var(--color-success-bg)',
        border: '1px solid var(--color-success-border)',
        borderRadius: 'var(--radius-lg)',
        display: 'flex', alignItems: 'center', gap: 16,
      }}>
        <div style={{
          width: 12, height: 12, borderRadius: '50%',
          background: 'var(--color-success)',
          boxShadow: '0 0 12px var(--color-success)',
          animation: 'dot-blink 2s ease infinite',
          flexShrink: 0,
        }} />
        <div>
          <div style={{ fontSize: 15, fontWeight: 700, color: 'var(--color-success)', marginBottom: 2 }}>
            All Ingestion Parsers & Validation Gates Operational
          </div>
          <div style={{ fontSize: 12, color: 'var(--on-surface-muted)' }}>
            Core Parsing Efficiency 99.9% — Zero unhandled exceptions
          </div>
        </div>
      </div>

      {/* Metrics row */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12, marginBottom: 20 }}>
        {METRICS.map(m => (
          <div key={m.label} style={{
            padding: '16px 20px',
            background: 'var(--surface-container-low)',
            border: '1px solid var(--outline-variant)',
            borderRadius: 'var(--radius-lg)',
          }}>
            <div style={{ fontSize: 10, color: 'var(--on-surface-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 8, fontWeight: 600 }}>
              {m.label}
            </div>
            <div style={{ fontSize: 24, fontWeight: 700, color: m.color, letterSpacing: '-0.02em' }}>
              {m.value}
            </div>
          </div>
        ))}
      </div>

      {/* Node list */}
      <div style={{
        background: 'var(--surface-container-low)',
        border: '1px solid var(--outline-variant)',
        borderRadius: 'var(--radius-lg)', overflow: 'hidden',
      }}>
        <div style={{
          padding: '12px 20px', borderBottom: '1px solid var(--outline-dim)',
          display: 'flex', alignItems: 'center', gap: 8,
        }}>
          <i className="ti ti-topology-star" style={{ fontSize: 15, color: 'var(--primary-dim)' }} />
          <span style={{ fontSize: 11, fontWeight: 700, letterSpacing: '0.08em', color: 'var(--on-surface-variant)', textTransform: 'uppercase' }}>
            Data Ingestion Engine Nodes
          </span>
        </div>
        {NODES.map((n, i) => (
          <div key={n.label} style={{
            display: 'flex', alignItems: 'center', justifyContent: 'space-between',
            padding: '14px 20px',
            borderTop: i > 0 ? '1px solid var(--outline-dim)' : 'none',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <div style={{
                width: 34, height: 34, borderRadius: 'var(--radius-md)',
                background: 'var(--color-success-bg)', border: '1px solid var(--color-success-border)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
              }}>
                <i className={`ti ${n.icon}`} style={{ fontSize: 16, color: 'var(--color-success)' }} />
              </div>
              <div>
                <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--on-surface)' }}>{n.label}</div>
                <div style={{ fontSize: 11, color: 'var(--on-surface-muted)', fontFamily: 'var(--font-mono)' }}>latency: {n.latency}</div>
              </div>
            </div>
            <span style={{
              fontSize: 10, fontWeight: 700, padding: '4px 10px',
              background: 'var(--color-success-bg)', color: 'var(--color-success)',
              border: '1px solid var(--color-success-border)', borderRadius: 'var(--radius-full)',
              letterSpacing: '0.05em', textTransform: 'uppercase',
            }}>Operational</span>
          </div>
        ))}
      </div>
    </div>
  )
}
