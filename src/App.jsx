import { useEffect, useRef, useState, useCallback } from 'react'
import { TEST_SAFE_FIXTURES, DEMO_FIXTURES, DEMO_EMAILS, getInitialRecords } from './data/fixtures.js'
import { normalizeRecord, calculateDashboardStats } from './utils/schema.js'
import { Dashboard }            from './pages/Dashboard.jsx'
import { Logs }                 from './pages/Logs.jsx'
import { Health }               from './pages/Health.jsx'
import { DemoCta }              from './components/DemoCta.jsx'
import { ModeControlToolbar }   from './components/ModeControlToolbar.jsx'
import { useReplayFeed }        from './hooks/useReplayFeed.js'

const NAV = [
  { id: 'dashboard', label: 'Dashboard',          icon: 'ti-layout-dashboard' },
  { id: 'logs',      label: 'Audit Log',          icon: 'ti-file-description' },
  { id: 'health',    label: 'System Diagnostics', icon: 'ti-activity-heartbeat' },
]

// ── Urgency Ticker ──────────────────────────────────────────────────────────
function UrgencyTicker() {
  const now         = new Date()
  const dayOfMonth  = now.getDate()
  const daysInMonth = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate()
  const mtdBase     = Math.round((1_800_000_000 / 12) * (dayOfMonth / daysInMonth))

  const [amount, setAmount] = useState(mtdBase)

  useEffect(() => {
    const timer = setInterval(() => {
      setAmount(prev => prev + Math.floor(Math.random() * 2600 + 1200))
    }, 3000)
    return () => clearInterval(timer)
  }, [])

  const formatted = new Intl.NumberFormat('en-US', {
    style: 'currency', currency: 'USD', maximumFractionDigits: 0,
  }).format(amount)

  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 6,
      padding: '4px 12px',
      background: 'rgba(251,191,36,0.06)',
      border: '1px solid rgba(251,191,36,0.15)',
      borderRadius: 'var(--radius-full)',
    }}>
      <i className="ti ti-alert-triangle" style={{ fontSize: 11, color: 'var(--color-warning)', flexShrink: 0 }} />
      <span style={{ fontSize: 10, color: 'var(--on-surface-muted)', letterSpacing: '0.04em', textTransform: 'uppercase', fontWeight: 500, whiteSpace: 'nowrap' }}>
        US shippers paid&nbsp;
        <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--color-warning)', fontWeight: 700 }}>
          {formatted}
        </span>
        &nbsp;in avoidable demurrage this month
      </span>
    </div>
  )
}

// ── Prospect Name Badge ─────────────────────────────────────────────────────
function ProspectBadge({ clientName, onChange }) {
  const [editing, setEditing] = useState(false)
  const inputRef = useRef(null)

  const handleClick = () => {
    setEditing(true)
    setTimeout(() => inputRef.current?.focus(), 10)
  }

  const handleBlur = () => setEditing(false)

  if (editing) {
    return (
      <input
        ref={inputRef}
        type="text"
        value={clientName}
        onChange={e => onChange(e.target.value)}
        onBlur={handleBlur}
        placeholder="Type prospect name…"
        style={{
          fontSize: 11, fontWeight: 600,
          background: 'rgba(0,245,255,0.06)',
          border: '1px solid var(--primary-dim)',
          borderRadius: 'var(--radius-full)',
          padding: '3px 12px', color: 'var(--primary)',
          outline: 'none', minWidth: 160, maxWidth: 220,
          letterSpacing: '0.02em',
        }}
      />
    )
  }

  if (clientName) {
    return (
      <button
        onClick={handleClick}
        title="Click to edit prospect name"
        style={{
          display: 'flex', alignItems: 'center', gap: 6,
          fontSize: 11, fontWeight: 700, letterSpacing: '0.04em',
          padding: '3px 12px', borderRadius: 'var(--radius-full)',
          background: 'rgba(251,191,36,0.10)', color: 'var(--color-warning)',
          border: '1px solid rgba(251,191,36,0.25)',
          cursor: 'pointer', textTransform: 'uppercase',
          transition: 'background 0.15s',
        }}
      >
        <span style={{
          width: 6, height: 6, borderRadius: '50%',
          background: 'var(--color-warning)',
          animation: 'dot-blink 2s ease infinite',
          display: 'inline-block',
        }} />
        Prospect: {clientName}
        <i className="ti ti-edit" style={{ fontSize: 10, opacity: 0.7 }} />
      </button>
    )
  }

  return (
    <button
      onClick={handleClick}
      title="Personalize this demo"
      style={{
        display: 'flex', alignItems: 'center', gap: 5,
        fontSize: 11, color: 'var(--on-surface-muted)',
        background: 'transparent', border: '1px dashed var(--outline-variant)',
        borderRadius: 'var(--radius-full)', padding: '3px 12px',
        cursor: 'pointer', letterSpacing: '0.02em',
      }}
    >
      <i className="ti ti-user-plus" style={{ fontSize: 11 }} />
      Enter prospect name
    </button>
  )
}

