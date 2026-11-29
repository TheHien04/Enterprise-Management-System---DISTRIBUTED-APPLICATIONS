import type { ServiceCatalogItem, Volume } from '@/types/domain'

export interface VolumeFilters {
  contractCode: string
  period: string
  serviceCode: string
}

export interface VolumeTrendPoint {
  period: string
  records: number
}

export interface RouteLaneSummary {
  origin: string
  destination: string
  quantity: number
  records: number
}

export function filterVolumes(volumes: Volume[], filters: VolumeFilters): Volume[] {
  const contractQuery = filters.contractCode.trim().toLowerCase()
  return volumes.filter((volume) => {
    if (contractQuery && !volume.contract_code.toLowerCase().includes(contractQuery)) return false
    if (filters.period && volume.period !== filters.period) return false
    if (filters.serviceCode && filters.serviceCode !== 'ALL' && volume.service_code !== filters.serviceCode) {
      return false
    }
    return true
  })
}

export function countVolumeRecordsByPeriod(volumes: Volume[], maxPoints = 6): VolumeTrendPoint[] {
  const totals = new Map<string, number>()
  for (const volume of volumes) {
    totals.set(volume.period, (totals.get(volume.period) ?? 0) + 1)
  }
  return [...totals.entries()]
    .sort(([periodA], [periodB]) => periodA.localeCompare(periodB))
    .slice(-maxPoints)
    .map(([period, records]) => ({ period, records }))
}

export function summarizeRouteLanes(volumes: Volume[], maxItems = 5): RouteLaneSummary[] {
  const lanes = new Map<string, RouteLaneSummary>()
  for (const volume of volumes) {
    if (volume.service_code !== 'DV004') continue
    const origin = volume.origin_location_code?.trim()
    const destination = volume.destination_location_code?.trim()
    if (!origin || !destination) continue
    const key = `${origin}\u0000${destination}`
    const lane = lanes.get(key) ?? { origin, destination, quantity: 0, records: 0 }
    lane.quantity += Number(volume.quantity) || 0
    lane.records += 1
    lanes.set(key, lane)
  }
  return [...lanes.values()]
    .sort((a, b) => b.quantity - a.quantity || a.origin.localeCompare(b.origin))
    .slice(0, maxItems)
}

function csvCell(value: string | number | null | undefined): string {
  let text = String(value ?? '')
  if (/^[\t\r\n ]*[=+\-@]/.test(text)) text = `'${text}`
  return `"${text.replace(/"/g, '""')}"`
}

export function volumesToCsv(
  volumes: Volume[],
  services: Map<string, ServiceCatalogItem> = new Map(),
  locations: Map<string, string> = new Map(),
): string {
  const rows: (string | number | null | undefined)[][] = [
    ['Contract reference', 'Service', 'Service code', 'Unit', 'Record date', 'Billing month', 'Quantity', 'Location / route'],
    ...volumes.map((volume) => {
      const service = services.get(volume.service_code)
      const locationLabel = (code: string | null | undefined) => {
        if (!code) return ''
        const name = locations.get(code)
        return name ? `${name} (${code})` : code
      }
      const location = volume.origin_location_code && volume.destination_location_code
        ? `${locationLabel(volume.origin_location_code)} → ${locationLabel(volume.destination_location_code)}`
        : locationLabel(volume.location_code)
      return [
        volume.contract_code,
        service?.name ?? volume.service_code,
        volume.service_code,
        service?.unit,
        volume.record_date,
        volume.period,
        volume.quantity,
        location,
      ]
    }),
  ]
  return rows.map((row) => row.map(csvCell).join(',')).join('\r\n')
}
