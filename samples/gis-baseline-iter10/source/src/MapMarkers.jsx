import { useEffect, useState } from 'react'
import { Marker, Popup } from 'react-leaflet'
import { divIcon } from 'leaflet'

const markerIcon = divIcon({
  className: '',
  html: '<span style="display:block;width:14px;height:14px;border-radius:50%;background:#2563eb;border:2px solid #fff;box-shadow:0 0 0 1px #1d4ed8;"></span>',
  iconSize: [14, 14],
  iconAnchor: [7, 7],
})

export default function MapMarkers({ endpoint = '/api/v1/facility-points' }) {
  const [points, setPoints] = useState([])
  useEffect(() => {
    let cancelled = false
    fetch(endpoint)
      .then((response) =>
        response.ok
          ? response.json()
          : Promise.reject(new Error(`HTTP ${response.status}`)),
      )
      .then((payload) => {
        if (cancelled) return
        const rows = Array.isArray(payload)
          ? payload
          : payload.items || payload.data || payload.records || []
        setPoints(Array.isArray(rows) ? rows : [])
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [endpoint])
  return (
    <>
      {points.map((point) => {
        const lat = Number(point.latitude ?? point.lat)
        const lng = Number(point.longitude ?? point.lng)
        if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null
        return (
          <Marker
            key={point.id ?? `${lat}:${lng}`}
            position={[lat, lng]}
            icon={markerIcon}
          >
            <Popup>{point.name ?? '设施点'}</Popup>
          </Marker>
        )
      })}
    </>
  )
}
