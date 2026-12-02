import asyncio
import logging
import random
import time
from typing import Any, Dict, List, Optional
import httpx
from ..job_extractor import get_stealth_headers
from .rate_limit import _BOARD_ETAG_CACHE
from .filters import _matches_target_location, is_us_eligible, matches_query

logger = logging.getLogger(__name__)

# 13. Direct Multi-Company ATS Boards (Greenhouse, Ashby, Lever for 45+ Top Tech Companies)
GREENHOUSE_COMPANIES = [
    ("anthropic", "Anthropic"),
    ("stripe", "Stripe"),
    ("cloudflare", "Cloudflare"),
    ("databricks", "Databricks"),
    ("datadog", "Datadog"),
    ("mongodb", "MongoDB"),
    ("elastic", "Elastic"),
    ("okta", "Okta"),
    ("toast", "Toast"),
    ("samsara", "Samsara"),
    ("brex", "Brex"),
    ("roblox", "Roblox"),
    ("affirm", "Affirm"),
    ("epicgames", "Epic Games"),
    ("asana", "Asana"),
    ("instacart", "Instacart"),
    ("carta", "Carta"),
    ("gusto", "Gusto"),
    ("twitch", "Twitch"),
    ("coursera", "Coursera"),
    ("vercel", "Vercel"),
    ("coinbase", "Coinbase"),
    ("discord", "Discord"),
    ("reddit", "Reddit"),
    ("robinhood", "Robinhood"),
    ("pinterest", "Pinterest"),
    ("figma", "Figma"),
    ("airbnb", "Airbnb"),
    ("gitlab", "GitLab"),
    ("duolingo", "Duolingo"),
    ("twilio", "Twilio"),
    ("scaleai", "Scale AI"),
    ("zscaler", "Zscaler"),
    ("ripple", "Ripple"),
    ("launchdarkly", "LaunchDarkly"),
]

ASHBY_COMPANIES = [
    ("openai", "OpenAI"),
    ("ramp", "Ramp"),
    ("linear", "Linear"),
    ("notion", "Notion"),
    ("plaid", "Plaid"),
    ("supabase", "Supabase"),
    ("posthog", "PostHog"),
    ("perplexity", "Perplexity"),
    ("elevenlabs", "ElevenLabs"),
    ("cohere", "Cohere"),
    ("modal", "Modal"),
    ("replit", "Replit"),
    ("warp", "Warp"),
    ("snyk", "Snyk"),
    ("deepgram", "Deepgram"),
    ("langchain", "LangChain"),
]

LEVER_COMPANIES = [
    ("palantir", "Palantir"),
    ("zoox", "Zoox"),
]

_COMPANY_BOARDS_CACHE: Dict[str, Any] = {"timestamp": 0.0, "jobs": []}


async def _fetch_single_greenhouse_board(
    client: httpx.AsyncClient,
    slug: str,
    company_name: str,
    sem: Optional[asyncio.Semaphore] = None,
) -> List[Dict[str, Any]]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
    cache_key = f"gh:{slug}"
    cached = _BOARD_ETAG_CACHE.get(cache_key)
    out = []
    try:
        if sem:
            async with sem:
                await asyncio.sleep(random.uniform(0.04, 0.20))
                req_headers = {}
                if cached and cached.get("etag"):
                    req_headers["If-None-Match"] = cached["etag"]
                if cached and cached.get("last_modified"):
                    req_headers["If-Modified-Since"] = cached["last_modified"]
                resp = await client.get(url, headers=req_headers)
        else:
            resp = await client.get(url)

        if resp.status_code == 304 and cached:
            return cached.get("jobs", [])

        if resp.status_code == 200:
            for j in resp.json().get("jobs", []):
                title = (j.get("title") or "").strip()
                loc = (j.get("location", {}) or {}).get("name", "United States") or "United States"
                apply_url = (j.get("absolute_url") or "").strip()
                if not title or not apply_url:
                    continue
                depts = [d.get("name", "") for d in (j.get("departments") or []) if isinstance(d, dict) and d.get("name")]
                is_remote = "remote" in loc.lower() or "remote" in title.lower() or "anywhere" in loc.lower()
                tags = ["company_boards", "greenhouse", slug] + [d.lower() for d in depts[:2]]
                if is_remote:
                    tags.append("remote")
                desc = f"{title} at {company_name} ({loc}). Department: {', '.join(depts) if depts else 'Engineering & Tech'}."
                out.append({
                    "title": title,
                    "company": company_name,
                    "location": loc,
                    "workplace_type": "remote" if is_remote else "hybrid",
                    "url": apply_url,
                    "salary_min": None,
                    "salary_max": None,
                    "salary_currency": "USD",
                    "tags": tags[:6],
                    "description": desc,
                    "source": "company_boards",
                })
            _BOARD_ETAG_CACHE[cache_key] = {
                "etag": resp.headers.get("ETag"),
                "last_modified": resp.headers.get("Last-Modified"),
                "jobs": out,
                "ts": time.time(),
            }
    except Exception as e:
        logger.debug(f"Greenhouse board {slug} error: {e}")
        if cached and cached.get("jobs"):
            return cached["jobs"]
    return out


