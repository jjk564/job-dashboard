import asyncio
import json
import logging
import random
import re
import time
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup
from ..job_extractor import (
    extract_salary_range,
    get_configured_proxy,
    get_stealth_headers,
)
from .rate_limit import (
    _BOARD_CACHE_TTL,
    _BOARD_RESULT_CACHE,
    _LINKEDIN_DELTA_CACHE,
    _domain_jitter_wait,
    _is_board_cooling_down,
    _trigger_board_cooldown,
    _unwrap_direct_job_url,
    clean_html,
)
from .filters import _is_senior_or_mid_title, is_us_eligible, matches_query

logger = logging.getLogger(__name__)


# 7. Indeed (Direct Scraper via JobSpy)
def _scrape_indeed_sync(
    search_term: str,
    location: str,
    is_remote: bool = False,
    results_wanted: int = 40,
    distance: Optional[int] = None
) -> List[Dict[str, Any]]:
    """Synchronous worker that scrapes live Indeed postings via JobSpy with location & radius distance."""
    try:
        from jobspy import scrape_jobs
        scrape_kwargs = {
            "site_name": ["indeed"],
            "search_term": search_term,
            "location": location,
            "is_remote": is_remote,
            "results_wanted": results_wanted,
            "country_indeed": "USA",
        }
        if distance is not None:
            scrape_kwargs["distance"] = distance

        df = scrape_jobs(**scrape_kwargs)
        if df is None or df.empty:
            return []

        jobs_list = []
        for _, row in df.iterrows():
            title = str(row.get("title") or "").strip()
            company = str(row.get("company") or "").strip()
            loc = str(row.get("location") or "USA").strip()
            raw_url = str(row.get("job_url") or "").strip()
            if not title or not raw_url or title.lower() == "nan" or raw_url.lower() == "nan":
                continue

            # Prefer employer's direct ATS URL when JobSpy provides job_url_direct!
            direct_url = _unwrap_direct_job_url(row.get("job_url_direct"), raw_url)

            desc = clean_html(str(row.get("description") or ""))
            min_sal = float(row.get("min_amount")) if row.get("min_amount") is not None and str(row.get("min_amount")) != "nan" else None
            max_sal = float(row.get("max_amount")) if row.get("max_amount") is not None and str(row.get("max_amount")) != "nan" else None
            if min_sal and min_sal < 200:
                min_sal = round(min_sal * 2080, 2)
            if max_sal and max_sal < 200:
                max_sal = round(max_sal * 2080, 2)
            job_is_remote = bool(row.get("is_remote", False)) or "remote" in loc.lower() or is_remote

            tags = ["indeed", "direct-hire"]
            if job_is_remote:
                tags.append("remote")

            jobs_list.append({
                "title": title,
                "company": company or "Indeed Employer",
                "location": "Remote" if job_is_remote and loc in ("", "USA") else loc,
                "workplace_type": "remote" if job_is_remote else "hybrid",
                "url": direct_url,
                "source_url": raw_url,
                "salary_min": min_sal,
                "salary_max": max_sal,
                "salary_currency": str(row.get("currency") or "USD") if str(row.get("currency")) != "nan" else "USD",
                "tags": tags,
                "description": desc,
                "source": "indeed",
            })
        return jobs_list
    except Exception as e:
        err_s = str(e).lower()
        if "429" in err_s or "403" in err_s or "rate" in err_s:
            _trigger_board_cooldown("indeed", 120.0)
        logger.warning(f"Error in Indeed JobSpy scraper: {e}")
        return []


