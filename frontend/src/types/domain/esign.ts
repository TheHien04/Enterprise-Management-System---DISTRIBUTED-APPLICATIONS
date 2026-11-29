export interface EsignSession {
  id: string
  document_type: string
  document_id: string
  status: string
  provider_ref?: string | null
  created_at: string
  updated_at: string
}
