export type JobStatus = 
  | 'TO_APPLY' 
  | 'APPLIED' 
  | 'INTERVIEWING' 
  | 'OFFER' 
  | 'REJECTED' 
  | 'ARCHIVED'
  | 'WISHLIST';

export type Priority = 'low' | 'medium' | 'high';

export type RoleTrack = 'ic' | 'manager' | 'unknown';
export type IcLevel = 'junior' | 'mid' | 'senior' | 'staff' | 'principal' | 'fellow';
export type ManagerLevel = 'manager' | 'senior_manager' | 'director' | 'vp' | 'cxo';
export type RoleLevel = IcLevel | ManagerLevel;
export type RoleDiscipline = 'eng' | 'adjacent' | 'unknown';

export interface SearchProfile {
  id: number;
  user_id?: string;
  name: string;
  is_default: boolean;
  keywords: string[];
  target_companies: string[];
  track: 'ic' | 'manager' | 'either';
  levels: RoleLevel[];
  remote_pref: 'remote' | 'hybrid' | 'onsite' | 'any';
  location: string;
  radius_miles: number;
  min_salary?: number | null;
  include_undisclosed_salary: boolean;
  us_only: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface Activity {
  id: number;
  job_id: number;
  activity_type: string;
  title: string;
  details?: string;
  created_at?: string;
}

export interface TailoredDocument {
  id: number;
  job_id: number;
  doc_type: string;
  content: string;
  created_at?: string;
}

export interface FitBreakdown {
  score: number;
  matched_skills: string[];
  missing_skills: string[];
  detected_requirements: string[];
  role_track?: RoleTrack;
  role_level?: RoleLevel | null;
  score_breakdown?: {
    keyword_match: number;
    title_match: number;
    level_match: number;
    remote_match: number;
  };
  summary: string;
}

export interface AnsweredQuestion {
  question: string;
  answer: string;
  category: string;
  confidence: 'high' | 'medium' | 'manual_needed';
}

export interface BotTrap {
  type: 'human_check' | 'ai_honeypot';
  severity: 'high' | 'medium';
  trigger_phrase?: string | null;
  target_field?: string | null;
  excerpt: string;
  action_required: string;
}

export interface ScamSignal {
  code: string;
  severity: 'high' | 'medium';
  reason: string;
}

export interface Job {
  id: number;
  title: string;
  company: string;
  location?: string;
  workplace_type?: string;
  url?: string;
  salary_min?: number;
  salary_max?: number;
  salary_currency?: string;
  description?: string;
  requirements?: string;
  source?: string;
  status: JobStatus;
  priority: Priority;
  fit_score?: number;
  fit_breakdown?: FitBreakdown;
  role_track?: RoleTrack;
  role_level?: RoleLevel | null;
  role_discipline?: RoleDiscipline;
  notes?: string;
  applied_at?: string;
  deadline?: string | null;
  is_expired?: boolean;
  expired_at?: string | null;
  expired_reason?: string | null;
  contact_person?: string;
  contact_email?: string;
  autopilot_status?: 'pending' | 'processing' | 'auto_applied' | 'needs_manual_apply' | 'skipped' | null;
  autopilot_reason?: string | null;
  answers?: AnsweredQuestion[];
  bot_traps?: BotTrap[];
  created_at?: string;
  updated_at?: string;
  activities?: Activity[];
  tailored_documents?: TailoredDocument[];
}

export interface AutopilotJobResult {
  job_id: number;
  title: string;
  company: string;
  fit_score?: number;
  outcome: 'auto_applied' | 'needs_manual_apply' | 'skipped_expired';
  status: JobStatus;
  reason: string;
  documents_generated: boolean;
  questions_answered: number;
}

export interface AutopilotRunSummary {
  started_at: string;
  finished_at: string;
  duration_seconds: number;
  search_profile_used: string;
  scraped_count: number;
  sources_breakdown?: Record<string, number>;
  imported_count: number;
  processed_count: number;
  resumes_generated: number;
  cover_letters_generated: number;
  questions_answered: number;
  auto_applied_count: number;
  routed_to_need_to_apply_count: number;
  skipped_expired_count: number;
  job_results: AutopilotJobResult[];
}

export interface AutopilotConfig {
  id: number;
  enabled: boolean;
  interval_minutes: number;
  search_profile_id?: number | null;
  sources: string[];
  min_discover_score: number;
  min_auto_apply_score: number;
  max_jobs_per_run: number;
  auto_submit: boolean;
  headless: boolean;
  require_full_qa_confidence: boolean;
  ai_provider: string;
  qa_api_key?: string;
  qa_api_key_configured?: boolean;
  qa_model?: string;
  blocked_companies: string[];
  imap_server?: string;
  imap_email?: string;
  imap_password?: string;
  imap_password_configured?: boolean;
  last_run_at?: string | null;
  last_run_summary?: AutopilotRunSummary | null;
  updated_at?: string | null;
  is_running?: boolean;
}

export interface Profile {
  id?: number;
  full_name: string;
  email: string;
  phone: string;
  location: string;
  street_address?: string;
  zip_code?: string;
  current_company?: string;
  title: string;
  summary: string;
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
  work_authorization: string;
  desired_salary: string;
  notice_period: string;
  willing_to_relocate?: boolean;
  master_resume_text: string;
  updated_at?: string;
}

export interface Skill {
  id: number;
  name: string;
  category: string;
  proficiency: 'beginner' | 'intermediate' | 'expert';
}

export interface DiscoveredJob {
  title: string;
  company: string;
  location?: string;
  workplace_type?: string;
  url: string;
  salary_min?: number;
  salary_max?: number;
  salary_currency?: string;
  tags?: string[];
  description: string;
  source: string;
  role_track?: RoleTrack;
  role_level?: RoleLevel | null;
  role_discipline?: RoleDiscipline;
  bot_traps?: BotTrap[];
  scam_risk?: 'high' | 'medium' | 'low';
  scam_score?: number;
  scam_signals?: ScamSignal[];
}

export interface Metrics {
  funnel: {
    total_tracked: number;
    wishlist: number;
    to_apply: number;
    applied: number;
    interviewing: number;
    offer: number;
    rejected: number;
    response_rate_percent: number;
    interview_rate_percent: number;
  };
  top_demanded_skills: { name: string; count: number }[];
  workplace_distribution: Record<string, number>;
}

export interface AutofillPayload {
  first_name: string;
  last_name: string;
  full_name: string;
  email: string;
  phone: string;
  location: string;
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
  work_authorization: string;
  desired_salary: string;
  notice_period: string;
  summary: string;
  cover_letter_snippet: string;
}

// Isolated High-Signal Mode types
export type HighSignalTier = 'tier_1_swe' | 'tier_2_hybrid' | 'tier_3_broad';
export type HighSignalTargetStatus = 'queued' | 'applied' | 'outreach_sent' | 'interviewing' | 'offer' | 'archived';
export type OutreachRole = 'engineer' | 'hiring_manager' | 'recruiter';
export type OutreachChannel = 'linkedin' | 'email' | 'github' | 'other';
export type OutreachStatus = 'draft' | 'sent' | 'followed_up' | 'replied' | 'no_response';

export interface HighSignalConfig {
  id: number;
  daily_app_cap: number;
  weekly_app_cap: number;
  max_posting_age_days: number;
  min_signal_score: number;
  enabled_tiers: HighSignalTier[];
  avoid_reposts: boolean;
  sources: string[];
  target_keywords: string[];
  location: string;
  include_remote: boolean;
  last_run_at?: string | null;
  last_run_summary?: HighSignalCopilotSummary | null;
  updated_at?: string | null;
}

export interface PacingStatus {
  daily_used: number;
  daily_cap: number;
  daily_remaining: number;
  weekly_used: number;
  weekly_cap: number;
  weekly_remaining: number;
  is_daily_capped: boolean;
  is_weekly_capped: boolean;
  queued_count: number;
  outreach_drafts: number;
  outreach_sent: number;
  follow_ups_due: number;
}

export interface PortfolioProject {
  id: number;
  name: string;
  tagline: string;
  problem_statement: string;
  architecture_summary: string;
  tech_stack: string[];
  github_url: string;
  live_url: string;
  test_proof: string;
  measurable_outcomes: string;
  is_featured: boolean;
  display_order: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface OutreachTouchpoint {
  id: number;
  target_id: number;
  contact_name: string;
  contact_role: OutreachRole;
  contact_url: string;
  channel: OutreachChannel;
  message_draft: string;
  status: OutreachStatus;
  sent_at?: string | null;
  follow_up_due_at?: string | null;
  notes: string;
  created_at?: string | null;
  updated_at?: string | null;
  target_title?: string;
  target_company?: string;
  target_url?: string;
}

export interface HighSignalTarget {
  id: number;
  linked_job_id?: number | null;
  title: string;
  company: string;
  location: string;
  workplace_type: string;
  url: string;
  source: string;
  description: string;
  posted_at?: string | null;
  age_days?: number | null;
  is_repost_suspect: boolean;
  target_tier: HighSignalTier;
  signal_score: number;
  fit_score: number;
  freshness_score: number;
  matched_skills: string[];
  matched_project_ids: number[];
  tailored_swe_resume: string;
  tailored_cover_letter: string;
  status: HighSignalTargetStatus;
  applied_at?: string | null;
  notes: string;
  created_at?: string | null;
  updated_at?: string | null;
  touchpoints: OutreachTouchpoint[];
}

export interface HighSignalCopilotSummary {
  started_at: string;
  finished_at: string;
  capped: boolean;
  message: string;
  scanned_count: number;
  filtered_stale_or_repost: number;
  filtered_tier_mismatch: number;
  filtered_scam_risk?: number;
  queued_new_count: number;
  queued_targets: {
    id: number;
    title: string;
    company: string;
    target_tier: HighSignalTier;
    signal_score: number;
    freshness_score: number;
  }[];
  pacing: PacingStatus;
}

export interface HighSignalAnalytics {
  total_targets: number;
  warm_outreach: {
    applied: number;
    interviewing: number;
    interview_rate_percent: number;
  };
  cold_only: {
    applied: number;
    interviewing: number;
    interview_rate_percent: number;
  };
  outreach_reply_rate_percent: number;
  outreach_sent_total: number;
  tier_breakdown: Record<string, { total: number; applied: number; interviewing: number }>;
}

export interface RecruiterVerificationResult {
  input: string;
  extracted_address: string;
  domain: string;
  likely_official_domain?: string | null;
  verdict: 'scam_likely' | 'suspicious' | 'verified_in_pipeline' | 'unverified';
  verdict_label: string;
  risk_score: number;
  matched_applications: {
    id: number;
    title: string;
    company: string;
    status: string;
    url: string;
    applied_at?: string | null;
    source_table: 'pipeline' | 'high_signal';
  }[];
  rdap: {
    checked: boolean;
    domain: string;
    registered_at?: string | null;
    age_days?: number | null;
    registrar?: string | null;
  };
  findings: {
    severity: 'critical' | 'high' | 'medium' | 'ok';
    title: string;
    detail: string;
  }[];
}

export interface PipelineScamAuditItem {
  id: number;
  title: string;
  company: string;
  status: string;
  source: string;
  url: string;
  applied_at?: string | null;
  risk_level: 'high' | 'medium' | 'low';
  risk_score: number;
  signals: ScamSignal[];
}