async def fetch_indeed_jobs(
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    radius: Optional[int] = None,
    include_remote: bool = True,
) -> List[Dict[str, Any]]:
    """Fetch live US listings directly from Indeed with polite jittered pacing, local + remote coverage, and caching."""
    if _is_board_cooling_down("indeed"):
        return []

    cache_key = f"indeed|{(query or '').lower().strip()}|{us_only}|{(location or '').lower().strip()}|{radius}|{include_remote}"
    cached = _BOARD_RESULT_CACHE.get(cache_key)
    if cached and (time.monotonic() - cached["ts"]) < _BOARD_CACHE_TTL:
        return list(cached["jobs"])

    q_lower = (query or "").lower().strip()
    is_remote_query = any(w in q_lower for w in ("remote", "wfh", "work from home"))
    is_junior_query = any(w in q_lower for w in ("junior", "jr", "entry", "entry-level", "associate", "intern", "new grad"))

    clean_term = re.sub(r"\b(remote|wfh|work from home)\b", "", q_lower, flags=re.I).strip()
    clean_term = re.sub(r"[/,()+-]", " ", clean_term)
    clean_term = " ".join(clean_term.split())
    search_term = clean_term if clean_term else "Software Developer"

    core_term = re.sub(
        r"\b(junior|jr|entry\s+level|entry|associate|new\s+grad|early\s+career|intern|internship|level)\b",
        "",
        clean_term,
        flags=re.I
    )
    core_term = " ".join(core_term.split()).strip()
    if not core_term:
        core_term = "software engineer"

    target_loc = re.sub(r"[\(\[\{].*?[\)\]\}]", "", location or "").strip() if location and location.strip() else None
    if target_loc and target_loc.lower() in ("remote", "united states", "us", "usa"):
        target_loc = None

    if is_remote_query:
        loc_str = "United States"
    elif target_loc:
        loc_str = target_loc
    else:
        loc_str = "United States" if us_only else "Remote"

    distance_val = radius if (target_loc and radius) else (50 if target_loc else None)

    try:
        # Polite sequential staggered queries (never hammer Indeed with 3 simultaneous bursts!)
        primary_q = (
            f"entry level {core_term}"
            if is_junior_query and core_term.lower() not in ("developer", "software developer", "software engineer", "engineer")
            else ("entry level software engineer" if is_junior_query else search_term)
        )
        raw_jobs: List[Dict[str, Any]] = []

        await _domain_jitter_wait("indeed.com", min_delay=0.4, max_delay=1.0)
        batch1 = await asyncio.to_thread(_scrape_indeed_sync, primary_q, loc_str, is_remote_query, 30, distance_val)
        if isinstance(batch1, list):
            raw_jobs.extend(batch1)

        # If searching a specific city AND remote is enabled, politely fetch a US Remote batch as well
        if include_remote and target_loc and not is_remote_query and not _is_board_cooling_down("indeed"):
            await _domain_jitter_wait("indeed.com", min_delay=0.6, max_delay=1.3)
            remote_q = f"junior {core_term}" if is_junior_query else search_term
            batch2 = await asyncio.to_thread(_scrape_indeed_sync, remote_q, "United States", True, 25, None)
            if isinstance(batch2, list):
                raw_jobs.extend(batch2)
        elif not target_loc and is_junior_query and len(raw_jobs) < 15 and not _is_board_cooling_down("indeed"):
            await _domain_jitter_wait("indeed.com", min_delay=0.6, max_delay=1.3)
            batch2 = await asyncio.to_thread(_scrape_indeed_sync, f"junior {core_term}", loc_str, is_remote_query, 25, distance_val)
            if isinstance(batch2, list):
                raw_jobs.extend(batch2)

        filtered = []
        seen = set()
        for j in raw_jobs:
            key = f"{j['title'].lower().strip()}|{j['company'].lower().strip()}"
            if key in seen:
                continue
            seen.add(key)
            if us_only and not is_us_eligible(location=j["location"], title=j["title"], text=j["description"]):
                continue
            if not matches_query(
                query, j["title"], j["company"], j["tags"], j["description"],
                location=j["location"], workplace_type=j["workplace_type"],
                salary_min=j.get("salary_min"), salary_max=j.get("salary_max")
            ):
                continue
            filtered.append(j)
        _BOARD_RESULT_CACHE[cache_key] = {"ts": time.monotonic(), "jobs": list(filtered)}
        return filtered
    except Exception as e:
        logger.warning(f"Error fetching Indeed jobs: {e}")
        return []


