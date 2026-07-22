import { useState } from 'react'

export function GuidedDemoTour({ onTestScenario }) {
  const [open, setOpen] = useState(true)

  if (!open) {
    return (
      <div style={{ flexShrink: 0 }}>
        <button
          onClick={() => setOpen(true)}
          style={{
            display: 'inline-flex', alignItems: 'center', gap: 6,
            fontSize: 11, fontWeight: 600, padding: '6px 14px',
            background: 'rgba(0, 245, 255, 0.08)', color: 'var(--primary)',
            border: '1px solid rgba(0, 245, 255, 0.3)', borderRadius: 'var(--radius-full)',
            cursor: 'pointer', transition: 'all 0.15s'
          }}
        >
          <i className="ti ti-info-circle" style={{ fontSize: 13 }} />
          Platform Executive Overview &amp; Interactive Scenarios
        </button>
      </div>
    )
  }

  return (
    <div style={{
      flexShrink: 0,
      background: 'linear-gradient(135deg, rgba(0, 245, 255, 0.06) 0%, rgba(13, 21, 21, 0.96) 100%)',
      border: '1px solid rgba(0, 245, 255, 0.28)',
      borderRadius: 'var(--radius-lg)',
      padding: '22px 26px',
      position: 'relative',
      boxShadow: '0 4px 20px rgba(0, 0, 0, 0.3)',
    }}>
      {/* Top accent border */}
      <div style={{
        position: 'absolute', top: 0, left: 0, right: 0, height: 3,
        background: 'linear-gradient(90deg, var(--primary) 0%, var(--color-warning) 50%, var(--color-exception) 100%)'
      }} />

      {/* Header & Collapse */}
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 16, marginBottom: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div style={{
            width: 40, height: 40, borderRadius: 'var(--radius-md)',
            background: 'var(--primary-glow)', border: '1px solid rgba(0, 245, 255, 0.4)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0
          }}>
            <i className="ti ti-shield-bolt" style={{ fontSize: 22, color: 'var(--primary)' }} />
          </div>
          <div>
            <h3 style={{ fontSize: 16, fontWeight: 700, color: 'var(--primary)', letterSpacing: '-0.01em', margin: 0 }}>
              Automated Port Demurrage Prevention &amp; Logistics Auditing
            </h3>
            <p style={{ fontSize: 12, color: 'var(--on-surface-variant)', margin: '3px 0 0' }}>
              Real-time carrier document intake, ISO 6346 validation, and Last Free Day tracking platform
            </p>
          </div>
        </div>

        <button
          onClick={() => setOpen(false)}
          title="Minimize overview"
          style={{
            background: 'var(--surface-container)', border: '1px solid var(--outline-dim)',
            color: 'var(--on-surface-muted)', cursor: 'pointer', padding: '4px 10px',
            borderRadius: 'var(--radius-sm)', fontSize: 11, display: 'flex', alignItems: 'center', gap: 4
          }}
        >
          <i className="ti ti-chevron-up" style={{ fontSize: 13 }} /> Minimize
        </button>
      </div>

      {/* Domain Context & System Capabilities */}
      <div style={{
        display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 16,
        padding: '16px 18px', background: 'rgba(8, 16, 16, 0.75)',
        borderRadius: 'var(--radius-md)', border: '1px solid var(--outline-dim)',
        marginBottom: 18
      }}>
        {/* Financial Exposure */}
        <div>
          <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--color-error)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 6, display: 'flex', alignItems: 'center', gap: 6 }}>
            <i className="ti ti-alert-triangle" style={{ fontSize: 14 }} /> Industry Context: Avoidable Demurrage Penalties
          </div>
          <p style={{ fontSize: 12, color: 'var(--on-surface-variant)', lineHeight: 1.55, margin: 0 }}>
            US East Coast ports charge importers <strong>$150–$500 per day</strong> per container once carrier free time expires. Human processing bottlenecks and overlooked email arrival notices lead to millions in unrecoverable operational penalties annually.
          </p>
        </div>

        {/* System Capability */}
        <div>
          <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--color-success)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 6, display: 'flex', alignItems: 'center', gap: 6 }}>
            <i className="ti ti-circle-check" style={{ fontSize: 14 }} /> Platform Protection Mechanism
          </div>
          <p style={{ fontSize: 12, color: 'var(--on-surface-variant)', lineHeight: 1.55, margin: 0 }}>
            pyTan automatically intercepts ocean carrier notices (MSC, Maersk, CMA CGM), validates container ISO compliance, calculates exact Last Free Day deadlines, and routes document discrepancies to human compliance desks before penalty clocks start.
          </p>
        </div>
      </div>

      {/* Interactive Simulation Scenarios */}
      <div>
        <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--on-surface)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 12, display: 'flex', alignItems: 'center', gap: 6 }}>
          <i className="ti ti-player-play" style={{ color: 'var(--primary)', fontSize: 14 }} />
          Execute Live Ingestion Simulations:
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 12 }}>
          {/* Scenario 1 */}
          <button
            onClick={() => onTestScenario('clean')}
            style={{
              padding: '12px 16px', borderRadius: 'var(--radius-md)',
              background: 'var(--surface-container)', border: '1px solid var(--color-success-border)',
              textAlign: 'left', cursor: 'pointer', transition: 'all 0.15s'
            }}
            onMouseEnter={e => e.currentTarget.style.background = 'rgba(74, 222, 128, 0.12)'}
            onMouseLeave={e => e.currentTarget.style.background = 'var(--surface-container)'}
          >
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--color-success)', marginBottom: 4, display: 'flex', alignItems: 'center', gap: 6 }}>
              <i className="ti ti-shield-check" style={{ fontSize: 15 }} /> Standard Notice Intake
            </div>
            <div style={{ fontSize: 11, color: 'var(--on-surface-muted)', lineHeight: 1.45 }}>
              Simulates clean arrival notice processing. Automatically validates ISO 6346 compliance and logs $1,450 in prevented demurrage.
            </div>
          </button>

          {/* Scenario 2 */}
          <button
            onClick={() => onTestScenario('urgent')}
            style={{
              padding: '12px 16px', borderRadius: 'var(--radius-md)',
              background: 'var(--surface-container)', border: '1px solid var(--color-warning-border)',
              textAlign: 'left', cursor: 'pointer', transition: 'all 0.15s'
            }}
            onMouseEnter={e => e.currentTarget.style.background = 'rgba(251, 191, 36, 0.12)'}
            onMouseLeave={e => e.currentTarget.style.background = 'var(--surface-container)'}
          >
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--color-warning)', marginBottom: 4, display: 'flex', alignItems: 'center', gap: 6 }}>
              <i className="ti ti-flame" style={{ fontSize: 15 }} /> Impending Expiry Alert
            </div>
            <div style={{ fontSize: 11, color: 'var(--on-surface-muted)', lineHeight: 1.45 }}>
              Simulates a notice with 48-hour free-time window remaining. Flags high-priority dispatch alert for immediate drayage pickup.
            </div>
          </button>

          {/* Scenario 3 */}
          <button
            onClick={() => onTestScenario('exception')}
            style={{
              padding: '12px 16px', borderRadius: 'var(--radius-md)',
              background: 'var(--surface-container)', border: '1px solid var(--color-exception-border)',
              textAlign: 'left', cursor: 'pointer', transition: 'all 0.15s'
            }}
            onMouseEnter={e => e.currentTarget.style.background = 'rgba(167, 139, 250, 0.12)'}
            onMouseLeave={e => e.currentTarget.style.background = 'var(--surface-container)'}
          >
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--color-exception)', marginBottom: 4, display: 'flex', alignItems: 'center', gap: 6 }}>
              <i className="ti ti-alert-triangle" style={{ fontSize: 15 }} /> Audit Discrepancy Gate
            </div>
            <div style={{ fontSize: 11, color: 'var(--on-surface-muted)', lineHeight: 1.45 }}>
              Simulates notice with malformed container ID and missing LFD. Routes to Exception Desk for manual compliance triage.
            </div>
          </button>
        </div>
      </div>
    </div>
  )
}
