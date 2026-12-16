import os
from datetime import datetime, timedelta
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.main import app
from app.database import Base, get_db
from app import models_high_signal  # noqa: F401
from app.services.high_signal import (
    classify_target_tier,
    evaluate_freshness,
    compute_high_signal_score,
    run_quality_first_copilot,
)

TEST_HS_DB_PATH = os.path.join(os.path.dirname(__file__), "test_high_signal.db")
TEST_HS_DATABASE_URL = f"sqlite+aiosqlite:///{TEST_HS_DB_PATH}"

hs_engine = create_async_engine(
    TEST_HS_DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False},
)

HSSessionLocal = async_sessionmaker(
    bind=hs_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def override_get_db():
    async with HSSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


@pytest_asyncio.fixture(autouse=True)
async def setup_hs_db():
    prev_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    async with hs_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with hs_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    if prev_override is not None:
        app.dependency_overrides[get_db] = prev_override
    else:
        app.dependency_overrides.pop(get_db, None)
    if os.path.exists(TEST_HS_DB_PATH):
        try:
            os.remove(TEST_HS_DB_PATH)
        except Exception:
            pass


def test_tier_and_freshness_scoring():
    assert classify_target_tier("Backend Software Engineer") == "tier_1_swe"
    assert classify_target_tier("Python Automation Engineer") == "tier_1_swe"
    assert classify_target_tier("Technical Support Engineer") == "tier_2_hybrid"
    assert classify_target_tier("Solutions Engineer") == "tier_2_hybrid"
    assert classify_target_tier("VP of Engineering") == "tier_3_broad"
    assert classify_target_tier("Marketing Coordinator") == "tier_3_broad"

    fresh_date = (datetime.utcnow() - timedelta(days=1)).isoformat()
    _, age_fresh, is_repost_fresh, fresh_score = evaluate_freshness(
        {"title": "Backend Engineer", "description": "Python FastAPI", "posted_at": fresh_date}
    )
    assert age_fresh is not None and age_fresh <= 2
    assert is_repost_fresh is False
    assert fresh_score == 100

    stale_date = (datetime.utcnow() - timedelta(days=30)).isoformat()
    _, age_stale, is_repost_stale, stale_score = evaluate_freshness(
        {"title": "Backend Engineer", "description": "Reposted opening", "posted_at": stale_date}
    )
    assert age_stale is not None and age_stale >= 29
    assert is_repost_stale is True
    assert stale_score < 30

    high_sig = compute_high_signal_score(85, "tier_1_swe", 100, False, matched_project_count=2)
    low_sig = compute_high_signal_score(40, "tier_3_broad", 25, True, matched_project_count=0)
    assert high_sig > 85
    assert low_sig < 35


@pytest.mark.asyncio
async def test_high_signal_projects_targets_caps_and_isolation():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Seed starter Airtight Builds
        seed_res = await ac.post("/api/high-signal/projects/seed-starters")
        assert seed_res.status_code == 200
        projects = seed_res.json()
        assert len(projects) == 3
        assert any(p["name"] == "JobPulse" for p in projects)

        # 2. Configure strict daily cap of 1
        cfg_res = await ac.put(
            "/api/high-signal/config",
            json={"daily_app_cap": 1, "weekly_app_cap": 5, "min_signal_score": 50},
        )
        assert cfg_res.status_code == 200
        assert cfg_res.json()["daily_app_cap"] == 1

        # 3. Create a High-Signal target manually
        create_res = await ac.post(
            "/api/high-signal/targets",
            json={
                "title": "Backend Python Engineer",
                "company": "SignalLabs",
                "location": "Remote",
                "url": "https://example.com/jobs/1",
                "description": "Build FastAPI REST APIs, SQLite/SQL pipelines, and automated pytest workflows.",
                "posted_at": "today",
            },
        )
        assert create_res.status_code == 200
        target = create_res.json()
        assert target["target_tier"] == "tier_1_swe"
        assert "JobPulse" in target["tailored_swe_resume"]
        assert "SignalLabs" in target["tailored_cover_letter"]
        assert len(target["touchpoints"]) == 1

        # 4. Verify complete isolation: main /api/jobs table is STILL empty!
        main_jobs = (await ac.get("/api/jobs")).json()
        assert len(main_jobs) == 0

        # 5. Mark target applied (uses 1/1 daily cap)
        patch_res = await ac.patch(f"/api/high-signal/targets/{target['id']}", json={"status": "applied"})
        assert patch_res.status_code == 200
        assert patch_res.json()["applied_at"] is not None

        # 6. Create a second target and verify daily cap blocks applying without force_over_cap
        create_res2 = await ac.post(
            "/api/high-signal/targets",
            json={
                "title": "Solutions Engineer",
                "company": "BridgeTech",
                "description": "Python API troubleshooting and customer automation.",
                "posted_at": "1 day ago",
            },
        )
        target2 = create_res2.json()
        assert target2["target_tier"] == "tier_2_hybrid"

        cap_block = await ac.patch(f"/api/high-signal/targets/{target2['id']}", json={"status": "applied"})
        assert cap_block.status_code == 409

        # 7. Opt-in promote first target to main Kanban Pipeline
        promo_res = await ac.post(f"/api/high-signal/targets/{target['id']}/promote")
        assert promo_res.status_code == 200
        assert promo_res.json()["promoted"] is True

        main_jobs_after = (await ac.get("/api/jobs")).json()
        assert len(main_jobs_after) == 1
        assert main_jobs_after[0]["company"] == "SignalLabs"

        # 8. Advance warm outreach touchpoint & verify Signal Analytics
        tp_id = target["touchpoints"][0]["id"]
        tp_patch = await ac.patch(f"/api/high-signal/outreach/{tp_id}", json={"status": "sent"})
        assert tp_patch.status_code == 200
        assert tp_patch.json()["follow_up_due_at"] is not None

        an_res = await ac.get("/api/high-signal/analytics")
        assert an_res.status_code == 200
        an = an_res.json()
        assert an["warm_outreach"]["applied"] == 1
        assert an["outreach_sent_total"] == 1


@pytest.mark.asyncio
async def test_quality_first_copilot_filters_and_caps():
    async with HSSessionLocal() as db:
        # Seed config with daily cap = 2, min_signal_score = 45
        cfg = await run_quality_first_copilot(
            db,
            candidate_jobs_override=[
                {
                    "title": "Backend Software Engineer",
                    "company": "FreshCo",
                    "location": "Remote",
                    "url": "https://example.com/fresh-1",
                    "description": "Python FastAPI SQL REST API backend development",
                    "posted_at": datetime.utcnow().isoformat(),
                },
                {
                    "title": "Automation & Systems Engineer",
                    "company": "HybridCo",
                    "location": "Remote",
                    "url": "https://example.com/fresh-2",
                    "description": "Python scripting, SQL, REST APIs, hardware troubleshooting",
                    "posted_at": (datetime.utcnow() - timedelta(days=2)).isoformat(),
                },
                {
                    "title": "Software Engineer",
                    "company": "StaleCo",
                    "location": "Remote",
                    "url": "https://example.com/stale-1",
                    "description": "Reposted evergreen requisition for Python",
                    "posted_at": (datetime.utcnow() - timedelta(days=30)).isoformat(),
                },
                {
                    "title": "Marketing Director",
                    "company": "WrongTierCo",
                    "location": "Remote",
                    "url": "https://example.com/wrong-1",
                    "description": "Brand campaigns",
                    "posted_at": datetime.utcnow().isoformat(),
                },
            ],
        )
        assert cfg["capped"] is False
        assert cfg["filtered_stale_or_repost"] == 1
        assert cfg["filtered_tier_mismatch"] == 1
        assert cfg["queued_new_count"] <= 3


@pytest.mark.asyncio
async def test_scam_shield_detector_and_recruiter_verifier():
    from app.services.scam_detector import detect_scam_signals, verify_recruiter_sender

    # 1. Intuit QuickBooks Workforce disposable trial URL
    intuit_bait = detect_scam_signals({
        "title": "junior software engineer",
        "company": "EnergyAlliance",
        "source": "indeed",
        "salary_min": 3300,
        "salary_max": 3405,
        "url": "https://workforce.intuit.com/recruiting/energyalliance-6e37cac8798e468e/39f29434",
        "description": "EnergyAlliance is seeking a junior software engineer...",
    })
    assert intuit_bait["is_high_risk"] is True
    assert any(s["code"] == "intuit_workforce_trial" for s in intuit_bait["signals"])

    # 2. Stolen job description mismatch (Thinkbrg posting Corporate Tools' listing)
    stolen = detect_scam_signals({
        "title": "Junior Software Engineer",
        "company": "Thinkbrg",
        "source": "ziprecruiter",
        "url": "https://www.ziprecruiter.com/c/Corporate-Tools/Job/Junior-Software-Engineer",
        "description": "Junior Software Engineer (Remote) at Thinkbrg. Overview Corporate Tools is hiring a Junior Software Engineer. You will be a traditional company employee.",
    })
    assert stolen["is_high_risk"] is True
    assert any(s["code"] == "stolen_description_mismatch" for s in stolen["signals"])

    # 3. Clean legitimate ATS listing
    legit = detect_scam_signals({
        "title": "Software Engineer, Backend",
        "company": "Stripe",
        "source": "company_boards",
        "salary_min": 135000,
        "salary_max": 175000,
        "url": "https://boards.greenhouse.io/stripe/jobs/551234",
        "description": "Stripe is hiring a Software Engineer to build resilient payment APIs in Python and Go.",
    })
    assert legit["is_high_risk"] is False
    assert legit["risk_level"] == "low"

    # 4. Recruiter verifier catches 5-day-old lookalike domain chesapeakecontrolscareers.com
    async with HSSessionLocal() as db:
        ver = await verify_recruiter_sender(
            sender_input="Gabrielle Rossi <gabrielle@chesapeakecontrolscareers.com>",
            db=db,
            rdap_override={
                "checked": True,
                "domain": "chesapeakecontrolscareers.com",
                "registered_at": "2026-12-09T20:49:52Z",
                "age_days": 5,
                "registrar": "Squarespace Domains II LLC",
            },
        )
        assert ver["verdict"] == "scam_likely"
        assert ver["likely_official_domain"] == "chesapeakecontrols.com"
        assert ver["risk_score"] >= 80


def test_ziprecruiter_open_ended_essay_not_hijacked_by_ged():
    from app.services.question_answerer import answer_single_question

    essay_q = (
        "Tell us about an LLM-powered application or agent you built that real users depend on. "
        "What problem did it solve, who used it, and how did you handle evaluation, monitoring, "
        "and cost once it was live? Include something that didn’t work as expected and what you changed."
    )
    res = answer_single_question(
        essay_q,
        {"title": "AI Engineer", "company": "TestCo"},
        {"full_name": "Justin Kilpatrick"},
        ["Python"],
        field_type="textarea",
        required=True,
    )
    assert res["confidence"] == "needs_generation"
    assert res["answer"] != "Yes"

    # Real High School / GED question still answers Yes
    ged_res = answer_single_question(
        "Do you have a High School Diploma or GED?",
        {"title": "AI Engineer", "company": "TestCo"},
        {"full_name": "Justin Kilpatrick"},
        ["Python"],
        options=["Yes", "No"],
        field_type="radio",
        required=True,
    )
    assert ged_res["answer"] == "Yes"


def test_analyst_and_tier_ii_it_ops_roles_included_across_scrapers():
    from app.services.role_classifier import classify_role
    from app.services.high_signal import classify_target_tier
    from app.services.job_fetcher.filters import matches_query, _is_senior_or_mid_title
    from app.services.autopilot import _NON_SOFTWARE_TITLE_RE, _TECH_TITLE_WORD_RE

    target_titles = [
        ("Data Analyst", "tier_1_swe"),
        ("Business Intelligence (BI) Analyst", "tier_1_swe"),
        ("Tier II IT / Operations Analyst", "tier_2_hybrid"),
    ]
    for title, expected_hs_tier in target_titles:
        cls = classify_role(title, "SQL, Python, dashboards, troubleshooting, and reporting.")
        assert cls["discipline"] == "eng", f"{title} should be classified as 'eng', got {cls}"
        assert not _NON_SOFTWARE_TITLE_RE.search(title), f"{title} must not be excluded by _NON_SOFTWARE_TITLE_RE"
        assert _TECH_TITLE_WORD_RE.search(title), f"{title} must match _TECH_TITLE_WORD_RE"
        assert classify_target_tier(title) == expected_hs_tier

    # Tier II IT / Operations Analyst is early-career (not treated as senior/mid)
    t2_cls = classify_role("Tier II IT / Operations Analyst")
    assert t2_cls["level"] == "junior"
    assert _is_senior_or_mid_title("Tier II IT / Operations Analyst") is False

    # Scraper query filters match all three
    assert matches_query("data analyst", "Junior Data Analyst", "Acme", [], "SQL and Python reporting")
    assert matches_query("business intelligence analyst", "Business Intelligence (BI) Analyst", "Acme", [], "Power BI and SQL")
    assert matches_query("tier 2 it operations analyst", "Tier II IT / Operations Analyst", "Acme", [], "ServiceNow and operations")


def test_never_claims_bachelor_degree_in_answers_or_documents():
    """Ensures no generated screening answer, resume, cover letter, or sanitizer ever claims a completed Bachelor's degree."""
    from app.services.hadoku_client import sanitize_false_bachelor_claims
    from app.services.question_answerer.engine import answer_single_question
    from app.services.question_answerer.tailored_qa import (
        generate_comprehensive_qa_bundle,
        generate_tailored_answer_for_question,
    )

    profile = {
        "full_name": "Justin Kilpatrick",
        "title": "Software Engineer",
        "summary": "Full-stack software engineer specializing in Python, TypeScript, React, FastAPI, and SQL.",
        "master_resume_text": (
            "TECHNICAL PROJECTS\n"
            "JobPulse — Automated Career Platform (Python, FastAPI, React, TypeScript, SQLite)\n"
            "Built an automated job discovery and ATS application assistant.\n\n"
            "PROFESSIONAL EXPERIENCE\n"
            "Hyperice | Watertown, MA\n"
            "Product Service Technician | Nov 2025 - Present\n"
            "Executed hardware diagnostics and workflow automation.\n\n"
            "EDUCATION\n"
            "Middlesex Community College, Associate in Liberal Studies\n"
            "University of Massachusetts Lowell, Undergraduate Coursework in Mathematics (Credits toward Bachelor's)\n"
        ),
    }
    job = {
        "title": "Junior Data Analyst",
        "company": "Acme Analytics",
        "description": "Python, SQL, BI dashboards, and data pipelines.",
    }

    # 1. Motivation answer must mention Associate's + Mathematics coursework, never a completed Bachelor's or Mathematics degree
    mot = generate_tailored_answer_for_question(
        "Why are you interested in this role at Acme Analytics?",
        job_data=job,
        profile_data=profile,
        candidate_skills=["Python", "SQL", "TypeScript"],
        field_type="textarea",
    )
    mot_ans = mot["answer"].lower()
    assert "mathematics degree" not in mot_ans
    assert "ba in mathematics" not in mot_ans
    assert "b.a." not in mot_ans
    assert "bachelor" not in mot_ans
    assert "associate's degree" in mot_ans
    assert "coursework" in mot_ans

    # 2. Direct Bachelor's degree screening checks must truthfully answer No (or explain Associate's + credits on open textareas)
    assert (
        answer_single_question(
            "Do you hold a Bachelor's degree?",
            job_data=job,
            profile_data=profile,
            candidate_skills=["Python"],
            field_type="text",
        )["answer"]
        == "No"
    )
    assert (
        generate_tailored_answer_for_question(
            "Do you have a Bachelor's degree in Computer Science or a related field?",
            job_data=job,
            profile_data=profile,
            options=["Yes", "No"],
            field_type="radio",
        )["answer"]
        == "No"
    )
    open_bach = generate_tailored_answer_for_question(
        "Do you possess a 4-year Bachelor's degree? If not, please describe your education.",
        job_data=job,
        profile_data=profile,
        field_type="textarea",
    )["answer"]
    assert open_bach.startswith("No")
    assert "Associate's degree" in open_bach
    assert "credits toward a Bachelor's in Mathematics" in open_bach

    # 3. Highest degree dropdown picks Associate's even when question mentions Bachelor's
    deg_opt = generate_tailored_answer_for_question(
        "Highest degree earned (High School, Associate's, Bachelor's, Master's)",
        job_data=job,
        profile_data=profile,
        options=["High School", "Associate's Degree", "Bachelor's Degree", "Master's Degree"],
        field_type="select",
    )["answer"]
    assert deg_opt == "Associate's Degree"

    # 4. Sanitizer scrubs false claims while preserving legitimate denials and 'credits toward a Bachelor's'
    dirty = (
        "I hold a Bachelor's degree and a B.A. in Mathematics, and my Mathematics degree from UMass Lowell prepared me well."
    )
    cleaned = sanitize_false_bachelor_claims(dirty)
    assert "B.A." not in cleaned
    assert "Mathematics degree" not in cleaned
    assert "hold a Bachelor's" not in cleaned
    assert "hold an Associate's degree" in cleaned

    truthful = (
        "I do not hold a Bachelor's degree; I earned an Associate's degree and completed credits toward a Bachelor's in Mathematics."
    )
    assert sanitize_false_bachelor_claims(truthful) == truthful

    # 5. Full Q&A bundle never emits a false Bachelor's claim even if legacy app_kit contains one
    bundle = generate_comprehensive_qa_bundle(
        job_data=job,
        profile_data=profile,
        candidate_skills=["Python", "SQL"],
        app_kit={"why_hook": "With a B.A. in Mathematics and my Mathematics degree from UMass Lowell, I love data."},
    )
    for item in bundle:
        a = item.get("answer") or ""
        assert "B.A." not in a
        assert "Mathematics degree" not in a


def test_open_ended_reading_comprehension_and_bullet_prose_grammar():
    """
    Verifies non-work self-taught prompts, behavioral prompts, and messy-data prompts
    are never hijacked by job-description overlap or ungrammatical resume bullets.
    """
    from app.services.question_answerer.tailored_qa import (
        _format_bullet_prose,
        generate_tailored_answer_for_question,
    )

    profile = {
        "full_name": "Justin Kilpatrick",
        "title": "Software Engineer",
        "summary": "Full-stack software engineer specializing in Python, TypeScript, React, FastAPI, and SQL.",
        "master_resume_text": (
            "TECHNICAL PROJECTS\n"
            "Nexus Master OS — Local-First Web OS (FastAPI, React, TypeScript, Tailwind CSS, Three.js, SQLite)\n"
            "Architected a 3-tier local-first operating environment combining a FastAPI async kernel daemon and React desktop shell.\n\n"
            "PROFESSIONAL EXPERIENCE\n"
            "Hyperice | Watertown, MA\n"
            "Product Service Technician | November 2025 – Present\n"
            "Executed systematic hardware diagnostics and root-cause analysis on complex electromechanical devices, Normatec systems, and PCBs.\n"
            "Administered Microsoft Dynamics 365 CRM workflows, optimizing ticket routing, RMA tracking, and SLA adherence.\n\n"
            "EDUCATION\n"
            "Middlesex Community College, Associate in Liberal Studies\n"
            "University of Massachusetts Lowell, Undergraduate Coursework in Mathematics (Credits toward Bachelor's)\n"
        ),
    }
    # Heavy keyword overlap in job description previously inflated top_role_score / top_proj_score >= 8 on every question
    job = {
        "title": "Data Analyst I",
        "company": "Gupta Media",
        "description": (
            "Analyze complex data workflows, CRM ticket routing, SLA tracking, diagnostics, "
            "root-cause analysis, SQLite, FastAPI, React, TypeScript, and Microsoft systems."
        ),
    }

    # 1. Non-work self-taught complex topic & process prompt (exact Gupta Media screenshot regression)
    non_work = generate_tailored_answer_for_question(
        "Tell us about a complex, non-work-related topic you recently taught yourself. Briefly explain your process for figuring it out.*",
        job_data=job,
        profile_data=profile,
        candidate_skills=["Python", "SQL"],
        field_type="textarea",
    )["answer"]
    assert non_work.startswith("Outside of work, I recently taught myself")
    assert "Hyperice" not in non_work
    assert "Gupta Media" not in non_work
    assert "first principles" in non_work
    assert "sandbox" in non_work

    # 2. Action-verb resume bullets always get first-person 'I ' subject
    assert _format_bullet_prose("Executed systematic hardware diagnostics on PCBs.") == "I executed systematic hardware diagnostics on PCBs."
    assert _format_bullet_prose("Administered Microsoft Dynamics 365 CRM workflows.") == "I administered Microsoft Dynamics 365 CRM workflows."

    # 3. Weakness prompt never brags 'My core strength is...'
    weak = generate_tailored_answer_for_question(
        "What is an area for improvement or weakness you are actively working on?",
        job_data=job,
        profile_data=profile,
        field_type="textarea",
    )["answer"]
    assert "my core strength" not in weak.lower()
    assert "time-boxing" in weak.lower()

    # 4. Collaboration & Messy-Data prompts reach their dedicated handlers instead of dumping Nexus/Hyperice bullets
    collab = generate_tailored_answer_for_question(
        "Tell us about how you collaborate with cross-functional stakeholders.",
        job_data=job,
        profile_data=profile,
        field_type="textarea",
    )["answer"]
    assert "empathetic communication" in collab

    messy = generate_tailored_answer_for_question(
        "Describe how you approach messy data to uncover an actionable insight.",
        job_data=job,
        profile_data=profile,
        field_type="textarea",
    )["answer"]
    assert "86,000+" in messy
    assert "outliers" in messy




