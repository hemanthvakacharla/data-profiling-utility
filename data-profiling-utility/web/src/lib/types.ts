// Shared API types — mirrors the FastAPI backend contract.

export interface Envelope<T> {
  success: boolean
  data: T | null
  error: { code: string; message: string; details?: unknown } | null
  correlationId: string
}

export interface LamLogStatus {
  available: boolean
  buffered_events?: number
  message?: string
}

export interface Health {
  status: string
  app: string
  version: string
  environment: string
  lamlog: LamLogStatus
}

export interface AuthUser {
  user_id: string
  display_name: string
  email: string | null
  roles: string[]
  auth_method: string
}

export interface AuthStatus {
  authenticated: boolean
  user: AuthUser | null
  entraConfigured: boolean
  devAuthEnabled: boolean
}

export type AuthMode =
  | 'entra_mfa'
  | 'entra_service_principal'
  | 'managed_identity'
  | 'sql_login'

export interface ConnectionRequest {
  connection_name?: string
  server_type?: string
  server: string
  database?: string
  auth_mode: AuthMode
  encrypt: boolean
  trust_server_certificate: boolean
  connection_timeout: number
}

export interface TestConnectionResult {
  status: 'succeeded' | 'failed'
  server: string
  authenticated_identity: string | null
  latency_ms: number | null
  server_version: string | null
  encryption: string | null
  error_category: string | null
  error_code: string | null
  guidance: string | null
  correlation_id: string
}

export interface DatabaseInfo {
  name: string
  status: string | null
  read_only: boolean
  accessible: boolean
}

export interface DatabasesResult {
  databases: DatabaseInfo[]
}

export interface SchemaInfo {
  name: string
  table_count: number
  view_count: number
}

export interface ObjectInfo {
  schema_name: string
  name: string
  object_type: string // TABLE | VIEW
  column_count: number
  estimated_rows: number | null
}

export interface ObjectsResult {
  schemas: SchemaInfo[]
  objects: ObjectInfo[]
}

// --- Profiling runs ---

export type RunState = 'created' | 'running' | 'completed' | 'failed'

export type PrivacyRisk = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' | 'INFORMATIONAL'

export interface RunObjectRef {
  schema_name: string
  table: string
}

export interface RunOptions {
  sample_rows: number
  confidence_threshold: number
}

export interface RunRequest {
  server: string
  database: string
  objects: RunObjectRef[]
  options: RunOptions
}

export interface RunStatus {
  run_id: string
  status: RunState
  phase: string
  objects_total: number
  objects_completed: number
  percent: number
  started_at: string | null
  completed_at: string | null
  server: string
  database: string
  error_message_safe: string | null
  correlation_id: string
}

export interface RunsResult {
  runs: RunStatus[]
}

export interface RunSummary {
  tables_profiled: number
  columns_profiled: number
  rows_evaluated: number
  sensitive_columns: number
  by_classification: Record<string, number>
  by_risk: Record<string, number>
  duration_ms: number
}

export interface ColumnResult {
  schema_name: string
  table_name: string
  column_name: string
  source_data_type: string
  classification: string
  sensitive_type: string
  confidence_score: number // 0-100
  confidence_band: string
  privacy_risk_level: PrivacyRisk
  detection_methods: string[]
  matched_rule_ids: string[]
  evidence_summary: string // already masked — safe to show
  recommended_action: string
  sample_count: number
  regex_match_percentage: number
  validator_pass_percentage: number
  uniqueness_ratio: number
}

export interface TableFinding {
  schema_name: string
  table_name: string
  combined_risk: PrivacyRisk
  contributing_columns: string[]
  quasi_identifier_groups: string[]
  narrative: string
}

export interface RunResults {
  run_id: string
  summary: RunSummary
  columns: ColumnResult[]
  findings: TableFinding[]
}

export interface SensitiveResult {
  findings: ColumnResult[]
  count: number
}

export interface LamLogEvent {
  timestamp_utc: string
  level: string
  event_type: string
  operation: string
  correlation_id: string | null
  run_id: string | null
  user_id: string | null
  server: string | null
  database: string | null
  status: string | null
  error_category: string | null
  error_code: string | null
  error_message_safe: string | null
  duration_ms: number | null
  extra: Record<string, unknown>
  [key: string]: unknown
}

export interface LamLogQueryResult {
  events: LamLogEvent[]
  count: number
  availability: LamLogStatus
}

export interface LamLogSummary {
  errors: number
  warnings: number
  by_level: Record<string, number>
  top_error_categories: { error_category: string | null; count: number }[]
  availability: LamLogStatus
}

export interface LamLogFilters {
  level?: string
  event_type?: string
  correlation_id_filter?: string
  run_id?: string
  server?: string
  database?: string
  status?: string
  error_code?: string
  text?: string
  limit?: number
  offset?: number
}