# 8. ZipRecruiter (Direct Live Scraper via curl_cffi)
def _scrape_ziprecruiter_sync(
    search_term: str,
    us_only: bool = True,
    is_remote: bool = False,
    max_pages: int = 2,
    location: Optional[str] = None,
    radius: Optional[int] = None
) -> List[Dict[str, Any]]:
    """Synchronous worker that scrapes live ZipRecruiter postings across multiple pages via curl_cffi with location & radius filtering."""
    try:
        from curl_cffi import requests as cffi_requests
        s = cffi_requests.Session(impersonate="safari")
        search_q = search_term or "software developer"

        # Remove the word 'remote' so ZipRecruiter doesn't search for 'remote' in job title text
        clean_q = re.sub(r"\b(remote|wfh|work from home)\b", "", search_q, flags=re.I)
        clean_q = re.sub(r"[/,()+-]", " ", clean_q)
        clean_q = " ".join(clean_q.split())
        if not clean_q:
            clean_q = "software developer"

        encoded_q = "+".join(clean_q.split())
        target_loc = location.strip() if location and location.strip() else None
        if is_remote:
            loc_param = "Remote"
        elif target_loc:
            loc_param = "+".join(target_loc.split())
        else:
            loc_param = "United+States" if us_only else "Remote"

        radius_query = f"&radius={radius}" if (target_loc and radius) else ""

        jobs_list = []
        seen_keys = set()

        for page in range(1, max_pages + 1):
            if page > 1:
                time.sleep(random.uniform(0.65, 1.35))
            url = f"https://www.ziprecruiter.com/jobs-search?search={encoded_q}&location={loc_param}{radius_query}&page={page}"
            r = s.get(url, timeout=12)
            if r.status_code in (403, 429):
                _trigger_board_cooldown("ziprecruiter", 120.0)
                break
            if r.status_code != 200:
                break

            soup = BeautifulSoup(r.text, "html.parser")

            # Parse canonical direct job URLs from Schema.org ItemList script tag
            url_map = {}
            for sc in soup.find_all("script"):
                txt = sc.text or ""
                if "schema.org" in txt and "ItemList" in txt:
                    try:
                        data = json.loads(txt)
                        for it in data.get("itemListElement", []):
                            name = it.get("name", "").strip()
                            u = it.get("url", "").strip()
                            if name and u:
                                url_map[name.lower()] = u
                    except Exception:
                        pass

            # Extract rich shortDescription & canonical URLs from embedded Next.js jobCards payload
            short_desc_map: Dict[str, str] = {}
            try:
                unescaped = r.text.replace('\\"', '"').replace('\\\\', '\\')
                card_matches = re.findall(
                    r'"listingKey":"[^"]+","title":"([^"]+)".*?"shortDescription":"([^"]*)".*?"rawCanonicalZipJobPageUrl":"([^"]*)"',
                    unescaped
                )
                for c_title, c_desc, c_url in card_matches:
                    t_key = c_title.strip().lower()
                    if c_desc:
                        short_desc_map[t_key] = clean_html(c_desc)
                    if c_url and t_key not in url_map:
                        url_map[t_key] = f"https://www.ziprecruiter.com{c_url}" if c_url.startswith("/") else c_url
            except Exception:
                pass

            articles = soup.find_all("article")
            if not articles:
                break

            for art in articles:
                h2 = art.find("h2")
                if not h2:
                    continue
                title = h2.text.strip()

                # Resolve direct job posting link
                link = url_map.get(title.lower(), "")
                if not link:
                    for a in art.find_all("a"):
                        href = a.get("href", "")
                        if "/Job/" in href or "jid=" in href:
                            link = href if href.startswith("http") else f"https://www.ziprecruiter.com{href}"
                            break
                if not link:
                    link_el = h2.find("a") or art.find("a")
                    link = link_el["href"] if link_el and "href" in link_el.attrs else ""
                    if link.startswith("/"):
                        link = f"https://www.ziprecruiter.com{link}"

                co_link = art.find("a", href=re.compile(r"/co/")) or art.find("a", {"data-testid": "job-card-company"})
                company = co_link.text.strip() if co_link else "ZipRecruiter Employer"

                loc_link = art.find("a", href=re.compile(r"location=")) or art.find("a", {"data-testid": "job-card-location"})
                job_loc = loc_link.text.strip() if loc_link else ("Remote" if is_remote else (target_loc or "USA"))

                card_is_remote = is_remote or "remote" in job_loc.lower() or "remote" in title.lower()
                salary_min = None
                salary_max = None
                tags = ["ziprecruiter", "direct-hire"]
                if card_is_remote:
                    tags.append("remote")

                for p in art.find_all(["p", "span"]):
                    t = p.text.strip()
                    if "remote" in t.lower():
                        card_is_remote = True
                        if "remote" not in tags:
                            tags.append("remote")
                    if t.startswith("$"):
                        is_hourly = "/hr" in t.lower() or "per hour" in t.lower() or "an hour" in t.lower()
                        m = re.findall(r"\$([0-9,]+(?:\.[0-9]+)?)(k)?", t, re.IGNORECASE)
                        if m:
                            nums = [float(n[0].replace(",", "")) * (1000 if n[1] else 1) for n in m]
                            if is_hourly or (nums and max(nums) < 200):
                                nums = [round(v * 2080, 2) for v in nums]
                            salary_min = min(nums)
                            salary_max = max(nums)
                    if t in ["Full-time", "Part-time", "Contract"]:
                        tags.append(t.lower())

                desc_loc = "Remote" if card_is_remote else job_loc
                key = f"{title.lower()}|{company.lower()}"
                if key in seen_keys:
                    continue
                seen_keys.add(key)

                snippet = short_desc_map.get(title.lower(), "")
                # If the role is not a senior/mid-level title, preserve the ZipRecruiter full-text search query context
                # so listings whose tech stack or entry-level keywords appear deeper in the posting body are retained
                if not _is_senior_or_mid_title(title):
                    q_tokens = [tok.lower() for tok in clean_q.split() if len(tok) > 1]
                    for tok in q_tokens:
                        if tok not in tags:
                            tags.append(tok)
                    context_note = f"Matched search criteria: {clean_q}."
                else:
                    context_note = ""

                full_desc = f"{title} ({desc_loc}) at {company}. {snippet} {context_note} Full listing available on ZipRecruiter.".strip()

                jobs_list.append({
                    "title": title,
                    "company": company,
                    "location": desc_loc,
                    "workplace_type": "remote" if card_is_remote else "hybrid",
                    "url": link,
                    "salary_min": salary_min,
                    "salary_max": salary_max,
                    "salary_currency": "USD",
                    "tags": tags,
                    "description": full_desc,
                    "source": "ziprecruiter",
                })
                if len(jobs_list) >= 80:
                    break

            if len(jobs_list) >= 80:
                break

        return jobs_list
    except Exception as e:
        logger.warning(f"Error scraping ZipRecruiter: {e}")
        return []


