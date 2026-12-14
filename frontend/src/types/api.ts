export interface ApiErrorPayload {
  error?: {
    code: string;
    message: string;
    details?: unknown;
  };
  detail?: string | Array<{ msg?: string; loc?: unknown[] }>;
}

export interface HealthResponse {
  status: string;
  environment: string;
  database: {
    status: string;
    detail: string;
  };
  llm: {
    primary_provider: string;
    primary_model: string;
    primary_configured: boolean;
    fallback_provider: string;
    fallback_model: string;
    fallback_configured: boolean;
  };
}

export interface UserProfile {
  id: string;
  email: string;
  created_at: string;
  updated_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface ResearchCreatePayload {
  original_request: string;
  role?: string;
  alternative_job_titles?: string[];
  location?: string;
  comparison_location?: string;
  seniority?: string;
  work_mode?: string;
  employment_type?: string;
  currency?: string;
  date_range?: string;
}

export interface ResearchComparePayload {
  role: string;
  location: string;
  comparison_location: string;
  seniority?: string;
  work_mode?: string;
  currency?: string;
  date_range?: string;
}

export type ResearchStatus =
  | "pending"
  | "running"
  | "pending_clarification"
  | "pending_plan_approval"
  | "completed"
  | "completed_limited"
  | "insufficient_data"
  | "failed";

export interface SearchPlan {
  target_role?: string;
  alternative_job_titles?: string[];
  location?: string;
  comparison_location?: string | null;
  seniority?: string;
  work_mode?: string;
  employment_type?: string;
  search_keywords?: string[];
  skill_keywords?: string[];
  date_range?: string;
  currency?: string;
  search_breadth?: "narrow" | "standard" | "broad";
  planned_results?: number;
  assumptions?: string[];
}

export interface ClarificationData {
  questions?: string[];
  answers?: Record<string, unknown>;
}

export interface ResearchRun {
  id: string;
  user_id: string;
  original_request: string;
  normalized_request: string | null;
  status: ResearchStatus | string;
  current_step: string | null;
  thread_id: string | null;
  role: string | null;
  location: string | null;
  comparison_location: string | null;
  seniority: string | null;
  work_mode: string | null;
  currency: string | null;
  date_range: string | null;
  clarification_data: ClarificationData | null;
  search_plan: SearchPlan | null;
  search_plan_edits: Record<string, unknown> | null;
  postings_fetched: number;
  duplicates_removed: number;
  retry_count: number;
  primary_provider: string | null;
  fallback_provider: string | null;
  actual_provider_used: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResearchListResponse {
  items: ResearchRun[];
  total: number;
}

export interface JobPosting {
  id: string;
  research_id: string;
  provider: string;
  external_job_id: string;
  title: string;
  company: string | null;
  location: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  salary_period: string | null;
  employment_type: string | null;
  posted_at: string | null;
  source_url: string | null;
  created_at: string;
}

export interface ResearchEvent {
  id: string;
  research_id: string;
  event_type: string;
  step_name: string | null;
  message: string;
  event_metadata: Record<string, unknown> | null;
  provider: string | null;
  duration_ms: number | null;
  created_at: string;
}

export interface EvidenceReference {
  evidence_id: string;
  finding: string;
  source_job_title: string;
  employer: string;
  location: string;
  source_url: string;
  supporting_values: Record<string, unknown>;
  method: string;
  sample_size: number;
  confidence_level: "high" | "medium" | "low";
  limitations: string;
}

export interface SalaryCurrencyGroup {
  currency: string;
  pay_period: string;
  sample_size: number;
  clean_sample_size: number;
  outlier_count: number;
  outlier_values: number[];
  min: number;
  p25: number;
  median: number;
  p75: number;
  max: number;
}

export interface SkillFrequency {
  skill: string;
  count: number;
  percentage: number;
  matched_variants: string[];
}

export interface EmployerSummary {
  employer: string;
  posting_count: number;
  titles: Record<string, number>;
}

export interface LocationComparisonResult {
  primary_location: string;
  comparison_location: string;
  primary_volume: number;
  comparison_volume: number;
  comparison_insufficient_data?: boolean;
  primary_disclosure_rate: number;
  comparison_disclosure_rate: number;
  primary_salary_groups: SalaryCurrencyGroup[];
  comparison_salary_groups: SalaryCurrencyGroup[];
  same_currency_comparable: boolean;
  salary_comparison_note: string;
  primary_top_skills: string[];
  comparison_top_skills: string[];
  primary_top_employers: string[];
  comparison_top_employers: string[];
  limitation: string;
}

export interface MarketBriefJson {
  report_metadata: {
    research_id?: string;
    thread_id?: string;
    role?: string;
    location?: string;
    limited_sample?: boolean;
  };
  original_research_question: string;
  executive_summary: string;
  hiring_outlook: {
    classification: "Favourable" | "Competitive" | "Hard to fill";
    justification: string;
  };
  research_scope_and_assumptions: Record<string, unknown>;
  job_posting_demand: {
    total_postings: number;
    title_distribution?: Record<string, number>;
    location_distribution?: Record<string, number>;
    seniority_distribution?: Record<string, number>;
    work_mode_distribution?: Record<string, number>;
    date_trend?: Record<string, number>;
  };
  compensation_and_salary_methodology: {
    total_postings?: number;
    disclosed_count?: number;
    disclosure_rate_percent?: number;
    currency_groups: SalaryCurrencyGroup[];
    methodology: string;
  };
  salary_disclosure_rate_percent: number;
  in_demand_skills: SkillFrequency[];
  top_employers: EmployerSummary[];
  seniority_and_work_mode_breakdowns: {
    seniority: Record<string, number>;
    work_mode: Record<string, number>;
  };
  location_comparison: LocationComparisonResult | null;
  market_observations: string[];
  recommendations: string[];
  confidence_and_sample_sizes: {
    total_postings: number;
    salary_disclosed: number;
    confidence: "high" | "medium" | "low";
  };
  evidence_references: EvidenceReference[];
  limitations_and_missing_data: string[];
  data_source_and_collection_date: {
    provider?: string;
    collected_at?: string;
  };
  llm_provider_metadata: {
    provider_used?: string;
    model_used?: string;
    used_fallback?: boolean;
    retry_count?: number;
    attempt_count?: number;
    latency_ms?: number;
    fallback_reason?: string | null;
  };
}

export interface MarketReport {
  id: string;
  research_id: string;
  report_json: MarketBriefJson | null;
  report_markdown: string | null;
  pdf_path: string | null;
  created_at: string;
}

export interface UserPreferences {
  id: string;
  user_id: string;
  preferred_locations: string[];
  preferred_currency: string | null;
  preferred_seniority: string | null;
  preferred_work_mode: string | null;
  preferred_job_titles: string[];
  skill_alias_preferences: Record<string, string>;
  other_preferences: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export type UserPreferencesUpdatePayload = Omit<
  UserPreferences,
  "id" | "user_id" | "created_at" | "updated_at"
>;
