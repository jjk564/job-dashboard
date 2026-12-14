"""
Scam & Shell-Listing Shield + Live RDAP Recruiter Domain Verifier.

Protects job seekers from:
1. Resume-harvesting bait listings on aggregators (abused QuickBooks Workforce
   trial URLs, stolen job descriptions with mismatched company names, off-platform
   Telegram/WhatsApp/equipment-check scams, and implausible salary bait).
2. Fake inbound interview emails sent from freshly registered lookalike domains
   such as `<company>careers.com` (verified against local `jobs.db` history +
   live Verisign / IANA RDAP registration timestamps).
"""
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from ..models import Job
from ..models_high_signal import HighSignalTarget


# 1. Disposable / abused free trial recruiting links
INTUIT_WORKFORCE_TRIAL_RE = re.compile(
    r"workforce\.intuit\.com/recruiting/[a-z0-9_-]+-[0-9a-f]{10,24}",
    re.IGNORECASE,
)

# 2. Off-platform chat / equipment-check / advance-fee scam phrases
SCAM_PHRASE_RULES: List[Tuple[re.Pattern, str]] = [
    (
        re.compile(
            r"\b(?:telegram|whatsapp|signal\s+app|wire\s+transfer|zelle|cashapp|venmo|"
            r"purchase\s+(?:your\s+)?(?:home\s+office\s+)?equipment\s+via\s+check|"
            r"send\s+you\s+a\s+check\s+to\s+purchase|company\s+check\s+for\s+equipment)\b",
            re.IGNORECASE,
        ),
        "Mentions off-platform messaging (Telegram/WhatsApp) or equipment-check payment scam patterns.",
    ),
    (
        re.compile(
            r"\b(?:no\s+interview\s+(?:needed|required)|instant\s+job\s+offer|"
            r"provide\s+your\s+(?:ssn|social\s+security|bank\s+account)\s+to\s+apply)\b",
            re.IGNORECASE,
        ),
        "Requests sensitive identity/banking details upfront or promises an instant offer without interviewing.",
    ),
]

# 3. Stolen job description intro pattern:
#    e.g. "Overview Corporate Tools is hiring a Junior Software Engineer" posted by "Thinkbrg"
STOLEN_INTRO_RE = re.compile(
    r"(?:^|\bOverview\s+|\bAbout\s+Us\s+)([A-Z][A-Za-z0-9&.,' -]{2,34}?)\s+is\s+"
    r"(?:hiring|seeking|looking\s+for)\s+(?:a|an)\s+",
)

_GENERIC_INTRO_SUBJECTS = {
    "our", "the", "this", "company", "team", "client", "our client", "our team",
    "our company", "organization", "department", "division", "agency", "partner",
    "overview", "summary", "position", "role", "about", "who we are",
}

_COMPANY_STOP_TOKENS = {
    "inc", "llc", "ltd", "corp", "corporation", "co", "company", "technologies",
    "technology", "tech", "software", "solutions", "systems", "group", "labs",
    "ai", "the", "and", "services", "global", "usa", "us",
}

FREE_WEBMAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com",
    "msn.com", "yahoo.com", "ymail.com", "icloud.com", "me.com", "aol.com",
    "proton.me", "protonmail.com", "gmx.com", "mail.com", "zoho.com",
}

LOOKALIKE_RECRUITING_SUFFIX_RE = re.compile(
    r"^([a-z0-9-]{3,}?)(?:-|_)?(careers?|jobs?|recruiting|recruitment|hiring|talent|hr|interview|staffing|work|apply)\.(com|net|org|co|io|us)$",
    re.IGNORECASE,
)


def _company_tokens(name: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (name or "").lower())
    meaningful = {w for w in words if len(w) >= 3 and w not in _COMPANY_STOP_TOKENS}
    return meaningful or {w for w in words if len(w) >= 2}


