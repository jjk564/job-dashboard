import asyncio
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional
import httpx
from .rate_limit import HEADERS, clean_html
from .filters import _matches_target_location, is_us_eligible, matches_query

logger = logging.getLogger(__name__)


# 1. RemoteOK (Disabled — requires paid subscription/premium to apply)
async def fetch_remoteok_jobs(query: Optional[str] = None, us_only: bool = True) -> List[Dict[str, Any]]:
    """Disabled: RemoteOK is excluded as a paid/paywalled board."""
    return []


# 2. Arbeitnow
async def fetch_arbeitnow_jobs(query: Optional[str] = None, us_only: bool = True) -> List[Dict[str, Any]]:
    """Fetch jobs from Arbeitnow public API."""
    url = "https://www.arbeitnow.com/api/job-board-api"
    results = []
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            resp = await client.get(url, headers=HEADERS)
            if resp.status_code == 200:
                data = resp.json()
                jobs = data.get("data", [])
                for j in jobs:
                    title = j.get("title", "")
                    company = j.get("company_name", "")
                    tags = j.get("tags", [])
                    description = clean_html(j.get("description", ""))
                    apply_url = j.get("url", "")
                    is_remote = j.get("remote", False)
                    location = j.get("location", "Remote" if is_remote else "Onsite") or "Remote"

                    # US filter
                    if us_only and not is_us_eligible(location=location, title=title, text=description):
                        continue

                    if not matches_query(query, title, company, tags, description, location=location, workplace_type="remote" if is_remote else "hybrid"):
                        continue

                    results.append({
                        "title": title,
                        "company": company,
                        "location": location,
                        "workplace_type": "remote" if is_remote else "hybrid",
                        "url": apply_url,
                        "salary_min": None,
                        "salary_max": None,
                        "salary_currency": "USD",
                        "tags": tags,
                        "description": description,
                        "source": "arbeitnow",
                    })
                    if len(results) >= 60:
                        break
    except Exception as e:
        logger.warning(f"Error fetching Arbeitnow jobs: {e}")
    return results


# 3. Jobicy
async def fetch_jobicy_jobs(query: Optional[str] = None, us_only: bool = True) -> List[Dict[str, Any]]:
    """Fetch jobs from Jobicy public API."""
    url = "https://jobicy.com/api/v2/remote-jobs?count=100&tag=dev&geo=usa" if us_only else "https://jobicy.com/api/v2/remote-jobs?count=100&tag=dev"
    results = []
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            resp = await client.get(url, headers=HEADERS)
            if resp.status_code == 200:
                data = resp.json()
                jobs = data.get("jobs", [])
                for j in jobs:
                    title = j.get("jobTitle", "")
                    company = j.get("companyName", "")
                    tags = [j.get("jobCategory", "")] if j.get("jobCategory") else []
                    description = clean_html(j.get("jobDescription", ""))
                    apply_url = j.get("url", "")
                    location = j.get("jobGeo", "Remote") or "Remote"
                    salary_min = float(j.get("annualSalaryMin", 0)) if j.get("annualSalaryMin") else None
                    salary_max = float(j.get("annualSalaryMax", 0)) if j.get("annualSalaryMax") else None

                    # US filter
                    if us_only and not is_us_eligible(location=location, title=title, text=description):
                        continue

                    if not matches_query(query, title, company, tags, description, location=location, workplace_type="remote"):
                        continue

                    results.append({
                        "title": title,
                        "company": company,
                        "location": location,
                        "workplace_type": "remote",
                        "url": apply_url,
                        "salary_min": salary_min,
                        "salary_max": salary_max,
                        "salary_currency": j.get("salaryCurrency", "USD") or "USD",
                        "tags": tags,
                        "description": description,
                        "source": "jobicy",
                    })
                    if len(results) >= 60:
                        break
    except Exception as e:
        logger.warning(f"Error fetching Jobicy jobs: {e}")
    return results


