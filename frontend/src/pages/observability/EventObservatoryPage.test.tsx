import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { LocaleProvider } from '@/context/LocaleContext'
import EventObservatoryPage from './EventObservatoryPage'

const { auditList, overview, callbackList, callbackReplay, hasRole } = vi.hoisted(() => ({
  auditList: vi.fn(),
  overview: vi.fn(),
  callbackList: vi.fn(),
  callbackReplay: vi.fn(),
  hasRole: vi.fn(),
}))

vi.mock('@/api/modules', () => ({
  auditApi: { list: auditList },
  observabilityApi: { overview },
  workflowsApi: {
    listStatusDeliveries: callbackList,
    replayStatusDelivery: callbackReplay,
  },
}))

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => ({ hasRole }),
}))

const snapshot = {
  sampled_at: '2026-11-28T09:30:00+00:00',
  overall_status: 'ok' as const,
  summary: {
    healthy_components: 4,
    total_components: 4,
    pending_outbox_events: 2,
    dead_letter_events: 0,
    outbox_sources_reporting: 1,
    outbox_sources_total: 1,
    consumer_lag: 3,
    consumer_lag_sources_reporting: 1,
    consumer_lag_sources_total: 1,
    consumer_dead_letter_events: 2,
    consumer_dlq_retained_records: 9,
  },
  components: [
    { id: 'api-gateway', name: 'API Gateway', group: 'edge' as const, status: 'ok' as const, latency_ms: 4, outbox: null, consumer: null },
    {
      id: 'contract-service', name: 'Contract Service', group: 'domain' as const, status: 'ok' as const,
      latency_ms: 12, outbox: {
        status: 'ok' as const, latency_ms: 3, pending: 2, dead_letters: 0, oldest_pending_age_seconds: 4,
        workflow_callbacks_pending: 2, workflow_callbacks_dead_letters: 1, workflow_callbacks_oldest_age_seconds: 15,
      },
      consumer: null,
    },
    { id: 'kafka', name: 'Kafka Broker', group: 'infrastructure' as const, status: 'ok' as const, latency_ms: 5, outbox: null, consumer: null, dlq_retained_records: 9 },
    {
      id: 'audit-service', name: 'Audit Service', group: 'consumer' as const, status: 'ok' as const,
      latency_ms: 8, outbox: null,
      consumer: { status: 'running' as const, lag_status: 'ok' as const, lag: 3, dead_letters: 2, processed: 55, assigned_partitions: 1, lag_sampled_at: '2026-11-28T09:29:50+00:00' },
    },
  ],
}

function renderPage() {
  return render(
    <LocaleProvider>
      <MemoryRouter initialEntries={['/observability']}>
        <EventObservatoryPage />
      </MemoryRouter>
    </LocaleProvider>,
  )
}

describe('EventObservatoryPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    hasRole.mockImplementation((...roles: string[]) => roles.includes('ADMIN'))
    overview.mockResolvedValue({ success: true, data: snapshot })
    callbackList.mockResolvedValue({ success: true, data: [{
      id: 'delivery-1', workflow_id: 'workflow-1', workflow_version: 3,
      document_type: 'BILLING_SHEET', document_id: 'sheet-123',
      workflow_status: 'APPROVED', status: 'DEAD_LETTER', attempts: 12,
      last_error_type: 'ConnectTimeout', created_at: '2026-11-28T09:30:00+00:00', delivered_at: null,
    }] })
    callbackReplay.mockResolvedValue({ success: true, data: { id: 'delivery-1', status: 'PENDING' } })
    auditList.mockResolvedValue({
      success: true,
      data: [{
        id: 'event-1', entity_type: 'CONTRACT', entity_id: 'contract-123', action: 'CONTRACT_APPROVED',
        actor_id: 'director01', before_state: null, after_state: { status: 'ACTIVE' }, note: null,
        created_at: '2026-11-28T09:20:00+00:00',
      }],
    })
  })

  it('shows live topology and outbox results from the observability API', async () => {
    renderPage()

    expect(await screen.findByText('Distributed service topology')).toBeInTheDocument()
    expect(screen.getAllByText('Contract Service')).toHaveLength(2)
    expect(screen.getByText('Kafka Broker')).toBeInTheDocument()
    expect(screen.getByText('Transactional outbox fleet')).toBeInTheDocument()
    expect(screen.getByText('Kafka consumer lag')).toBeInTheDocument()
    expect(screen.getByText('Consumer DLQ since process start')).toBeInTheDocument()
    expect(screen.getByText('Kafka DLQ records retained')).toBeInTheDocument()
    expect(screen.getByText('Durable records in the broker topic; replay preserves history')).toBeInTheDocument()
    expect(await screen.findByText('Workflow callback dead letters')).toBeInTheDocument()
    expect(screen.getByText('15 sec')).toBeInTheDocument()
    expect(screen.getByText('ConnectTimeout')).toBeInTheDocument()
    expect(overview).toHaveBeenCalledOnce()
  })

  it('lets Admins replay callback dead letters and keeps the action role-gated', async () => {
    renderPage()

    fireEvent.click(await screen.findByRole('button', { name: 'Replay' }))

    await waitFor(() => expect(callbackReplay).toHaveBeenCalledWith('delivery-1'))
    expect(await screen.findByRole('status')).toHaveTextContent('Callback replay queued for BILLING_SHEET sheet-123.')

    cleanup()
    vi.clearAllMocks()
    hasRole.mockImplementation((...roles: string[]) => roles.includes('DIRECTOR'))
    callbackList.mockResolvedValue({ success: true, data: [{
      id: 'delivery-2', workflow_id: 'workflow-2', workflow_version: 2,
      document_type: 'CONTRACT', document_id: 'contract-456',
      workflow_status: 'REJECTED', status: 'DEAD_LETTER', attempts: 12,
      last_error_type: 'ReadTimeout', created_at: '2026-11-28T09:30:00+00:00', delivered_at: null,
    }] })

    renderPage()
    expect(await screen.findByText('Admin replay required')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Replay' })).not.toBeInTheDocument()
  })

  it('queries audit history by selected entity type and record ID', async () => {
    renderPage()
    await screen.findByText('Distributed service topology')

    fireEvent.change(screen.getByLabelText('Record ID'), { target: { value: 'contract-123' } })
    fireEvent.click(screen.getByRole('button', { name: /trace record/i }))

    expect(await screen.findByText('CONTRACT APPROVED')).toBeInTheDocument()
    expect(auditList).toHaveBeenCalledWith('CONTRACT', 'contract-123')
    fireEvent.click(screen.getByText('Inspect recorded state'))
    expect(screen.getByText(/"status": "ACTIVE"/)).toBeInTheDocument()
  })
})