async def _fetch_single_ashby_board(
    client: httpx.AsyncClient,
    slug: str,
    company_name: str,
    sem: Optional[asyncio.Semaphore] = None,
) -> List[Dict[str, Any]]:
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"
    cache_key = f"ashby:{slug}"
    cached = _BOARD_ETAG_CACHE.get(cache_key)
    out = []
    try:
        if sem:
            async with sem:
                await asyncio.sleep(random.uniform(0.05, 0.25))
                req_headers = {}
                if cached and cached.get("etag"):
                    req_headers["If-None-Match"] = cached["etag"]
                resp = await client.get(url, headers=req_headers)
        else:
            resp = await client.get(url)

        if resp.status_code == 304 and cached:
            return cached.get("jobs", [])

        if resp.status_code == 200:
            for j in resp.json().get("jobs", []):
                if not j.get("isListed", True):
                    continue
                title = (j.get("title") or "").strip()
                loc = (j.get("location") or "United States").strip()
                apply_url = (j.get("jobUrl") or j.get("applyUrl") or "").strip()
                if not title or not apply_url:
                    continue
                dept = (j.get("department") or "").strip()
                team = (j.get("team") or "").strip()
                is_remote = bool(j.get("isRemote")) or str(j.get("workplaceType") or "").lower() == "remote" or "remote" in loc.lower()

                sal_min = None
                sal_max = None
                comp = j.get("compensation") or {}
                for sc in (comp.get("summaryComponents") or []):
                    if sc.get("compensationType") == "Salary":
                        if sc.get("minValue"):
                            sal_min = float(sc["minValue"])
                        if sc.get("maxValue"):
                            sal_max = float(sc["maxValue"])
                        break

                tags = ["company_boards", "ashby", slug]
                if dept:
                    tags.append(dept.lower())
                if is_remote:
                    tags.append("remote")

                plain = (j.get("descriptionPlain") or "").strip()
                desc = plain[:4000] if plain else f"{title} at {company_name} ({loc}). {dept} {team}."

                out.append({
                    "title": title,
                    "company": company_name,
                    "location": loc,
                    "workplace_type": "remote" if is_remote else "hybrid",
                    "url": apply_url,
                    "salary_min": sal_min,
                    "salary_max": sal_max,
                    "salary_currency": "USD",
                    "tags": tags[:6],
                    "description": desc,
                    "source": "company_boards",
                })
            _BOARD_ETAG_CACHE[cache_key] = {
                "etag": resp.headers.get("ETag"),
                "last_modified": resp.headers.get("Last-Modified"),
                "jobs": out,
                "ts": time.time(),
            }
    except Exception as e:
        logger.debug(f"Ashby board {slug} error: {e}")
        if cached and cached.get("jobs"):
            return cached["jobs"]
    return out


