export type ComponentStatus = 'ok' | 'degraded' | 'unavailable'
export interface OutboxHealth {
  status: ComponentStatus
  latency_ms: number | null
  pending: number | null
  dead_letters: number | null
  oldest_pending_age_seconds: number | null
  workflow_callbacks_pending?: number | null
  workflow_callbacks_dead_letters?: number | null
  workflow_callbacks_oldest_age_seconds?: number | null
  detail?: string | null
}
export interface ConsumerHealth {
  status: 'starting' | 'running' | 'stopped' | ComponentStatus
  lag_status: 'starting' | ComponentStatus
  lag: number | null
  dead_letters: number | null
  processed: number | null
  assigned_partitions: number | null
  lag_sampled_at: string | null
}
export interface SystemComponent {
  id: string
  name: string
  group: 'edge' | 'domain' | 'consumer' | 'infrastructure'
  status: ComponentStatus
  latency_ms: number | null
  detail?: string | null
  outbox: OutboxHealth | null
  consumer: ConsumerHealth | null
  dlq_retained_records?: number | null
}
export interface ObservabilityOverview {
  sampled_at: string
  overall_status: ComponentStatus
  components: SystemComponent[]
  summary: {
    healthy_components: number
    total_components: number
    pending_outbox_events: number
    dead_letter_events: number
    outbox_sources_reporting: number
    outbox_sources_total: number
    consumer_lag: number | null
    consumer_lag_sources_reporting: number
    consumer_lag_sources_total: number
    consumer_dead_letter_events: number | null
    consumer_dlq_retained_records: number | null
  }
}