// ── Root App ────────────────────────────────────────────────────────────────
export default function App() {
  const [page, setPage]               = useState('dashboard')
  const [mode, setMode]               = useState('test') // 'test' | 'demo'
  const [records, setRecords]         = useState([])
  const [clientName, setClientName]   = useState('')
  const [pipelineEmails, setPipelineEmails] = useState([])
  const [isReplaying, setIsReplaying] = useState(false)

  // Initialize mode from URL params or default to test-safe mode
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const urlMode = params.get('mode') === 'demo' ? 'demo' : 'test'
    setMode(urlMode)
    setRecords(getInitialRecords(urlMode))
    if (urlMode === 'demo') {
      setPipelineEmails(DEMO_EMAILS)
    }
  }, [])

  // Auto-replay feed hook
  const { currentStream } = useReplayFeed(isReplaying)

  // When auto-replay streams a record, add it to state
  useEffect(() => {
    if (isReplaying && currentStream) {
      const normalized = normalizeRecord(currentStream)
      setRecords(prev => [normalized, ...prev])
    }
  }, [isReplaying, currentStream])

  // Derive dashboard statistics dynamically
  const stats = calculateDashboardStats(records)

  const handleIngest = useCallback((rawRec) => {
    const normalized = normalizeRecord(rawRec)
    setRecords(prev => [normalized, ...prev.filter(r => r.id !== normalized.id)])
  }, [])

  const handleResolve = useCallback((id) => {
    setRecords(prev => prev.map(r => {
      if (r.id === id) {
        return normalizeRecord({
          ...r,
          status: 'clean',
          accuracy: 100,
          failures: [],
        })
      }
      return r
    }))
  }, [])

  const handleDismiss = useCallback((id) => {
    setRecords(prev => prev.filter(r => r.id !== id))
  }, [])

  const handleSwitchMode = (newMode) => {
    setMode(newMode)
    setRecords(getInitialRecords(newMode))
    setPipelineEmails(newMode === 'demo' ? DEMO_EMAILS : [])
    
    // Update URL query without page reload
    const url = new URL(window.location.href)
    url.searchParams.set('mode', newMode)
    window.history.replaceState({}, '', url)
  }

  const handleResetSession = () => {
    localStorage.removeItem('ddz_usage_count')
    setRecords(getInitialRecords(mode))
    setPipelineEmails(mode === 'demo' ? DEMO_EMAILS : [])
    setIsReplaying(false)
  }

  return (
    <div style={{
      display: 'flex', flexDirection: 'column',
      height: '100vh', overflow: 'hidden',
      background: 'var(--surface)',
      fontFamily: 'var(--font-sans)',
    }}>
      {/* ── Mode Control Toolbar ── */}
      <ModeControlToolbar
        mode={mode}
        onSwitchMode={handleSwitchMode}
        onResetSession={handleResetSession}
        isReplaying={isReplaying}
        onToggleReplay={() => setIsReplaying(!isReplaying)}
        recordCount={records.length}
      />

      {/* ── Top Header ── */}
      <header style={{
        flexShrink: 0,
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        padding: '0 16px',
        background: 'var(--surface-container-low)',
        borderBottom: '1px solid var(--outline-dim)',
        gap: 12, flexWrap: 'wrap',
        minHeight: 52,
      }}>
        {/* Logo */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexShrink: 0 }}>
          <i className="ti ti-anchor" style={{ fontSize: 18, color: 'var(--primary)' }} />
          <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--on-surface)', letterSpacing: '-0.01em' }}>
            pyTan
          </span>
          <span style={{ fontSize: 12, color: 'var(--on-surface-muted)', fontWeight: 400 }}>
            / Demurrage Shield
          </span>
        </div>

        {/* Urgency Ticker */}
        <div style={{ flex: 1, display: 'flex', justifyContent: 'center', minWidth: 0, overflow: 'hidden' }}>
          <UrgencyTicker />
        </div>

        {/* Right — Prospect Badge */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
          <ProspectBadge clientName={clientName} onChange={setClientName} />
        </div>
      </header>

      {/* ── Main Content ── */}
      <main style={{ flex: 1, overflow: 'hidden', position: 'relative' }}>
        {page === 'dashboard' && (
          <Dashboard
            records={records}
            stats={stats}
            clientName={clientName}
            onIngest={handleIngest}
            onResolve={handleResolve}
            onDismiss={handleDismiss}
            pipelineEmails={pipelineEmails}
            mode={mode}
          />
        )}
        {page === 'logs'   && <Logs records={records} />}
        {page === 'health' && <Health records={records} mode={mode} />}
      </main>

      {/* ── Bottom Navigation ── */}
      <nav style={{
        height: 60, flexShrink: 0,
        display: 'flex', alignItems: 'stretch',
        background: 'var(--surface-container-low)',
        borderTop: '1px solid var(--outline-dim)',
      }}>
        {NAV.map(tab => {
          const active = page === tab.id
          return (
            <button
              key={tab.id}
              onClick={() => setPage(tab.id)}
              style={{
                flex: 1, display: 'flex', flexDirection: 'column',
                alignItems: 'center', justifyContent: 'center', gap: 4,
                background: 'transparent', border: 'none',
                cursor: 'pointer', position: 'relative',
                transition: 'background 0.15s',
                borderTop: active ? '2px solid var(--primary)' : '2px solid transparent',
              }}
              onMouseEnter={e => { if (!active) e.currentTarget.style.background = 'var(--surface-container)' }}
              onMouseLeave={e => { if (!active) e.currentTarget.style.background = 'transparent' }}
            >
              <i className={`ti ${tab.icon}`} style={{
                fontSize: 20,
                color: active ? 'var(--primary)' : 'var(--on-surface-muted)',
                transition: 'color 0.15s',
              }} />
              <span style={{
                fontSize: 10, fontWeight: active ? 600 : 400,
                color: active ? 'var(--primary)' : 'var(--on-surface-muted)',
                letterSpacing: '0.02em', transition: 'color 0.15s',
              }}>
                {tab.label}
              </span>
            </button>
          )
        })}
      </nav>

      {/* Sales CTA Modal */}
      <DemoCta />
    </div>
  )
}
