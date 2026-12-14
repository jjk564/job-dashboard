"""
Isolated REST Router for High-Signal Mode (`/api/high-signal/*`).

Operates independently of existing JobPulse routers (`/api/jobs`, `/api/autopilot`,
`/api/discovery`, etc.) so current workflows remain unchanged.
"""
import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from ..database import get_db
from ..models import Job, Profile, Skill, TailoredDocument
from ..models_high_signal import (
    HighSignalTarget,
    OutreachTouchpoint,
    PortfolioProject,
)
from ..schemas_high_signal import (
    HighSignalConfigUpdate,
    HighSignalCopilotRunRequest,
    HighSignalTargetCreate,
    HighSignalTargetUpdate,
    OutreachDraftRequest,
    OutreachTouchpointCreate,
    OutreachTouchpointUpdate,
    PortfolioProjectCreate,
    PortfolioProjectUpdate,
    RecruiterVerifyRequest,
)
from ..services.scam_detector import detect_scam_signals, verify_recruiter_sender
from ..services.high_signal import (
    STARTER_BUILDS,
    build_target_from_raw,
    compute_signal_analytics,
    generate_outreach_draft,
    generate_proof_cover_letter,
    generate_swe_framed_resume,
    get_or_create_high_signal_config,
    get_pacing_status,
    rank_projects_for_job,
    run_quality_first_copilot,
)

router = APIRouter(prefix="/api/high-signal", tags=["High-Signal Mode"])


async def _load_candidate_context(db: AsyncSession):
    p_res = await db.execute(select(Profile).order_by(Profile.id.asc()).limit(1))
    profile = p_res.scalars().first()
    profile_dict = profile.to_dict() if profile else {}
    s_res = await db.execute(select(Skill))
    skills = [s.to_dict() for s in s_res.scalars().all()]
    pr_res = await db.execute(
        select(PortfolioProject).order_by(PortfolioProject.display_order.asc(), PortfolioProject.id.asc())
    )
    projects = [p.to_dict() for p in pr_res.scalars().all()]
    return profile_dict, skills, projects


# ---------------------------------------------------------------------------
# Config & Pacing
# ---------------------------------------------------------------------------