async def fetch_ziprecruiter_jobs(
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    radius: Optional[int] = None,
    include_remote: bool = True,
) -> List[Dict[str, Any]]:
    """Fetch live US listings from ZipRecruiter with polite sequential pacing and TTL caching."""
    if _is_board_cooling_down("ziprecruiter"):
        return []

    cache_key = f"ziprecruiter|{(query or '').lower().strip()}|{us_only}|{(location or '').lower().strip()}|{radius}|{include_remote}"
    cached = _BOARD_RESULT_CACHE.get(cache_key)
    if cached and (time.monotonic() - cached["ts"]) < _BOARD_CACHE_TTL:
        return list(cached["jobs"])

    q_lower = (query or "").lower().strip()
    is_remote_query = any(w in q_lower for w in ("remote", "wfh", "work from home"))
    is_junior_query = any(w in q_lower for w in ("junior", "jr", "entry", "entry-level", "associate", "intern", "new grad"))

    clean_term = re.sub(r"\b(remote|wfh|work from home)\b", "", q_lower, flags=re.I).strip()
    clean_term = re.sub(r"[/,()+-]", " ", clean_term)
    clean_term = " ".join(clean_term.split())

    core_term = re.sub(
        r"\b(junior|jr|entry\s+level|entry|associate|new\s+grad|early\s+career|intern|internship|level)\b",
        "",
        clean_term,
        flags=re.I
    )
    core_term = " ".join(core_term.split()).strip()
    if not core_term:
        core_term = "software engineer"

    clean_loc = re.sub(r"[\(\[\{].*?[\)\]\}]", "", location or "").strip() if location and location.strip() else None
    if clean_loc and clean_loc.lower() in ("remote", "united states", "us", "usa"):
        clean_loc = None

    try:
        raw_jobs: List[Dict[str, Any]] = []
        primary_q = f"entry level {core_term}" if is_junior_query else (clean_term or "software engineer")
        await _domain_jitter_wait("ziprecruiter.com", min_delay=0.5, max_delay=1.2)
        b1 = await asyncio.to_thread(_scrape_ziprecruiter_sync, primary_q, us_only, is_remote_query, 2, clean_loc, radius)
        if isinstance(b1, list):
            raw_jobs.extend(b1)

        if include_remote and clean_loc and not is_remote_query and not _is_board_cooling_down("ziprecruiter"):
            await _domain_jitter_wait("ziprecruiter.com", min_delay=0.8, max_delay=1.5)
            rem_q = f"junior {core_term}" if is_junior_query else primary_q
            b2 = await asyncio.to_thread(_scrape_ziprecruiter_sync, rem_q, us_only, True, 1, None, None)
            if isinstance(b2, list):
                raw_jobs.extend(b2)

        filtered = []
        seen = set()
        for j in raw_jobs:
            key = f"{j['title'].lower().strip()}|{j['company'].lower().strip()}"
            if key in seen:
                continue
            seen.add(key)
            if us_only and not is_us_eligible(location=j["location"], title=j["title"], text=j["description"]):
                continue
            if not matches_query(
                query, j["title"], j["company"], j["tags"], j["description"],
                location=j["location"], workplace_type=j["workplace_type"],
                salary_min=j.get("salary_min"), salary_max=j.get("salary_max")
            ):
                continue
            filtered.append(j)
        _BOARD_RESULT_CACHE[cache_key] = {"ts": time.monotonic(), "jobs": list(filtered)}
        return filtered
    except Exception as e:
        logger.warning(f"Error fetching ZipRecruiter jobs: {e}")
        return []


