/**
 * Maritime Demurrage Shield — Unified Schema & Validation Engine
 * 
 * Provides single-source normalization for container records, ISO 6346 check digit validation,
 * dynamic deadline/urgency derivation, Customs/Freight hold status tracking, and failure reason classification.
 */

// ISO 6346 owner code character to numerical value map
const ISO_LETTER_VALUES = {
  A: 10, B: 12, C: 13, D: 14, E: 15, F: 16, G: 17, H: 18, I: 19,
  J: 20, K: 21, L: 23, M: 24, N: 25, O: 26, P: 27, Q: 28, R: 29,
  S: 30, T: 31, U: 32, V: 34, W: 35, X: 36, Y: 37, Z: 38
}

/**
 * Validates container ID format and ISO 6346 check digit.
 * Standard format: 4 letters (owner code + equipment category) + 6 serial digits + 1 check digit.
 */
export function validateIso6346(containerId) {
  if (!containerId || typeof containerId !== 'string') {
    return { valid: false, reason: 'container_id missing or empty' }
  }

  const cleanId = containerId.replace(/\s+/g, '').toUpperCase()
  if (!/^[A-Z]{4}\d{6,7}$/.test(cleanId)) {
    return { valid: false, reason: `container_id '${containerId}' fails ISO 6346 pattern (expected 4 letters + 6-7 digits)` }
  }

  if (cleanId.length === 11) {
    const chars = cleanId.slice(0, 10)
    const checkDigit = parseInt(cleanId.slice(10), 10)
    let sum = 0

    for (let i = 0; i < 10; i++) {
      const char = chars[i]
      const val = /\d/.test(char) ? parseInt(char, 10) : ISO_LETTER_VALUES[char]
      const weight = Math.pow(2, i)
      sum += val * weight
    }

    const calculatedCheck = (sum % 11) % 10
    if (calculatedCheck !== checkDigit) {
      return { 
        valid: false, 
        reason: `ISO 6346 checksum mismatch for '${cleanId}' (check digit is ${checkDigit}, calculated ${calculatedCheck})` 
      }
    }
  }

  return { valid: true, cleanId }
}

/**
 * Calculates remaining days from today until deadline date.
 */
export function calculateDaysRemaining(deadlineDateStr) {
  if (!deadlineDateStr) return null
  const deadline = new Date(deadlineDateStr)
  if (isNaN(deadline.getTime())) return null

  const now = new Date()
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const target = new Date(deadline.getFullYear(), deadline.getMonth(), deadline.getDate())

  const diffTime = target - today
  return Math.ceil(diffTime / (1000 * 60 * 60 * 24))
}

/**
 * Infers ocean carrier name from container prefix.
 */
export function guessCarrier(containerId) {
  if (!containerId) return 'UNKNOWN'
  const prefix = containerId.slice(0, 4).toUpperCase()
  const CARRIER_MAP = {
    MSCU: 'MSC',
    MAEU: 'MAERSK',
    CMAU: 'CMA CGM',
    ONEU: 'ONE',
    HLCU: 'HAPAG-LLOYD',
    ZIMU: 'ZIM',
    EGLV: 'EVERGREEN',
    COSU: 'COSCO',
    OOLU: 'OOCL',
    YMLU: 'YANG MING'
  }
  return CARRIER_MAP[prefix] || prefix
}

/**
 * Normalizes a raw container record to ensure consistent data contracts across screens.
 */
export function normalizeRecord(rawRecord) {
  const containerId = (rawRecord.container || '').trim().toUpperCase()
  const isoCheck = validateIso6346(containerId)
  
  const failures = Array.isArray(rawRecord.failures) ? [...rawRecord.failures] : []
  
  if (!containerId || containerId === 'MISSING_ID') {
    if (!failures.includes('container_id: field not found in document')) {
      failures.push('container_id: field not found in document')
    }
  } else if (!isoCheck.valid && !failures.some(f => f.includes('ISO 6346'))) {
    failures.push(isoCheck.reason)
  }

  const deadline = rawRecord.deadline || null
  if (!deadline && !failures.some(f => f.includes('free_time_deadline'))) {
    failures.push('free_time_deadline: missing — CRITICAL: demurrage penalty exposure unknown')
  }

  const daysLeft = calculateDaysRemaining(deadline)

  // Derive status
  let status = rawRecord.status
  if (failures.length > 0) {
    status = 'exception'
  } else if (daysLeft !== null) {
    if (daysLeft <= 2) status = 'critical'
    else if (daysLeft <= 4) status = 'urgent'
    else status = 'clean'
  } else {
    status = rawRecord.status || 'clean'
  }

  const containerSeed = (containerId || '123456').replace(/\D/g, '') || '987654'

  return {
    id: rawRecord.id || `MDP-${Date.now().toString().slice(-6)}`,
    ts: rawRecord.ts || new Date().toISOString(),
    vessel: rawRecord.vessel || 'UNASSIGNED VESSEL',
    container: containerId || 'MISSING_ID',
    pod: rawRecord.pod || 'New York (USNYC)',
    terminal: rawRecord.terminal || (rawRecord.pod?.includes('Savannah') ? 'Garden City Terminal' : rawRecord.pod?.includes('Baltimore') ? 'Seagirt Terminal' : 'APM Terminal (NY)'),
    mbl: rawRecord.mbl || `MBL-${(rawRecord.carrier || 'MSC').slice(0,3)}-${containerSeed.slice(-6)}`,
    hbl: rawRecord.hbl || `HBL-PYT-${containerSeed.slice(-5)}`,
    deadline: deadline,
    status: status,
    carrier: rawRecord.carrier || guessCarrier(containerId),
    daysLeft: daysLeft,
    detentionDaysLeft: rawRecord.detentionDaysLeft !== undefined ? rawRecord.detentionDaysLeft : (daysLeft !== null ? daysLeft + 3 : 7),
    customsStatus: rawRecord.customsStatus || (status === 'exception' ? 'cbp_hold' : 'cleared'),
    freightHold: rawRecord.freightHold || (status === 'exception' ? 'financial_hold' : 'released'),
    failures: failures,
    accuracy: failures.length === 0 ? 100 : Math.max(20, Math.round((1 - failures.length / 4) * 100)),
    demurrageRate: rawRecord.demurrageRate || 250,
    _sourceFile: rawRecord._sourceFile || null,
  }
}

/**
 * Calculates aggregate dashboard metrics dynamically from an array of records.
 */
export function calculateDashboardStats(records = []) {
  const total = records.length
  const cleared = records.filter(r => r.status === 'clean').length
  const exceptions = records.filter(r => r.status === 'exception').length
  const urgentCount = records.filter(r => ['urgent', 'critical'].includes(r.status)).length

  // Estimated Demurrage Saved ($1,450 saved per cleared container average)
  const totalSaved = cleared * 1450
  
  // At Risk Value (Containers with <= 3 days left or exceptions)
  const atRiskCount = records.filter(r => r.status === 'exception' || (r.daysLeft !== null && r.daysLeft <= 3)).length
  const atRiskValue = atRiskCount * 2250

  return {
    totalTracked: total,
    clearedCount: cleared,
    exceptionCount: exceptions,
    urgentCount: urgentCount,
    demurrageSaved: totalSaved,
    atRiskValue: atRiskValue,
    exceptionRate: total > 0 ? ((exceptions / total) * 100).toFixed(1) + '%' : '0%',
  }
}
