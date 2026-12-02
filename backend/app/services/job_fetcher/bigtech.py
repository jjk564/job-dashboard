import asyncio
import logging
import re
from typing import Any, Dict, List, Optional
import httpx
from bs4 import BeautifulSoup
from .rate_limit import clean_html
from .filters import _matches_target_location, is_us_eligible, matches_query

logger = logging.getLogger(__name__)


# 14. Direct Big Tech Career Portals (Google, Microsoft, Amazon, Apple, Netflix, NVIDIA, Salesforce)
def _clean_bigtech_query(query: Optional[str], company_name: str) -> str:
    """Strips the company's own name and 'remote' from the search term sent to a single-company portal."""
    q = (query or "").lower().strip()
    q = re.sub(r"\b" + re.escape(company_name.lower()) + r"\b", "", q, flags=re.I)
    q = re.sub(r"\b(remote|wfh|work from home)\b", "", q, flags=re.I)
    q = re.sub(r"[/,()+-]", " ", q)
    q = " ".join(q.split()).strip()
    return q if q else "software engineer"


async def _fetch_amazon_careers(client: httpx.AsyncClient, query: Optional[str], us_only: bool, location: Optional[str]) -> List[Dict[str, Any]]:
    search_q = _clean_bigtech_query(query, "amazon")
    loc_q = location.strip() if location and location.strip() else "United States"
    url = "https://www.amazon.jobs/en/search.json"
    params = {"base_query": search_q, "loc_query": loc_q, "result_limit": 25}
    out = []
    try:
        resp = await client.get(url, params=params)
        if resp.status_code == 200:
            for j in resp.json().get("jobs", []):
                if us_only and j.get("country_code") not in ("USA", "US", None):
                    continue
                title = (j.get("title") or "").strip()
                loc = (j.get("normalized_location") or j.get("location") or "United States").strip()
                path = (j.get("job_path") or "").strip()
                if not title or not path:
                    continue
                apply_url = f"https://www.amazon.jobs{path}" if path.startswith("/") else path
                desc_parts = [
                    clean_html(j.get("description_short") or ""),
                    clean_html(j.get("basic_qualifications") or ""),
                    clean_html(j.get("preferred_qualifications") or ""),
                ]
                desc = " ".join(p for p in desc_parts if p).strip()
                is_remote = "remote" in loc.lower() or "virtual" in loc.lower() or "remote" in title.lower()
                tags = ["bigtech", "amazon", "direct-hire"]
                if j.get("university_job") or j.get("is_intern"):
                    tags.append("entry-level")
                if is_remote:
                    tags.append("remote")
                out.append({
                    "title": title,
                    "company": "Amazon",
                    "location": loc,
                    "workplace_type": "remote" if is_remote else "hybrid",
                    "url": apply_url,
                    "salary_min": None,
                    "salary_max": None,
                    "salary_currency": "USD",
                    "tags": tags,
                    "description": desc or f"{title} at Amazon ({loc}).",
                    "source": "bigtech",
                })
    except Exception as e:
        logger.debug(f"Amazon careers error: {e}")
    return out


async def _fetch_microsoft_careers(query: Optional[str], us_only: bool, location: Optional[str]) -> List[Dict[str, Any]]:
    search_q = _clean_bigtech_query(query, "microsoft")
    loc_q = location.strip() if location and location.strip() else ("United States" if us_only else "")
    out = []
    try:
        ms_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Referer": "https://apply.careers.microsoft.com/careers",
            "Accept-Encoding": "gzip, deflate",
        }
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=ms_headers) as client:
            await client.get("https://apply.careers.microsoft.com/careers")
            resp = await client.get(
                "https://apply.careers.microsoft.com/api/pcsx/search",
                params={"domain": "microsoft.com", "query": search_q, "location": loc_q, "start": 0}
            )
            if resp.status_code == 200:
                positions = (resp.json().get("data") or {}).get("positions") or []
                for p in positions:
                    title = (p.get("name") or "").strip()
                    locs = p.get("standardizedLocations") or p.get("locations") or ["Redmond, WA, US"]
                    loc = ", ".join(str(l) for l in locs[:2] if l)
                    pos_url = (p.get("positionUrl") or "").strip()
                    if not title or not pos_url:
                        continue
                    apply_url = f"https://apply.careers.microsoft.com{pos_url}" if pos_url.startswith("/") else pos_url
                    work_opt = str(p.get("workLocationOption") or "").lower()
                    is_remote = work_opt == "remote" or "remote" in loc.lower() or "remote" in title.lower()
                    dept = (p.get("department") or "Software Engineering").strip()
                    tags = ["bigtech", "microsoft", dept.lower()]
                    if is_remote:
                        tags.append("remote")
                    out.append({
                        "title": title,
                        "company": "Microsoft",
                        "location": loc,
                        "workplace_type": "remote" if is_remote else ("onsite" if work_opt == "onsite" else "hybrid"),
                        "url": apply_url,
                        "salary_min": None,
                        "salary_max": None,
                        "salary_currency": "USD",
                        "tags": tags,
                        "description": f"{title} ({dept}) at Microsoft in {loc}. Matched search: {search_q}.",
                        "source": "bigtech",
                    })
    except Exception as e:
        logger.debug(f"Microsoft careers error: {e}")
    return out