# 10. LinkedIn & Glassdoor (Direct Scrapers via JobSpy)
def _scrape_jobspy_board_sync(
    site_name: str,
    search_term: str,
    location: str,
    is_remote: bool = False,
    results_wanted: int = 30,
    distance: Optional[int] = None
) -> List[Dict[str, Any]]:
    """Synchronous worker that scrapes LinkedIn or Glassdoor via JobSpy with location & radius distance."""
    try:
        from jobspy import scrape_jobs
        scrape_kwargs: Dict[str, Any] = {
            "site_name": [site_name],
            "search_term": search_term,
            "location": location,
            "is_remote": is_remote,
            "results_wanted": results_wanted,
            "country_indeed": "USA",
        }
        if distance is not None:
            scrape_kwargs["distance"] = distance

        df = scrape_jobs(**scrape_kwargs)
        if df is None or df.empty:
            return []

        clean_q = re.sub(r"\b(remote|wfh|work from home)\b", "", search_term, flags=re.I).strip()
        q_tokens = [tok.lower() for tok in re.split(r'\W+', clean_q) if len(tok) > 1]

        jobs_list = []
        for _, row in df.iterrows():
            title = str(row.get("title") or "").strip()
            company = str(row.get("company") or "").strip()
            loc = str(row.get("location") or "USA").strip()
            raw_url = str(row.get("job_url") or "").strip()
            if not title or not raw_url or title.lower() == "nan" or raw_url.lower() == "nan":
                continue
            direct_url = _unwrap_direct_job_url(row.get("job_url_direct"), raw_url)
            if company.lower() == "nan" or not company:
                company = f"{site_name.capitalize()} Employer"
            if loc.lower() == "nan" or not loc:
                loc = "Remote" if is_remote else "USA"

            raw_desc = str(row.get("description") or "").strip()
            desc = clean_html(raw_desc) if raw_desc and raw_desc.lower() != "nan" else ""

            min_sal = float(row.get("min_amount")) if row.get("min_amount") is not None and str(row.get("min_amount")) != "nan" else None
            max_sal = float(row.get("max_amount")) if row.get("max_amount") is not None and str(row.get("max_amount")) != "nan" else None
            if min_sal and min_sal < 200:
                min_sal = round(min_sal * 2080, 2)
            if max_sal and max_sal < 200:
                max_sal = round(max_sal * 2080, 2)

            job_is_remote = bool(row.get("is_remote", False)) or "remote" in loc.lower() or is_remote
            tags = [site_name, "direct-hire"]
            if job_is_remote:
                tags.append("remote")

            if not _is_senior_or_mid_title(title):
                for tok in q_tokens:
                    if tok not in tags:
                        tags.append(tok)
                if not desc:
                    desc = f"{title} ({loc}) at {company}. Matched search criteria: {clean_q}. Full listing available on {site_name.capitalize()}."
            elif not desc:
                desc = f"{title} ({loc}) at {company}. Full listing available on {site_name.capitalize()}."

            jobs_list.append({
                "title": title,
                "company": company,
                "location": "Remote" if job_is_remote and loc in ("", "USA") else loc,
                "workplace_type": "remote" if job_is_remote else "hybrid",
                "url": direct_url,
                "source_url": raw_url,
                "salary_min": min_sal,
                "salary_max": max_sal,
                "salary_currency": str(row.get("currency") or "USD") if str(row.get("currency")) != "nan" else "USD",
                "tags": tags,
                "description": desc,
                "source": site_name,
            })
        return jobs_list
    except Exception as e:
        err_s = str(e).lower()
        if "429" in err_s or "403" in err_s or "rate" in err_s:
            _trigger_board_cooldown(site_name, 120.0)
        logger.warning(f"Error in {site_name} JobSpy scraper: {e}")
        return []


