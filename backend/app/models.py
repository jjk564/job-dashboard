import json
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, Float, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from .database import Base

class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    company = Column(String(255), nullable=False)
    location = Column(String(255), nullable=True, default="Remote")
    workplace_type = Column(String(50), default="remote")  # remote, hybrid, onsite
    url = Column(String(1024), nullable=True)
    salary_min = Column(Float, nullable=True)
    salary_max = Column(Float, nullable=True)
    salary_currency = Column(String(10), default="USD")
    description = Column(Text, nullable=True)
    requirements = Column(Text, nullable=True)
    source = Column(String(100), default="manual")
    status = Column(String(50), default="TO_APPLY")  # TO_APPLY, APPLIED, INTERVIEWING, OFFER, REJECTED, ARCHIVED
    priority = Column(String(20), default="medium")  # low, medium, high
    fit_score = Column(Integer, nullable=True)
    fit_breakdown = Column(Text, nullable=True)  # JSON {matched: [], missing: [], score: int}
    role_track = Column(String(50), nullable=True)  # ic, manager, unknown
    role_level = Column(String(50), nullable=True)  # junior, mid, senior, staff, principal, fellow, manager, senior_manager, director, vp, cxo
    role_discipline = Column(String(50), nullable=True)  # eng, adjacent, unknown
    notes = Column(Text, nullable=True)
    applied_at = Column(DateTime, nullable=True)
    deadline = Column(DateTime, nullable=True)
    is_expired = Column(Boolean, default=False)
    expired_at = Column(DateTime, nullable=True)
    expired_reason = Column(String(255), nullable=True)
    contact_person = Column(String(255), nullable=True)
    contact_email = Column(String(255), nullable=True)
    autopilot_status = Column(String(50), nullable=True)  # pending, processing, auto_applied, needs_manual_apply, skipped
    autopilot_reason = Column(String(500), nullable=True)
    answers_json = Column(Text, nullable=True)  # JSON list of {"question": str, "answer": str, "category": str, "confidence": str}
    bot_traps_json = Column(Text, nullable=True)  # JSON list of detected human_check / ai_honeypot traps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    activities = relationship("ApplicationActivity", back_populates="job", cascade="all, delete-orphan", lazy="selectin")
    tailored_documents = relationship("TailoredDocument", back_populates="job", cascade="all, delete-orphan", lazy="selectin")

    def to_dict(self):
        breakdown = None
        if self.fit_breakdown:
            try:
                breakdown = json.loads(self.fit_breakdown)
            except Exception:
                breakdown = None

        answers = []
        if self.answers_json:
            try:
                parsed_ans = json.loads(self.answers_json)
                if isinstance(parsed_ans, list):
                    answers = parsed_ans
            except Exception:
                answers = []

        bot_traps = []
        if self.bot_traps_json is not None:
            try:
                parsed_traps = json.loads(self.bot_traps_json)
                if isinstance(parsed_traps, list):
                    bot_traps = parsed_traps
            except Exception:
                bot_traps = []
        elif self.description:
            try:
                from .services.bot_trap_detector import detect_bot_traps
                bot_traps = detect_bot_traps(self.description)
            except Exception:
                bot_traps = []

        r_track = self.role_track
        r_level = self.role_level
        r_disc = self.role_discipline
        if not r_track:
            try:
                from .services.role_classifier import classify_role
                classified = classify_role(self.title or "", self.description or "")
                r_track = classified["track"]
                r_level = classified["level"]
                r_disc = classified["discipline"]
            except Exception:
                r_track = "unknown"

        return {
            "id": self.id,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "workplace_type": self.workplace_type,
            "url": self.url,
            "salary_min": self.salary_min,
            "salary_max": self.salary_max,
            "salary_currency": self.salary_currency,
            "description": self.description,
            "requirements": self.requirements,
            "source": self.source,
            "status": self.status,
            "priority": self.priority,
            "fit_score": self.fit_score,
            "fit_breakdown": breakdown,
            "role_track": r_track,
            "role_level": r_level,
            "role_discipline": r_disc,
            "notes": self.notes,
            "applied_at": self.applied_at.isoformat() if self.applied_at else None,
            "deadline": self.deadline.isoformat() if self.deadline else None,
            "is_expired": bool(self.is_expired) if self.is_expired is not None else False,
            "expired_at": self.expired_at.isoformat() if self.expired_at else None,
            "expired_reason": self.expired_reason,
            "contact_person": self.contact_person,
            "contact_email": self.contact_email,
            "autopilot_status": self.autopilot_status,
            "autopilot_reason": self.autopilot_reason,
            "answers": answers,
            "bot_traps": bot_traps,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "activities": [a.to_dict() for a in (self.activities or [])] if "activities" in self.__dict__ else [],
            "tailored_documents": [d.to_dict() for d in (self.tailored_documents or [])] if "tailored_documents" in self.__dict__ else [],
        }

