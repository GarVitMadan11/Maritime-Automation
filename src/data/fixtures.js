/**
 * Maritime Demurrage Shield — Fixtures & Data Separation Layer
 * 
 * Separates Test-Safe baseline (empty/clean) from Demo Mode preloaded dataset.
 */

import { normalizeRecord } from '../utils/schema.js'

// ── 1. TEST-SAFE BASELINE FIXTURES (Clean slate for custom manual testing) ──
export const TEST_SAFE_FIXTURES = []

// ── 2. DEMO FIXTURES (Rich story dataset for executive presentations) ────────
export const DEMO_RAW_RECORDS = [
  {
    id: "MDP-20260722-9421",
    ts: new Date(Date.now() - 3600000 * 2).toISOString(),
    vessel: "MSC MAYA",
    container: "MSCU1234567",
    pod: "New York (USNYC)",
    deadline: new Date(Date.now() + 86400000 * 5).toISOString().split('T')[0],
    status: "clean",
    carrier: "MSC",
  },
  {
    id: "MDP-20260722-7832",
    ts: new Date(Date.now() - 3600000 * 4).toISOString(),
    vessel: "MAERSK ELBA",
    container: "MAEU9871234",
    pod: "Savannah (USSAV)",
    deadline: new Date(Date.now() + 86400000 * 3).toISOString().split('T')[0],
    status: "urgent",
    carrier: "MAERSK",
  },
  {
    id: "MDP-20260722-6610",
    ts: new Date(Date.now() - 3600000 * 6).toISOString(),
    vessel: "EVER EXCEL",
    container: "BADID999",
    pod: "Baltimore (USBAL)",
    deadline: null,
    status: "exception",
    carrier: "EVERGREEN",
    failures: [
      "container_id: 'BADID999' fails ISO 6346 pattern (expected 4 letters + 6-7 digits)",
      "free_time_deadline: missing — CRITICAL: demurrage penalty exposure unknown"
    ],
  },
  {
    id: "MDP-20260722-5501",
    ts: new Date(Date.now() - 3600000 * 8).toISOString(),
    vessel: "CMA CGM MARCO POLO",
    container: "CMAU4561237",
    pod: "Norfolk (USORF)",
    deadline: new Date(Date.now() + 86400000 * 7).toISOString().split('T')[0],
    status: "clean",
    carrier: "CMA CGM",
  },
  {
    id: "MDP-20260722-4488",
    ts: new Date(Date.now() - 3600000 * 12).toISOString(),
    vessel: "ONE HARMONY",
    container: "ONEU8882341",
    pod: "Charleston (USCHS)",
    deadline: new Date(Date.now() + 86400000 * 1).toISOString().split('T')[0],
    status: "critical",
    carrier: "ONE",
  },
]

export const DEMO_FIXTURES = DEMO_RAW_RECORDS.map(normalizeRecord)

// ── 3. DEMO CARRIER EMAIL NOTICES ───────────────────────────────────────────
export const DEMO_EMAILS = [
  {
    id: 'eml-001',
    from: 'arrival-notices@msc.com',
    subject: 'ARRIVAL NOTICE — MSC MAYA / V.2401 — B/L MSCU991204',
    body: `MEDITERRANEAN SHIPPING COMPANY
ARRIVAL NOTICE & INLAND DELIVERY ORDER

Vessel Name: MSC MAYA
Container ID: MSCU1234567
Port of Discharge: New York (USNYC)
Free Time Deadline: 2026-07-27
Last Free Day (LFD): July 27, 2026

Cargo must be picked up prior to LFD to avoid demurrage storage fees of $350/day.`,
  },
  {
    id: 'eml-002',
    from: 'import-alerts@maersk.com',
    subject: 'MAERSK LINE — LAST FREE DAY WARNING — MAEU9871234',
    body: `MAERSK LINE IMPORT NOTIFICATION

Vessel Name: MAERSK ELBA
Container ID: MAEU9871234
Port of Discharge: Savannah (USSAV)
Last Free Day (LFD): 2026-07-25

URGENT: Only 3 days remaining before demurrage fees accrue at $250/day.`,
  },
  {
    id: 'eml-003',
    from: 'ops-notice@evergreen-line.com',
    subject: 'EVERGREEN — ARRIVAL NOTICE — B/L EGLV-882190',
    body: `EVERGREEN MARINE CORP
ARRIVAL NOTICE

Vessel Name: EVER EXCEL
Container ID: BADID999
Port of Discharge: Baltimore (USBAL)
Free Time Expires: NOT SPECIFIED

WARNING: Notice received with incomplete LFD and malformed container serial.`,
  },
]

/**
 * Returns initial records for the chosen application mode.
 */
export function getInitialRecords(mode = 'test') {
  if (mode === 'demo') {
    return DEMO_FIXTURES.map(r => ({ ...r }))
  }
  return TEST_SAFE_FIXTURES.map(r => ({ ...r }))
}
