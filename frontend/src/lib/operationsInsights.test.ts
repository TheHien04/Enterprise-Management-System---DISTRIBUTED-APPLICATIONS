import { describe, expect, it } from 'vitest'
import type { Volume } from '@/types/domain'
import {
  filterVolumes,
  summarizeRouteLanes,
  countVolumeRecordsByPeriod,
  volumesToCsv,
} from './operationsInsights'

const volumes: Volume[] = [
  {
    id: '1', contract_code: 'HD-001', service_code: 'DV004', quantity: 8,
    record_date: '2026-10-15', period: '2026-10', origin_location_code: 'VNSGN',
    destination_location_code: 'VNHPH',
  },
  {
    id: '2', contract_code: 'HD-001', service_code: 'DV004', quantity: 4,
    record_date: '2026-10-18', period: '2026-10', origin_location_code: 'VNSGN',
    destination_location_code: 'VNHPH',
  },
  {
    id: '3', contract_code: 'HD-002', service_code: 'DV001', quantity: 3,
    record_date: '2026-11-02', period: '2026-11', location_code: 'VNDAD',
  },
]

describe('operations insights', () => {
  it('filters records by contract, period, and service', () => {
    expect(filterVolumes(volumes, {
      contractCode: 'hd-001', period: '2026-10', serviceCode: 'DV004',
    }).map((volume) => volume.id)).toEqual(['1', '2'])
  })

  it('counts records by month instead of adding quantities with different units', () => {
    expect(countVolumeRecordsByPeriod(volumes)).toEqual([
      { period: '2026-10', records: 2 },
      { period: '2026-11', records: 1 },
    ])
  })

  it('groups domestic transport trips and ignores other service quantities', () => {
    const serviceAtSameLocation: Volume = {
      ...volumes[0], id: '4', service_code: 'DV001', quantity: 100,
    }
    expect(summarizeRouteLanes([...volumes, serviceAtSameLocation])).toEqual([
      { origin: 'VNSGN', destination: 'VNHPH', quantity: 12, records: 2 },
    ])
  })

  it('escapes CSV fields and protects spreadsheet formula cells', () => {
    const csv = volumesToCsv([{
      ...volumes[0], contract_code: '=HYPERLINK("https://bad.invalid")',
    }])
    expect(csv).toContain("\"'=HYPERLINK(\"\"https://bad.invalid\"\")\"")
    expect(csv.split('\r\n')[0]).toContain('Service code')
    expect(csv.split('\r\n')[0]).toContain('Billing month')
    expect(csv.split('\r\n')).toHaveLength(2)
  })
})