class Profile(Base):
    __tablename__ = "profiles"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(255), default="")
    email = Column(String(255), default="")
    phone = Column(String(50), default="")
    location = Column(String(255), default="")
    street_address = Column(String(255), default="")
    zip_code = Column(String(30), default="")
    current_company = Column(String(255), default="")
    title = Column(String(255), default="")
    summary = Column(Text, default="")
    linkedin_url = Column(String(500), default="")
    github_url = Column(String(500), default="")
    portfolio_url = Column(String(500), default="")
    work_authorization = Column(String(255), default="Authorized to work in the US without sponsorship")
    desired_salary = Column(String(100), default="")
    notice_period = Column(String(100), default="Immediate / 2 weeks")
    willing_to_relocate = Column(Boolean, default=False)
    master_resume_text = Column(Text, default="")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "phone": self.phone,
            "location": self.location,
            "street_address": self.street_address or "",
            "zip_code": self.zip_code or "",
            "current_company": self.current_company or "",
            "title": self.title,
            "summary": self.summary,
            "linkedin_url": self.linkedin_url,
            "github_url": self.github_url,
            "portfolio_url": self.portfolio_url,
            "work_authorization": self.work_authorization,
            "desired_salary": self.desired_salary,
            "notice_period": self.notice_period,
            "willing_to_relocate": bool(self.willing_to_relocate),
            "master_resume_text": self.master_resume_text,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

class Skill(Base):
    __tablename__ = "skills"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, unique=True)
    category = Column(String(100), default="general")  # languages, frameworks, databases, cloud_devops, tools, soft_skills
    proficiency = Column(String(50), default="intermediate")  # beginner, intermediate, expert

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "proficiency": self.proficiency,
        }

