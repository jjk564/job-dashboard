import asyncio
import logging
import time
from typing import Any, Dict, List, Optional
from ..job_extractor import extract_salary_range
from ..location_matcher import is_job_in_range
from .filters import is_paid_or_paywalled_job
from .public_boards import (
    fetch_adzuna_jobs,
    fetch_arbeitnow_jobs,
    fetch_hackernews_jobs,
    fetch_himalayas_jobs,
    fetch_jobicy_jobs,
    fetch_simplify_jobs,
    fetch_themuse_jobs,
)
from .aggregators import (
    fetch_glassdoor_jobs,
    fetch_indeed_jobs,
    fetch_linkedin_jobs,
    fetch_ziprecruiter_jobs,
)
from .company_boards import fetch_company_boards_jobs
from .bigtech import fetch_bigtech_jobs
from .hadoku_board import fetch_hadoku_scraper_jobs

logger = logging.getLogger(__name__)

# Aggregated Search with Source Filtering, US-Only, and Location Radius Support
_SEARCH_CACHE: Dict[str, Dict[str, Any]] = {}
_SEARCH_CACHE_TTL_SECONDS = 300  # 5 minutes TTL


async def search_aggregated_jobs(
    query: Optional[str] = None,
    source: Optional[str] = None,
    adzuna_app_id: Optional[str] = None,
    adzuna_app_key: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    radius: Optional[int] = None,
    include_remote: bool = True,
    min_salary: Optional[float] = None,
    include_undisclosed_salary: bool = True,
    force_refresh: bool = False
) -> List[Dict[str, Any]]:
    """Aggregates listings concurrently across all supported boards with US, salary, and location/radius filtering."""
    q_norm = (query or "").lower().strip()
    cache_key = f"{q_norm}|{source or 'all'}|{us_only}|{(location or '').lower().strip()}|{radius or 0}|{include_remote}|{min_salary or 0}|{include_undisclosed_salary}"
    now = time.time()

    if not force_refresh and cache_key in _SEARCH_CACHE:
        entry = _SEARCH_CACHE[cache_key]
        if now - entry["timestamp"] < _SEARCH_CACHE_TTL_SECONDS:
            logger.info(f"Returning {len(entry['jobs'])} cached jobs for search key: {cache_key}")
            return list(entry["jobs"])

    tasks = []
    source_lower = (source or "all").lower()

    if source_lower in ("all", "hadoku"):
        tasks.append(fetch_hadoku_scraper_jobs(query, us_only=us_only, location=location, include_remote=include_remote))
    if source_lower in ("all", "bigtech"):
        tasks.append(fetch_bigtech_jobs(query, us_only=us_only, location=location, include_remote=include_remote))
    if source_lower in ("all", "company_boards"):
        tasks.append(fetch_company_boards_jobs(query, us_only=us_only, location=location, include_remote=include_remote))
    if source_lower in ("all", "simplify"):
        tasks.append(fetch_simplify_jobs(query, us_only=us_only, location=location, include_remote=include_remote))
    if source_lower in ("all", "indeed"):
        tasks.append(fetch_indeed_jobs(query, us_only=us_only, location=location, radius=radius, include_remote=include_remote))
    if source_lower in ("all", "linkedin"):
        tasks.append(fetch_linkedin_jobs(query, us_only=us_only, location=location, radius=radius, include_remote=include_remote))
    if source_lower in ("all", "glassdoor"):
        tasks.append(fetch_glassdoor_jobs(query, us_only=us_only, location=location, radius=radius, include_remote=include_remote))
    if source_lower in ("all", "ziprecruiter"):
        tasks.append(fetch_ziprecruiter_jobs(query, us_only=us_only, location=location, radius=radius, include_remote=include_remote))
    if source_lower in ("all", "themuse"):
        tasks.append(fetch_themuse_jobs(query, us_only=us_only, location=location, include_remote=include_remote))
    if source_lower in ("all", "adzuna"):
        tasks.append(fetch_adzuna_jobs(query, adzuna_app_id, adzuna_app_key, us_only=us_only, location=location, radius=radius, min_salary=min_salary))

    # Remote / global boards: include if include_remote is True, or if user hasn't specified a strict local location, or if explicitly selected
    should_fetch_remote_boards = include_remote or not location or source_lower != "all"

    if should_fetch_remote_boards:
        if source_lower in ("all", "arbeitnow"):
            tasks.append(fetch_arbeitnow_jobs(query, us_only=us_only))
        if source_lower in ("all", "jobicy"):
            tasks.append(fetch_jobicy_jobs(query, us_only=us_only))
        if source_lower in ("all", "himalayas"):
            tasks.append(fetch_himalayas_jobs(query, us_only=us_only))
        if source_lower in ("all", "hackernews"):
            tasks.append(fetch_hackernews_jobs(query, us_only=us_only))

    results_lists = await asyncio.gather(*tasks, return_exceptions=True)

    combined = []
    for r in results_lists:
        if isinstance(r, list):
            for item in r:
                if is_paid_or_paywalled_job(item.get("url"), item.get("source")):
                    continue
                combined.append(item)
        elif isinstance(r, Exception):
            logger.warning(f"Error during parallel job fetch: {r}")

    # If location is provided, enforce location and radius filtering across all aggregated sources:
    # 1. Pure remote positions are kept if include_remote is True, and excluded if include_remote is False.
    # 2. Hybrid and Onsite positions (which expect physical office presence) MUST be within radius of location.
    if location and location.strip():
        combined = [
            j for j in combined
            if is_job_in_range(
                job_location=j.get("location", ""),
                target_location=location,
                radius_miles=radius,
                workplace_type=j.get("workplace_type", ""),
                is_remote=j.get("workplace_type") == "remote" or "remote" in (j.get("location") or "").lower(),
                include_remote=include_remote,
                title=j.get("title", "")
            )
        ]

    # Backfill salary from description for any listings missing salary
    for j in combined:
        if j.get("salary_min") is None and j.get("salary_max") is None and j.get("description"):
            s_min, s_max = extract_salary_range(j["description"])
            if s_min is not None or s_max is not None:
                j["salary_min"] = s_min
                j["salary_max"] = s_max

    # Enforce minimum compensation filter if requested
    if min_salary and min_salary > 0:
        def meets_salary(job: Dict[str, Any]) -> bool:
            s_min = job.get("salary_min")
            s_max = job.get("salary_max")
            if s_max is not None:
                return s_max >= min_salary
            if s_min is not None:
                return s_min >= min_salary
            return include_undisclosed_salary

        combined = [j for j in combined if meets_salary(j)]

    # Deduplicate by title + company
    seen = set()
    unique_jobs = []
    for j in combined:
        key = f"{j['title'].lower().strip()}|{j['company'].lower().strip()}"
        if key not in seen:
            seen.add(key)
            unique_jobs.append(j)

    _SEARCH_CACHE[cache_key] = {
        "timestamp": now,
        "jobs": list(unique_jobs)
    }

    return unique_jobs
