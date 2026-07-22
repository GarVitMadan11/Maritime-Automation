import { useState } from 'react'
import { KpiHero }            from '../components/KpiHero.jsx'
import { RoiCalculator }      from '../components/RoiCalculator.jsx'
import { LiveFeed }           from '../components/LiveFeed.jsx'
import { PipelineTerminal }   from '../components/PipelineTerminal.jsx'
import { ExceptionGate }      from '../components/ExceptionGate.jsx'
import { RecordDetail }       from '../components/RecordDetail.jsx'
import { DocumentDropZone }   from '../components/DocumentDropZone.jsx'
import { GuidedDemoTour }     from '../components/GuidedDemoTour.jsx'
import { normalizeRecord }    from '../utils/schema.js'

export function Dashboard({ records, stats, clientName, onIngest, onResolve, onDismiss, pipelineEmails }) {
  const [selected, setSelected] = useState(null)
  const [filter,   setFilter]   = useState('all')
  const [search,   setSearch]   = useState('')

  const exceptions = records.filter(r => r.status === 'exception')

  const handleIngest = (rec) => {
    const normalized = normalizeRecord(rec)
    onIngest(normalized)
    setSelected(normalized)
  }

  const handleTestScenario = (scenario) => {
    let testRaw
    if (scenario === 'clean') {
      testRaw = {
        id: `MDP-TEST-${Date.now().toString().slice(-6)}`,
        ts: new Date().toISOString(),
        vessel: 'MSC MAYA',
        container: 'MSCU1234566',
        pod: 'New York (USNYC)',
        deadline: new Date(Date.now() + 86400000 * 5).toISOString().split('T')[0],
        carrier: 'MSC',
      }
    } else if (scenario === 'urgent') {
      testRaw = {
        id: `MDP-TEST-${Date.now().toString().slice(-6)}`,
        ts: new Date().toISOString(),
        vessel: 'MAERSK ELBA',
        container: 'MAEU9871234',
        pod: 'Savannah (USSAV)',
        deadline: new Date(Date.now() + 86400000 * 2).toISOString().split('T')[0],
        carrier: 'MAERSK',
      }
    } else {
      testRaw = {
        id: `MDP-TEST-${Date.now().toString().slice(-6)}`,
        ts: new Date().toISOString(),
        vessel: 'EVER EXCEL',
        container: 'BADID999',
        pod: 'Baltimore (USBAL)',
        deadline: null,
        carrier: 'EVERGREEN',
        failures: [
          "container_id: 'BADID999' fails ISO 6346 checksum validation",
          "free_time_deadline: missing — CRITICAL: demurrage penalty exposure unknown"
        ]
      }
    }
    handleIngest(testRaw)
  }

  return (
    <div style={{ display: 'flex', height: '100%', overflow: 'hidden' }}>
      {/* Main scrollable column */}
      <div style={{ flex: 1, minWidth: 0, overflowY: 'auto', padding: 24, display: 'flex', flexDirection: 'column', gap: 24 }}>

        {/* 1. Layman Product Guide & Quick Test Banner */}
        <GuidedDemoTour onTestScenario={handleTestScenario} />

        {/* 2. KPI Hero */}
        <KpiHero stats={stats} clientName={clientName} />

        {/* 3. Interactive ROI Calculator */}
        <RoiCalculator />

        {/* 4. Live Feed + Right sidebar (Drop Zone + Terminal) */}
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 340px', gap: 24, alignItems: 'start' }}>
          <div style={{ minHeight: 400, display: 'flex', flexDirection: 'column' }}>
            <LiveFeed
              records={records}
              selected={selected}
              onSelect={setSelected}
              filter={filter}
              onFilterChange={setFilter}
              search={search}
              onSearchChange={setSearch}
              isReplaying={false}
            />
          </div>

          {/* Right column: Document Drop Zone + Pipeline Terminal stacked */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <DocumentDropZone onIngest={handleIngest} />
            <div style={{ height: 380, display: 'flex', flexDirection: 'column' }}>
              <PipelineTerminal onIngest={handleIngest} demoEmails={pipelineEmails} />
            </div>
          </div>
        </div>

        {/* 5. Exception Gate */}
        <ExceptionGate exceptions={exceptions} onResolve={onResolve} onDismiss={onDismiss} />

        {/* Bottom padding */}
        <div style={{ height: 8 }} />
      </div>

      {/* Sliding detail panel */}
      <div style={{
        width: selected ? 340 : 0,
        overflow: 'hidden',
        borderLeft: selected ? '1px solid var(--outline-dim)' : 'none',
        background: 'var(--surface-container-low)',
        transition: 'width 0.25s cubic-bezier(0.4, 0, 0.2, 1)',
        flexShrink: 0,
      }}>
        <div style={{ width: 340, height: '100%' }}>
          <RecordDetail
            record={selected}
            onClose={() => setSelected(null)}
            onResolve={onResolve}
            onDismiss={onDismiss}
          />
        </div>
      </div>
    </div>
  )
}