# 4. Himalayas (Public API) - Filtered to US Only
async def fetch_himalayas_jobs(query: Optional[str] = None, us_only: bool = True) -> List[Dict[str, Any]]:
    """Fetch remote opportunities from Himalayas public API (filtered for US eligibility)."""
    results = []
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            offsets = (0, 20, 40, 60)
            responses = await asyncio.gather(
                *[client.get(f"https://himalayas.app/jobs/api?limit=20&offset={offset}", headers=HEADERS) for offset in offsets],
                return_exceptions=True
            )
            for resp in responses:
                if isinstance(resp, Exception) or resp.status_code != 200:
                    continue
                data = resp.json()
                jobs = data.get("jobs", [])
                for j in jobs:
                    title = j.get("title", "")
                    company = j.get("companyName", "")
                    categories = j.get("categories", [])
                    description = clean_html(j.get("description", ""))
                    apply_url = j.get("applicationLink") or f"https://himalayas.app/companies/{j.get('companySlug')}/jobs/{j.get('guid')}"
                    location_restrictions = j.get("locationRestrictions", [])
                    location = ", ".join(location_restrictions) if location_restrictions else "United States / Remote"
                    salary_min = float(j.get("minSalary", 0)) if j.get("minSalary") else None
                    salary_max = float(j.get("maxSalary", 0)) if j.get("maxSalary") else None

                    # Strict US filtering for Himalayas
                    if us_only and not is_us_eligible(
                        location=location,
                        title=title,
                        text=description,
                        location_list=location_restrictions
                    ):
                        continue

                    if not matches_query(query, title, company, categories, description, location=location, workplace_type="remote", salary_min=salary_min, salary_max=salary_max):
                        continue

                    results.append({
                        "title": title,
                        "company": company,
                        "location": location,
                        "workplace_type": "remote",
                        "url": apply_url,
                        "salary_min": salary_min,
                        "salary_max": salary_max,
                        "salary_currency": j.get("currency", "USD") or "USD",
                        "tags": categories[:5],
                        "description": description,
                        "source": "himalayas",
                    })
    except Exception as e:
        logger.warning(f"Error fetching Himalayas jobs: {e}")
    return results


# 6. Hacker News "Who is Hiring?" (Algolia API)
async def fetch_hackernews_jobs(query: Optional[str] = None, us_only: bool = True) -> List[Dict[str, Any]]:
    """Fetch startup & tech roles from the latest monthly Hacker News Who is Hiring thread."""
    results = []
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            story_res = await client.get(
                "https://hn.algolia.com/api/v1/search_by_date?query=Ask+HN:+Who+is+hiring&tags=story,author_whoishiring&hitsPerPage=1"
            )
            if story_res.status_code != 200:
                return []
            hits = story_res.json().get("hits", [])
            if not hits:
                return []

            story_id = hits[0].get("objectID")
            q_lower = (query or "").lower().strip()
            is_junior_q = any(w in q_lower for w in ("junior", "jr", "entry", "entry-level", "associate", "intern", "new grad", "grad"))

            # Fetch a broad set of comments so synonym matching (intern, new grad, entry-level, junior) can evaluate all posts
            requests_to_make = [
                client.get("https://hn.algolia.com/api/v1/search", params={"tags": f"comment,story_{story_id}", "hitsPerPage": 150})
            ]
            if is_junior_q:
                for kw in ("intern", "grad", "junior"):
                    requests_to_make.append(
                        client.get("https://hn.algolia.com/api/v1/search", params={"tags": f"comment,story_{story_id}", "hitsPerPage": 50, "query": kw})
                    )
            elif query:
                requests_to_make.append(
                    client.get("https://hn.algolia.com/api/v1/search", params={"tags": f"comment,story_{story_id}", "hitsPerPage": 60, "query": query})
                )

            responses = await asyncio.gather(*requests_to_make, return_exceptions=True)
            comments = []
            seen_cids = set()
            for r in responses:
                if isinstance(r, Exception) or r.status_code != 200:
                    continue
                for hit in r.json().get("hits", []):
                    cid = hit.get("objectID")
                    if cid and cid not in seen_cids:
                        seen_cids.add(cid)
                        comments.append(hit)

            for c in comments:
                html_text = c.get("comment_text", "")
                if not html_text:
                    continue
                clean_desc = clean_html(html_text)
                first_line = clean_desc.split(". ")[0] if clean_desc else ""

                # Parse company and title: common format "Company | Role | Location | Remote"
                company = "YC / Tech Startup"
                title = first_line[:60]
                location = "Remote (USA)"
                is_remote = "remote" in clean_desc.lower()

                if "|" in first_line:
                    parts = [p.strip() for p in first_line.split("|")]
                    if len(parts) >= 1 and parts[0]:
                        company = re.sub(r"\(.*?\)", "", parts[0]).strip()
                    if len(parts) >= 2 and parts[1]:
                        title = parts[1].strip()
                    if len(parts) >= 3 and parts[2]:
                        location = parts[2].strip()

                # US filter
                if us_only and not is_us_eligible(location=location, title=title, text=clean_desc):
                    continue

                if not matches_query(query, title, company, ["hacker-news", "startup", "direct-hire"], clean_desc, location=location, workplace_type="remote" if is_remote else "hybrid"):
                    continue

                cid = c.get("objectID")
                hn_url = f"https://news.ycombinator.com/item?id={cid}"

                results.append({
                    "title": title or "Software Engineer",
                    "company": company or "HN Startup",
                    "location": location or ("Remote" if is_remote else "Onsite"),
                    "workplace_type": "remote" if is_remote else "hybrid",
                    "url": hn_url,
                    "salary_min": None,
                    "salary_max": None,
                    "salary_currency": "USD",
                    "tags": ["hacker-news", "startup", "direct-hire"],
                    "description": clean_desc,
                    "source": "hackernews",
                })
    except Exception as e:
        logger.warning(f"Error fetching Hacker News Who is Hiring jobs: {e}")
    return results


