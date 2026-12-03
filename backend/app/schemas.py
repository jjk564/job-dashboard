from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

# Skill Schemas
class SkillBase(BaseModel):
    name: str
    category: str = "general"
    proficiency: str = "intermediate"

class SkillCreate(SkillBase):
    pass

class SkillResponse(SkillBase):
    id: int

    class Config:
        from_attributes = True

# Activity Schemas
class ActivityCreate(BaseModel):
    activity_type: str  # status_change, note, interview, email, follow_up
    title: str
    details: Optional[str] = None

class ActivityResponse(BaseModel):
    id: int
    job_id: int
    activity_type: str
    title: str
    details: Optional[str] = None
    created_at: Optional[str] = None

    class Config:
        from_attributes = True

# Document Schemas
class TailoredDocCreate(BaseModel):
    doc_type: str = "cover_letter"
    content: str

class TailoredDocResponse(BaseModel):
    id: int
    job_id: int
    doc_type: str
    content: str
    created_at: Optional[str] = None

    class Config:
        from_attributes = True

# Job Schemas
class JobBase(BaseModel):
    title: str
    company: str
    location: Optional[str] = "Remote"
    workplace_type: Optional[str] = "remote"
    url: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = "USD"
    description: Optional[str] = None
    requirements: Optional[str] = None
    source: Optional[str] = "manual"
    status: Optional[str] = "TO_APPLY"
    priority: Optional[str] = "medium"
    notes: Optional[str] = None
    deadline: Optional[datetime] = None
    is_expired: Optional[bool] = False
    expired_at: Optional[datetime] = None
    expired_reason: Optional[str] = None
    contact_person: Optional[str] = None
    contact_email: Optional[str] = None

class JobCreate(JobBase):
    pass

class JobUpdate(BaseModel):
    title: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    workplace_type: Optional[str] = None
    url: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    description: Optional[str] = None
    requirements: Optional[str] = None
    source: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    fit_score: Optional[int] = None
    fit_breakdown: Optional[Dict[str, Any]] = None
    role_track: Optional[str] = None
    role_level: Optional[str] = None
    role_discipline: Optional[str] = None
    notes: Optional[str] = None
    applied_at: Optional[datetime] = None
    deadline: Optional[datetime] = None
    is_expired: Optional[bool] = None
    expired_at: Optional[datetime] = None
    expired_reason: Optional[str] = None
    contact_person: Optional[str] = None
    contact_email: Optional[str] = None
    autopilot_status: Optional[str] = None
    autopilot_reason: Optional[str] = None
    answers: Optional[List[Dict[str, Any]]] = None
    bot_traps: Optional[List[Dict[str, Any]]] = None

class JobResponse(BaseModel):
    id: int
    title: str
    company: str
    location: Optional[str] = None
    workplace_type: Optional[str] = None
    url: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = "USD"
    description: Optional[str] = None
    requirements: Optional[str] = None
    source: Optional[str] = None
    status: str
    priority: str
    fit_score: Optional[int] = None
    fit_breakdown: Optional[Dict[str, Any]] = None
    role_track: Optional[str] = None
    role_level: Optional[str] = None
    role_discipline: Optional[str] = None
    notes: Optional[str] = None
    applied_at: Optional[str] = None
    deadline: Optional[str] = None
    is_expired: Optional[bool] = False
    expired_at: Optional[str] = None
    expired_reason: Optional[str] = None
    contact_person: Optional[str] = None
    contact_email: Optional[str] = None
    autopilot_status: Optional[str] = None
    autopilot_reason: Optional[str] = None
    answers: Optional[List[Dict[str, Any]]] = []
    bot_traps: Optional[List[Dict[str, Any]]] = []
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    activities: Optional[List[ActivityResponse]] = []
    tailored_documents: Optional[List[TailoredDocResponse]] = []

    class Config:
        from_attributes = True

# Profile Schemas
class ProfileBase(BaseModel):
    full_name: Optional[str] = ""
    email: Optional[str] = ""
    phone: Optional[str] = ""
    location: Optional[str] = ""
    street_address: Optional[str] = ""
    zip_code: Optional[str] = ""
    current_company: Optional[str] = ""
    title: Optional[str] = ""
    summary: Optional[str] = ""
    linkedin_url: Optional[str] = ""
    github_url: Optional[str] = ""
    portfolio_url: Optional[str] = ""
    work_authorization: Optional[str] = "Authorized to work in the US without sponsorship"
    desired_salary: Optional[str] = ""
    notice_period: Optional[str] = "Immediate / 2 weeks"
    willing_to_relocate: Optional[bool] = False
    master_resume_text: Optional[str] = ""

class ProfileUpdate(ProfileBase):
    pass

class ProfileResponse(ProfileBase):
    id: int
    updated_at: Optional[str] = None

    class Config:
        from_attributes = True

# URL Import Schema
class URLImportRequest(BaseModel):
    url: str

class URLImportResponse(BaseModel):
    title: str
    company: str
    location: Optional[str] = "Remote"
    workplace_type: Optional[str] = "remote"
    url: str
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    description: str
    requirements: Optional[str] = None
    source: str = "url_import"
    bot_traps: Optional[List[Dict[str, Any]]] = []