async def _fetch_jobspy_board_jobs(
    site_name: str,
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    radius: Optional[int] = None,
    include_remote: bool = True,
) -> List[Dict[str, Any]]:
    """Generic async wrapper for LinkedIn and Glassdoor JobSpy scrapers with polite sequential pacing & caching."""
    if _is_board_cooling_down(site_name):
        return []

    cache_key = f"jobspy_{site_name}|{(query or '').lower().strip()}|{us_only}|{(location or '').lower().strip()}|{radius}|{include_remote}"
    cached = _BOARD_RESULT_CACHE.get(cache_key)
    if cached and (time.monotonic() - cached["ts"]) < _BOARD_CACHE_TTL:
        return list(cached["jobs"])

    q_lower = (query or "").lower().strip()
    is_remote_query = any(w in q_lower for w in ("remote", "wfh", "work from home"))
    is_junior_query = any(w in q_lower for w in ("junior", "jr", "entry", "entry-level", "associate", "intern", "new grad"))

    clean_term = re.sub(r"\b(remote|wfh|work from home)\b", "", q_lower, flags=re.I).strip()
    clean_term = re.sub(r"[/,()+-]", " ", clean_term)
    clean_term = " ".join(clean_term.split())
    search_term = clean_term if clean_term else "Software Engineer"

    core_term = re.sub(
        r"\b(junior|jr|entry\s+level|entry|associate|new\s+grad|early\s+career|intern|internship|level)\b",
        "",
        clean_term,
        flags=re.I
    )
    core_term = " ".join(core_term.split()).strip() or "software engineer"

    target_loc = re.sub(r"[\(\[\{].*?[\)\]\}]", "", location or "").strip() if location and location.strip() else None
    if target_loc and target_loc.lower() in ("remote", "united states", "us", "usa"):
        target_loc = None

    if is_remote_query:
        loc_str = "United States"
    elif target_loc:
        loc_str = target_loc
    else:
        loc_str = "United States" if us_only else "Remote"

    distance_val = radius if (target_loc and radius) else (50 if target_loc else None)

    try:
        primary_q = f"entry level {core_term}" if is_junior_query else search_term
        raw_jobs: List[Dict[str, Any]] = []

        await _domain_jitter_wait(f"{site_name}.com", min_delay=0.5, max_delay=1.2)
        b1 = await asyncio.to_thread(_scrape_jobspy_board_sync, site_name, primary_q, loc_str, is_remote_query, 30, distance_val)
        if isinstance(b1, list):
            raw_jobs.extend(b1)

        if include_remote and target_loc and not is_remote_query and not _is_board_cooling_down(site_name):
            await _domain_jitter_wait(f"{site_name}.com", min_delay=0.7, max_delay=1.4)
            rem_q = f"junior {core_term}" if is_junior_query else search_term
            b2 = await asyncio.to_thread(_scrape_jobspy_board_sync, site_name, rem_q, "United States", True, 20, None)
            if isinstance(b2, list):
                raw_jobs.extend(b2)

        filtered = []
        seen = set()
        for j in raw_jobs:
            key = f"{j['title'].lower().strip()}|{j['company'].lower().strip()}"
            if key in seen:
                continue
            seen.add(key)
            if us_only and not is_us_eligible(location=j["location"], title=j["title"], text=j["description"]):
                continue
            if not matches_query(
                query, j["title"], j["company"], j["tags"], j["description"],
                location=j["location"], workplace_type=j["workplace_type"],
                salary_min=j.get("salary_min"), salary_max=j.get("salary_max")
            ):
                continue
            filtered.append(j)
        _BOARD_RESULT_CACHE[cache_key] = {"ts": time.monotonic(), "jobs": list(filtered)}
        return filtered
    except Exception as e:
        logger.warning(f"Error fetching {site_name} jobs: {e}")
        return []