# 9. Adzuna API (US Jobs across Indeed, ZipRecruiter, etc.)
async def fetch_adzuna_jobs(
    query: Optional[str] = None,
    app_id: Optional[str] = None,
    app_key: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    radius: Optional[int] = None,
    min_salary: Optional[float] = None
) -> List[Dict[str, Any]]:
    """Fetch live US jobs across Indeed, ZipRecruiter & major boards via Adzuna API with location & radius distance."""
    app_id = app_id or os.getenv("ADZUNA_APP_ID")
    app_key = app_key or os.getenv("ADZUNA_APP_KEY")

    if not app_id or not app_key:
        logger.debug("Adzuna API ID and Key not provided.")
        return []

    search_query = query or "software developer"
    params = {
        "app_id": app_id,
        "app_key": app_key,
        "results_per_page": 100,
        "what": search_query,
        "content-type": "application/json",
    }
    if min_salary and min_salary > 0:
        params["salary_min"] = int(min_salary)
    if location and location.strip():
        params["where"] = location.strip()
        if radius:
            params["distance"] = radius

    results = []
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            url_p1 = "https://api.adzuna.com/v1/api/jobs/us/search/1"
            url_p2 = "https://api.adzuna.com/v1/api/jobs/us/search/2"
            r1, r2 = await asyncio.gather(
                client.get(url_p1, params=params),
                client.get(url_p2, params=params),
                return_exceptions=True
            )
            items = []
            for resp in (r1, r2):
                if not isinstance(resp, Exception) and resp.status_code == 200:
                    items.extend(resp.json().get("results", []))
                for item in items:
                    title = item.get("title", "")
                    company = item.get("company", {}).get("display_name", "Company")
                    loc_display = item.get("location", {}).get("display_name", "United States")
                    salary_min = float(item.get("salary_min", 0)) if item.get("salary_min") else None
                    salary_max = float(item.get("salary_max", 0)) if item.get("salary_max") else None
                    desc = clean_html(item.get("description", ""))
                    apply_url = item.get("redirect_url", "")
                    category = item.get("category", {}).get("label", "IT Jobs")
                    is_remote = "remote" in title.lower() or "remote" in desc.lower() or "remote" in loc_display.lower()

                    if us_only and not is_us_eligible(location=loc_display, title=title, text=desc):
                        continue

                    if not matches_query(query, title, company, ["adzuna", "indeed-aggregated", category.lower()], desc, location=loc_display, workplace_type="remote" if is_remote else "hybrid"):
                        continue

                    results.append({
                        "title": title,
                        "company": company,
                        "location": loc_display,
                        "workplace_type": "remote" if is_remote else "hybrid",
                        "url": apply_url,
                        "salary_min": salary_min,
                        "salary_max": salary_max,
                        "salary_currency": "USD",
                        "tags": ["adzuna", "indeed-aggregated", category.lower()],
                        "description": desc,
                        "source": "adzuna",
                    })
    except Exception as e:
        logger.warning(f"Error fetching Adzuna jobs: {e}")
    return results


