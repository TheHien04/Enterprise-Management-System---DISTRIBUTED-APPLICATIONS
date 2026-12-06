import { FormEvent, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { operationsApi } from '@/api/modules'
import { FreightBrandMark, FreightRouteIllustration } from '@/components/brand/FreightBrand'
import { defaultHomePath } from '@/config/rbac'
import { useAuth } from '@/context/AuthContext'
import type { PublicShipmentTracking } from '@/types/domain'
import './PublicLandingPage.css'

const statusLabels: Record<PublicShipmentTracking['status'], string> = {
  PLANNED: 'Planned',
  IN_TRANSIT: 'In transit',
  DELIVERED: 'Delivered',
  EXCEPTION: 'Needs attention',
  CANCELLED: 'Cancelled',
}

const modeLabels: Record<PublicShipmentTracking['transport_mode'], string> = {
  ROAD: 'Road freight',
  RAIL: 'Rail freight',
  SEA: 'Ocean freight',
  AIR: 'Air freight',
  MULTIMODAL: 'Multimodal',
  NOT_SPECIFIED: 'Mode not specified',
}

function formatDate(value: string | null | undefined) {
  if (!value) return 'Not available yet'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? 'Not available yet'
    : new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'UTC' }).format(date) + ' UTC'
}

export default function PublicLandingPage() {
  const { isAuthenticated, hasRole } = useAuth()
  const [reference, setReference] = useState('')
  const [shipment, setShipment] = useState<PublicShipmentTracking | null>(null)
  const [error, setError] = useState('')
  const [searching, setSearching] = useState(false)

  if (isAuthenticated) return <Navigate to={defaultHomePath(hasRole)} replace />

  async function track(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = reference.trim()
    if (!value) return
    setSearching(true)
    setShipment(null)
    setError('')
    try {
      const response = await operationsApi.publicTrack(value)
      setShipment(response.data)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'We could not find that shipment.')
    } finally {
      setSearching(false)
    }
  }

  return (
    <main className="public-logistics">
      <header className="public-topbar">
        <Link to="/" className="public-brand" aria-label="Logistics ABC home">
          <span className="public-brand-mark brand-mascot-frame" aria-hidden="true"><FreightBrandMark /></span>
          <span>LOGISTICS <b>ABC</b></span>
        </Link>
        <nav aria-label="Main navigation">
          <a href="#services">Services</a>
          <a href="#visibility">Visibility</a>
          <Link to="/quotes" className="public-quote-link">Request a quote</Link>
          <Link to="/login" className="public-login-link">Sign in <span aria-hidden="true">↗</span></Link>
        </nav>
      </header>

      <section className="public-hero" aria-labelledby="public-hero-title">
        <div className="public-hero-grid" aria-hidden="true"><i /><i /><i /><i /><i /><i /><i /><i /><i /></div>
        <div className="public-hero-copy">
          <span className="public-eyebrow"><i /> FREIGHT OPERATIONS PLATFORM</span>
          <h1 id="public-hero-title">One clear view.<br /><em>Every handoff.</em></h1>
          <p>Coordinate freight agreements, operations, shipment milestones and billing in one shared workspace.</p>
          <div className="public-hero-links">
            <Link to="/quotes" className="public-primary-link">Request a freight quote <span aria-hidden="true">→</span></Link>
            <a href="#services" className="public-secondary-link">Explore the platform <span aria-hidden="true">↓</span></a>
          </div>
          <p className="public-access-note">Quote requests are available to provisioned Customer portal accounts.</p>
          <div className="public-proofline"><span>CONTRACTS</span><i /><span>OPERATIONS</span><i /><span>VISIBILITY</span><i /><span>BILLING</span></div>
          <FreightRouteIllustration className="public-freight-art" />
        </div>
        <div className="public-track-panel" id="visibility">
          <div className="public-panel-kicker"><span>01 / SHIPMENT LOOKUP</span><span>PUBLIC TRACKING</span></div>
          <h2>Where is your freight?</h2>
          <p>Enter a shipment reference or tracking number to see the latest recorded milestone.</p>
          <form onSubmit={(event) => void track(event)} className="public-track-form">
            <label htmlFor="public-tracking-reference">Shipment or tracking reference</label>
            <div className="public-track-input-wrap">
              <input
                id="public-tracking-reference"
                autoComplete="off"
                required
                minLength={2}
                maxLength={100}
                pattern="[A-Za-z0-9][A-Za-z0-9._-]{1,99}"
                title="Use 2–100 letters, numbers, dots, underscores or hyphens."
                value={reference}
                onChange={(event) => setReference(event.target.value)}
                placeholder="e.g. SHP-SG-2048"
              />
              <button type="submit" disabled={searching}>{searching ? 'Checking…' : 'Track shipment'} <span aria-hidden="true">→</span></button>
            </div>
          </form>
          <p className="public-track-note">Tracking shows recorded carrier or Operations updates. It is not live GPS positioning.</p>
          {error && <div className="public-track-error" role="alert">{error}</div>}
          {shipment && (
            <section className="public-track-result" aria-live="polite" aria-label="Shipment status">
              <div className="public-result-heading">
                <div><span>SHIPMENT</span><strong>{shipment.shipment_reference}</strong></div>
                <b className={`public-result-status public-result-${shipment.status.toLowerCase()}`}>{statusLabels[shipment.status]}</b>
              </div>
              <div className="public-result-route">
                <div><span>ORIGIN</span><strong>{shipment.origin_location_code}</strong></div>
                <i aria-hidden="true">⟶</i>
                <div><span>DESTINATION</span><strong>{shipment.destination_location_code}</strong></div>
              </div>
              <div className="public-result-details">
                <div><span>MODE</span><strong>{modeLabels[shipment.transport_mode]}</strong></div>
                <div><span>LAST RECORDED MILESTONE</span><strong>{shipment.last_milestone?.replace(/_/g, ' ') ?? 'No update recorded'}</strong></div>
                <div><span>{shipment.estimated_arrival_at ? 'LATEST ESTIMATE' : 'PLANNED DELIVERY'}</span><strong>{formatDate(shipment.estimated_arrival_at ?? shipment.planned_arrival_at)}</strong></div>
                <div><span>LAST UPDATE</span><strong>{formatDate(shipment.last_event_at)}</strong></div>
              </div>
            </section>
          )}
        </div>
      </section>

      <section className="public-services" id="services">
        <div className="public-services-heading">
          <div><span className="public-section-kicker">A CONNECTED FREIGHT WORKFLOW</span><h2>From agreement<br />to delivered.</h2></div>
          <p>Logistics ABC brings the teams and records behind a shipment together, so work moves forward with context.</p>
        </div>
        <div className="public-service-grid">
          <article><span>01</span><h3>Agree</h3><p>Send a freight brief to Sales, then manage service agreements, pricing and approvals.</p><b>COMMERCIAL</b></article>
          <article><span>02</span><h3>Coordinate</h3><p>Record shipment plans, milestones, exceptions and supporting documents.</p><b>OPERATIONS</b></article>
          <article><span>03</span><h3>Reconcile</h3><p>Connect recorded service volumes to billing review and customer statements.</p><b>FINANCE</b></article>
        </div>
      </section>
      <section className="public-modes" aria-labelledby="public-modes-title">
        <div className="public-modes-heading">
          <div>
            <span className="public-section-kicker">FREIGHT MODES</span>
            <h2 id="public-modes-title">Start with the way<br />your cargo moves.</h2>
          </div>
          <p>Choose a transport mode to open a shipment brief. Sales reviews the route and cargo details; this does not return a live rate or reserve capacity.</p>
        </div>
        <div className="public-mode-grid">
          {[
            { code: 'SEA', label: 'Ocean freight', mark: 'SEA', detail: 'Port-to-port cargo moves' },
            { code: 'AIR', label: 'Air freight', mark: 'AIR', detail: 'Time-sensitive cargo moves' },
            { code: 'ROAD', label: 'Road freight', mark: 'ROAD', detail: 'Regional road movements' },
            { code: 'RAIL', label: 'Rail freight', mark: 'RAIL', detail: 'Rail-based cargo movements' },
            { code: 'MULTIMODAL', label: 'Multimodal', mark: 'MULTI', detail: 'Connected transport modes' },
          ].map((mode) => (
            <Link key={mode.code} to={`/quotes?mode=${mode.code}`} className="public-mode-card">
              <span className="public-mode-mark" aria-hidden="true">{mode.mark}</span>
              <strong>{mode.label}</strong>
              <small>{mode.detail}</small>
              <span className="public-mode-action">Build a freight brief <i aria-hidden="true">↗</i></span>
            </Link>
          ))}
        </div>
      </section>
      <footer className="public-footer"><span>LOGISTICS ABC</span><span>Distributed logistics operations workspace</span><Link to="/login">Sign in to continue →</Link></footer>
    </main>
  )
}