async def _fetch_google_careers(client: httpx.AsyncClient, query: Optional[str], us_only: bool, location: Optional[str]) -> List[Dict[str, Any]]:
    search_q = _clean_bigtech_query(query, "google")
    loc_q = location.strip() if location and location.strip() else ("United States" if us_only else "")
    params: List[Any] = [("q", search_q)]
    if loc_q:
        params.append(("location", loc_q))
    q_lower = (query or "").lower()
    if any(w in q_lower for w in ("junior", "jr", "entry", "new grad", "associate", "early")):
        params.append(("target_level", "EARLY"))
        params.append(("target_level", "INTERN_AND_APPRENTICE"))

    out = []
    try:
        resp = await client.get("https://www.google.com/about/careers/applications/jobs/results/", params=params)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            for li in soup.find_all("li"):
                a = li.find("a", href=re.compile(r"^jobs/results/\d+"))
                if not a:
                    continue
                h3 = li.find("h3")
                title = h3.get_text(strip=True) if h3 else ""
                if not title:
                    continue
                href = a["href"]
                apply_url = f"https://www.google.com/about/careers/applications/{href}"
                card_text = li.get_text(" | ", strip=True)
                loc_match = re.search(r"place\s*\|\s*([^|]+)", card_text)
                loc = loc_match.group(1).strip() if loc_match else (loc_q or "United States")
                lvl_match = re.search(r"bar_chart\s*\|\s*([^|]+)", card_text)
                lvl = lvl_match.group(1).strip() if lvl_match else ""
                is_remote = "remote" in loc.lower() or "remote" in title.lower()
                tags = ["bigtech", "google", "direct-hire"]
                if lvl:
                    tags.append(lvl.lower())
                if is_remote:
                    tags.append("remote")
                out.append({
                    "title": title,
                    "company": "Google",
                    "location": loc,
                    "workplace_type": "remote" if is_remote else "hybrid",
                    "url": apply_url,
                    "salary_min": None,
                    "salary_max": None,
                    "salary_currency": "USD",
                    "tags": tags,
                    "description": f"{title} at Google ({loc}). Level: {lvl or 'Engineering'}. {card_text[:600]}",
                    "source": "bigtech",
                })
    except Exception as e:
        logger.debug(f"Google careers error: {e}")
    return out


async def _fetch_apple_careers(client: httpx.AsyncClient, query: Optional[str], us_only: bool) -> List[Dict[str, Any]]:
    search_q = _clean_bigtech_query(query, "apple")
    url = "https://jobs.apple.com/en-us/search"
    params = {"search": search_q, "sort": "relevance", "location": "united-states-USA"}
    out = []
    seen_urls = set()
    try:
        resp = await client.get(url, params=params)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.find_all("a", href=re.compile(r"^/en-us/details/\d+")):
                title = a.get_text(strip=True)
                if not title or title.lower() == "see full role description":
                    continue
                href = a["href"]
                apply_url = f"https://jobs.apple.com{href}"
                if apply_url in seen_urls:
                    continue
                seen_urls.add(apply_url)
                parent = a.find_parent("li") or a.find_parent("div") or a.find_parent("tr")
                card_text = parent.get_text(" | ", strip=True) if parent else ""
                loc_match = re.search(r"Location\s*\|\s*([^|]+)", card_text)
                loc = f"{loc_match.group(1).strip()}, USA" if loc_match else "Cupertino, CA, USA"
                is_remote = "remote" in loc.lower() or "home office" in loc.lower() or "remote" in title.lower()
                tags = ["bigtech", "apple", "direct-hire"]
                if is_remote:
                    tags.append("remote")
                out.append({
                    "title": title,
                    "company": "Apple",
                    "location": loc,
                    "workplace_type": "remote" if is_remote else "hybrid",
                    "url": apply_url,
                    "salary_min": None,
                    "salary_max": None,
                    "salary_currency": "USD",
                    "tags": tags,
                    "description": f"{title} at Apple ({loc}). Matched search: {search_q}. {card_text[:400]}",
                    "source": "bigtech",
                })
                if len(out) >= 20:
                    break
    except Exception as e:
        logger.debug(f"Apple careers error: {e}")
    return out


