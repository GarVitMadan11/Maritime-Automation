/**
 * Bespoke Maritime Architectural SVG Visuals
 * Zero emojis, zero generic stock illustrations — pure technical maritime instruments
 * inspired by warm obsidian & burnished brass marine bridge consoles.
 */

export function VesselCrestMark({ size = 22 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <path d="M14 3L21 15H7L14 3Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <path d="M4 18.5L7.5 23H20.5L24 18.5H4Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <line x1="14" y1="3" x2="14" y2="18.5" stroke="currentColor" strokeWidth="1.2" opacity="0.7" />
      <circle cx="14" cy="11.5" r="1.4" fill="currentColor" />
    </svg>
  )
}

export function ContainerShipBlueprint({ className = '' }) {
  return (
    <svg
      viewBox="0 0 420 96"
      fill="none"
      className={className}
      style={{ width: '100%', height: 'auto', display: 'block' }}
      aria-hidden="true"
    >
      {/* Waterline */}
      <line x1="12" y1="78" x2="408" y2="78" stroke="#363a42" strokeWidth="1" strokeDasharray="4 4" />
      <line x1="28" y1="84" x2="392" y2="84" stroke="#282b31" strokeWidth="1" />

      {/* Hull silhouette */}
      <path
        d="M34 56 L362 56 L386 64 L374 78 L54 78 L34 65 Z"
        stroke="#dea35c"
        strokeWidth="1.35"
        fill="rgba(222,163,92,0.06)"
      />
      {/* Plimsoll & deck line */}
      <line x1="48" y1="65" x2="372" y2="65" stroke="#dea35c" strokeWidth="0.75" opacity="0.45" />

      {/* Superstructure / Bridge aft */}
      <path
        d="M72 56 V26 H102 V56 M78 26 V16 H96 V26 M84 16 V8 M90 16 V11"
        stroke="#aba69d"
        strokeWidth="1.2"
      />
      <rect x="76" y="31" width="22" height="5" stroke="#dea35c" strokeWidth="0.9" fill="rgba(222,163,92,0.18)" />

      {/* Stacked ISO container bays */}
      {[118, 152, 186, 220, 254, 288, 322].map((x, idx) => (
        <g key={x}>
          <rect x={x} y="44" width="30" height="12" stroke="#77736b" strokeWidth="1" fill="#1b1d21" />
          <rect x={x} y="32" width="30" height="12" stroke={idx === 2 || idx === 5 ? '#dea35c' : '#55524c'} strokeWidth="1" fill={idx === 2 || idx === 5 ? 'rgba(222,163,92,0.14)' : '#17191d'} />
          {idx % 2 === 0 && (
            <rect x={x} y="20" width="30" height="12" stroke="#474950" strokeWidth="0.9" fill="#141619" />
          )}
        </g>
      ))}

      {/* Bow mast */}
      <line x1="364" y1="56" x2="364" y2="38" stroke="#aba69d" strokeWidth="1.1" />
      <circle cx="364" cy="36" r="1.8" fill="#dea35c" />
    </svg>
  )
}

export function NauticalCompassGauge({ score = 92, label = 'FLEET CLEARANCE', sublabel = '0 Missed LFD Clocks' }) {
  const clamped = Math.max(0, Math.min(100, Number(score) || 0))
  const r = 64
  const circ = 2 * Math.PI * r
  const dashOffset = circ - (clamped / 100) * circ

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '6px 0' }}>
      <svg width="176" height="176" viewBox="0 0 180 180" role="img" aria-label={`${label}: ${clamped}%`}>
        {/* Outer compass ticks */}
        {Array.from({ length: 36 }).map((_, i) => {
          const angle = (i * 10 * Math.PI) / 180
          const major = i % 9 === 0
          const r1 = major ? 76 : 79
          const r2 = 84
          return (
            <line
              key={i}
              x1={90 + r1 * Math.cos(angle)}
              y1={90 + r1 * Math.sin(angle)}
              x2={90 + r2 * Math.cos(angle)}
              y2={90 + r2 * Math.sin(angle)}
              stroke={major ? '#dea35c' : '#363a42'}
              strokeWidth={major ? '1.5' : '1'}
            />
          )
        })}

        {/* Track ring */}
        <circle cx="90" cy="90" r={r} fill="none" stroke="#25282e" strokeWidth="8" />

        {/* Brass progress arc */}
        <circle
          cx="90"
          cy="90"
          r={r}
          fill="none"
          stroke="#dea35c"
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={dashOffset}
          transform="rotate(-90 90 90)"
          style={{ transition: 'stroke-dashoffset 0.5s ease' }}
        />

        {/* Inner crosshair rings */}
        <circle cx="90" cy="90" r="48" fill="#16181c" stroke="#2b2e34" strokeWidth="1" />
        <text x="90" y="88" textAnchor="middle" fill="#efece6" fontSize="26" fontWeight="600" fontFamily="IBM Plex Mono, monospace">
          {clamped}%
        </text>
        <text x="90" y="106" textAnchor="middle" fill="#77736b" fontSize="8.5" fontWeight="600" letterSpacing="1.2">
          {label}
        </text>
      </svg>
      <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)', marginTop: 4 }}>{sublabel}</div>
    </div>
  )
}

