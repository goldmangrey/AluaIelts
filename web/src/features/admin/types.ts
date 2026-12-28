export type AdminPeriod = 'today' | 'yesterday' | '7d' | '30d' | '90d' | 'custom';

export interface AdminMeta {
  generated_at: string;
  timezone: string;
  period: AdminPeriod;
  from: string;
  to: string;
  previous_from: string;
  previous_to: string;
  data_status: string;
}

export interface DeltaValue {
  delta: number | null;
  pct_change: number | null;
}

export interface FirebaseSnapshot {
  snapshot_date: string;
  total_firebase_users: number;
  matched_backend_users: number;
  firebase_only_users: number;
  captured_at: string;
}

export interface OverviewPoint {
  date: string;
  registrations: number;
  active_learners: number;
  completed_tests: number;
  ai_reviews: number;
  writing_evaluations: number;
}

export interface OverviewResponse {
  meta: AdminMeta;
  firebase_snapshot: FirebaseSnapshot | null;
  kpis: {
    backend_registered_users: number;
    new_registrations: number;
    new_registrations_delta: DeltaValue;
    activated_learners: number;
    activation_rate_pct?: number | null;
    first_completed_test_learners?: number;
    first_completed_test_rate_pct?: number | null;
    dau: number;
    wau: number;
    mau: number;
    retention_d1_pct: number | null;
    retention_d7_pct: number | null;
    retention_d30_pct: number | null;
    completed_tests: number;
    completed_tests_delta?: DeltaValue;
    ai_reviews: number;
    ai_reviews_delta?: DeltaValue;
    writing_evaluations: number;
    writing_evaluations_delta?: DeltaValue;
    ai_logical_requests: number;
    ai_input_tokens: number;
    ai_output_tokens: number;
    estimated_ai_cost_usd: string | null;
    actual_ai_cost_usd: string | null;
    cache_hit_rate: number | null;
  };
  timeseries?: OverviewPoint[];
}

export interface AdminUserItem {
  learner_id: string;
  registered_at: string;
  last_activity_at: string | null;
  completed_tests: number;
  ai_reviews_count: number;
  writing_count: number;
  acquisition_source: string;
}

export interface UsersResponse {
  meta: AdminMeta;
  items: AdminUserItem[];
  pagination: { page: number; page_size: number; total: number };
}

export interface AcquisitionItem {
  source: string;
  medium: string | null;
  campaign: string | null;
  source_medium: string;
  registrations: number;
}

export interface AcquisitionResponse {
  meta: AdminMeta;
  touch: 'first' | 'last';
  total_registrations: number;
  attributed_registrations: number;
  attribution_coverage_pct?: number | null;
  items: AcquisitionItem[];
}

export interface RetentionBucket {
  cohort_size: number;
  retained: number;
  rate_pct: number | null;
  matured: boolean;
}

export interface RetentionCohortCell {
  retained: number;
  eligible: number;
  rate_pct: number | null;
  mature: boolean;
}

export interface RetentionCohortRow {
  cohort_week: string;
  size: number;
  d1: RetentionCohortCell;
  d7: RetentionCohortCell;
  d14: RetentionCohortCell;
  d30: RetentionCohortCell;
}

export interface RetentionResponse {
  meta: AdminMeta;
  summary: Record<'d1' | 'd7' | 'd14' | 'd30', RetentionBucket>;
  cohorts?: RetentionCohortRow[];
}

export interface LearningSeriesPoint {
  date: string;
  reading_completed: number;
  listening_completed: number;
  writing_submitted: number;
  unique_learners: number;
}

export interface LearningResponse {
  meta: AdminMeta;
  unique_learners: number;
  reading: { started: number; completed: number; completion_rate: number | null };
  listening: {
    started: number;
    completed: number;
    completion_rate: number | null;
    play_moment_used: number;
    loop_moment_used: number;
  };
  writing: { created: number; submitted: number; assessed: number };
  timeseries?: LearningSeriesPoint[];
}

export interface WritingResponse {
  meta: AdminMeta;
  attempts: number;
  submitted: number;
  assessed: number;
  invalid_response: number;
  rate_limited: number;
  provider_unavailable: number;
  pending: number;
  success_rate: number | null;
  avg_calls_per_assessed: number | null;
}

export interface SpeakingInterestResponse {
  meta: AdminMeta;
  page_views: number;
  unique_visitors: number;
  interest_events: number;
  speaking_sessions_enabled: boolean;
}

export interface AIOverviewResponse {
  meta: AdminMeta;
  logical_requests: number;
  provider_attempts: number;
  provider_failures: number;
  successful_generations: number;
  retry_count: number;
  fallback_count: number;
  personal_cache_hits: number;
  shared_cache_hits: number;
  single_flight_followers: number;
  avoided_generations: number;
  personal_cache_hit_rate: number | null;
  shared_cache_hit_rate: number | null;
  overall_cache_hit_rate: number | null;
  input_tokens: number;
  cached_input_tokens: number;
  output_tokens: number;
  reasoning_tokens: number;
  total_tokens: number;
  actual_cost_usd: string | null;
  estimated_cost_usd: string | null;
  full_paid_cost_usd: string | null;
  estimated_cost_kzt: string | null;
  estimated_cost_savings_usd: string | null;
  cost_coverage_pct: number | null;
  unknown_cost_attempts: number;
}

export interface ProviderBreakdownItem {
  provider: string;
  model: string;
  attempts: number;
  successes: number;
  failures: number;
  success_rate: number | null;
  fallback_count: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  avg_latency_ms: number | null;
  p95_latency_ms: number | null;
  actual_cost_usd: string | null;
  estimated_cost_usd: string | null;
  full_paid_cost_usd: string | null;
}

export interface AIProvidersResponse {
  meta: AdminMeta;
  items: ProviderBreakdownItem[];
}

export interface AICacheResponse {
  meta: AdminMeta;
  personal_hits: number;
  shared_hits: number;
  single_flight_followers: number;
  avoided_generations: number;
  personal_hit_rate: number | null;
  shared_hit_rate: number | null;
  overall_hit_rate: number | null;
  estimated_savings_usd: string | null;
  canary_percent: number;
}

export interface AICostsResponse {
  meta: AdminMeta;
  latest_event_at?: string | null;
  total_events?: number;
  actual_cost_usd: string | null;
  estimated_cost_usd: string | null;
  full_paid_cost_usd: string | null;
  estimated_cost_kzt: string | null;
  cost_coverage_pct: number | null;
  unknown_cost_attempts: number;
  by_provider: ProviderBreakdownItem[];
  by_module: Array<{
    module: string;
    attempts: number;
    estimated_cost_usd: string | null;
    full_paid_cost_usd: string | null;
  }>;
}