# 11. The Muse Public API (Zero-Auth JSON API with Native Experience Level & Tech Categories)
async def fetch_themuse_jobs(
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    include_remote: bool = True
) -> List[Dict[str, Any]]:
    """Fetch curated tech & engineering listings from The Muse public API."""
    q_lower = (query or "").lower().strip()
    is_junior_q = any(w in q_lower for w in ("junior", "jr", "entry", "entry-level", "associate", "intern", "new grad", "early career"))
    is_senior_q = any(w in q_lower for w in ("senior", "sr", "staff", "principal", "lead"))

    base_url = "https://www.themuse.com/api/public/jobs"
    categories = ["Software Engineering", "Data and Analytics", "IT", "Computer and IT"]

    params_list = []
    if is_junior_q:
        for lvl in ("Entry Level", "Internship"):
            params_list.append([("category", c) for c in categories] + [("level", lvl), ("page", "1")])
    elif is_senior_q:
        params_list.append([("category", c) for c in categories] + [("level", "Senior Level"), ("page", "1")])
    else:
        params_list.append([("category", c) for c in categories] + [("page", "1")])
        params_list.append([("category", c) for c in categories] + [("level", "Entry Level"), ("page", "1")])

    results = []
    seen = set()
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            responses = await asyncio.gather(
                *[client.get(base_url, params=p, headers=HEADERS) for p in params_list],
                return_exceptions=True
            )
            for resp in responses:
                if isinstance(resp, Exception) or resp.status_code != 200:
                    continue
                items = resp.json().get("results", [])
                for item in items:
                    title = (item.get("name") or "").strip()
                    company = (item.get("company", {}) or {}).get("name", "The Muse Employer").strip()
                    if not title:
                        continue
                    key = f"{title.lower()}|{company.lower()}"
                    if key in seen:
                        continue

                    locs = [l.get("name", "") for l in (item.get("locations") or []) if l.get("name")]
                    loc_str = ", ".join(locs) if locs else "United States"
                    is_remote = any("remote" in l.lower() or "flexible" in l.lower() for l in locs) or "remote" in title.lower()

                    levels = [lv.get("name", "") for lv in (item.get("levels") or []) if lv.get("name")]
                    cats = [ct.get("name", "") for ct in (item.get("categories") or []) if ct.get("name")]
                    tags = ["themuse"] + [lv.lower() for lv in levels] + [ct.lower() for ct in cats[:2]]
                    if is_remote:
                        tags.append("remote")

                    desc = clean_html(item.get("contents", ""))
                    if levels:
                        desc = f"Experience Level: {', '.join(levels)}. {desc}"

                    apply_url = (item.get("refs", {}) or {}).get("landing_page", "")
                    if not apply_url:
                        continue

                    if us_only and not is_us_eligible(location=loc_str, title=title, text=desc, location_list=locs if locs else None):
                        continue
                    if not _matches_target_location(loc_str, location, is_remote, include_remote):
                        continue
                    if not matches_query(query, title, company, tags, desc, location=loc_str, workplace_type="remote" if is_remote else "hybrid"):
                        continue

                    seen.add(key)
                    results.append({
                        "title": title,
                        "company": company,
                        "location": "Remote (USA)" if is_remote and "flexible" in loc_str.lower() else loc_str,
                        "workplace_type": "remote" if is_remote else "hybrid",
                        "url": apply_url,
                        "salary_min": None,
                        "salary_max": None,
                        "salary_currency": "USD",
                        "tags": tags[:6],
                        "description": desc[:6000],
                        "source": "themuse",
                    })
                    if len(results) >= 60:
                        break
    except Exception as e:
        logger.warning(f"Error fetching The Muse jobs: {e}")
    return results


# 12. SimplifyJobs Curated Entry-Level / New-Grad & Internship GitHub Feeds
_SIMPLIFY_CACHE: Dict[str, Any] = {"timestamp": 0.0, "newgrad": [], "internship": []}


