import { useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

/**
 * Interactive WebGL Dark Nautical Map powered by MapLibre GL JS (BSD-3)
 * + OpenSeaMap Nautical Seamarks + real ocean corridors computed by Python `searoute`.
 */
export function InteractiveNauticalMap({ routesGeoJson, selectedContainer }) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const latestGeoJsonRef = useRef(routesGeoJson)
  const [activeRouteInfo, setActiveRouteInfo] = useState(null)

  latestGeoJsonRef.current = routesGeoJson

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return

    const map = new maplibregl.Map({
      container: containerRef.current,
      attributionControl: false,
      style: {
        version: 8,
        sources: {
          esriDark: {
            type: 'raster',
            tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}'],
            tileSize: 256,
          },
          openSeaMap: {
            type: 'raster',
            tiles: ['https://tiles.openseamap.org/seamark/{z}/{x}/{y}.png'],
            tileSize: 256,
          },
        },
        layers: [
          {
            id: 'base-dark',
            type: 'raster',
            source: 'esriDark',
            paint: { 'raster-saturation': -0.6, 'raster-brightness-max': 0.85, 'raster-contrast': 0.12 },
          },
          {
            id: 'nautical-seamarks',
            type: 'raster',
            source: 'openSeaMap',
            paint: { 'raster-opacity': 0.55 },
          },
        ],
      },
      center: [24, 22],
      zoom: 1.35,
    })

    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), 'top-right')

    map.on('load', () => {
      map.addSource('maritime-routes', {
        type: 'geojson',
        data: latestGeoJsonRef.current || { type: 'FeatureCollection', features: [] },
      })

      map.addLayer({
        id: 'route-lines',
        type: 'line',
        source: 'maritime-routes',
        filter: ['==', ['get', 'kind'], 'route'],
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: {
          'line-color': [
            'match',
            ['get', 'status'],
            'exception', '#cf6e5c',
            'critical', '#cf6e5c',
            'urgent', '#ecc082',
            '#dea35c',
          ],
          'line-width': 2.6,
          'line-opacity': 0.92,
        },
      })

      map.addLayer({
        id: 'port-points',
        type: 'circle',
        source: 'maritime-routes',
        filter: ['==', ['get', 'kind'], 'port'],
        paint: {
          'circle-radius': 4.5,
          'circle-color': '#ecc082',
          'circle-stroke-width': 1.5,
          'circle-stroke-color': '#121315',
        },
      })

      map.on('click', 'route-lines', (e) => {
        const props = e.features?.[0]?.properties
        if (props) setActiveRouteInfo(props)
      })
      map.on('mouseenter', 'route-lines', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'route-lines', () => { map.getCanvas().style.cursor = '' })
    })

    mapRef.current = map
    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !routesGeoJson) return
    const updateData = () => {
      const src = map.getSource('maritime-routes')
      if (src) src.setData(routesGeoJson)
    }
    if (map.isStyleLoaded()) updateData()
    else map.once('load', updateData)
  }, [routesGeoJson])

  const selectedRoute = routesGeoJson?.features?.find(
    (f) => f.properties?.kind === 'route' && f.properties?.container === selectedContainer
  )?.properties

  const info = activeRouteInfo || selectedRoute

  return (
    <div style={{ position: 'relative', width: '100%' }}>
      <div
        ref={containerRef}
        style={{
          width: '100%',
          height: 215,
          borderRadius: 'var(--radius-md)',
          overflow: 'hidden',
          border: '1px solid var(--border-subtle)',
          background: '#141619',
        }}
        aria-label="Interactive WebGL Maritime Sea Route Map"
      />
      {info && (
        <div
          style={{
            marginTop: 8,
            padding: '7px 10px',
            background: 'var(--bg-inset)',
            border: '1px solid var(--border-subtle)',
            borderRadius: 'var(--radius-sm)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 8,
            fontSize: 11.5,
          }}
        >
          <div>
            <span className="mono" style={{ color: 'var(--brass-bright)', fontWeight: 600 }}>{info.container}</span>
            <span style={{ color: 'var(--ink-secondary)' }}> · {info.origin} → {info.destination}</span>
          </div>
          <span className="mono" style={{ color: 'var(--ink-muted)', whiteSpace: 'nowrap' }}>
            {info.distance_nm} nm (~{info.est_transit_days}d)
          </span>
        </div>
      )}
    </div>
  )
}
