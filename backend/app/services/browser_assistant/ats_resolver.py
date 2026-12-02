import json
import re
import urllib.request
from typing import Any, Dict, Optional
from urllib.parse import urlparse

# Portals and aggregators that require candidate account authentication / SSO or lock listings behind registrations
AUTH_GATED_DOMAINS = (
    "myworkdayjobs.com",
    "workday.com",
    "linkedin.com",
    "indeed.com",
    "glassdoor.com",
    "ziprecruiter.com",
    "icims.com",
    "taleo.net",
    "brassring.com",
    "successfactors.com",
    "ultipro.com",
    "adp.com",
    "usajobs.gov",
    "weworkremotely.com",
    "jobicy.com",
    "remoteok.com",
    "builtin.com",
    "simplyhired.com",
    "monster.com",
    "dice.com",
)

# Direct ATS platforms that host public, single-page or direct-apply forms without login walls
DIRECT_ATS_DOMAINS = (
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "workable.com",
    "breezy.hr",
    "recruitee.com",
    "jazzhr.com",
    "applytojob.com",
    "dover.com",
    "gem.com",
    "pinpointhq.com",
    "personio.de",
    "personio.com",
    "bamboohr.com",
    "jobvite.com",
    "eightfold.ai",
)


def is_direct_ats_url(job_url: Optional[str]) -> bool:
    """
    Returns True if the URL points directly to a supported single-page ATS form
    (e.g. Greenhouse, Lever, Ashby, Workable, BambooHR, ApplyToJob).
    """
    if not job_url or not job_url.strip():
        return False
    u = job_url.strip().lower()
    if "gh_jid=" in u:
        return True
    try:
        parsed = urlparse(u)
        host = (parsed.netloc or "").lower()
        return any(d in host for d in DIRECT_ATS_DOMAINS)
    except Exception:
        return False


def classify_ats_url(job_url: Optional[str]) -> Dict[str, Any]:
    """
    Classifies a job URL to determine whether it is a direct-apply ATS board,
    an auth-gated portal requiring manual login, or a generic company career page.
    """
    if not job_url or not job_url.strip():
        return {
            "can_auto_attempt": False,
            "ats_type": "missing_url",
            "reason": "Job posting does not have an application URL",
        }

    url_clean = job_url.strip()
    parsed = urlparse(url_clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return {
            "can_auto_attempt": False,
            "ats_type": "invalid_url",
            "reason": f"Invalid application URL format: {url_clean}",
        }

    host = parsed.netloc.lower()
    for gated in AUTH_GATED_DOMAINS:
        if gated in host:
            return {
                "can_auto_attempt": False,
                "ats_type": "auth_gated",
                "portal": gated,
                "reason": f"Portal ({gated}) requires candidate account login / authentication",
            }

    if "gh_jid=" in url_clean.lower():
        return {
            "can_auto_attempt": True,
            "ats_type": "greenhouse",
            "portal": "greenhouse.io",
            "reason": "Direct Greenhouse ATS form detected via gh_jid",
        }

    for direct in DIRECT_ATS_DOMAINS:
        if direct.lower() in host:
            return {
                "can_auto_attempt": True,
                "ats_type": direct.split(".")[0].lower(),
                "portal": direct,
                "reason": f"Direct ATS form supported ({direct})",
            }

    return {
        "can_auto_attempt": True,
        "ats_type": "generic",
        "portal": host,
        "reason": f"Company career portal ({host})",
    }


def resolve_direct_ats_url(company: str, title: str, original_url: Optional[str] = None) -> Optional[str]:
    """
    Attempts to discover the direct ATS job posting URL (Greenhouse, Ashby, Lever)
    for a given company and job title when the posting was scraped from an aggregator or gated portal.
    """
    if not company:
        return None

    raw_slug = company.lower().strip()
    slug_clean = re.sub(r"[^a-z0-9]+", "-", raw_slug).strip("-")
    slug_compact = re.sub(r"[^a-z0-9]+", "", raw_slug)
    slugs = list(dict.fromkeys([slug_clean, slug_compact]))

    title_words = set(re.findall(r"[a-z0-9]+", (title or "").lower()))
    title_words.difference_update({"senior", "junior", "staff", "lead", "associate", "role", "position", "the", "and", "or", "in", "at", "for"})

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

    for slug in slugs:
        # 1. Check Greenhouse public board API
        try:
            req = urllib.request.Request(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", headers=headers)
            with urllib.request.urlopen(req, timeout=3) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    jobs = data.get("jobs", [])
                    best_match = None
                    best_score = 0
                    for j in jobs:
                        j_title = (j.get("title") or "").lower()
                        j_words = set(re.findall(r"[a-z0-9]+", j_title))
                        overlap = len(title_words.intersection(j_words))
                        if overlap > best_score and overlap >= min(2, len(title_words)):
                            best_score = overlap
                            best_match = j.get("absolute_url")
                    if best_match:
                        return best_match
        except Exception:
            pass

        # 2. Check Lever public postings API
        try:
            req = urllib.request.Request(f"https://api.lever.co/v0/postings/{slug}?mode=json", headers=headers)
            with urllib.request.urlopen(req, timeout=3) as resp:
                if resp.status == 200:
                    jobs = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    best_match = None
                    best_score = 0
                    for j in jobs:
                        j_title = (j.get("text") or "").lower()
                        j_words = set(re.findall(r"[a-z0-9]+", j_title))
                        overlap = len(title_words.intersection(j_words))
                        if overlap > best_score and overlap >= min(2, len(title_words)):
                            best_score = overlap
                            best_match = j.get("hostedUrl") or j.get("applyUrl")
                    if best_match:
                        return best_match
        except Exception:
            pass

        # 3. Check Ashby public job board API
        try:
            req = urllib.request.Request(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", headers=headers)
            with urllib.request.urlopen(req, timeout=3) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    jobs = data.get("jobs", [])
                    best_match = None
                    best_score = 0
                    for j in jobs:
                        j_title = (j.get("title") or "").lower()
                        j_words = set(re.findall(r"[a-z0-9]+", j_title))
                        overlap = len(title_words.intersection(j_words))
                        if overlap > best_score and overlap >= min(2, len(title_words)):
                            best_score = overlap
                            best_match = j.get("jobUrl")
                    if best_match:
                        return best_match
        except Exception:
            pass

    return None