async def _fetch_netflix_careers(client: httpx.AsyncClient, query: Optional[str], us_only: bool, location: Optional[str]) -> List[Dict[str, Any]]:
    search_q = _clean_bigtech_query(query, "netflix")
    url = "https://explore.jobs.netflix.net/api/apply/v2/jobs"
    params = {"domain": "netflix.com", "start": 0, "num": 20, "query": search_q}
    if location and location.strip():
        params["location"] = location.strip()
    out = []
    try:
        resp = await client.get(url, params=params)
        if resp.status_code == 200:
            for p in resp.json().get("positions", []):
                title = (p.get("name") or "").strip()
                loc = (p.get("location") or "Los Gatos, CA, USA").strip()
                apply_url = (p.get("canonicalPositionUrl") or "").strip()
                if not title or not apply_url:
                    continue
                desc = clean_html(p.get("job_description") or "")
                work_opt = str(p.get("work_location_option") or "").lower()
                is_remote = work_opt == "remote" or "remote" in loc.lower() or "remote" in title.lower()
                dept = (p.get("department") or "Engineering").strip()
                tags = ["bigtech", "netflix", dept.lower()]
                if is_remote:
                    tags.append("remote")
                out.append({
                    "title": title,
                    "company": "Netflix",
                    "location": loc,
                    "workplace_type": "remote" if is_remote else "hybrid",
                    "url": apply_url,
                    "salary_min": None,
                    "salary_max": None,
                    "salary_currency": "USD",
                    "tags": tags,
                    "description": desc[:4000] if desc else f"{title} at Netflix ({loc}).",
                    "source": "bigtech",
                })
    except Exception as e:
        logger.debug(f"Netflix careers error: {e}")
    return out


async def _fetch_workday_careers(
    client: httpx.AsyncClient,
    company_name: str,
    api_url: str,
    public_base_url: str,
    query: Optional[str]
) -> List[Dict[str, Any]]:
    search_q = _clean_bigtech_query(query, company_name)
    out = []
    try:
        resp = await client.post(
            api_url,
            json={"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": search_q}
        )
        if resp.status_code == 200:
            for p in resp.json().get("jobPostings", []):
                title = (p.get("title") or "").strip()
                loc = (p.get("locationsText") or "United States").strip()
                ext_path = (p.get("externalPath") or "").strip()
                if not title or not ext_path:
                    continue
                apply_url = f"{public_base_url}{ext_path}"
                is_remote = "remote" in loc.lower() or "remote" in title.lower()
                tags = ["bigtech", company_name.lower(), "workday"]
                if is_remote:
                    tags.append("remote")
                out.append({
                    "title": title,
                    "company": company_name,
                    "location": loc,
                    "workplace_type": "remote" if is_remote else "hybrid",
                    "url": apply_url,
                    "salary_min": None,
                    "salary_max": None,
                    "salary_currency": "USD",
                    "tags": tags,
                    "description": f"{title} at {company_name} ({loc}). Matched search: {search_q}.",
                    "source": "bigtech",
                })
    except Exception as e:
        logger.debug(f"Workday {company_name} error: {e}")
    return out


async def fetch_bigtech_jobs(
    query: Optional[str] = None,
    us_only: bool = True,
    location: Optional[str] = None,
    include_remote: bool = True
) -> List[Dict[str, Any]]:
    """Fetch live roles directly from Google, Microsoft, Amazon, Apple, Netflix, NVIDIA, and Salesforce career portals."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept-Encoding": "gzip, deflate",
    }
    try:
        async with httpx.AsyncClient(timeout=11.0, follow_redirects=True, headers=headers) as client:
            tasks = [
                _fetch_amazon_careers(client, query, us_only, location),
                _fetch_microsoft_careers(query, us_only, location),
                _fetch_google_careers(client, query, us_only, location),
                _fetch_apple_careers(client, query, us_only),
                _fetch_netflix_careers(client, query, us_only, location),
                _fetch_workday_careers(
                    client,
                    "NVIDIA",
                    "https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs",
                    "https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite",
                    query
                ),
                _fetch_workday_careers(
                    client,
                    "Salesforce",
                    "https://salesforce.wd12.myworkdayjobs.com/wday/cxs/salesforce/External_Career_Site/jobs",
                    "https://salesforce.wd12.myworkdayjobs.com/en-US/External_Career_Site",
                    query
                ),
            ]
            res_lists = await asyncio.gather(*tasks, return_exceptions=True)

        raw_jobs = []
        for r in res_lists:
            if isinstance(r, list):
                raw_jobs.extend(r)

        filtered = []
        seen = set()
        for j in raw_jobs:
            key = f"{j['title'].lower().strip()}|{j['company'].lower().strip()}"
            if key in seen:
                continue
            if us_only and not is_us_eligible(location=j["location"], title=j["title"], text=j["description"]):
                continue
            is_rem = j["workplace_type"] == "remote" or "remote" in j["location"].lower()
            if not _matches_target_location(j["location"], location, is_rem, include_remote):
                continue
            if not matches_query(
                query, j["title"], j["company"], j["tags"], j["description"],
                location=j["location"], workplace_type=j["workplace_type"],
                salary_min=j.get("salary_min"), salary_max=j.get("salary_max")
            ):
                continue
            seen.add(key)
            filtered.append(j)
        return filtered
    except Exception as e:
        logger.warning(f"Error fetching Big Tech jobs: {e}")
        return []
