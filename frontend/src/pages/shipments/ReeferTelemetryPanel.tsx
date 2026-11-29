import { useMemo, useState, type FormEvent } from 'react'
import { operationsApi } from '@/api/modules'
import { useLocale } from '@/context/LocaleContext'
import { useToast } from '@/context/ToastContext'
import { useAsync } from '@/hooks/useAsync'
import { formatDate } from '@/i18n/helpers'
import './styles/reefer-telemetry.css'

interface ReeferTelemetryPanelProps {
  shipmentId: string
  canProvision: boolean
}

export function ReeferTelemetryPanel({ shipmentId, canProvision }: ReeferTelemetryPanelProps) {
  const { t, locale } = useLocale()
  const { showToast } = useToast()
  const [createOpen, setCreateOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [deviceReference, setDeviceReference] = useState('')
  const [minimum, setMinimum] = useState('2')
  const [maximum, setMaximum] = useState('8')
  const [issuedCredential, setIssuedCredential] = useState<{
    deviceReference: string
    token: string
    webhookPath: string
  } | null>(null)
  const readings = useAsync(
    async () => (await operationsApi.listReeferReadings(shipmentId)).data,
    [shipmentId],
  )
  const devices = useAsync(
    async () => (await operationsApi.listReeferDevices(shipmentId)).data,
    [shipmentId],
  )
  const items = readings.data ?? []
  const latest = items[0]
  const chart = useMemo(() => {
    const points = [...items].slice(0, 12).reverse()
    if (points.length < 2) return ''
    const values = points.map((point) => point.temperature_c)
    const low = Math.min(...values)
    const high = Math.max(...values)
    const span = Math.max(high - low, 1)
    return points.map((point, index) => {
      const x = 8 + index * (204 / (points.length - 1))
      const y = 46 - ((point.temperature_c - low) / span) * 36
      return `${x},${y}`
    }).join(' ')
  }, [items])

  async function submitDevice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    try {
      const result = await operationsApi.provisionReeferDevice(shipmentId, {
        device_reference: deviceReference.trim(),
        minimum_temperature_c: Number(minimum),
        maximum_temperature_c: Number(maximum),
      })
      setIssuedCredential({
        deviceReference: result.data.device.device_reference,
        token: result.data.token,
        webhookPath: result.data.webhook_path,
      })
      setCreateOpen(false)
      setDeviceReference('')
      await Promise.all([readings.reload(), devices.reload()])
      showToast('success', t('shipments.sensorCreated'))
    } catch (error) {
      showToast('error', t('toast.createFailed'), error instanceof Error ? error.message : t('error.unknown'))
    } finally {
      setSaving(false)
    }
  }

  async function rotateDevice(deviceId: string, deviceReference: string) {
    setSaving(true)
    try {
      const result = await operationsApi.rotateReeferDeviceToken(shipmentId, deviceId)
      setIssuedCredential({
        deviceReference: result.data.device.device_reference,
        token: result.data.token,
        webhookPath: result.data.webhook_path,
      })
      await devices.reload()
      showToast('success', t('shipments.sensorTokenRotated'), deviceReference)
    } catch (error) {
      showToast('error', t('toast.createFailed'), error instanceof Error ? error.message : t('error.unknown'))
    } finally {
      setSaving(false)
    }
  }

  async function revokeDevice(deviceId: string, deviceReference: string) {
    if (!window.confirm(t('shipments.revokeSensorConfirm').replace('{device}', deviceReference))) return
    setSaving(true)
    try {
      await operationsApi.revokeReeferDeviceToken(shipmentId, deviceId)
      if (issuedCredential?.deviceReference === deviceReference) setIssuedCredential(null)
      await devices.reload()
      showToast('success', t('shipments.sensorRevoked'), deviceReference)
    } catch (error) {
      showToast('error', t('toast.createFailed'), error instanceof Error ? error.message : t('error.unknown'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="card shipment-telemetry-card" aria-labelledby="reefer-telemetry-title">
      <div className="shipment-telemetry-heading">
        <div>
          <span className="shipment-telemetry-eyebrow">{t('shipments.reeferEyebrow')}</span>
          <h3 id="reefer-telemetry-title">{t('shipments.reeferTitle')}</h3>
        </div>
        {canProvision && (
          <button className="btn btn-secondary btn-sm" type="button" onClick={() => setCreateOpen((open) => !open)}>
            {createOpen ? t('common.cancel') : t('shipments.addSensor')}
          </button>
        )}
      </div>

      {readings.loading && items.length === 0 ? (
        <div className="shipment-loading" role="status">{t('common.loading')}</div>
      ) : readings.error ? (
        <div className="alert alert-error" role="alert">{readings.error}</div>
      ) : items.length === 0 ? (
        <div className="shipment-telemetry-empty">
          <span aria-hidden="true">◉</span>
          <p>{t('shipments.noSensorData')}</p>
        </div>
      ) : (
        <>
          <div className={`shipment-telemetry-latest${latest?.within_range ? '' : ' is-out-of-range'}`}>
            <div>
              <span>{t('shipments.latestTemperature')}</span>
              <strong>{latest?.temperature_c.toFixed(1)}°C</strong>
              <small>{latest ? formatDate(latest.observed_at, locale) : ''}</small>
            </div>
            <span className="shipment-telemetry-range">
              {latest?.within_range ? t('shipments.withinRange') : t('shipments.temperatureAlert')}
            </span>
          </div>
          <div className="shipment-telemetry-chart" role="img" aria-label={t('shipments.temperatureTrend')}>
            <svg viewBox="0 0 220 56" preserveAspectRatio="none" aria-hidden="true">
              <path className="shipment-telemetry-grid" d="M0 10H220M0 28H220M0 46H220" />
              {chart && <polyline className="shipment-telemetry-line" points={chart} />}
            </svg>
          </div>
          <ul className="shipment-telemetry-list">
            {items.slice(0, 5).map((reading) => (
              <li key={reading.id} className={reading.within_range ? '' : 'is-out-of-range'}>
                <span className="shipment-telemetry-dot" aria-hidden="true" />
                <time dateTime={reading.observed_at}>{formatDate(reading.observed_at, locale)}</time>
                <strong>{reading.temperature_c.toFixed(1)}°C</strong>
                <small>{reading.minimum_temperature_c.toFixed(1)}–{reading.maximum_temperature_c.toFixed(1)}°C</small>
              </li>
            ))}
          </ul>
        </>
      )}

      {devices.data && devices.data.length > 0 && (
        <ul className="shipment-sensor-devices" aria-label={t('shipments.sensorDevices')}>
          {devices.data.map((device) => (
            <li key={device.id} className={device.active ? '' : 'is-revoked'}>
              <div>
                <strong>{device.device_reference}</strong>
                <span>{device.minimum_temperature_c.toFixed(1)}–{device.maximum_temperature_c.toFixed(1)}°C · {device.active ? t('shipments.sensorActive') : t('shipments.sensorRevokedStatus')}</span>
                <small>{device.last_seen_at ? `${t('shipments.sensorLastSeen')}: ${formatDate(device.last_seen_at, locale)}` : t('shipments.sensorNeverSeen')}</small>
              </div>
              {canProvision && (
                <div className="shipment-sensor-device-actions">
                  <button className="btn btn-secondary btn-sm" type="button" disabled={saving} onClick={() => void rotateDevice(device.id, device.device_reference)}>{t('shipments.rotateSensorToken')}</button>
                  {device.active && <button className="btn btn-secondary btn-sm" type="button" disabled={saving} onClick={() => void revokeDevice(device.id, device.device_reference)}>{t('shipments.revokeSensor')}</button>}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {createOpen && canProvision && (
        <form className="shipment-sensor-form" onSubmit={submitDevice}>
          <div className="form-field">
            <label htmlFor="sensor-reference">{t('shipments.sensorReference')}</label>
            <input id="sensor-reference" className="input" required minLength={2} maxLength={64} value={deviceReference} onChange={(event) => setDeviceReference(event.target.value)} />
          </div>
          <div className="form-grid-2">
            <div className="form-field"><label htmlFor="sensor-minimum">{t('shipments.minimumTemperature')}</label><input id="sensor-minimum" className="input" type="number" min="-80" max="79.99" step="0.1" required value={minimum} onChange={(event) => setMinimum(event.target.value)} /></div>
            <div className="form-field"><label htmlFor="sensor-maximum">{t('shipments.maximumTemperature')}</label><input id="sensor-maximum" className="input" type="number" min="-79.99" max="80" step="0.1" required value={maximum} onChange={(event) => setMaximum(event.target.value)} /></div>
          </div>
          <p className="shipment-sensor-help">{t('shipments.temperatureRangeHelp')}</p>
          <button className="btn btn-primary btn-sm" type="submit" disabled={saving}>{saving ? t('common.processing') : t('shipments.provisionSensor')}</button>
        </form>
      )}

      {issuedCredential && (
        <div className="shipment-sensor-credential" role="alert">
          <strong>{t('shipments.sensorCredentialOnce')} · {issuedCredential.deviceReference}</strong>
          <p>{t('shipments.sensorCredentialHelp')}</p>
          <label htmlFor="sensor-token">{t('shipments.sensorBearerToken')}</label>
          <code id="sensor-token" className="shipment-sensor-token">{issuedCredential.token}</code>
          <label htmlFor="sensor-webhook">{t('shipments.sensorWebhookPath')}</label>
          <code id="sensor-webhook" className="shipment-sensor-token">{issuedCredential.webhookPath}</code>
          <pre>{`POST ${issuedCredential.webhookPath}\nAuthorization: Bearer <device-token>\nContent-Type: application/json\n\n{"source_event_id":"sensor-reading-001","temperature_c":4.2,"humidity_pct":61,"observed_at":"${new Date().toISOString()}"}`}</pre>
          <button className="btn btn-secondary btn-sm" type="button" onClick={() => setIssuedCredential(null)}>{t('common.cancel')}</button>
        </div>
      )}
    </section>
  )
}