# Match & Tailor Schemas
class MatchAnalysisResponse(BaseModel):
    score: int
    matched_skills: List[str]
    missing_skills: List[str]
    detected_requirements: List[str]
    summary: str

class GenerateDocumentRequest(BaseModel):
    doc_type: str = "cover_letter"  # cover_letter, resume_bullets, pitch
    tone: Optional[str] = "professional"  # professional, confident, concise
    custom_instructions: Optional[str] = None
    provider: Optional[str] = "template"  # template, gemini, openai, ollama
    api_key: Optional[str] = None

class GenerateDocumentResponse(BaseModel):
    doc_type: str
    content: str
    provider_used: str

class AutofillPayloadResponse(BaseModel):
    first_name: str
    last_name: str
    full_name: str
    email: str
    phone: str
    location: str
    linkedin_url: str
    github_url: str
    portfolio_url: str
    work_authorization: str
    desired_salary: str
    notice_period: str
    summary: str
    cover_letter_snippet: str


# Search Profile Schemas (Multi-Profile per-user search & scoring criteria)
class SearchProfileBase(BaseModel):
    name: str
    is_default: Optional[bool] = False
    keywords: List[str] = Field(default_factory=list)
    target_companies: List[str] = Field(default_factory=list)
    track: str = "ic"  # ic, manager, either
    levels: List[str] = Field(default_factory=list)  # junior, mid, senior, staff, principal, fellow, manager, senior_manager, director, vp, cxo
    remote_pref: str = "any"  # remote, hybrid, onsite, any
    location: Optional[str] = ""
    radius_miles: Optional[int] = 50
    min_salary: Optional[float] = None
    include_undisclosed_salary: Optional[bool] = True
    us_only: Optional[bool] = True


class SearchProfileCreate(SearchProfileBase):
    pass


class SearchProfileUpdate(BaseModel):
    name: Optional[str] = None
    is_default: Optional[bool] = None
    keywords: Optional[List[str]] = None
    target_companies: Optional[List[str]] = None
    track: Optional[str] = None
    levels: Optional[List[str]] = None
    remote_pref: Optional[str] = None
    location: Optional[str] = None
    radius_miles: Optional[int] = None
    min_salary: Optional[float] = None
    include_undisclosed_salary: Optional[bool] = None
    us_only: Optional[bool] = None


class SearchProfileResponse(SearchProfileBase):
    id: int
    user_id: str = "default"
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    class Config:
        from_attributes = True


class DirectivesResponse(BaseModel):
    companies: List[str]
    keywords: List[str]
    profiles_count: int


class IngestJobItem(BaseModel):
    id: Optional[str] = None
    title: str
    company: str
    url: Optional[str] = None
    location: Optional[str] = "Remote"
    remote_type: Optional[str] = None
    workplace_type: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    description: Optional[str] = ""
    source: Optional[str] = None
    source_site: Optional[str] = None


class IngestBatchRequest(BaseModel):
    jobs: List[IngestJobItem]
    source: Optional[str] = "scraper"
    batch_number: Optional[int] = 1
    is_final: Optional[bool] = True
    search_term: Optional[str] = None


# Autopilot Schemas
class AutopilotConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    interval_minutes: Optional[int] = None
    search_profile_id: Optional[int] = None
    sources: Optional[List[str]] = None
    min_discover_score: Optional[int] = None
    min_auto_apply_score: Optional[int] = None
    max_jobs_per_run: Optional[int] = None
    auto_submit: Optional[bool] = None
    headless: Optional[bool] = None
    require_full_qa_confidence: Optional[bool] = None
    ai_provider: Optional[str] = None
    qa_api_key: Optional[str] = None
    qa_model: Optional[str] = None
    blocked_companies: Optional[List[str]] = None
    imap_server: Optional[str] = None
    imap_email: Optional[str] = None
    imap_password: Optional[str] = None


class AutopilotConfigResponse(BaseModel):
    id: int
    enabled: bool
    interval_minutes: int
    search_profile_id: Optional[int] = None
    sources: List[str] = Field(default_factory=lambda: ["all"])
    min_discover_score: int = 50
    min_auto_apply_score: int = 70
    max_jobs_per_run: int = 15
    auto_submit: bool = True
    headless: bool = True
    require_full_qa_confidence: bool = True
    ai_provider: str = "hadoku"
    qa_api_key_configured: bool = False
    qa_model: str = ""
    blocked_companies: List[str] = Field(default_factory=list)
    imap_server: str = "imap.gmail.com"
    imap_email: str = ""
    imap_password_configured: bool = False
    last_run_at: Optional[str] = None
    last_run_summary: Optional[Dict[str, Any]] = None
    updated_at: Optional[str] = None
    is_running: Optional[bool] = False


class AutopilotRunRequest(BaseModel):
    scrape_new: Optional[bool] = True
    process_existing_queue: Optional[bool] = True
    search_profile_id: Optional[int] = None
    query_override: Optional[str] = None
    source_override: Optional[str] = None
    min_discover_score: Optional[int] = None
    min_auto_apply_score: Optional[int] = None
    max_jobs: Optional[int] = None
    auto_submit: Optional[bool] = None
    headless: Optional[bool] = None
    require_full_qa_confidence: Optional[bool] = None
    ai_provider: Optional[str] = None
    api_key: Optional[str] = None


