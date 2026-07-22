import { useState } from 'react'

export function ModeControlToolbar({ 
  mode, 
  onSwitchMode, 
  onResetSession, 
  isReplaying,
  onToggleReplay,
  recordCount
}) {
  const [collapsed, setCollapsed] = useState(false)

  return (
    <div style={{
      position: 'sticky',
      top: 0,
      zIndex: 900,
      background: 'rgba(13, 21, 21, 0.94)',
      backdropFilter: 'blur(12px)',
      borderBottom: '1px solid var(--outline-variant)',
      padding: collapsed ? '6px 16px' : '10px 24px',
      transition: 'all 0.2s cubic-bezier(0.4, 0, 0.2, 1)',
    }}>
      <div style={{
        maxWidth: 1400,
        margin: '0 auto',
        display: 'flex',
        alignItems: 'center',
        justify: 'space-between',
        gap: 16,
        flexWrap: 'wrap'
      }}>
        {/* Left: Mode Title & Active Pill */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ 
              fontSize: 11, 
              fontWeight: 700, 
              letterSpacing: '0.08em', 
              textTransform: 'uppercase',
              color: 'var(--on-surface-muted)' 
            }}>
              System Environment:
            </span>
            <span style={{
              fontSize: 11,
              fontWeight: 700,
              padding: '3px 10px',
              borderRadius: 'var(--radius-full)',
              letterSpacing: '0.05em',
              textTransform: 'uppercase',
              background: mode === 'demo' ? 'rgba(0, 245, 255, 0.12)' : 'rgba(251, 191, 36, 0.12)',
              color: mode === 'demo' ? 'var(--primary-container)' : 'var(--color-warning)',
              border: `1px solid ${mode === 'demo' ? 'rgba(0, 245, 255, 0.3)' : 'rgba(251, 191, 36, 0.3)'}`,
              display: 'flex',
              alignItems: 'center',
              gap: 6
            }}>
              <i className={`ti ti-${mode === 'demo' ? 'presentation' : 'flask'}`} style={{ fontSize: 13 }} />
              {mode === 'demo' ? 'Executive Presentation' : 'Test-Safe Baseline'}
            </span>

            {isReplaying && (
              <span style={{
                fontSize: 10,
                fontWeight: 700,
                padding: '2px 8px',
                borderRadius: 'var(--radius-full)',
                background: 'rgba(74, 222, 128, 0.15)',
                color: '#4ADE80',
                border: '1px solid rgba(74, 222, 128, 0.3)',
                display: 'flex',
                alignItems: 'center',
                gap: 4
              }}>
                <span style={{
                  width: 6, height: 6, borderRadius: '50%', background: '#4ADE80',
                  boxShadow: '0 0 8px #4ADE80'
                }} />
                SIMULATION ACTIVE
              </span>
            )}
          </div>

          <span style={{ fontSize: 11, color: 'var(--on-surface-muted)', fontFamily: 'var(--font-mono)' }}>
            [{recordCount} record{recordCount === 1 ? '' : 's'} active]
          </span>
        </div>

        {/* Right: Actions */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {/* Switch Mode Button */}
          <button
            onClick={() => onSwitchMode(mode === 'demo' ? 'test' : 'demo')}
            title={mode === 'demo' ? 'Switch to empty baseline for clean manual testing' : 'Switch to preloaded executive demo dataset'}
            style={{
              fontSize: 11,
              fontWeight: 600,
              padding: '5px 12px',
              borderRadius: 'var(--radius-sm)',
              background: 'var(--surface-container-high)',
              color: 'var(--on-surface)',
              border: '1px solid var(--outline-dim)',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              transition: 'all 0.15s'
            }}
          >
            <i className={`ti ti-${mode === 'demo' ? 'flask' : 'presentation'}`} style={{ color: 'var(--primary-container)' }} />
            {mode === 'demo' ? 'Switch to Baseline Environment' : 'Load Executive Demo Dataset'}
          </button>

          {/* Toggle Replay */}
          <button
            onClick={onToggleReplay}
            style={{
              fontSize: 11,
              fontWeight: 600,
              padding: '5px 12px',
              borderRadius: 'var(--radius-sm)',
              background: isReplaying ? 'rgba(74, 222, 128, 0.12)' : 'var(--surface-container-high)',
              color: isReplaying ? '#4ADE80' : 'var(--on-surface)',
              border: `1px solid ${isReplaying ? 'rgba(74, 222, 128, 0.3)' : 'var(--outline-dim)'}`,
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: 6
            }}
          >
            <i className={`ti ti-${isReplaying ? 'player-pause' : 'player-play'}`} />
            {isReplaying ? 'Pause Event Stream' : 'Simulate Event Stream'}
          </button>

          {/* Reset Session */}
          <button
            onClick={onResetSession}
            title="Reset dataset to current environment defaults and clear local session quota"
            style={{
              fontSize: 11,
              fontWeight: 600,
              padding: '5px 12px',
              borderRadius: 'var(--radius-sm)',
              background: 'var(--surface-container-high)',
              color: 'var(--on-surface-muted)',
              border: '1px solid var(--outline-dim)',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: 6
            }}
          >
            <i className="ti ti-refresh" />
            Reset Pipeline Session
          </button>

          {/* Minimize/Collapse */}
          <button
            onClick={() => setCollapsed(!collapsed)}
            aria-label="Toggle control toolbar"
            style={{
              background: 'none',
              border: 'none',
              color: 'var(--on-surface-muted)',
              cursor: 'pointer',
              padding: 4,
              fontSize: 14
            }}
          >
            <i className={`ti ti-chevron-${collapsed ? 'down' : 'up'}`} />
          </button>
        </div>
      </div>
    </div>
  )
}
