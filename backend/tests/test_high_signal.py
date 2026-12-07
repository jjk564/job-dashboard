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
