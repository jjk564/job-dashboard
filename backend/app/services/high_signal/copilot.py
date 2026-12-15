"""
Quality-First Copilot & Pacing Engine for High-Signal Mode.

Enforces daily & weekly application caps, scouts fresh Tier 1/2 roles read-only
from existing job fetchers, ranks by High-Signal Score, and prepares SWE-framed
materials + warm outreach drafts without modifying existing JobPulse Autopilot
or Kanban workflows.
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from ...models import Profile, Skill
from ...models_high_signal import (
    HighSignalConfig,
    HighSignalTarget,
    OutreachTouchpoint,
    PortfolioProject,
)
from ..job_fetcher import search_aggregated_jobs
from ..matcher import analyze_job_fit
from ..scam_detector import detect_scam_signals
from .tier_freshness import (
    classify_target_tier,
    compute_high_signal_score,
    evaluate_freshness,
)
from .swe_framer import (
    generate_outreach_draft,
    generate_proof_cover_letter,
    generate_swe_framed_resume,
    rank_projects_for_job,
)

logger = logging.getLogger(__name__)


async def get_or_create_high_signal_config(db: AsyncSession) -> HighSignalConfig:
    res = await db.execute(select(HighSignalConfig).order_by(HighSignalConfig.id.asc()).limit(1))
    cfg = res.scalars().first()
    if not cfg:
        cfg = HighSignalConfig(
            daily_app_cap=3,
            weekly_app_cap=15,
            max_posting_age_days=7,
            min_signal_score=65,
            enabled_tiers_json=json.dumps(["tier_1_swe", "tier_2_hybrid"]),
            avoid_reposts=True,
            sources_json=json.dumps(["company_boards", "simplify", "bigtech", "hadoku"]),
            target_keywords_json=json.dumps(["Python", "SQL", "API", "Backend", "Automation", "FastAPI"]),
            location="",
            include_remote=True,
        )
        db.add(cfg)
        await db.commit()
        await db.refresh(cfg)
    return cfg


async def _load_profile_skills_projects(
    db: AsyncSession,
) -> tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    p_res = await db.execute(select(Profile).order_by(Profile.id.asc()).limit(1))
    profile = p_res.scalars().first()
    profile_dict = profile.to_dict() if profile else {
        "full_name": "",
        "email": "",
        "location": "Remote",
        "title": "Software Engineer",
        "summary": "",
        "linkedin_url": "",
        "github_url": "",
        "portfolio_url": "",
        "master_resume_text": "",
    }
    s_res = await db.execute(select(Skill))
    skills = [s.to_dict() for s in s_res.scalars().all()]

    pr_res = await db.execute(
        select(PortfolioProject).order_by(PortfolioProject.display_order.asc(), PortfolioProject.id.asc())
    )
    projects = [p.to_dict() for p in pr_res.scalars().all()]
    return profile_dict, skills, projects


async def get_pacing_status(db: AsyncSession, cfg: Optional[HighSignalConfig] = None) -> Dict[str, Any]:
    """Calculates rolling 24h and 7d High-Signal application counts against caps."""
    if cfg is None:
        cfg = await get_or_create_high_signal_config(db)

    now = datetime.utcnow()
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)

    t_res = await db.execute(select(HighSignalTarget))
    targets = t_res.scalars().all()

    daily_used = 0
    weekly_used = 0
    queued_count = 0
    for t in targets:
        if t.status == "queued":
            queued_count += 1
        if t.applied_at is not None:
            if t.applied_at >= day_ago:
                daily_used += 1
            if t.applied_at >= week_ago:
                weekly_used += 1

    o_res = await db.execute(select(OutreachTouchpoint))
    touchpoints = o_res.scalars().all()
    drafts_count = sum(1 for o in touchpoints if o.status == "draft")
    sent_count = sum(1 for o in touchpoints if o.status in ("sent", "followed_up", "replied"))
    follow_ups_due = sum(
        1
        for o in touchpoints
        if o.status == "sent" and o.follow_up_due_at is not None and o.follow_up_due_at <= now
    )

    daily_cap = cfg.daily_app_cap if cfg.daily_app_cap is not None else 3
    weekly_cap = cfg.weekly_app_cap if cfg.weekly_app_cap is not None else 15
    daily_remaining = max(0, daily_cap - daily_used)
    weekly_remaining = max(0, weekly_cap - weekly_used)

    return {
        "daily_used": daily_used,
        "daily_cap": daily_cap,
        "daily_remaining": daily_remaining,
        "weekly_used": weekly_used,
        "weekly_cap": weekly_cap,
        "weekly_remaining": weekly_remaining,
        "is_daily_capped": daily_remaining == 0,
        "is_weekly_capped": weekly_remaining == 0,
        "queued_count": queued_count,
        "outreach_drafts": drafts_count,
        "outreach_sent": sent_count,
        "follow_ups_due": follow_ups_due,
    }


def build_target_from_raw(
    raw_job: Dict[str, Any],
    profile: Dict[str, Any],
    skills: List[Dict[str, Any]],
    projects: List[Dict[str, Any]],
) -> tuple[HighSignalTarget, str]:
    """
    Scores a raw job dict with tier/freshness/project matching and returns an
    unsaved (HighSignalTarget, initial_outreach_draft) pair.
    """
    title = raw_job.get("title") or "Software Engineer"
    company = raw_job.get("company") or "Unknown Company"
    description = raw_job.get("description") or ""

    skill_names = [s["name"] for s in skills if s.get("name")]
    fit_data = analyze_job_fit(
        job_text=f"{title} {description}",
        candidate_skills=skill_names,
        profile_text=f"{profile.get('summary', '')} {profile.get('master_resume_text', '')}",
    )
    fit_score = int(fit_data.get("score") or 0)
    matched_skills = fit_data.get("matched_skills") or []

    target_tier = classify_target_tier(title, description)
    posted_at, age_days, is_repost, freshness_score = evaluate_freshness(raw_job)
    top_projects = rank_projects_for_job(projects, title, description, max_projects=3)
    matched_project_ids = [p["id"] for p in top_projects if p.get("id") is not None]

    signal_score = compute_high_signal_score(
        fit_score=fit_score,
        target_tier=target_tier,
        freshness_score=freshness_score,
        is_repost_suspect=is_repost,
        matched_project_count=len(top_projects),
    )

    job_payload = {
        "title": title,
        "company": company,
        "description": description,
        "target_tier": target_tier,
        "matched_skills": matched_skills,
    }
    swe_resume = generate_swe_framed_resume(profile, skills, top_projects, job_payload, matched_skills)
    cover_letter = generate_proof_cover_letter(profile, top_projects, job_payload, matched_skills)
    outreach_draft = generate_outreach_draft(
        profile=profile,
        top_project=top_projects[0] if top_projects else None,
        job=job_payload,
        contact_role="engineer",
    )

    target = HighSignalTarget(
        title=title,
        company=company,
        location=raw_job.get("location") or "Remote",
        workplace_type=raw_job.get("workplace_type") or "remote",
        url=raw_job.get("url") or "",
        source=raw_job.get("source") or "high_signal",
        description=description,
        posted_at=posted_at,
        age_days=age_days,
        is_repost_suspect=is_repost,
        target_tier=target_tier,
        signal_score=signal_score,
        fit_score=fit_score,
        freshness_score=freshness_score,
        matched_skills_json=json.dumps(matched_skills),
        matched_project_ids_json=json.dumps(matched_project_ids),
        tailored_swe_resume=swe_resume,
        tailored_cover_letter=cover_letter,
        status="queued",
        notes=raw_job.get("notes") or "",
    )
    return target, outreach_draft


async def run_quality_first_copilot(
    db: AsyncSession,
    force_refresh: bool = False,
    query_override: Optional[str] = None,
    candidate_jobs_override: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Quality-First Copilot:
    1. Respects daily & weekly application caps (refuses to over-queue when capped).
    2. Scouts fresh Tier 1/2 roles read-only via existing job_fetcher.
    3. Filters stale/repost listings and already-queued roles.
    4. Selects only the top remaining-cap roles meeting min_signal_score.
    5. Prepares SWE-framed resume, proof-backed cover letter, and an initial warm outreach draft.
    """
    started_at = datetime.utcnow()
    cfg = await get_or_create_high_signal_config(db)
    cfg_dict = cfg.to_dict()
    pacing = await get_pacing_status(db, cfg)

    allowance = min(pacing["daily_remaining"], pacing["weekly_remaining"])
    if allowance <= 0:
        reason = (
            "Weekly application cap reached"
            if pacing["is_weekly_capped"]
            else "Daily application cap reached"
        )
        summary = {
            "started_at": started_at.isoformat(),
            "finished_at": datetime.utcnow().isoformat(),
            "capped": True,
            "message": f"{reason}. Focus on warm outreach or tailoring your existing queue instead of adding more volume.",
            "scanned_count": 0,
            "filtered_stale_or_repost": 0,
            "filtered_tier_mismatch": 0,
            "queued_new_count": 0,
            "queued_targets": [],
            "pacing": pacing,
        }
        cfg.last_run_at = datetime.utcnow()
        cfg.last_run_summary_json = json.dumps(summary)
        await db.commit()
        return summary

    profile, skills, projects = await _load_profile_skills_projects(db)

    # Deduplicate against existing HighSignalTarget entries
    existing_res = await db.execute(select(HighSignalTarget))
    existing_targets = existing_res.scalars().all()
    existing_keys = {
        f"{(t.title or '').lower().strip()}|{(t.company or '').lower().strip()}"
        for t in existing_targets
    }
    existing_urls = {t.url.strip().lower() for t in existing_targets if t.url}

    # Fetch candidates read-only (or use override in deterministic tests)
    if candidate_jobs_override is not None:
        raw_jobs = list(candidate_jobs_override)
    else:
        keywords = cfg_dict.get("target_keywords") or ["Python", "Backend"]
        base_query = (query_override or " ".join(keywords[:3])).strip()
        scout_queries = (
            [query_override.strip()]
            if query_override and query_override.strip()
            else [
                base_query,
                "data analyst",
                "business intelligence analyst",
                "tier 2 it operations analyst",
            ]
        )
        sources = cfg_dict.get("sources") or ["company_boards"]
        raw_jobs = []
        seen_raw = set()
        for src in sources:
            for q_str in scout_queries:
                try:
                    batch = await search_aggregated_jobs(
                        query=q_str,
                        source=src,
                        us_only=True,
                        location=cfg_dict.get("location") or None,
                        include_remote=cfg_dict.get("include_remote", True),
                        force_refresh=force_refresh,
                    )
                    for item in batch:
                        k = f"{(item.get('title') or '').lower().strip()}|{(item.get('company') or '').lower().strip()}"
                        if k not in seen_raw:
                            seen_raw.add(k)
                            raw_jobs.append(item)
                except Exception as exc:
                    logger.warning("High-Signal scout error for source %s (%s): %s", src, q_str, exc)

    enabled_tiers = set(cfg_dict.get("enabled_tiers") or ["tier_1_swe", "tier_2_hybrid"])
    max_age = cfg_dict.get("max_posting_age_days", 7)
    min_signal = cfg_dict.get("min_signal_score", 65)
    avoid_reposts = cfg_dict.get("avoid_reposts", True)

    filtered_stale_or_repost = 0
    filtered_tier_mismatch = 0
    filtered_scam_risk = 0
    scored_candidates: List[tuple[int, HighSignalTarget, str]] = []

    for raw in raw_jobs:
        title = (raw.get("title") or "").strip()
        company = (raw.get("company") or "").strip()
        url = (raw.get("url") or "").strip().lower()
        key = f"{title.lower()}|{company.lower()}"
        if not title or not company or key in existing_keys or (url and url in existing_urls):
            continue

        scam_eval = detect_scam_signals(raw)
        if scam_eval["is_high_risk"]:
            filtered_scam_risk += 1
            continue

        target, draft = build_target_from_raw(raw, profile, skills, projects)

        if target.target_tier not in enabled_tiers:
            filtered_tier_mismatch += 1
            continue
        if avoid_reposts and target.is_repost_suspect:
            filtered_stale_or_repost += 1
            continue
        if target.age_days is not None and target.age_days > max_age:
            filtered_stale_or_repost += 1
            continue
        if target.signal_score < min_signal:
            continue

        scored_candidates.append((target.signal_score, target, draft))

    scored_candidates.sort(key=lambda item: (item[0], item[1].freshness_score), reverse=True)
    selected = scored_candidates[:allowance]

    queued_dicts = []
    for _, target, draft in selected:
        db.add(target)
        await db.flush()
        tp = OutreachTouchpoint(
            target_id=target.id,
            contact_name="",
            contact_role="engineer",
            channel="linkedin",
            message_draft=draft,
            status="draft",
            notes="Auto-drafted by Quality-First Copilot — find an engineer or hiring manager at this company to send.",
        )
        db.add(tp)
        await db.flush()
        queued_dicts.append(
            {
                "id": target.id,
                "title": target.title,
                "company": target.company,
                "target_tier": target.target_tier,
                "signal_score": target.signal_score,
                "freshness_score": target.freshness_score,
            }
        )

    await db.commit()
    updated_pacing = await get_pacing_status(db, cfg)

    summary = {
        "started_at": started_at.isoformat(),
        "finished_at": datetime.utcnow().isoformat(),
        "capped": False,
        "message": (
            f"Queued {len(queued_dicts)} high-signal target(s) with SWE-framed resumes and outreach drafts (cap allowance: {allowance})."
            if queued_dicts
            else "No new listings met your High-Signal tier, freshness, and score thresholds."
        ),
        "scanned_count": len(raw_jobs),
        "filtered_stale_or_repost": filtered_stale_or_repost,
        "filtered_tier_mismatch": filtered_tier_mismatch,
        "filtered_scam_risk": filtered_scam_risk,
        "queued_new_count": len(queued_dicts),
        "queued_targets": queued_dicts,
        "pacing": updated_pacing,
    }
    cfg.last_run_at = datetime.utcnow()
    cfg.last_run_summary_json = json.dumps(summary)
    await db.commit()
    return summary