async def _fetch_linkedin_guest_api(
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    radius: Optional[int] = None
) -> List[Dict[str, Any]]:
    """
    Zero-Auth LinkedIn Guest API Scraper (/jobs-guest/jobs/api/seeMoreJobPostings/search)
    using curl_cffi Chrome TLS impersonation, randomized per-page jitter, and delta caching.
    Requires zero login cookies (li_at), eliminating personal account ban risk.
    """
    q_lower = (query or "").lower().strip()
    is_remote_query = any(w in q_lower for w in ("remote", "wfh", "work from home"))
    is_junior_query = any(w in q_lower for w in ("junior", "jr", "entry", "entry-level", "associate", "intern", "new grad"))

    clean_term = re.sub(r"\b(remote|wfh|work from home)\b", "", q_lower, flags=re.I).strip()
    clean_term = re.sub(r"[/,()+-]", " ", clean_term)
    clean_term = " ".join(clean_term.split()) or "software engineer"

    clean_loc = re.sub(r"[\(\[\{].*?[\)\]\}]", "", location or "").strip() if (location and location.strip()) else ""
    if clean_loc.lower() in ("remote", "united states", "us", "usa"):
        clean_loc = ""
    loc_str = clean_loc if clean_loc else ("United States" if us_only else "Worldwide")
    base_url = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"

    # Strip junior words from LinkedIn keywords when f_E=1,2,3 handles experience level natively
    li_keywords = re.sub(r"\b(entry\s+level|junior|jr)\b", "", clean_term, flags=re.I).strip() or "software engineer"
    li_keywords = " ".join(li_keywords.split())

    params: Dict[str, Any] = {
        "keywords": li_keywords,
        "location": loc_str,
        "start": 0,
    }
    if is_remote_query:
        params["f_WT"] = "2"  # LinkedIn Remote workplace code
    if is_junior_query:
        params["f_E"] = "1,2,3"  # Internship, Entry level, Associate
    if radius and clean_loc:
        params["distance"] = radius

    results: List[Dict[str, Any]] = []
    seen_ids = set()

    if _is_board_cooling_down("linkedin"):
        return []

    try:
        from curl_cffi.requests import AsyncSession
        proxy = get_configured_proxy()
        headers = get_stealth_headers(base_url, referer="https://www.linkedin.com/jobs/search/")
        session_kwargs: Dict[str, Any] = {
            "impersonate": "chrome124",
            "timeout": 12.0,
            "headers": headers,
        }
        if proxy:
            session_kwargs["proxies"] = {"http": proxy, "https": proxy}

        async with AsyncSession(**session_kwargs) as session:
            # Fetch a single polite page (up to 25 cards) per call to avoid triggering LinkedIn Guest API 429 limits
            await _domain_jitter_wait("linkedin.com", min_delay=1.1, max_delay=2.0)
            resp = await session.get(base_url, params=params, allow_redirects=True)
            if resp.status_code in (429, 403):
                _trigger_board_cooldown("linkedin", 90.0)
            elif resp.status_code == 200 and resp.text.strip():
                soup = BeautifulSoup(resp.text, "html.parser")
                cards = soup.find_all("li") or soup.find_all("div", class_=re.compile(r"base-card", re.I))
                for card in cards:
                    urn_div = card.find(attrs={"data-entity-urn": True})
                    urn = urn_div["data-entity-urn"] if urn_div else ""
                    job_id_match = re.search(r"jobPosting:(\d+)", urn)
                    job_id = job_id_match.group(1) if job_id_match else ""
                    if job_id and job_id in seen_ids:
                        continue

                    title_el = card.find("h3", class_=re.compile(r"base-search-card__title", re.I)) or card.find("h3")
                    comp_el = card.find("h4", class_=re.compile(r"base-search-card__subtitle", re.I)) or card.find("h4")
                    loc_el = card.find("span", class_=re.compile(r"job-search-card__location", re.I))
                    link_el = card.find("a", class_=re.compile(r"base-card__full-link", re.I)) or card.find("a", href=True)
                    sal_el = card.find("span", class_=re.compile(r"job-search-card__salary-info", re.I))

                    title = title_el.get_text(strip=True) if title_el else ""
                    company = comp_el.get_text(strip=True) if comp_el else ""
                    loc = loc_el.get_text(strip=True) if loc_el else loc_str
                    href = (link_el["href"].split("?")[0] if link_el and link_el.get("href") else "").strip()
                    if not title or not href:
                        continue

                    if job_id:
                        seen_ids.add(job_id)

                    if job_id and job_id in _LINKEDIN_DELTA_CACHE:
                        cached_item = dict(_LINKEDIN_DELTA_CACHE[job_id])
                        results.append(cached_item)
                        continue

                    sal_text = sal_el.get_text(strip=True) if sal_el else ""
                    sal_min, sal_max = extract_salary_range(sal_text) if sal_text else (None, None)
                    card_remote = is_remote_query or "remote" in loc.lower() or "remote" in title.lower()
                    tags = ["linkedin", "guest-api", "direct-hire"]
                    if card_remote:
                        tags.append("remote")
                    if is_junior_query and not _is_senior_or_mid_title(title):
                        tags.append("entry-level")

                    desc = (
                        f"{'Entry-Level ' if (is_junior_query and not _is_senior_or_mid_title(title)) else ''}"
                        f"{title} ({loc}) at {company}. Matched LinkedIn criteria: {clean_term}."
                    )
                    item = {
                        "title": title,
                        "company": company or "LinkedIn Employer",
                        "location": loc,
                        "workplace_type": "remote" if card_remote else "hybrid",
                        "url": href,
                        "salary_min": sal_min,
                        "salary_max": sal_max,
                        "salary_currency": "USD",
                        "tags": tags,
                        "description": desc,
                        "source": "linkedin",
                    }
                    if job_id:
                        _LINKEDIN_DELTA_CACHE[job_id] = item
                    results.append(item)
    except Exception as e:
        logger.debug(f"LinkedIn Guest API scraper error: {e}")

    return results


