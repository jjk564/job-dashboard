"""
Isolated SQLAlchemy models for High-Signal Mode.

These tables are completely separate from JobPulse's core tables (jobs, profiles,
skills, autopilot_configs, etc.) so High-Signal Mode operates as an opt-in
parallel workflow without altering existing JobPulse behavior.
"""
import json
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from .database import Base


def _safe_json(raw: str, default):
    if not raw:
        return default
    try:
        val = json.loads(raw)
        return val
    except Exception:
        return default


class HighSignalConfig(Base):
    """Stores caps, freshness thresholds, and tier preferences for High-Signal Mode."""
    __tablename__ = "high_signal_configs"

    id = Column(Integer, primary_key=True, index=True)
    daily_app_cap = Column(Integer, default=3)
    weekly_app_cap = Column(Integer, default=15)
    max_posting_age_days = Column(Integer, default=7)
    min_signal_score = Column(Integer, default=65)
    enabled_tiers_json = Column(Text, default='["tier_1_swe", "tier_2_hybrid"]')
    avoid_reposts = Column(Boolean, default=True)
    sources_json = Column(Text, default='["company_boards", "simplify", "bigtech", "hadoku"]')
    target_keywords_json = Column(
        Text,
        default='["Python", "SQL", "API", "Backend", "Automation", "FastAPI"]',
    )
    location = Column(String(255), default="")
    include_remote = Column(Boolean, default=True)
    last_run_at = Column(DateTime, nullable=True)
    last_run_summary_json = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "daily_app_cap": self.daily_app_cap if self.daily_app_cap is not None else 3,
            "weekly_app_cap": self.weekly_app_cap if self.weekly_app_cap is not None else 15,
            "max_posting_age_days": self.max_posting_age_days if self.max_posting_age_days is not None else 7,
            "min_signal_score": self.min_signal_score if self.min_signal_score is not None else 65,
            "enabled_tiers": _safe_json(self.enabled_tiers_json, ["tier_1_swe", "tier_2_hybrid"]),
            "avoid_reposts": bool(self.avoid_reposts) if self.avoid_reposts is not None else True,
            "sources": _safe_json(self.sources_json, ["company_boards", "simplify", "bigtech", "hadoku"]),
            "target_keywords": _safe_json(
                self.target_keywords_json,
                ["Python", "SQL", "API", "Backend", "Automation", "FastAPI"],
            ),
            "location": self.location or "",
            "include_remote": bool(self.include_remote) if self.include_remote is not None else True,
            "last_run_at": self.last_run_at.isoformat() if self.last_run_at else None,
            "last_run_summary": _safe_json(self.last_run_summary_json, None),
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class PortfolioProject(Base):
    """Featured 'Airtight Builds' with problem statement, architecture, and runnable proof."""
    __tablename__ = "portfolio_projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    tagline = Column(String(300), default="")
    problem_statement = Column(Text, default="")
    architecture_summary = Column(Text, default="")
    tech_stack_json = Column(Text, default="[]")
    github_url = Column(String(500), default="")
    live_url = Column(String(500), default="")
    test_proof = Column(String(500), default="")
    measurable_outcomes = Column(Text, default="")
    is_featured = Column(Boolean, default=True)
    display_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "tagline": self.tagline or "",
            "problem_statement": self.problem_statement or "",
            "architecture_summary": self.architecture_summary or "",
            "tech_stack": _safe_json(self.tech_stack_json, []),
            "github_url": self.github_url or "",
            "live_url": self.live_url or "",
            "test_proof": self.test_proof or "",
            "measurable_outcomes": self.measurable_outcomes or "",
            "is_featured": bool(self.is_featured) if self.is_featured is not None else True,
            "display_order": self.display_order or 0,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class HighSignalTarget(Base):
    """Curated, cap-respecting Focus Queue item for High-Signal Mode."""
    __tablename__ = "high_signal_targets"

    id = Column(Integer, primary_key=True, index=True)
    linked_job_id = Column(Integer, nullable=True, index=True)
    title = Column(String(255), nullable=False)
    company = Column(String(255), nullable=False)
    location = Column(String(255), default="Remote")
    workplace_type = Column(String(50), default="remote")
    url = Column(String(1024), nullable=True)
    source = Column(String(100), default="high_signal")
    description = Column(Text, default="")
    posted_at = Column(DateTime, nullable=True)
    age_days = Column(Integer, nullable=True)
    is_repost_suspect = Column(Boolean, default=False)
    target_tier = Column(String(50), default="tier_1_swe")  # tier_1_swe | tier_2_hybrid | tier_3_broad
    signal_score = Column(Integer, default=0)
    fit_score = Column(Integer, default=0)
    freshness_score = Column(Integer, default=55)
    matched_skills_json = Column(Text, default="[]")
    matched_project_ids_json = Column(Text, default="[]")
    tailored_swe_resume = Column(Text, default="")
    tailored_cover_letter = Column(Text, default="")
    status = Column(String(50), default="queued")  # queued | applied | outreach_sent | interviewing | offer | archived
    applied_at = Column(DateTime, nullable=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    touchpoints = relationship(
        "OutreachTouchpoint",
        back_populates="target",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "linked_job_id": self.linked_job_id,
            "title": self.title,
            "company": self.company,
            "location": self.location or "Remote",
            "workplace_type": self.workplace_type or "remote",
            "url": self.url or "",
            "source": self.source or "high_signal",
            "description": self.description or "",
            "posted_at": self.posted_at.isoformat() if self.posted_at else None,
            "age_days": self.age_days,
            "is_repost_suspect": bool(self.is_repost_suspect),
            "target_tier": self.target_tier or "tier_1_swe",
            "signal_score": self.signal_score or 0,
            "fit_score": self.fit_score or 0,
            "freshness_score": self.freshness_score if self.freshness_score is not None else 55,
            "matched_skills": _safe_json(self.matched_skills_json, []),
            "matched_project_ids": _safe_json(self.matched_project_ids_json, []),
            "tailored_swe_resume": self.tailored_swe_resume or "",
            "tailored_cover_letter": self.tailored_cover_letter or "",
            "status": self.status or "queued",
            "applied_at": self.applied_at.isoformat() if self.applied_at else None,
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "touchpoints": [t.to_dict() for t in (self.touchpoints or [])] if "touchpoints" in self.__dict__ else [],
        }


class OutreachTouchpoint(Base):
    """Warm outreach touchpoint linked to a High-Signal target (engineer, hiring manager, or recruiter)."""
    __tablename__ = "outreach_touchpoints"

    id = Column(Integer, primary_key=True, index=True)
    target_id = Column(Integer, ForeignKey("high_signal_targets.id"), nullable=False, index=True)
    contact_name = Column(String(255), default="")
    contact_role = Column(String(50), default="engineer")  # engineer | hiring_manager | recruiter
    contact_url = Column(String(500), default="")
    channel = Column(String(50), default="linkedin")  # linkedin | email | github | other
    message_draft = Column(Text, default="")
    status = Column(String(50), default="draft")  # draft | sent | followed_up | replied | no_response
    sent_at = Column(DateTime, nullable=True)
    follow_up_due_at = Column(DateTime, nullable=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    target = relationship("HighSignalTarget", back_populates="touchpoints")

    def to_dict(self):
        return {
            "id": self.id,
            "target_id": self.target_id,
            "contact_name": self.contact_name or "",
            "contact_role": self.contact_role or "engineer",
            "contact_url": self.contact_url or "",
            "channel": self.channel or "linkedin",
            "message_draft": self.message_draft or "",
            "status": self.status or "draft",
            "sent_at": self.sent_at.isoformat() if self.sent_at else None,
            "follow_up_due_at": self.follow_up_due_at.isoformat() if self.follow_up_due_at else None,
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