def detect_scam_signals(job_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyzes a job listing for shell-company / resume-harvester / scam fingerprints.
    Returns:
      {
        "risk_level": "high" | "medium" | "low",
        "risk_score": int (0..100),
        "is_high_risk": bool,
        "signals": [{"code": str, "severity": "high" | "medium", "reason": str}]
      }
    """
    title = (job_dict.get("title") or "").strip()
    company = (job_dict.get("company") or "").strip()
    url = (job_dict.get("url") or "").strip()
    desc = (job_dict.get("description") or "").strip()
    source = (job_dict.get("source") or "").lower().strip()
    s_min = job_dict.get("salary_min")
    s_max = job_dict.get("salary_max")

    signals: List[Dict[str, str]] = []
    score = 0

    # 1. Abused Intuit QuickBooks Workforce free-trial recruiting links
    if url and INTUIT_WORKFORCE_TRIAL_RE.search(url):
        score += 75
        signals.append({
            "code": "intuit_workforce_trial",
            "severity": "high",
            "reason": "Uses a disposable QuickBooks Workforce trial recruiting URL (frequently abused to syndicate fake listings to Indeed).",
        })

    # 2. Explicit off-platform chat / check-scam phrases
    for pattern, reason in SCAM_PHRASE_RULES:
        if pattern.search(desc):
            score += 85
            signals.append({
                "code": "off_platform_or_check_scam",
                "severity": "high",
                "reason": reason,
            })
            break

    # 3. Stolen job description (posted company name doesn't match explicit "<Company> is hiring" in intro)
    if company and len(desc) >= 60:
        # Strip aggregator lead-in like "Junior Software Engineer (Remote) at Thinkbrg. "
        cleaned_intro = re.sub(
            r"^.{0,120}?\bat\s+" + re.escape(company) + r"\.\s*",
            "",
            desc[:450],
            flags=re.IGNORECASE,
        )
        m_stolen = STOLEN_INTRO_RE.search(cleaned_intro[:320])
        if m_stolen:
            claimed_co = m_stolen.group(1).strip()
            claimed_low = claimed_co.lower()
            if (
                claimed_low not in _GENERIC_INTRO_SUBJECTS
                and not claimed_low.startswith(("our ", "the ", "a ", "an "))
                and len(claimed_co.split()) <= 4
            ):
                posted_toks = _company_tokens(company)
                claimed_toks = _company_tokens(claimed_co)
                comp_norm = re.sub(r"[^a-z0-9]", "", company.lower())
                claim_norm = re.sub(r"[^a-z0-9]", "", claimed_low)
                if (
                    posted_toks
                    and claimed_toks
                    and not (posted_toks & claimed_toks)
                    and comp_norm not in claim_norm
                    and claim_norm not in comp_norm
                ):
                    score += 70
                    signals.append({
                        "code": "stolen_description_mismatch",
                        "severity": "high",
                        "reason": f"Stolen description mismatch: listing is posted under '{company}' but the body states '{claimed_co} is hiring...'.",
                    })

    # 4. Implausible annualized salary bait (e.g. $3,300 - $3,405/yr on full-time US SWE)
    hi_sal = s_max if s_max is not None else s_min
    if hi_sal is not None:
        try:
            hi_val = float(hi_sal)
            is_intern_or_part = bool(re.search(r"\b(?:intern|internship|part[\s-]time|contract|hourly)\b", title, re.I))
            if 500 <= hi_val < 18000 and not is_intern_or_part:
                score += 55
                signals.append({
                    "code": "implausible_salary_bait",
                    "severity": "high",
                    "reason": f"Implausible full-time compensation (${int(hi_val):,}) typical of automated scraper/bait postings.",
                })
            elif hi_val >= 350000 and re.search(r"\b(?:junior|jr\.?|entry[\s-]level)\b", title, re.I):
                score += 55
                signals.append({
                    "code": "implausible_salary_bait",
                    "severity": "high",
                    "reason": f"Unrealistic entry-level salary bait (${int(hi_val):,}) on a junior listing.",
                })
        except Exception:
            pass

    # 5. All-lowercase generic title + AI template harvester fingerprint on open aggregators
    if (
        title
        and title == title.lower()
        and len(title) >= 12
        and source in ("indeed", "ziprecruiter", "")
    ):
        score += 35
        signals.append({
            "code": "lowercase_aggregator_bait",
            "severity": "medium",
            "reason": "All-lowercase generic title on an open aggregator (common pattern in bulk automated bait listings).",
        })

    score = min(100, score)
    risk_level = "high" if score >= 60 else ("medium" if score >= 35 else "low")
    return {
        "risk_level": risk_level,
        "risk_score": score,
        "is_high_risk": risk_level == "high",
        "signals": signals,
    }


def _extract_domain_from_input(raw: str) -> Tuple[str, str]:
    """
    Extracts (clean_domain, email_or_raw) from inputs like:
      - 'Gabrielle Rossi <gabrielle@chesapeakecontrolscareers.com>'
      - 'gabrielle@chesapeakecontrolscareers.com'
      - 'https://chesapeakecontrolscareers.com/apply'
      - 'chesapeakecontrolscareers.com'
    """
    text = (raw or "").strip()
    if not text:
        return ("", "")

    m_email = re.search(r"([a-zA-Z0-9_.+-]+@([a-zA-Z0-9-]+\.[a-zA-Z0-9.-]+))", text)
    if m_email:
        full_email = m_email.group(1).lower()
        dom = m_email.group(2).lower().strip(".")
        return (dom, full_email)

    if "://" in text:
        parsed = urlparse(text)
        host = (parsed.netloc or "").lower().split(":")[0].lstrip("www.")
        return (host, text)

    m_dom = re.search(r"\b([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)\b", text)
    if m_dom:
        dom = m_dom.group(1).lower().lstrip("www.")
        return (dom, text)

    return ("", text)


def _registered_root_domain(domain: str) -> str:
    parts = [p for p in (domain or "").lower().split(".") if p]
    if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "net") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return domain.lower()


async def lookup_rdap_domain_age(domain: str) -> Dict[str, Any]:
    """
    Queries Verisign RDAP (for .com/.net) or rdap.org for exact domain registration date and registrar.
    """
    root_dom = _registered_root_domain(domain)
    if not root_dom or "." not in root_dom:
        return {"checked": False, "domain": root_dom, "registered_at": None, "age_days": None, "registrar": None}

    tld = root_dom.rsplit(".", 1)[-1]
    urls: List[str] = []
    if tld == "com":
        urls.append(f"https://rdap.verisign.com/com/v1/domain/{root_dom}")
    elif tld == "net":
        urls.append(f"https://rdap.verisign.com/net/v1/domain/{root_dom}")
    elif tld == "org":
        urls.append(f"https://rdap.publicinterestregistry.org/rdap/domain/{root_dom}")
    urls.append(f"https://rdap.org/domain/{root_dom}")

    data = None
    async with httpx.AsyncClient(timeout=4.5, follow_redirects=True) as client:
        for u in urls:
            try:
                resp = await client.get(u, headers={"Accept": "application/rdap+json, application/json"})
                if resp.status_code == 200:
                    data = resp.json()
                    break
            except Exception:
                continue

    if not isinstance(data, dict):
        return {"checked": False, "domain": root_dom, "registered_at": None, "age_days": None, "registrar": None}

    reg_date_str: Optional[str] = None
    for ev in data.get("events") or []:
        if (ev.get("eventAction") or "").lower() == "registration" and ev.get("eventDate"):
            reg_date_str = ev["eventDate"]
            break

    age_days: Optional[int] = None
    if reg_date_str:
        try:
            dt = datetime.fromisoformat(reg_date_str.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            age_days = max(0, int((now - dt).total_seconds() // 86400))
        except Exception:
            age_days = None

    registrar: Optional[str] = None
    for ent in data.get("entities") or []:
        vcard = ent.get("vcardArray")
        if isinstance(vcard, list) and len(vcard) >= 2 and isinstance(vcard[1], list):
            for row in vcard[1]:
                if isinstance(row, list) and len(row) >= 4 and row[0] == "fn" and row[3]:
                    registrar = str(row[3])
                    break
        if registrar:
            break

    return {
        "checked": True,
        "domain": root_dom,
        "registered_at": reg_date_str,
        "age_days": age_days,
        "registrar": registrar,
    }


async def verify_recruiter_sender(
    sender_input: str,
    db: AsyncSession,
    company_claim: Optional[str] = None,
    rdap_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Cross-checks an inbound recruiter email/domain against:
      1. Lookalike `<company>careers.com` / free-webmail phishing patterns
      2. Live RDAP domain registration age (flags newly registered domains < 90 days old)
      3. Candidate's tracked applications in `jobs` and `high_signal_targets`
    """
    domain, extracted = _extract_domain_from_input(sender_input)
    root_dom = _registered_root_domain(domain) if domain else ""

    findings: List[Dict[str, str]] = []
    risk_score = 0

    is_free_webmail = root_dom in FREE_WEBMAIL_DOMAINS
    if is_free_webmail:
        risk_score += 55
        findings.append({
            "severity": "high",
            "title": f"Sent from Free Webmail ({root_dom})",
            "detail": "Legitimate corporate recruiters almost always email from their official company domain, not personal webmail.",
        })

    lookalike_match = LOOKALIKE_RECRUITING_SUFFIX_RE.match(root_dom) if root_dom else None
    inferred_brand_stem = ""
    likely_official_domain: Optional[str] = None
    if lookalike_match:
        inferred_brand_stem = lookalike_match.group(1).replace("-", " ").strip()
        suffix_word = lookalike_match.group(2)
        tld = lookalike_match.group(3)
        likely_official_domain = f"{lookalike_match.group(1).strip('-')}.{tld}"
        risk_score += 45
        findings.append({
            "severity": "high",
            "title": f"Lookalike Recruiting Domain ('-{suffix_word}.{tld}')",
            "detail": f"'{root_dom}' appends '{suffix_word}' to a company name — a classic impersonation tactic when the real company owns '{likely_official_domain}'.",
        })
    elif root_dom:
        inferred_brand_stem = root_dom.split(".")[0].replace("-", " ").strip()

    # Search Pipeline (`jobs` + `high_signal_targets`) for matching company or domain
    search_terms = set()
    if company_claim and company_claim.strip():
        search_terms.add(company_claim.strip().lower())
    if inferred_brand_stem and len(inferred_brand_stem) >= 4:
        search_terms.add(inferred_brand_stem.lower())
    compact_stem = re.sub(r"[^a-z0-9]", "", (company_claim or inferred_brand_stem).lower())

    j_res = await db.execute(select(Job).order_by(Job.updated_at.desc()))
    all_jobs = j_res.scalars().all()
    hs_res = await db.execute(select(HighSignalTarget).order_by(HighSignalTarget.updated_at.desc()))
    all_hs = hs_res.scalars().all()

    matched_applications: List[Dict[str, Any]] = []
    for item in list(all_jobs) + list(all_hs):
        co_low = (item.company or "").lower().strip()
        co_compact = re.sub(r"[^a-z0-9]", "", co_low)
        url_low = (item.url or "").lower()
        dom_hit = bool(root_dom and not is_free_webmail and root_dom in url_low)
        official_dom_hit = bool(likely_official_domain and likely_official_domain in url_low)
        name_hit = bool(
            (compact_stem and len(compact_stem) >= 4 and (compact_stem in co_compact or (len(co_compact) >= 5 and co_compact in compact_stem)))
            or any(term in co_low for term in search_terms if len(term) >= 4)
        )
        if dom_hit or official_dom_hit or name_hit:
            matched_applications.append({
                "id": item.id,
                "title": item.title,
                "company": item.company,
                "status": item.status,
                "url": item.url or "",
                "applied_at": item.applied_at.isoformat() if item.applied_at else None,
                "source_table": "high_signal" if isinstance(item, HighSignalTarget) else "pipeline",
            })

    if not matched_applications:
        risk_score += 30
        findings.append({
            "severity": "medium",
            "title": "Zero Matching Applications in JobPulse",
            "detail": "No tracked application in your Pipeline or High-Signal queue matches this company or domain.",
        })
    else:
        findings.append({
            "severity": "ok",
            "title": f"Found {len(matched_applications)} Matching Application(s) in JobPulse",
            "detail": f"Matched: {matched_applications[0]['company']} — {matched_applications[0]['title']} ({matched_applications[0]['status']}).",
        })

    # Live RDAP check (skip for well-known free webmail providers)
    rdap_info: Dict[str, Any] = {"checked": False, "domain": root_dom, "registered_at": None, "age_days": None, "registrar": None}
    if root_dom and not is_free_webmail:
        rdap_info = rdap_override if rdap_override is not None else await lookup_rdap_domain_age(root_dom)
        age = rdap_info.get("age_days")
        if age is not None:
            if age < 90:
                risk_score += 70
                reg_via = f" via {rdap_info.get('registrar')}" if rdap_info.get("registrar") else ""
                reg_date_disp = (rdap_info.get("registered_at") or "recently")[:10]
                findings.append({
                    "severity": "critical",
                    "title": f"Newly Registered Domain ({age} days old!)",
                    "detail": (
                        f"RDAP records show '{root_dom}' was registered on {reg_date_disp}{reg_via}. "
                        f"Scammers register fresh lookalike domains days before emailing applicants."
                    ),
                })
            elif age < 365 and lookalike_match:
                risk_score += 35
                findings.append({
                    "severity": "high",
                    "title": f"Young Lookalike Domain ({age} days old)",
                    "detail": f"Registered less than a year ago ({rdap_info.get('registered_at', '')[:10]}) with a recruiting suffix.",
                })
            else:
                years = round(age / 365.25, 1)
                findings.append({
                    "severity": "ok",
                    "title": f"Established Domain ({years} years old)",
                    "detail": f"Registered on {(rdap_info.get('registered_at') or '')[:10]}.",
                })

    risk_score = min(100, risk_score)
    if risk_score >= 70:
        verdict = "scam_likely"
        verdict_label = "High Scam Risk — Do Not Reply"
    elif risk_score >= 40:
        verdict = "suspicious"
        verdict_label = "Suspicious — Verify Directly on Official Company Site"
    elif matched_applications:
        verdict = "verified_in_pipeline"
        verdict_label = "Low Risk — Established Domain & Matched in Your Pipeline"
    else:
        verdict = "unverified"
        verdict_label = "Established Domain (Not Found in Your Pipeline)"

    return {
        "input": sender_input,
        "extracted_address": extracted,
        "domain": root_dom,
        "likely_official_domain": likely_official_domain,
        "verdict": verdict,
        "verdict_label": verdict_label,
        "risk_score": risk_score,
        "matched_applications": matched_applications[:5],
        "rdap": rdap_info,
        "findings": findings,
    }
