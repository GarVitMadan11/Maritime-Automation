import { validateIso6346, calculateDaysRemaining, guessCarrier, normalizeRecord, calculateDashboardStats } from './schema.js'

function assert(condition, message) {
  if (!condition) {
    throw new Error(`Assertion Failed: ${message}`)
  }
}

export function runSchemaTests() {
  console.log('🧪 Running Maritime Schema & ISO 6346 Validation Tests...')

  // Test 1: ISO 6346 valid check digit (MSCU1234566 -> calculated checksum 6)
  const validIso = validateIso6346('MSCU1234566')
  assert(validIso.valid === true, 'MSCU1234566 should pass ISO 6346 format & checksum check')

  // Test 2: ISO 6346 invalid check digit (BADID999)
  const invalidIso = validateIso6346('BADID999')
  assert(invalidIso.valid === false, 'BADID999 should fail ISO 6346 format check')

  // Test 3: Carrier guessing
  assert(guessCarrier('MSCU1234566') === 'MSC', 'MSCU prefix should map to MSC')
  assert(guessCarrier('MAEU9871234') === 'MAERSK', 'MAEU prefix should map to MAERSK')
  assert(guessCarrier('CMAU4561237') === 'CMA CGM', 'CMAU prefix should map to CMA CGM')

  // Test 4: Days remaining arithmetic
  const futureDate = new Date(Date.now() + 86400000 * 5).toISOString().split('T')[0]
  const days = calculateDaysRemaining(futureDate)
  assert(days === 5, `Expected 5 days remaining, got ${days}`)

  // Test 5: Normalize Record status
  const cleanRec = normalizeRecord({
    container: 'MSCU1234566',
    deadline: futureDate,
    vessel: 'MSC MAYA'
  })
  assert(cleanRec.status === 'clean', `Expected clean status, got ${cleanRec.status}`)
  assert(cleanRec.failures.length === 0, 'Clean record should have zero failures')

  // Test 6: Dashboard stats math
  const stats = calculateDashboardStats([cleanRec])
  assert(stats.totalTracked === 1, 'Total tracked should be 1')
  assert(stats.clearedCount === 1, 'Cleared count should be 1')
  assert(stats.demurrageSaved === 1450, 'Demurrage saved should be 1450')

  console.log('✅ All 6 Maritime Schema tests passed successfully!')
  return true
}

runSchemaTests()
