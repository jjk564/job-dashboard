import asyncio
import logging
import time
from typing import Any, Dict, List, Optional
from .filters import (
    _matches_target_location,
    is_paid_or_paywalled_job,
    is_us_eligible,
    matches_query,
)

logger = logging.getLogger(__name__)

# 15. Hadoku Scraper Corpus (https://hadoku.me/jobplatform/api/jobs fed by scraper.hadoku.me)
_HADOKU_CORPUS_CACHE: Dict[str, Any] = {"timestamp": 0.0, "jobs": []}


async def fetch_hadoku_scraper_jobs(
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    include_remote: bool = True,
) -> List[Dict[str, Any]]:
    """
    Pulls scraped postings from the Hadoku JobPlatform D1 corpus (populated nightly
    and on-demand by hadoku-scrape across 200+ Greenhouse, Ashby, Lever, RemoteOK,
    Remotive, and Muse targets).
    Fetches both general date-sorted and remote-specific postings in parallel,
    cleans synthetic test entries, and normalizes them for discovery.
    """
    from ..hadoku_client import fetch_hadoku_jobplatform_jobs, get_hadoku_user_key

    now = time.time()
    try:
        if now - _HADOKU_CORPUS_CACHE["timestamp"] > 300 or not _HADOKU_CORPUS_CACHE["jobs"]:
            if not get_hadoku_user_key():
                return []

            # Fetch multiple pages in parallel: junior/early-career profile + recent date + remote postings
            HADOKU_JUNIOR_PROFILE_ID = "c97441d2-f543-4991-b0ff-056f4469ee70"
            fetch_tasks = [
                fetch_hadoku_jobplatform_jobs(limit=100, page=1, profile_id=HADOKU_JUNIOR_PROFILE_ID, sort="score"),
                fetch_hadoku_jobplatform_jobs(limit=100, page=2, profile_id=HADOKU_JUNIOR_PROFILE_ID, sort="score"),
                fetch_hadoku_jobplatform_jobs(limit=100, page=3, profile_id=HADOKU_JUNIOR_PROFILE_ID, sort="score"),
                fetch_hadoku_jobplatform_jobs(limit=100, page=1, sort="date"),
                fetch_hadoku_jobplatform_jobs(limit=100, page=2, sort="date"),
                fetch_hadoku_jobplatform_jobs(limit=100, page=1, workplace="remote", sort="date"),
                fetch_hadoku_jobplatform_jobs(limit=100, page=2, workplace="remote", sort="date"),
            ]
            pages_result = await asyncio.gather(*fetch_tasks, return_exceptions=True)

            raw_list = []
            seen_raw_keys = set()
            for batch in pages_result:
                if isinstance(batch, list):
                    for item in batch:
                        key = (item.get("url") or (item.get("title"), item.get("company")))
                        if key not in seen_raw_keys:
                            seen_raw_keys.add(key)
                            raw_list.append(item)

            normalized = []
            for item in raw_list:
                title = (item.get("title") or "").strip()
                company = (item.get("company") or "").strip()
                apply_url = (item.get("url") or item.get("application_url") or "").strip()
                if not title or not company or not apply_url:
                    continue

                # Filter out synthetic test jobs (e.g. bug bash testing or synthetic deauth tests)
                title_lower = title.lower()
                company_lower = company.lower()
                if company_lower == "linkedin" and any(
                    k in title_lower for k in ["bug bash", "deauth test", "sj_test", "rf_test", "test_job", "test job", "anirban", "sgupta", "bo prim"]
                ):
                    continue

                loc = (item.get("location") or "United States").strip()
                wp_raw = (item.get("workplace_type") or "").lower().strip()
                is_rem = wp_raw == "remote" or "remote" in loc.lower() or "remote" in title_lower
                wp = "remote" if is_rem else ("onsite" if wp_raw in ("onsite", "on_site") else "hybrid")
                ats_tag = (item.get("ats") or item.get("source_site") or "hadoku").lower()
                if is_paid_or_paywalled_job(apply_url, ats_tag):
                    continue
                slug_tag = (item.get("slug") or "").lower()
                role_level = (item.get("role_level") or "").lower()
                tags = [t for t in ["hadoku", ats_tag, slug_tag, role_level, "remote" if is_rem else ""] if t]
                desc = (
                    item.get("description")
                    or f"{title} at {company} ({loc}). Scraped via Hadoku ({ats_tag}{':' + slug_tag if slug_tag else ''})."
                )
                normalized.append({
                    "title": title,
                    "company": company,
                    "location": loc,
                    "workplace_type": wp,
                    "url": apply_url,
                    "salary_min": float(item["salary_min"]) if item.get("salary_min") else None,
                    "salary_max": float(item["salary_max"]) if item.get("salary_max") else None,
                    "salary_currency": "USD",
                    "tags": tags[:6],
                    "description": desc[:4000],
                    "source": "hadoku",
                })
            if normalized:
                _HADOKU_CORPUS_CACHE["jobs"] = normalized
                _HADOKU_CORPUS_CACHE["timestamp"] = now

        results = []
        for j in _HADOKU_CORPUS_CACHE["jobs"]:
            if us_only and not is_us_eligible(location=j["location"], title=j["title"], text=j["description"]):
                continue
            is_rem = j["workplace_type"] == "remote" or "remote" in j["location"].lower()
            if not _matches_target_location(j["location"], location, is_rem, include_remote):
                continue
            if not matches_query(
                query, j["title"], j["company"], j["tags"], j["description"],
                location=j["location"], workplace_type=j["workplace_type"],
                salary_min=j.get("salary_min"), salary_max=j.get("salary_max"),
            ):
                continue
            results.append(j)
            if len(results) >= 400:
                break
        return results
    except Exception as e:
        logger.debug(f"Hadoku scraper corpus fetch error: {e}")
        return []
