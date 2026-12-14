"""Pydantic request/response schemas for isolated High-Signal Mode endpoints."""
from typing import List, Optional
from pydantic import BaseModel, Field


class HighSignalConfigUpdate(BaseModel):
    daily_app_cap: Optional[int] = Field(None, ge=1, le=25)
    weekly_app_cap: Optional[int] = Field(None, ge=1, le=100)
    max_posting_age_days: Optional[int] = Field(None, ge=1, le=60)
    min_signal_score: Optional[int] = Field(None, ge=0, le=100)
    enabled_tiers: Optional[List[str]] = None
    avoid_reposts: Optional[bool] = None
    sources: Optional[List[str]] = None
    target_keywords: Optional[List[str]] = None
    location: Optional[str] = None
    include_remote: Optional[bool] = None


class PortfolioProjectCreate(BaseModel):
    name: str
    tagline: Optional[str] = ""
    problem_statement: Optional[str] = ""
    architecture_summary: Optional[str] = ""
    tech_stack: List[str] = Field(default_factory=list)
    github_url: Optional[str] = ""
    live_url: Optional[str] = ""
    test_proof: Optional[str] = ""
    measurable_outcomes: Optional[str] = ""
    is_featured: Optional[bool] = True
    display_order: Optional[int] = 0


class PortfolioProjectUpdate(BaseModel):
    name: Optional[str] = None
    tagline: Optional[str] = None
    problem_statement: Optional[str] = None
    architecture_summary: Optional[str] = None
    tech_stack: Optional[List[str]] = None
    github_url: Optional[str] = None
    live_url: Optional[str] = None
    test_proof: Optional[str] = None
    measurable_outcomes: Optional[str] = None
    is_featured: Optional[bool] = None
    display_order: Optional[int] = None


class HighSignalTargetCreate(BaseModel):
    title: str
    company: str
    location: Optional[str] = "Remote"
    workplace_type: Optional[str] = "remote"
    url: Optional[str] = ""
    source: Optional[str] = "manual"
    description: Optional[str] = ""
    posted_at: Optional[str] = None
    notes: Optional[str] = ""


class HighSignalTargetUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    force_over_cap: Optional[bool] = False


class OutreachTouchpointCreate(BaseModel):
    target_id: int
    contact_name: Optional[str] = ""
    contact_role: Optional[str] = "engineer"  # engineer | hiring_manager | recruiter
    contact_url: Optional[str] = ""
    channel: Optional[str] = "linkedin"  # linkedin | email | github | other
    message_draft: Optional[str] = None
    notes: Optional[str] = ""


class OutreachTouchpointUpdate(BaseModel):
    contact_name: Optional[str] = None
    contact_role: Optional[str] = None
    contact_url: Optional[str] = None
    channel: Optional[str] = None
    message_draft: Optional[str] = None
    status: Optional[str] = None  # draft | sent | followed_up | replied | no_response
    notes: Optional[str] = None


class OutreachDraftRequest(BaseModel):
    target_id: int
    contact_role: str = "engineer"
    contact_name: Optional[str] = ""


class HighSignalCopilotRunRequest(BaseModel):
    force_refresh: bool = False
    query_override: Optional[str] = None


class RecruiterVerifyRequest(BaseModel):
    sender: str
    company: Optional[str] = None

