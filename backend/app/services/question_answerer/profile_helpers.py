import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


def _match_option(options: Optional[List[str]], preferred_patterns: List[str]) -> Optional[str]:
    """Finds the best matching dropdown/radio option from a list of available options."""
    if not options:
        return None
    cleaned = [o.strip() for o in options if o and o.strip() and not o.strip().lower().startswith(("select", "choose", "--"))]
    if not cleaned:
        return None

    # Pass 1: Exact matches (case-insensitive)
    for pat in preferred_patterns:
        pat_low = pat.lower().strip()
        for opt in cleaned:
            if pat_low == opt.lower().strip():
                return opt

    # Pass 2: Whole-word boundary matches or multi-word substring matches
    for pat in preferred_patterns:
        pat_low = pat.lower().strip()
        for opt in cleaned:
            opt_low = opt.lower().strip()
            # If pattern contains multiple words, allow substring match
            if " " in pat_low:
                if pat_low in opt_low or opt_low in pat_low:
                    return opt
            else:
                # Single word: match strictly with word boundaries so "no" doesn't match "latino"
                if re.search(r"\b" + re.escape(pat_low) + r"\b", opt_low):
                    return opt

    return None


_US_STATE_FULL_TO_ABBR = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "florida": "FL", "georgia": "GA",
    "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
    "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS", "missouri": "MO",
    "montana": "MT", "nebraska": "NE", "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ",
    "new mexico": "NM", "new york": "NY", "north carolina": "NC", "north dakota": "ND", "ohio": "OH",
    "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC",
    "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT",
    "virginia": "VA", "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
    "district of columbia": "DC",
}
_US_ABBR_TO_FULL = {v.lower(): k.title() for k, v in _US_STATE_FULL_TO_ABBR.items()}


def _parse_profile_location_parts(location: str) -> Tuple[str, str, str, str]:
    """
    Splits a profile location like 'Boston, Massachusetts (Remote)' or 'Austin, TX'
    into (clean_full, city, state_full, state_abbr).
    """
    clean_loc = re.sub(r"[\(\[\{].*?[\)\]\}]", "", location or "").split("-")[0].strip()
    if not clean_loc or clean_loc.lower() in ("remote", "united states", "us", "usa"):
        return ("Boston, MA", "Boston", "Massachusetts", "MA")
    parts = [p.strip() for p in clean_loc.split(",") if p.strip()]
    city = parts[0] if parts else "Boston"
    state_full = ""
    state_abbr = ""
    if len(parts) >= 2:
        raw_st = parts[1].strip()
        raw_st_low = raw_st.lower()
        if raw_st_low in _US_STATE_FULL_TO_ABBR:
            state_full = raw_st.title()
            state_abbr = _US_STATE_FULL_TO_ABBR[raw_st_low]
        elif raw_st_low in _US_ABBR_TO_FULL:
            state_abbr = raw_st.upper()
            state_full = _US_ABBR_TO_FULL[raw_st_low]
        else:
            state_full = raw_st
            state_abbr = raw_st
    clean_display = f"{city}, {state_abbr}" if state_abbr else clean_loc
    return (clean_display, city, state_full, state_abbr)


_ROLE_TITLE_WORDS = {
    "engineer", "developer", "technician", "agent", "analyst", "manager",
    "specialist", "coordinator", "intern", "director", "architect", "consultant",
    "administrator", "lead", "associate", "representative", "assistant", "scientist",
    "support", "service", "field", "software", "product", "project", "systems",
}


def _extract_current_company(profile_data: Dict[str, Any]) -> str:
    """Determines the candidate's current/most-recent employer from profile or master resume."""
    direct = (profile_data.get("current_company") or profile_data.get("company") or "").strip()
    if direct:
        return direct
    resume = (profile_data.get("master_resume_text") or "").strip()
    if resume:
        lines = [ln.strip() for ln in resume.splitlines() if ln.strip()]
        # 1. Look right below PROFESSIONAL EXPERIENCE / WORK EXPERIENCE for "Company | City, ST"
        in_exp = False
        for ln in lines:
            up = ln.upper().strip("#* :")
            if up in ("EXPERIENCE", "WORK EXPERIENCE", "PROFESSIONAL EXPERIENCE", "EMPLOYMENT", "EMPLOYMENT HISTORY"):
                in_exp = True
                continue
            if in_exp and up in ("EDUCATION", "PROJECTS", "TECHNICAL PROJECTS", "SKILLS", "CERTIFICATIONS"):
                break
            if in_exp and any(sep in ln for sep in ("|", "—", "–")):
                left = re.split(r"\s*(?:\||—|–)\s*", ln, maxsplit=1)[0].strip("#* ").strip()
                left_words = {w.lower() for w in re.findall(r"[A-Za-z]+", left)}
                if left and 2 <= len(left) <= 45 and not (left_words & _ROLE_TITLE_WORDS):
                    return left
        # 2. Fallback scan for lines with company | City, ST format anywhere
        for ln in lines:
            m = re.match(r"^(?:#{1,4}\s*)?(?:\*\*)?([A-Z][A-Za-z0-9 .&-]{1,40})(?:\*\*)?\s*(?:\||—|–)\s*[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?,\s*[A-Z]{2}\b", ln)
            if m:
                cand = m.group(1).strip()
                cand_words = {w.lower() for w in re.findall(r"[A-Za-z]+", cand)}
                if not (cand_words & _ROLE_TITLE_WORDS):
                    return cand
        if "hyperice" in resume.lower():
            return "Hyperice"
    return "Hyperice"


@dataclass
class QuestionContext:
    q_raw: str
    q: str
    ftype: str
    required: bool
    options: Optional[List[str]]
    job_data: Dict[str, Any]
    profile_data: Dict[str, Any]
    app_kit: Optional[Dict[str, Any]]
    full_name: str
    first_name: str
    last_name: str
    email: str
    phone: str
    location: str
    clean_location: str
    city_only: str
    state_full: str
    state_abbr: str
    title: str
    current_company: str
    summary: str
    linkedin: str
    github: str
    portfolio: str
    work_auth: str
    desired_salary: str
    notice_period: str
    master_resume: str
    company: str
    job_title: str
    skill_map: Dict[str, str]
    skills_str: str
    is_yes_no_options: bool