async def fetch_linkedin_jobs(
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    radius: Optional[int] = None,
    include_remote: bool = True,
) -> List[Dict[str, Any]]:
    """
    Fetch live US listings from LinkedIn using the zero-auth TLS-impersonated Guest API
    (local + remote when applicable), falling back to JobSpy ONLY if Guest API returns <5 results
    so we never hit LinkedIn with redundant parallel bursts.
    """
    if _is_board_cooling_down("linkedin"):
        return []

    cache_key = f"linkedin|{(query or '').lower().strip()}|{us_only}|{(location or '').lower().strip()}|{radius}|{include_remote}"
    cached = _BOARD_RESULT_CACHE.get(cache_key)
    if cached and (time.monotonic() - cached["ts"]) < _BOARD_CACHE_TTL:
        return list(cached["jobs"])

    combined: List[Dict[str, Any]] = []
    guest_jobs = await _fetch_linkedin_guest_api(query=query, us_only=us_only, location=location, radius=radius)
    if isinstance(guest_jobs, list):
        combined.extend(guest_jobs)

    # If a local city was provided and remote is enabled, also do one polite US-Remote guest fetch
    clean_loc = re.sub(r"[\(\[\{].*?[\)\]\}]", "", location or "").strip() if location else ""
    if include_remote and clean_loc and "remote" not in (query or "").lower() and not _is_board_cooling_down("linkedin"):
        remote_q = f"{query or 'software engineer'} remote"
        remote_guest = await _fetch_linkedin_guest_api(query=remote_q, us_only=us_only, location="United States", radius=None)
        if isinstance(remote_guest, list):
            combined.extend(remote_guest)

    # Only fall back to JobSpy if Guest API yielded very few listings
    if len(combined) < 5 and not _is_board_cooling_down("linkedin"):
        jobspy_jobs = await _fetch_jobspy_board_jobs("linkedin", query=query, us_only=us_only, location=location, radius=radius, include_remote=include_remote)
        if isinstance(jobspy_jobs, list):
            combined.extend(jobspy_jobs)

    filtered = []
    seen = set()
    for j in combined:
        key = f"{j['title'].lower().strip()}|{j['company'].lower().strip()}"
        if key in seen:
            continue
        if us_only and not is_us_eligible(location=j["location"], title=j["title"], text=j["description"]):
            continue
        if not matches_query(
            query, j["title"], j["company"], j.get("tags", []), j["description"],
            location=j["location"], workplace_type=j["workplace_type"],
            salary_min=j.get("salary_min"), salary_max=j.get("salary_max")
        ):
            continue
        seen.add(key)
        filtered.append(j)
    _BOARD_RESULT_CACHE[cache_key] = {"ts": time.monotonic(), "jobs": list(filtered)}
    return filtered


async def fetch_glassdoor_jobs(
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    radius: Optional[int] = None,
    include_remote: bool = True,
) -> List[Dict[str, Any]]:
    """Fetch live US listings with salary data from Glassdoor via JobSpy."""
    return await _fetch_jobspy_board_jobs("glassdoor", query=query, us_only=us_only, location=location, radius=radius, include_remote=include_remote)