class ApplicationActivity(Base):
    __tablename__ = "application_activities"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False, index=True)
    activity_type = Column(String(50), nullable=False)  # status_change, note, interview, email, follow_up
    title = Column(String(255), nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    job = relationship("Job", back_populates="activities")

    def to_dict(self):
        return {
            "id": self.id,
            "job_id": self.job_id,
            "activity_type": self.activity_type,
            "title": self.title,
            "details": self.details,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

class TailoredDocument(Base):
    __tablename__ = "tailored_documents"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False, index=True)
    doc_type = Column(String(50), default="cover_letter")  # cover_letter, resume_bullet_points, pitch
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    job = relationship("Job", back_populates="tailored_documents")

    def to_dict(self):
        return {
            "id": self.id,
            "job_id": self.job_id,
            "doc_type": self.doc_type,
            "content": self.content,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class SearchProfile(Base):
    """
    Per-user customizable job search & scoring profile (hadoku-jobplatform compatible).
    Isolates preferred search criteria: keywords, target companies, orthogonal role track
    (ic vs manager), target ladder levels, workplace preference, salary floor, and geo radius.
    """
    __tablename__ = "search_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(128), default="default", index=True)
    name = Column(String(255), nullable=False)
    is_default = Column(Boolean, default=False)
    keywords_json = Column(Text, default="[]")  # JSON list[str]
    target_companies_json = Column(Text, default="[]")  # JSON list[str]
    track = Column(String(32), default="ic")  # ic, manager, either
    levels_json = Column(Text, default="[]")  # JSON list[str] e.g. ["mid", "senior", "staff"]
    remote_pref = Column(String(32), default="any")  # remote, hybrid, onsite, any
    location = Column(String(255), default="")
    radius_miles = Column(Integer, default=50)
    min_salary = Column(Float, nullable=True)
    include_undisclosed_salary = Column(Boolean, default=True)
    us_only = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def _parse_json_list(self, raw: str) -> list:
        if not raw:
            return []
        try:
            val = json.loads(raw)
            return val if isinstance(val, list) else []
        except Exception:
            return []

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id or "default",
            "name": self.name,
            "is_default": bool(self.is_default),
            "keywords": self._parse_json_list(self.keywords_json),
            "target_companies": self._parse_json_list(self.target_companies_json),
            "track": self.track or "ic",
            "levels": self._parse_json_list(self.levels_json),
            "remote_pref": self.remote_pref or "any",
            "location": self.location or "",
            "radius_miles": self.radius_miles if self.radius_miles is not None else 50,
            "min_salary": self.min_salary,
            "include_undisclosed_salary": bool(self.include_undisclosed_salary) if self.include_undisclosed_salary is not None else True,
            "us_only": bool(self.us_only) if self.us_only is not None else True,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class AutopilotConfig(Base):
    """
    Stores configuration and last-run telemetry for the Autonomous JobPulse Autopilot engine.
    """
    __tablename__ = "autopilot_configs"

    id = Column(Integer, primary_key=True, index=True)
    enabled = Column(Boolean, default=False)
    interval_minutes = Column(Integer, default=60)
    search_profile_id = Column(Integer, nullable=True)
    sources_json = Column(Text, default='["all"]')
    min_discover_score = Column(Integer, default=50)
    min_auto_apply_score = Column(Integer, default=70)
    max_jobs_per_run = Column(Integer, default=15)
    auto_submit = Column(Boolean, default=True)
    headless = Column(Boolean, default=True)
    require_full_qa_confidence = Column(Boolean, default=True)
    ai_provider = Column(String(50), default="hadoku")
    qa_api_key = Column(String(255), default="")
    qa_model = Column(String(120), default="")
    blocked_companies_json = Column(Text, default="[]")
    imap_server = Column(String(255), default="imap.gmail.com")
    imap_email = Column(String(255), default="")
    imap_password = Column(String(255), default="")
    last_run_at = Column(DateTime, nullable=True)
    last_run_summary_json = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def _parse_json(self, raw: str, default_val):
        if not raw:
            return default_val
        try:
            return json.loads(raw)
        except Exception:
            return default_val

    def to_dict(self):
        return {
            "id": self.id,
            "enabled": bool(self.enabled),
            "interval_minutes": self.interval_minutes if self.interval_minutes is not None else 60,
            "search_profile_id": self.search_profile_id,
            "sources": self._parse_json(self.sources_json, ["all"]),
            "min_discover_score": self.min_discover_score if self.min_discover_score is not None else 50,
            "min_auto_apply_score": self.min_auto_apply_score if self.min_auto_apply_score is not None else 70,
            "max_jobs_per_run": self.max_jobs_per_run if self.max_jobs_per_run is not None else 15,
            "auto_submit": bool(self.auto_submit) if self.auto_submit is not None else True,
            "headless": bool(self.headless) if self.headless is not None else True,
            "require_full_qa_confidence": bool(self.require_full_qa_confidence) if self.require_full_qa_confidence is not None else True,
            "ai_provider": self.ai_provider or "hadoku",
            "qa_api_key_configured": bool(self.qa_api_key and self.qa_api_key.strip()),
            "qa_model": self.qa_model or "",
            "blocked_companies": self._parse_json(self.blocked_companies_json, []),
            "imap_server": self.imap_server or "imap.gmail.com",
            "imap_email": self.imap_email or "",
            "imap_password_configured": bool(self.imap_password and self.imap_password.strip()),
            "last_run_at": self.last_run_at.isoformat() if self.last_run_at else None,
            "last_run_summary": self._parse_json(self.last_run_summary_json, None),
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


