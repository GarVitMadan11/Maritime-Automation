import { AnomalousMatterHero } from '../components/ui/anomalous-matter-hero.jsx'
import { GuidedDemoTour }     from '../components/GuidedDemoTour.jsx'
import { RoiCalculator }      from '../components/RoiCalculator.jsx'

export function LandingPage({ onLaunchDashboard, onSwitchMode, mode, onTestScenario }) {
  return (
    <div style={{
      height: '100%',
      overflowY: 'auto',
      background: 'var(--surface-lowest)',
      color: 'var(--on-surface)',
      display: 'flex',
      flexDirection: 'column',
    }}>
      {/* Container */}
      <div style={{ maxWidth: 1240, margin: '0 auto', width: '100%', padding: '24px 20px', display: 'flex', flexDirection: 'column', gap: 32 }}>

        {/* 1. 3D WebGL Three.js Shader Hero */}
        <AnomalousMatterHero
          title="AUTONOMOUS MARITIME LOGISTICS INTELLIGENCE"
          subtitle="Prevent $500/Day Port Demurrage Penalties Automatically"
          description="pyTan automatically intercepts ocean carrier notices, verifies container ISO 6346 checksums, calculates exact Last Free Days, and flags discrepancies before penalty clocks start."
          onExploreClick={onLaunchDashboard}
        />

        {/* 2. Platform Executive Overview & 1-Click Simulation Scenarios */}
        {onTestScenario && <GuidedDemoTour onTestScenario={onTestScenario} />}

        {/* 3. Direct Action Navigation Bar Banner */}
        <div style={{
          display: 'flex',
          alignItems: 'center',
          justify: 'space-between',
          padding: '20px 28px',
          background: 'linear-gradient(135deg, rgba(0, 245, 255, 0.08) 0%, rgba(13, 21, 21, 0.95) 100%)',
          border: '1px solid rgba(0, 245, 255, 0.3)',
          borderRadius: 'var(--radius-lg)',
          gap: 20,
          flexWrap: 'wrap',
          boxShadow: '0 8px 32px rgba(0, 0, 0, 0.4)'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <div style={{
              width: 48, height: 48, borderRadius: 'var(--radius-md)',
              background: 'var(--primary-glow)', border: '1px solid rgba(0, 245, 255, 0.4)',
              display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0
            }}>
              <i className="ti ti-layout-dashboard" style={{ fontSize: 24, color: 'var(--primary)' }} />
            </div>
            <div>
              <h3 style={{ fontSize: 16, fontWeight: 700, color: '#FFFFFF', margin: 0 }}>
                Ready to Test the Live Operational Tool?
              </h3>
              <p style={{ fontSize: 12, color: 'var(--on-surface-variant)', margin: '3px 0 0' }}>
                Access document drop zone, live freight feed, ISO 6346 validator, and exception gate.
              </p>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <button
              onClick={() => onSwitchMode(mode === 'demo' ? 'test' : 'demo')}
              style={{
                fontSize: 12, fontWeight: 600, padding: '10px 16px',
                borderRadius: 'var(--radius-md)', background: 'var(--surface-container-high)',
                color: 'var(--on-surface)', border: '1px solid var(--outline-dim)',
                cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 6
              }}
            >
              <i className={`ti ti-${mode === 'demo' ? 'flask' : 'presentation'}`} style={{ color: 'var(--primary-container)' }} />
              {mode === 'demo' ? 'Switch to Test Baseline' : 'Load Demo Fixtures'}
            </button>

            <button
              onClick={onLaunchDashboard}
              style={{
                fontSize: 13, fontWeight: 700, padding: '12px 24px',
                borderRadius: 'var(--radius-md)', background: 'var(--primary)',
                color: 'var(--on-primary)', border: 'none', cursor: 'pointer',
                letterSpacing: '0.03em', textTransform: 'uppercase',
                boxShadow: '0 0 20px var(--primary-glow-md)',
                display: 'flex', alignItems: 'center', gap: 8,
                transition: 'transform 0.15s'
              }}
              onMouseEnter={e => e.currentTarget.style.transform = 'translateY(-2px)'}
              onMouseLeave={e => e.currentTarget.style.transform = 'translateY(0)'}
            >
              <i className="ti ti-rocket" style={{ fontSize: 16 }} />
              Launch Operational Dashboard &amp; Tool →
            </button>
          </div>
        </div>

        {/* 4. Core Platform Value Pillars Grid */}
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
          gap: 20
        }}>
          {/* Feature 1 */}
          <div style={{
            padding: 24, borderRadius: 'var(--radius-lg)',
            background: 'var(--surface-container-low)', border: '1px solid var(--outline-dim)',
            display: 'flex', flexDirection: 'column', gap: 12
          }}>
            <div style={{ width: 36, height: 36, borderRadius: 'var(--radius-md)', background: 'rgba(0,245,255,0.1)', color: 'var(--primary)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <i className="ti ti-file-search" style={{ fontSize: 20 }} />
            </div>
            <h4 style={{ fontSize: 15, fontWeight: 700, color: 'var(--on-surface)', margin: 0 }}>
              Automated Document Parser
            </h4>
            <p style={{ fontSize: 13, color: 'var(--on-surface-variant)', lineHeight: 1.5, margin: 0 }}>
              Drag &amp; drop PDF arrival notices, EML email bodies, and TXT logs. Extracts container IDs, vessel names, and free time deadlines instantly.
            </p>
          </div>

          {/* Feature 2 */}
          <div style={{
            padding: 24, borderRadius: 'var(--radius-lg)',
            background: 'var(--surface-container-low)', border: '1px solid var(--outline-dim)',
            display: 'flex', flexDirection: 'column', gap: 12
          }}>
            <div style={{ width: 36, height: 36, borderRadius: 'var(--radius-md)', background: 'rgba(74,222,128,0.1)', color: '#4ADE80', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <i className="ti ti-checkup-list" style={{ fontSize: 20 }} />
            </div>
            <h4 style={{ fontSize: 15, fontWeight: 700, color: 'var(--on-surface)', margin: 0 }}>
              ISO 6346 Checksum Validator
            </h4>
            <p style={{ fontSize: 13, color: 'var(--on-surface-variant)', lineHeight: 1.5, margin: 0 }}>
              Mathematically audits container IDs (e.g. MSCU1234566) against ISO specifications to catch typos and malformed codes before terminal dispatch.
            </p>
          </div>

          {/* Feature 3 */}
          <div style={{
            padding: 24, borderRadius: 'var(--radius-lg)',
            background: 'var(--surface-container-low)', border: '1px solid var(--outline-dim)',
            display: 'flex', flexDirection: 'column', gap: 12
          }}>
            <div style={{ width: 36, height: 36, borderRadius: 'var(--radius-md)', background: 'rgba(251,191,36,0.1)', color: '#FBBF24', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <i className="ti ti-clock-play" style={{ fontSize: 20 }} />
            </div>
            <h4 style={{ fontSize: 15, fontWeight: 700, color: 'var(--on-surface)', margin: 0 }}>
              Last Free Day Countdown
            </h4>
            <p style={{ fontSize: 13, color: 'var(--on-surface-variant)', lineHeight: 1.5, margin: 0 }}>
              Real-time countdown indicators flag containers nearing free-time expiration (&lt;48 hours) to prioritize drayage truckers and avoid port storage fees.
            </p>
          </div>

          {/* Feature 4 */}
          <div style={{
            padding: 24, borderRadius: 'var(--radius-lg)',
            background: 'var(--surface-container-low)', border: '1px solid var(--outline-dim)',
            display: 'flex', flexDirection: 'column', gap: 12
          }}>
            <div style={{ width: 36, height: 36, borderRadius: 'var(--radius-md)', background: 'rgba(167,139,250,0.1)', color: '#A78BFA', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <i className="ti ti-shield-half" style={{ fontSize: 20 }} />
            </div>
            <h4 style={{ fontSize: 15, fontWeight: 700, color: 'var(--on-surface)', margin: 0 }}>
              Compliance Exception Gate
            </h4>
            <p style={{ fontSize: 13, color: 'var(--on-surface-variant)', lineHeight: 1.5, margin: 0 }}>
              Automatically intercepts unverified or missing free-time documents and routes them to human compliance teams for 1-click resolution.
            </p>
          </div>
        </div>

        {/* 5. ROI Financial Savings Calculator */}
        <RoiCalculator />

        {/* 6. Bottom Launch CTA Card */}
        <div style={{
          textAlign: 'center',
          padding: '40px 24px',
          background: 'var(--surface-container-low)',
          border: '1px solid var(--outline-dim)',
          borderRadius: 'var(--radius-lg)',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          gap: 16
        }}>
          <h3 style={{ fontSize: 22, fontWeight: 800, color: '#FFFFFF', margin: 0 }}>
            Start Eliminating Demurrage Penalties Today
          </h3>
          <p style={{ fontSize: 14, color: 'var(--on-surface-variant)', maxWidth: 540, margin: 0, lineHeight: 1.6 }}>
            Experience pyTan Demurrage Shield live in action with preloaded carrier notices or test your own custom documents in our isolated test-safe environment.
          </p>

          <button
            onClick={onLaunchDashboard}
            style={{
              fontSize: 14, fontWeight: 700, padding: '14px 32px',
              borderRadius: 'var(--radius-full)', background: 'var(--primary)',
              color: 'var(--on-primary)', border: 'none', cursor: 'pointer',
              letterSpacing: '0.04em', textTransform: 'uppercase',
              boxShadow: '0 0 24px var(--primary-glow-md)',
              display: 'flex', alignItems: 'center', gap: 10,
              marginTop: 8,
              transition: 'transform 0.15s'
            }}
            onMouseEnter={e => e.currentTarget.style.transform = 'scale(1.03)'}
            onMouseLeave={e => e.currentTarget.style.transform = 'scale(1)'}
          >
            Open Operational Tool &amp; Live Feed →
          </button>
        </div>

      </div>
    </div>
  )
}