export function MaritimeTradeMap({ activePorts = [] }) {
  const hubs = [
    { id: 'USNYC', name: 'NY / NJ', x: 118, y: 66 },
    { id: 'USHOU', name: 'Houston', x: 96, y: 82 },
    { id: 'BRSSZ', name: 'Santos', x: 146, y: 148 },
    { id: 'GBFXT', name: 'Felixstowe', x: 204, y: 50 },
    { id: 'NLRTM', name: 'Rotterdam', x: 215, y: 52 },
    { id: 'AEJEA', name: 'Jebel Ali', x: 274, y: 88 },
    { id: 'INNSA', name: 'JNPT / Mundra', x: 298, y: 98 },
    { id: 'AUSYD', name: 'Sydney', x: 374, y: 156 },
  ]

  const activeText = activePorts.join(' ').toUpperCase()

  return (
    <div style={{ position: 'relative', width: '100%' }}>
      <svg viewBox="0 0 430 190" style={{ width: '100%', height: 'auto', display: 'block' }} role="img" aria-label="Global maritime port corridor monitor">
        <rect x="0" y="0" width="430" height="190" rx="10" fill="#141619" stroke="#282b31" />
        {/* Lat/Lon chart grid */}
        {[48, 95, 142].map(y => (
          <line key={y} x1="0" y1={y} x2="430" y2={y} stroke="#1f2228" strokeWidth="1" />
        ))}
        {[86, 172, 258, 344].map(x => (
          <line key={x} x1={x} y1="0" x2={x} y2="190" stroke="#1f2228" strokeWidth="1" />
        ))}

        {/* Simplified stylized continental silhouettes */}
        <path d="M44 46 L112 36 L130 68 L106 96 L82 94 L68 72 Z" fill="#23262c" stroke="#31353e" strokeWidth="0.9" />
        <path d="M118 108 L154 118 L162 152 L138 176 L124 148 Z" fill="#23262c" stroke="#31353e" strokeWidth="0.9" />
        <path d="M196 34 L256 36 L252 68 L200 66 Z" fill="#23262c" stroke="#31353e" strokeWidth="0.9" />
        <path d="M198 76 L248 78 L256 126 L232 156 L210 132 Z" fill="#23262c" stroke="#31353e" strokeWidth="0.9" />
        <path d="M260 52 L352 54 L362 96 L316 112 L286 108 L266 84 Z" fill="#23262c" stroke="#31353e" strokeWidth="0.9" />
        <path d="M342 134 L388 136 L392 164 L350 166 Z" fill="#23262c" stroke="#31353e" strokeWidth="0.9" />

        {/* Brass shipping lanes */}
        <path d="M118 66 Q162 42 204 50" stroke="#dea35c" strokeWidth="1.2" strokeDasharray="3 3" fill="none" opacity="0.65" />
        <path d="M215 52 Q248 64 274 88" stroke="#dea35c" strokeWidth="1.2" fill="none" opacity="0.7" />
        <path d="M274 88 L298 98" stroke="#ecc082" strokeWidth="1.4" fill="none" opacity="0.85" />
        <path d="M298 98 Q340 124 374 156" stroke="#dea35c" strokeWidth="1.2" strokeDasharray="3 3" fill="none" opacity="0.65" />
        <path d="M146 148 Q120 118 118 66" stroke="#dea35c" strokeWidth="1.1" strokeDasharray="3 3" fill="none" opacity="0.55" />

        {/* Port hub nodes */}
        {hubs.map(h => {
          const isHot = activeText.includes(h.id) || activeText.includes(h.name.split(' ')[0].toUpperCase())
          return (
            <g key={h.id}>
              {isHot && <circle cx={h.x} cy={h.y} r="7" fill="rgba(222,163,92,0.22)" />}
              <circle cx={h.x} cy={h.y} r={isHot ? 3.5 : 2.6} fill={isHot ? '#ecc082' : '#aba69d'} />
              <text
                x={h.x}
                y={h.y - 7}
                textAnchor="middle"
                fill={isHot ? '#efece6' : '#77736b'}
                fontSize="7.5"
                fontFamily="IBM Plex Mono, monospace"
              >
                {h.name}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

export function CarrierBrassBars({ items = [] }) {
  const maxVal = Math.max(1, ...items.map(i => i.count))
  if (!items.length) {
    return <div style={{ color: 'var(--ink-muted)', fontSize: 12 }}>No active carrier allocations.</div>
  }
  return (
    <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-around', gap: 10, height: 128, paddingTop: 12 }}>
      {items.map((item, idx) => {
        const pct = Math.max(16, Math.round((item.count / maxVal) * 100))
        return (
          <div key={item.label} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6, flex: 1 }}>
            <span className="mono" style={{ fontSize: 11, color: 'var(--ink-secondary)' }}>{item.count}</span>
            <div
              style={{
                width: 18,
                height: `${pct * 0.78}px`,
                borderRadius: '999px',
                background: idx === 0 ? 'var(--brass-bright)' : 'linear-gradient(180deg, #dea35c 0%, #8f6430 100%)',
                transition: 'height 0.35s ease',
              }}
            />
            <span style={{ fontSize: 9.5, color: 'var(--ink-muted)', textAlign: 'center', maxWidth: 56, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {item.label}
            </span>
          </div>
        )
      })}
    </div>
  )
}