async def compute_signal_analytics(db: AsyncSession) -> Dict[str, Any]:
    """Computes Cold-Only vs. Warm-Outreach callback rates and Tier 1 vs. Tier 2 traction."""
    t_res = await db.execute(select(HighSignalTarget))
    targets = t_res.scalars().all()

    o_res = await db.execute(select(OutreachTouchpoint))
    touchpoints = o_res.scalars().all()

    sent_target_ids = {
        o.target_id for o in touchpoints if o.status in ("sent", "followed_up", "replied")
    }
    replied_target_ids = {o.target_id for o in touchpoints if o.status == "replied"}

    warm_applied = 0
    warm_interviews = 0
    cold_applied = 0
    cold_interviews = 0

    tier_stats: Dict[str, Dict[str, int]] = {
        "tier_1_swe": {"total": 0, "applied": 0, "interviewing": 0},
        "tier_2_hybrid": {"total": 0, "applied": 0, "interviewing": 0},
        "tier_3_broad": {"total": 0, "applied": 0, "interviewing": 0},
    }

    for t in targets:
        bucket = tier_stats.setdefault(t.target_tier or "tier_3_broad", {"total": 0, "applied": 0, "interviewing": 0})
        bucket["total"] += 1
        is_applied = t.status in ("applied", "outreach_sent", "interviewing", "offer") or t.applied_at is not None
        is_interview = t.status in ("interviewing", "offer")
        if is_applied:
            bucket["applied"] += 1
            if t.id in sent_target_ids or t.status == "outreach_sent":
                warm_applied += 1
                if is_interview:
                    warm_interviews += 1
            else:
                cold_applied += 1
                if is_interview:
                    cold_interviews += 1
        if is_interview:
            bucket["interviewing"] += 1

    warm_rate = round((warm_interviews / warm_applied) * 100, 1) if warm_applied > 0 else 0.0
    cold_rate = round((cold_interviews / cold_applied) * 100, 1) if cold_applied > 0 else 0.0
    outreach_sent_total = sum(1 for o in touchpoints if o.status in ("sent", "followed_up", "replied"))
    outreach_reply_rate = (
        round((len(replied_target_ids) / outreach_sent_total) * 100, 1) if outreach_sent_total > 0 else 0.0
    )

    return {
        "total_targets": len(targets),
        "warm_outreach": {
            "applied": warm_applied,
            "interviewing": warm_interviews,
            "interview_rate_percent": warm_rate,
        },
        "cold_only": {
            "applied": cold_applied,
            "interviewing": cold_interviews,
            "interview_rate_percent": cold_rate,
        },
        "outreach_reply_rate_percent": outreach_reply_rate,
        "outreach_sent_total": outreach_sent_total,
        "tier_breakdown": tier_stats,
    }