@router.get("/config")
async def get_config(db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    cfg = await get_or_create_high_signal_config(db)
    return cfg.to_dict()


@router.put("/config")
async def update_config(
    payload: HighSignalConfigUpdate,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    cfg = await get_or_create_high_signal_config(db)
    data = payload.model_dump(exclude_unset=True)
    if "daily_app_cap" in data:
        cfg.daily_app_cap = data["daily_app_cap"]
    if "weekly_app_cap" in data:
        cfg.weekly_app_cap = data["weekly_app_cap"]
    if "max_posting_age_days" in data:
        cfg.max_posting_age_days = data["max_posting_age_days"]
    if "min_signal_score" in data:
        cfg.min_signal_score = data["min_signal_score"]
    if "enabled_tiers" in data and data["enabled_tiers"] is not None:
        cfg.enabled_tiers_json = json.dumps(data["enabled_tiers"])
    if "avoid_reposts" in data:
        cfg.avoid_reposts = data["avoid_reposts"]
    if "sources" in data and data["sources"] is not None:
        cfg.sources_json = json.dumps(data["sources"])
    if "target_keywords" in data and data["target_keywords"] is not None:
        cfg.target_keywords_json = json.dumps(data["target_keywords"])
    if "location" in data:
        cfg.location = data["location"] or ""
    if "include_remote" in data:
        cfg.include_remote = bool(data["include_remote"])
    cfg.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(cfg)
    return cfg.to_dict()


@router.get("/pacing")
async def get_pacing(db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    return await get_pacing_status(db)


# ---------------------------------------------------------------------------
# Portfolio Projects ("Airtight Builds")
# ---------------------------------------------------------------------------

@router.get("/projects")
async def list_projects(db: AsyncSession = Depends(get_db)) -> List[Dict[str, Any]]:
    res = await db.execute(
        select(PortfolioProject).order_by(PortfolioProject.display_order.asc(), PortfolioProject.id.asc())
    )
    return [p.to_dict() for p in res.scalars().all()]


@router.post("/projects")
async def create_project(
    payload: PortfolioProjectCreate,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    proj = PortfolioProject(
        name=payload.name.strip(),
        tagline=(payload.tagline or "").strip(),
        problem_statement=(payload.problem_statement or "").strip(),
        architecture_summary=(payload.architecture_summary or "").strip(),
        tech_stack_json=json.dumps([t.strip() for t in payload.tech_stack if t and t.strip()]),
        github_url=(payload.github_url or "").strip(),
        live_url=(payload.live_url or "").strip(),
        test_proof=(payload.test_proof or "").strip(),
        measurable_outcomes=(payload.measurable_outcomes or "").strip(),
        is_featured=bool(payload.is_featured) if payload.is_featured is not None else True,
        display_order=payload.display_order or 0,
    )
    db.add(proj)
    await db.commit()
    await db.refresh(proj)
    return proj.to_dict()


@router.patch("/projects/{project_id}")
async def update_project(
    project_id: int,
    payload: PortfolioProjectUpdate,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    res = await db.execute(select(PortfolioProject).where(PortfolioProject.id == project_id))
    proj = res.scalars().first()
    if not proj:
        raise HTTPException(status_code=404, detail="Portfolio project not found")

    data = payload.model_dump(exclude_unset=True)
    for field in (
        "name",
        "tagline",
        "problem_statement",
        "architecture_summary",
        "github_url",
        "live_url",
        "test_proof",
        "measurable_outcomes",
        "is_featured",
        "display_order",
    ):
        if field in data and data[field] is not None:
            setattr(proj, field, data[field])
    if "tech_stack" in data and data["tech_stack"] is not None:
        proj.tech_stack_json = json.dumps([t.strip() for t in data["tech_stack"] if t and t.strip()])
    proj.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(proj)
    return proj.to_dict()


@router.delete("/projects/{project_id}")
async def delete_project(project_id: int, db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    res = await db.execute(select(PortfolioProject).where(PortfolioProject.id == project_id))
    proj = res.scalars().first()
    if not proj:
        raise HTTPException(status_code=404, detail="Portfolio project not found")
    await db.delete(proj)
    await db.commit()
    return {"deleted": True, "id": project_id}


@router.post("/projects/seed-starters")
async def seed_starter_projects(db: AsyncSession = Depends(get_db)) -> List[Dict[str, Any]]:
    """Seeds editable starter Airtight Builds (JobPulse, Alpaca Trading Bot, Nexus Master OS) if not present."""
    res = await db.execute(select(PortfolioProject))
    existing = res.scalars().all()
    existing_names = {(p.name or "").strip().lower() for p in existing}

    created = []
    for item in STARTER_BUILDS:
        if item["name"].strip().lower() in existing_names:
            continue
        proj = PortfolioProject(
            name=item["name"],
            tagline=item["tagline"],
            problem_statement=item["problem_statement"],
            architecture_summary=item["architecture_summary"],
            tech_stack_json=json.dumps(item["tech_stack"]),
            github_url=item["github_url"],
            live_url=item["live_url"],
            test_proof=item["test_proof"],
            measurable_outcomes=item["measurable_outcomes"],
            is_featured=item["is_featured"],
            display_order=item["display_order"],
        )
        db.add(proj)
        created.append(proj)

    await db.commit()
    all_res = await db.execute(
        select(PortfolioProject).order_by(PortfolioProject.display_order.asc(), PortfolioProject.id.asc())
    )
    return [p.to_dict() for p in all_res.scalars().all()]


# ---------------------------------------------------------------------------
# High-Signal Focus Queue Targets & Quality-First Copilot
# ---------------------------------------------------------------------------

@router.get("/targets")
async def list_targets(
    status: Optional[str] = Query(None),
    tier: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    stmt = select(HighSignalTarget).order_by(HighSignalTarget.signal_score.desc(), HighSignalTarget.created_at.desc())
    if status:
        stmt = stmt.where(HighSignalTarget.status == status)
    if tier:
        stmt = stmt.where(HighSignalTarget.target_tier == tier)
    res = await db.execute(stmt)
    return [t.to_dict() for t in res.scalars().all()]


@router.post("/targets")
async def create_target(
    payload: HighSignalTargetCreate,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    profile, skills, projects = await _load_candidate_context(db)
    target, draft = build_target_from_raw(payload.model_dump(), profile, skills, projects)
    db.add(target)
    await db.flush()
    tp = OutreachTouchpoint(
        target_id=target.id,
        contact_name="",
        contact_role="engineer",
        channel="linkedin",
        message_draft=draft,
        status="draft",
    )
    db.add(tp)
    await db.commit()
    await db.refresh(target)
    return target.to_dict()


@router.patch("/targets/{target_id}")
async def update_target(
    target_id: int,
    payload: HighSignalTargetUpdate,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    res = await db.execute(select(HighSignalTarget).where(HighSignalTarget.id == target_id))
    target = res.scalars().first()
    if not target:
        raise HTTPException(status_code=404, detail="High-signal target not found")

    if payload.status is not None:
        new_status = payload.status
        was_applied = target.applied_at is not None or target.status in ("applied", "outreach_sent", "interviewing", "offer")
        if new_status in ("applied", "outreach_sent") and not was_applied:
            pacing = await get_pacing_status(db)
            if (pacing["is_daily_capped"] or pacing["is_weekly_capped"]) and not payload.force_over_cap:
                raise HTTPException(
                    status_code=409,
                    detail="Application cap reached for today/this week. Focus on warm outreach or pass force_over_cap=true to override.",
                )
            target.applied_at = datetime.utcnow()
        target.status = new_status

    if payload.notes is not None:
        target.notes = payload.notes

    target.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(target)
    return target.to_dict()


@router.delete("/targets/{target_id}")
async def delete_target(target_id: int, db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    res = await db.execute(select(HighSignalTarget).where(HighSignalTarget.id == target_id))
    target = res.scalars().first()
    if not target:
        raise HTTPException(status_code=404, detail="High-signal target not found")
    await db.delete(target)
    await db.commit()
    return {"deleted": True, "id": target_id}


@router.post("/targets/{target_id}/regenerate-materials")
async def regenerate_target_materials(
    target_id: int,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    res = await db.execute(select(HighSignalTarget).where(HighSignalTarget.id == target_id))
    target = res.scalars().first()
    if not target:
        raise HTTPException(status_code=404, detail="High-signal target not found")

    profile, skills, projects = await _load_candidate_context(db)
    t_dict = target.to_dict()
    top_projects = rank_projects_for_job(projects, target.title, target.description or "", max_projects=3)
    matched_skills = t_dict.get("matched_skills") or []

    target.matched_project_ids_json = json.dumps([p["id"] for p in top_projects if p.get("id") is not None])
    target.tailored_swe_resume = generate_swe_framed_resume(profile, skills, top_projects, t_dict, matched_skills)
    target.tailored_cover_letter = generate_proof_cover_letter(profile, top_projects, t_dict, matched_skills)
    target.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(target)
    return target.to_dict()


@router.post("/targets/{target_id}/promote")
async def promote_target_to_pipeline(
    target_id: int,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Opt-in 1-click copy of a High-Signal target into the main JobPulse Kanban Pipeline."""
    res = await db.execute(select(HighSignalTarget).where(HighSignalTarget.id == target_id))
    target = res.scalars().first()
    if not target:
        raise HTTPException(status_code=404, detail="High-signal target not found")

    if target.linked_job_id:
        existing_res = await db.execute(select(Job).where(Job.id == target.linked_job_id))
        existing_job = existing_res.scalars().first()
        if existing_job:
            return {"promoted": False, "already_linked": True, "job": existing_job.to_dict(), "target": target.to_dict()}

    pipeline_status = "APPLIED" if target.status in ("applied", "outreach_sent") else (
        "INTERVIEWING" if target.status == "interviewing" else (
            "OFFER" if target.status == "offer" else "TO_APPLY"
        )
    )
    job = Job(
        title=target.title,
        company=target.company,
        location=target.location,
        workplace_type=target.workplace_type,
        url=target.url,
        description=target.description,
        source=f"high_signal:{target.source}",
        status=pipeline_status,
        priority="high",
        fit_score=target.fit_score,
        notes=f"[Promoted from High-Signal | Tier: {target.target_tier} | Signal Score: {target.signal_score}]\n{target.notes or ''}".strip(),
        applied_at=target.applied_at,
    )
    db.add(job)
    await db.flush()

    if target.tailored_swe_resume:
        db.add(TailoredDocument(job_id=job.id, doc_type="tailored_resume", content=target.tailored_swe_resume))
    if target.tailored_cover_letter:
        db.add(TailoredDocument(job_id=job.id, doc_type="cover_letter", content=target.tailored_cover_letter))

    target.linked_job_id = job.id
    target.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(job)
    await db.refresh(target)
    return {"promoted": True, "already_linked": False, "job": job.to_dict(), "target": target.to_dict()}


@router.post("/copilot/run")
async def trigger_quality_copilot(
    payload: HighSignalCopilotRunRequest,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return await run_quality_first_copilot(
        db=db,
        force_refresh=payload.force_refresh,
        query_override=payload.query_override,
    )


# ---------------------------------------------------------------------------
# Warm Outreach & Active Touchpoints
# ---------------------------------------------------------------------------

@router.get("/outreach")
async def list_outreach(
    status: Optional[str] = Query(None),
    target_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    stmt = select(OutreachTouchpoint).order_by(OutreachTouchpoint.created_at.desc())
    if status:
        stmt = stmt.where(OutreachTouchpoint.status == status)
    if target_id is not None:
        stmt = stmt.where(OutreachTouchpoint.target_id == target_id)
    res = await db.execute(stmt)
    touchpoints = res.scalars().all()

    # Attach target title & company for convenient display
    t_res = await db.execute(select(HighSignalTarget))
    t_map = {t.id: t for t in t_res.scalars().all()}
    enriched = []
    for tp in touchpoints:
        d = tp.to_dict()
        parent = t_map.get(tp.target_id)
        d["target_title"] = parent.title if parent else ""
        d["target_company"] = parent.company if parent else ""
        d["target_url"] = parent.url if parent else ""
        enriched.append(d)
    return enriched


@router.post("/outreach")
async def create_outreach(
    payload: OutreachTouchpointCreate,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    t_res = await db.execute(select(HighSignalTarget).where(HighSignalTarget.id == payload.target_id))
    target = t_res.scalars().first()
    if not target:
        raise HTTPException(status_code=404, detail="High-signal target not found")

    draft = payload.message_draft
    if not draft or not draft.strip():
        profile, _, projects = await _load_candidate_context(db)
        top_projects = rank_projects_for_job(projects, target.title, target.description or "", max_projects=1)
        draft = generate_outreach_draft(
            profile=profile,
            top_project=top_projects[0] if top_projects else None,
            job=target.to_dict(),
            contact_role=payload.contact_role or "engineer",
            contact_name=payload.contact_name or "",
        )

    tp = OutreachTouchpoint(
        target_id=target.id,
        contact_name=(payload.contact_name or "").strip(),
        contact_role=(payload.contact_role or "engineer").strip(),
        contact_url=(payload.contact_url or "").strip(),
        channel=(payload.channel or "linkedin").strip(),
        message_draft=draft,
        status="draft",
        notes=(payload.notes or "").strip(),
    )
    db.add(tp)
    await db.commit()
    await db.refresh(tp)
    out = tp.to_dict()
    out["target_title"] = target.title
    out["target_company"] = target.company
    out["target_url"] = target.url or ""
    return out


@router.patch("/outreach/{touchpoint_id}")
async def update_outreach(
    touchpoint_id: int,
    payload: OutreachTouchpointUpdate,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    res = await db.execute(select(OutreachTouchpoint).where(OutreachTouchpoint.id == touchpoint_id))
    tp = res.scalars().first()
    if not tp:
        raise HTTPException(status_code=404, detail="Outreach touchpoint not found")

    data = payload.model_dump(exclude_unset=True)
    for field in ("contact_name", "contact_role", "contact_url", "channel", "message_draft", "notes"):
        if field in data and data[field] is not None:
            setattr(tp, field, data[field])

    if "status" in data and data["status"] is not None:
        new_status = data["status"]
        if new_status == "sent" and tp.sent_at is None:
            now = datetime.utcnow()
            tp.sent_at = now
            tp.follow_up_due_at = now + timedelta(days=4)
        tp.status = new_status

    tp.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(tp)
    return tp.to_dict()


@router.delete("/outreach/{touchpoint_id}")
async def delete_outreach(touchpoint_id: int, db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    res = await db.execute(select(OutreachTouchpoint).where(OutreachTouchpoint.id == touchpoint_id))
    tp = res.scalars().first()
    if not tp:
        raise HTTPException(status_code=404, detail="Outreach touchpoint not found")
    await db.delete(tp)
    await db.commit()
    return {"deleted": True, "id": touchpoint_id}


@router.post("/outreach/draft")
async def generate_outreach_preview(
    payload: OutreachDraftRequest,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    t_res = await db.execute(select(HighSignalTarget).where(HighSignalTarget.id == payload.target_id))
    target = t_res.scalars().first()
    if not target:
        raise HTTPException(status_code=404, detail="High-signal target not found")

    profile, _, projects = await _load_candidate_context(db)
    top_projects = rank_projects_for_job(projects, target.title, target.description or "", max_projects=1)
    draft = generate_outreach_draft(
        profile=profile,
        top_project=top_projects[0] if top_projects else None,
        job=target.to_dict(),
        contact_role=payload.contact_role,
        contact_name=payload.contact_name or "",
    )
    return {"draft": draft, "featured_project": top_projects[0]["name"] if top_projects else None}


# ---------------------------------------------------------------------------
# Signal Analytics
# ---------------------------------------------------------------------------

@router.get("/analytics")
async def get_signal_analytics(db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    return await compute_signal_analytics(db)


# ---------------------------------------------------------------------------
# Scam & Shell-Listing Shield + Live RDAP Recruiter Domain Verifier
# ---------------------------------------------------------------------------

@router.post("/verify-sender")
async def verify_inbound_recruiter_sender(
    payload: RecruiterVerifyRequest,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Verifies an inbound recruiter email/domain against jobs.db history + live RDAP domain age."""
    if not payload.sender or not payload.sender.strip():
        raise HTTPException(status_code=400, detail="Please enter an email address or domain to verify")
    return await verify_recruiter_sender(
        sender_input=payload.sender.strip(),
        db=db,
        company_claim=payload.company,
    )


@router.get("/scam-audit")
async def audit_pipeline_for_scams(db: AsyncSession = Depends(get_db)) -> List[Dict[str, Any]]:
    """Audits active Pipeline jobs (TO_APPLY, APPLIED, INTERVIEWING) for scam / shell-listing signals."""
    res = await db.execute(
        select(Job)
        .where(Job.status.in_(["TO_APPLY", "APPLIED", "INTERVIEWING"]))
        .order_by(Job.updated_at.desc())
    )
    flagged = []
    for j in res.scalars().all():
        scam = detect_scam_signals({
            "title": j.title,
            "company": j.company,
            "url": j.url,
            "description": j.description,
            "source": j.source,
            "salary_min": j.salary_min,
            "salary_max": j.salary_max,
        })
        if scam["signals"]:
            flagged.append({
                "id": j.id,
                "title": j.title,
                "company": j.company,
                "status": j.status,
                "source": j.source,
                "url": j.url or "",
                "applied_at": j.applied_at.isoformat() if j.applied_at else None,
                "risk_level": scam["risk_level"],
                "risk_score": scam["risk_score"],
                "signals": scam["signals"],
            })
    flagged.sort(key=lambda item: item["risk_score"], reverse=True)
    return flagged