async def _fetch_single_lever_board(
    client: httpx.AsyncClient,
    slug: str,
    company_name: str,
    sem: Optional[asyncio.Semaphore] = None,
) -> List[Dict[str, Any]]:
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    cache_key = f"lever:{slug}"
    cached = _BOARD_ETAG_CACHE.get(cache_key)
    out = []
    try:
        if sem:
            async with sem:
                await asyncio.sleep(random.uniform(0.05, 0.22))
                req_headers = {}
                if cached and cached.get("etag"):
                    req_headers["If-None-Match"] = cached["etag"]
                resp = await client.get(url, headers=req_headers)
        else:
            resp = await client.get(url)

        if resp.status_code == 304 and cached:
            return cached.get("jobs", [])

        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list):
                for j in data:
                    title = (j.get("text") or "").strip()
                    cats = j.get("categories") or {}
                    loc = (cats.get("location") or "United States").strip()
                    team = (cats.get("team") or "").strip()
                    apply_url = (j.get("hostedUrl") or j.get("applyUrl") or "").strip()
                    if not title or not apply_url:
                        continue
                    is_remote = str(j.get("workplaceType") or "").lower() == "remote" or "remote" in loc.lower()
                    tags = ["company_boards", "lever", slug]
                    if team:
                        tags.append(team.lower())
                    if is_remote:
                        tags.append("remote")
                    plain = (j.get("descriptionPlain") or "").strip()
                    desc = plain[:4000] if plain else f"{title} at {company_name} ({loc}). {team}."
                    out.append({
                        "title": title,
                        "company": company_name,
                        "location": loc,
                        "workplace_type": "remote" if is_remote else "hybrid",
                        "url": apply_url,
                        "salary_min": None,
                        "salary_max": None,
                        "salary_currency": "USD",
                        "tags": tags[:6],
                        "description": desc,
                        "source": "company_boards",
                    })
                _BOARD_ETAG_CACHE[cache_key] = {
                    "etag": resp.headers.get("ETag"),
                    "last_modified": resp.headers.get("Last-Modified"),
                    "jobs": out,
                    "ts": time.time(),
                }
    except Exception as e:
        logger.debug(f"Lever board {slug} error: {e}")
        if cached and cached.get("jobs"):
            return cached["jobs"]
    return out


async def fetch_company_boards_jobs(
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    include_remote: bool = True
) -> List[Dict[str, Any]]:
    """Fetch jobs directly from 50+ top tech companies' Greenhouse, Ashby, and Lever ATS boards with bounded concurrency, micro-jitter, and conditional ETag caching."""
    now = time.time()
    headers = get_stealth_headers(json_api=True)

    try:
        if now - _COMPANY_BOARDS_CACHE["timestamp"] > 300 or not _COMPANY_BOARDS_CACHE["jobs"]:
            sem = asyncio.Semaphore(8)
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=headers) as client:
                board_tasks = (
                    [_fetch_single_greenhouse_board(client, s, n, sem=sem) for s, n in GREENHOUSE_COMPANIES]
                    + [_fetch_single_ashby_board(client, s, n, sem=sem) for s, n in ASHBY_COMPANIES]
                    + [_fetch_single_lever_board(client, s, n, sem=sem) for s, n in LEVER_COMPANIES]
                )
                board_results = await asyncio.gather(*board_tasks, return_exceptions=True)
                all_board_jobs = []
                for br in board_results:
                    if isinstance(br, list):
                        all_board_jobs.extend(br)
                if all_board_jobs:
                    _COMPANY_BOARDS_CACHE["jobs"] = all_board_jobs
                    _COMPANY_BOARDS_CACHE["timestamp"] = now

        q_lower = (query or "").lower().strip()
        all_company_names = [n.lower() for _, n in GREENHOUSE_COMPANIES + ASHBY_COMPANIES + LEVER_COMPANIES]
        is_specific_company_q = any(c in q_lower for c in all_company_names)
        max_per_company = 60 if is_specific_company_q else 25

        company_counts: Dict[str, int] = {}
        results = []

        for j in _COMPANY_BOARDS_CACHE["jobs"]:
            comp = j["company"]
            if company_counts.get(comp, 0) >= max_per_company:
                continue
            if us_only and not is_us_eligible(location=j["location"], title=j["title"], text=j["description"]):
                continue
            is_rem = j["workplace_type"] == "remote" or "remote" in j["location"].lower()
            if not _matches_target_location(j["location"], location, is_rem, include_remote):
                continue
            if not matches_query(
                query, j["title"], comp, j["tags"], j["description"],
                location=j["location"], workplace_type=j["workplace_type"],
                salary_min=j.get("salary_min"), salary_max=j.get("salary_max")
            ):
                continue

            company_counts[comp] = company_counts.get(comp, 0) + 1
            results.append(j)
            if len(results) >= 350:
                break

        return results
    except Exception as e:
        logger.warning(f"Error fetching company boards jobs: {e}")
        return []