async def fetch_simplify_jobs(
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    include_remote: bool = True
) -> List[Dict[str, Any]]:
    """Fetch curated active US Entry-Level, New-Grad & Internship tech roles from SimplifyJobs GitHub JSON feeds."""
    now = time.time()
    newgrad_url = "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json"
    intern_url = "https://raw.githubusercontent.com/SimplifyJobs/Summer2026-Internships/dev/.github/scripts/listings.json"

    q_lower = (query or "").lower().strip()
    want_internships = any(w in q_lower for w in ("intern", "internship", "co-op"))

    try:
        if now - _SIMPLIFY_CACHE["timestamp"] > 300 or not _SIMPLIFY_CACHE["newgrad"]:
            async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
                r_ng, r_in = await asyncio.gather(
                    client.get(newgrad_url, headers=HEADERS),
                    client.get(intern_url, headers=HEADERS),
                    return_exceptions=True
                )
                if not isinstance(r_ng, Exception) and r_ng.status_code == 200:
                    ng_data = [x for x in r_ng.json() if isinstance(x, dict) and x.get("active") and x.get("is_visible", True)]
                    ng_data.sort(key=lambda x: x.get("date_posted", 0), reverse=True)
                    _SIMPLIFY_CACHE["newgrad"] = ng_data
                if not isinstance(r_in, Exception) and r_in.status_code == 200:
                    in_data = [x for x in r_in.json() if isinstance(x, dict) and x.get("active") and x.get("is_visible", True)]
                    in_data.sort(key=lambda x: x.get("date_posted", 0), reverse=True)
                    _SIMPLIFY_CACHE["internship"] = in_data
                if _SIMPLIFY_CACHE["newgrad"] or _SIMPLIFY_CACHE["internship"]:
                    _SIMPLIFY_CACHE["timestamp"] = now

        pool = list(_SIMPLIFY_CACHE["newgrad"])
        if want_internships:
            pool = list(_SIMPLIFY_CACHE["internship"]) + pool
        else:
            pool = pool + list(_SIMPLIFY_CACHE["internship"][:150])

        results = []
        seen = set()
        for item in pool:
            title = (item.get("title") or "").strip()
            company = (item.get("company_name") or "").strip()
            apply_url = (item.get("url") or "").strip()
            if not title or not company or not apply_url:
                continue

            key = f"{title.lower()}|{company.lower()}"
            if key in seen:
                continue

            locs = [str(l).strip() for l in (item.get("locations") or []) if l]
            loc_str = ", ".join(locs) if locs else "United States"
            is_remote = any("remote" in l.lower() for l in locs) or "remote" in title.lower()

            category = (item.get("category") or "Software").strip()
            sponsorship = (item.get("sponsorship") or "").strip()
            degrees = [str(d) for d in (item.get("degrees") or []) if d]

            tags = ["simplify", "new-grad", "entry-level", category.lower()]
            if is_remote:
                tags.append("remote")

            desc = (
                f"Entry-Level / New Grad {title} ({category} Engineering / Tech) at {company} in {loc_str}. "
                f"Target degrees: {', '.join(degrees) if degrees else 'BS/MS'}. "
                f"{f'Sponsorship: {sponsorship}. ' if sponsorship else ''}"
                f"Curated active early-career software & tech opening via SimplifyJobs."
            )

            if us_only and not is_us_eligible(location=loc_str, title=title, text=desc, location_list=locs if locs else None):
                continue
            if not _matches_target_location(loc_str, location, is_remote, include_remote):
                continue
            if not matches_query(query, title, company, tags, desc, location=loc_str, workplace_type="remote" if is_remote else "hybrid"):
                continue

            seen.add(key)
            results.append({
                "title": title,
                "company": company,
                "location": loc_str,
                "workplace_type": "remote" if is_remote else "hybrid",
                "url": apply_url,
                "salary_min": None,
                "salary_max": None,
                "salary_currency": "USD",
                "tags": tags,
                "description": desc,
                "source": "simplify",
            })
            if len(results) >= 80:
                break
        return results
    except Exception as e:
        logger.warning(f"Error fetching SimplifyJobs feed: {e}")
        return []
