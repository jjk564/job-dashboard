import re
from typing import Any, List, Optional
from ..location_matcher import is_job_in_range

_US_STATE_CODES = {
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga",
    "hi", "id", "il", "in", "ia", "ks", "ky", "la", "me", "md",
    "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj",
    "nm", "ny", "nc", "nd", "oh", "ok", "or", "pa", "ri", "sc",
    "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy", "dc"
}


def _has_us_indicator(loc_str: str) -> bool:
    """Checks if a location string explicitly indicates a US state, country, or global-remote open to US."""
    loc_lower = (loc_str or "").lower()
    if any(u in loc_lower for u in [
        "united states", "usa", "u.s.", "us remote", "remote in usa", "remote - us",
        "remote (us", "north america", "worldwide", "global", "americas", "anywhere"
    ]):
        return True
    # Check for ", XX" two-letter US state code (e.g. "San Francisco, CA" or "Austin, TX")
    for m in re.finditer(r',\s*([a-z]{2})\b', loc_lower):
        if m.group(1) in _US_STATE_CODES:
            return True
    return False


def _matches_target_location(
    job_location: str,
    target_location: Optional[str],
    is_remote: bool,
    include_remote: bool = True,
    radius: Optional[int] = 50,
    workplace_type: str = "",
    title: str = ""
) -> bool:
    """Filters listings with distance radius matching and ensures hybrid/onsite jobs outside target range are excluded."""
    return is_job_in_range(
        job_location=job_location,
        target_location=target_location,
        radius_miles=radius,
        workplace_type=workplace_type,
        is_remote=is_remote,
        include_remote=include_remote,
        title=title
    )


def is_us_eligible(
    location: str,
    title: str = "",
    text: str = "",
    location_list: Optional[List[str]] = None
) -> bool:
    """
    Filters out foreign and non-US jobs.
    Ensures jobs are either based in the US, US-remote, or global remote open to US.
    """
    loc_lower = (location or "").lower()
    title_lower = (title or "").lower()
    full_header = f"{title_lower} {loc_lower}"

    # 1. Reject German / foreign specific hiring abbreviations and markers
    foreign_markers = [
        "(m/w/d)", "(d/m/w)", "(w/m/d)", "m/w/d", "d/m/w", "w/m/d",
        "festanstellung", "vollzeit", "standort", "stellenanzeige",
        "zur verstärkung", "sobre a vaga", "vaga afirmativa",
    ]
    for marker in foreign_markers:
        if marker in full_header or marker in (text or "")[:400].lower():
            return False

    # 2. Check structured location restrictions (e.g. Himalayas, SimplifyJobs)
    if location_list is not None and len(location_list) > 0:
        locs_lower = [str(l).lower() for l in location_list]
        has_us = any(_has_us_indicator(l) for l in locs_lower)
        if not has_us:
            return False

    # 3. Check location string for explicit foreign exclusivity
    explicit_foreign_regions = [
        "europe only", "eu only", "uk only", "emea only", "apac only", "latam only",
        "remote in uk", "remote - uk", "united kingdom", ", uk", "(uk)",
        "canada", "toronto", "vancouver", "montreal", "waterloo", "ottawa", "calgary",
        "germany", "deutschland", "berlin", "munich", "frankfurt", "london", "bristol",
        "slough", "cambridge, uk", "manchester, uk", "edinburgh", "belfast",
        "ireland", "dublin", "paris", "france", "madrid", "barcelona", "spain",
        "tokyo", "japan", "singapore", "brazil", "brasil", "são paulo", "portugal", "lisbon",
        "india", "bangalore", "bengaluru", "mumbai", "hyderabad", "pune", "chennai", "gurugram", "noida",
        "sydney", "melbourne", "australia", "new south wales", ", aus",
        "netherlands", "amsterdam", "poland", "warsaw", "krakow", "wroclaw",
        "israel", "tel aviv", "yokneam", "haifa", "romania", "bucharest",
        "mexico", "mexico city", "guadalajara", "monterrey", "argentina", "buenos aires",
        "colombia", "bogota", "chile", "santiago", "korea", "seoul", "taiwan", "taipei",
        "china", "beijing", "shanghai", "shenzhen", "hong kong", "switzerland", "zurich",
        "sweden", "stockholm", "austria", "vienna", "belgium", "brussels", "italy", "milan",
        "czech", "prague", "hungary", "budapest", "uae", "dubai", "philippines", "manila",
    ]
    for region in explicit_foreign_regions:
        if region in loc_lower:
            # If it doesn't also explicitly state a US state or US / Worldwide / Americas / Anywhere, reject
            if not _has_us_indicator(loc_lower):
                return False

    # Check word-boundary 'uk' so 'Luke' or 'Duke' is not rejected, but 'London, UK' or 'UK Remote' is
    if re.search(r'\buk\b', loc_lower) and not _has_us_indicator(loc_lower):
        return False

    return True


def _has_explicit_junior_title(title: str) -> bool:
    t = (title or "").lower()
    if re.search(
        r'\b(junior|jr\.?|entry[\s-]level|new\s+grad(?:uate)?|recent\s+grad(?:uate)?|fresh\s+grad(?:uate)?|'
        r'early[\s-]career|apprentice|apprenticeship|intern|internship|trainee|rotational|campus|'
        r'university\s+grad(?:uate)?|college\s+grad(?:uate)?)\b',
        t
    ):
        return True
    if re.search(r'\bassociate\b', t) and not re.search(
        r'\b(director|vp|vice\s+president|partner|principal|counsel|dean|professor|budtender|retail|store|warehouse|cashier)\b', t
    ):
        if re.search(
            r'\b(developer|engineer|engineering|programmer|software|web|frontend|backend|full[\s-]stack|data|analyst|qa|devops|cloud|cyber|security|it|systems|tech|technology|technical|application|support|scientist|consultant|designer|product)\b',
            t
        ):
            return True
    if re.search(
        r'\b(software\s+engineer|developer|engineer|analyst|programmer|specialist|technician|'
        r'administrator|consultant|scientist|designer|qa|sdet|devops|support|swe|sde)\s*(?:-\s*)?(?:i|1)\b',
        t
    ) or re.search(r'\b(?:level|tier)\s*(?:i|1)\b', t):
        return True
    return False


def _is_senior_or_mid_title(title: str) -> bool:
    t = (title or "").lower()
    if re.search(
        r'\b(staff|senior|sr\.?|principal|lead|tech\s+lead|team\s+lead|manager|director|vp|'
        r'vice\s+president|head\s+of|architect|distinguished|fellow|chief|cto|cio)\b',
        t
    ):
        if not re.search(r'\b(junior|jr\.?|entry[\s-]level|intern|apprentice)\b', t):
            return True
    if re.search(r'\b(mid[\s-]level|intermediate)\b', t):
        if not re.search(r'\b(junior|jr\.?|entry[\s-]level|early)\b', t):
            return True
    if _has_explicit_junior_title(t):
        return False
    # Tier 2 / Level 2 IT, operations, analyst, support, and technician roles are early-career (1-2 years)
    is_early_support_tier = bool(
        re.search(r'\b(support|help\s*desk|technician|service\s*desk|desktop|it|operations|analyst)\b', t) and
        re.search(r'\b(?:tier|level)\s*(?:ii|2)\b', t)
    )
    if not is_early_support_tier:
        if re.search(r'\b(iii|iv|v|vi)\b', t):
            return True
        if re.search(
            r'\b(?:engineer|developer|programmer|analyst|specialist|scientist|technician|level|tier|swe|sde)\s*(?:-\s*)?(?:3|4|5|6)\b',
            t
        ):
            return True
    else:
        if re.search(r'\b(?:tier|level)\s*(?:iii|3|4|5)\b', t):
            return True
    return False


def _requires_4plus_years(description: str) -> bool:
    if not description:
        return False
    desc_lower = description.lower()
    # Strip company history / legacy blurbs and age requirements before checking candidate experience
    cleaned = re.sub(
        r'\b(?:must\s+be\s+|at\s+least\s+)?\d{2}\s*(?:years?|yrs?)\s+of\s+age\b',
        '', desc_lower
    )
    cleaned = re.sub(
        r'\b(?:company|team|organization|firm|business|industry|leader|legacy|history|combined)\s+'
        r'(?:with|of|for|celebrating|bringing)\s+(?:more\s+than\s+|over\s+)?\d+\+?\s*(?:years?|yrs?)\b',
        '', cleaned
    )
    cleaned = re.sub(
        r'\b(?:more\s+than|over)\s+(?:1[5-9]|[2-9]\d)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp)?\b',
        '', cleaned
    )

    # Check if there is an explicit entry-level range like 0-4, 1-4, 2-4, 0 to 3, 1 to 4 years
    has_entry_range = bool(
        re.search(r'\b[0-2]\s*(?:to|-|–|—)\s*[1-4]\s*(?:years?|yrs?)\b', cleaned)
    )

    # Require actual experience keywords so "4 years vesting" or "10 years ago" never triggers
    if re.search(
        r'\b(?:(?:minimum|at\s+least|over|requires?)\s+(?:of\s+)?)?([4-9]|1[0-5])\s*\+?\s*(?:(?:to|-|–|—)\s*\d+\s*)?'
        r'(?:years?|yrs?)\s+(?:of\s+)?(?:[\w/-]+\s+){0,3}?(?:experience|exp|hands-on|background|development|engineering|programming)\b',
        cleaned
    ):
        if not has_entry_range:
            return True

    if re.search(r'\b(4-6|4-7|5-7|5-8|6-8|6-10|7-10|8-10|8-12|10-15)\s*(?:years?|yrs?)\b', cleaned):
        return True
    return False


def _has_junior_signals(
    title: str,
    description: str,
    salary_min: Optional[float] = None,
    salary_max: Optional[float] = None
) -> bool:
    if _is_senior_or_mid_title(title):
        return False
    if _has_explicit_junior_title(title):
        return True
    if _requires_4plus_years(description):
        return False
    if (salary_min and salary_min >= 160000) or (salary_max and salary_max >= 185000):
        return False

    desc_lower = (description or "").lower()
    # Remove mentorship false-positives and "graduate degree"
    clean_text = re.sub(
        r'\b(?:mentor|mentoring|mentors|lead|leading|leads|coach|coaching|coaches|supervise|supervising|guide|guiding)\s+'
        r'(?:and\s+\w+\s+)?(?:to\s+)?(?:junior|entry|intern|early[\s-]career)\b',
        '', desc_lower
    )
    clean_text = re.sub(r'\bgraduate\s+degree\b', '', clean_text)

    if (
        re.search(
            r'\b(junior|jr\.?|entry[\s-]level|entrylevel|new\s+grad(?:uate)?|recent\s+grad(?:uate)?|'
            r'fresh\s+grad(?:uate)?|early[\s-]career|earlycareer|apprentice|apprenticeship|'
            r'internship|trainee|campus\s+hire|rotational\s+program|university\s+grad(?:uate)?|'
            r'college\s+grad(?:uate)?|bootcamp)\b',
            clean_text
        ) or
        re.search(
            r'\b(software\s+engineer|developer|engineer|analyst|programmer|specialist|technician)\s+(?:i|1)\b',
            clean_text
        ) or
        re.search(r'\b(?:level|tier)\s+(?:i|1)\b', clean_text) or
        re.search(r'\b[0-2]\s*(?:to|-|–|—)\s*[1-3]\s*(?:years?|yrs?)\b', clean_text) or
        re.search(
            r'\b[0-2]\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:[\w/-]+\s+){0,2}?(?:experience|exp|hands-on|development|engineering)\b',
            clean_text
        ) or
        re.search(r'\b(?:minimum|at\s+least|up\s+to|under|less\s+than)\s+(?:of\s+)?[1-2]\s*(?:years?|yrs?)\b', clean_text) or
        "no experience required" in clean_text or
        "no prior experience" in clean_text or
        "on-the-job training" in clean_text or
        "on-job-training" in clean_text
    ):
        return True

    # Entry-level compensation band signal when job title is clearly a technical, IT, or software role
    is_tech_title = bool(
        re.search(r'\b(developer|engineer|programmer|software|web|frontend|front-end|backend|back-end|full[\s-]stack|data|analyst|qa|devops|cloud|cyber|security|it|systems|network|ai|ml|support|technician|administrator|helpdesk|desktop)\b', (title or "").lower())
    )
    if is_tech_title:
        if salary_max and 40000 <= salary_max <= 95000:
            return True
        if salary_min and 40000 <= salary_min <= 85000 and (not salary_max or salary_max <= 105000):
            return True

    return False


def _term_matches(term: str, full_text: str, title: str = "", description: str = "") -> bool:
    t = term.lower().strip()
    if not t:
        return True

    junior_group = {
        "junior", "jr", "entry", "entry-level", "entrylevel", "associate",
        "newgrad", "graduate", "apprentice", "intern", "internship", "trainee", "earlycareer"
    }
    if t in junior_group:
        return _has_junior_signals(title, description or full_text)

    # Word boundary match for short tokens (<= 4 chars, e.g. ui, ai, ml, go, jr, sr, c++, sql, aws, it, soc, noc)
    if len(t) <= 4:
        if re.search(r'(?:\b|(?<=\s))' + re.escape(t) + r'(?:\b|(?=\s))', full_text):
            return True
    else:
        if t in full_text:
            return True
        # Basic plural/singular stem matching (e.g. "solutions" -> "solution", "cloud" -> "clouds")
        if t.endswith('s') and t[:-1] in full_text:
            return True
        if not t.endswith('s') and (t + 's') in full_text:
            return True

    synonym_groups = [
        {
            "solutions engineer", "solutionsengineer", "solution engineer", "solutions consultant",
            "solution consultant", "technical solutions engineer", "technical solutions consultant",
            "sales engineer", "presales engineer", "pre-sales engineer", "customer solutions engineer",
            "solutions specialist", "solution architect", "solutions architect"
        },
        {"developer", "engineer", "dev", "programmer", "software", "coder", "architect", "engineering", "development"},
        {"senior", "sr", "lead", "principal", "staff"},
        {"frontend", "front-end", "ui", "react", "vue", "angular", "javascript", "typescript"},
        {"backend", "back-end", "api", "server", "django", "fastapi", "nodejs", "node.js"},
        {"fullstack", "full-stack", "full stack"},
        {"devops", "sre", "infrastructure", "cloud", "aws", "kubernetes", "docker", "platform"},
        {
            "data", "machine learning", "ml", "ai", "data engineer", "data scientist",
            "data analyst", "business intelligence", "business intelligence analyst",
            "bi analyst", "reporting analyst", "analytics analyst", "analytics", "analyst", "etl",
        },
        {"remote", "wfh", "work from home", "anywhere", "telecommute"},
        {
            "it support", "itsupport", "technical support", "tech support", "help desk", "helpdesk",
            "desktop support", "desktopsupport", "field technician", "it technician", "support specialist",
            "endpoint support", "service desk", "service desk analyst", "it analyst",
            "operations analyst", "it operations", "it operations analyst", "systems analyst",
            "tier ii it", "tier 2 it",
        },
        {"sysadmin", "systems administrator", "system administrator", "systems admin", "system admin", "endpoint administrator", "it administrator", "windows administrator"},
        {"network", "network technician", "network administrator", "network specialist", "noc technician", "noc", "network engineer", "networking"},
        {"cybersecurity", "cyber security", "soc analyst", "soc", "security analyst", "information security", "infosec", "threat analyst"},
        {"hardware technician", "repair technician", "service technician", "pcb", "diagnostic technician"},
    ]
    for group in synonym_groups:
        if t in group:
            for syn in group:
                if len(syn) <= 4:
                    if re.search(r'\b' + re.escape(syn) + r'\b', full_text):
                        return True
                else:
                    if syn in full_text:
                        return True
    return False


def matches_query(
    query: Optional[str],
    title: str,
    company: str,
    tags: List[Any],
    description: str,
    location: str = "",
    workplace_type: str = "",
    salary_min: Optional[float] = None,
    salary_max: Optional[float] = None
) -> bool:
    """
    Smart multi-keyword and synonym matching across title, company, tags, description, and workplace type.
    When multiple keywords are queried (e.g. 'python remote' or 'junior react developer'),
    every keyword or concept cluster is evaluated flexibly.
    """
    if not query:
        return True
    q = query.lower().strip()
    if not q:
        return True

    tag_str = " ".join(str(t) for t in tags)
    full_text = f"{title} {company} {location} {workplace_type} {tag_str} {description}".lower()

    is_junior_q = any(
        k in q for k in (
            "junior", "jr", "entry", "entry-level", "entrylevel",
            "associate", "new grad", "newgrad", "early career", "earlycareer", "intern"
        )
    )
    if is_junior_q:
        if not _has_junior_signals(title, f"{tag_str} {description}", salary_min=salary_min, salary_max=salary_max):
            return False

    # Direct exact substring match (only if not a junior query or already passed junior signal check)
    if q in full_text:
        return True

    # Normalize composite phrases BEFORE splitting punctuation/whitespace
    normalized_q = q
    normalized_q = re.sub(r'\bentry[\s-]+level\b', 'entrylevel', normalized_q)
    normalized_q = re.sub(r'\bnew\s+grad(?:uate)?\b', 'newgrad', normalized_q)
    normalized_q = re.sub(r'\brecent\s+grad(?:uate)?\b', 'newgrad', normalized_q)
    normalized_q = re.sub(r'\bearly[\s-]+career\b', 'earlycareer', normalized_q)
    normalized_q = re.sub(r'\bmid[\s-]+level\b', 'midlevel', normalized_q)
    normalized_q = re.sub(r'\bfull[\s-]+stack\b', 'fullstack', normalized_q)
    normalized_q = re.sub(r'\bfront[\s-]+end\b', 'frontend', normalized_q)
    normalized_q = re.sub(r'\bback[\s-]+end\b', 'backend', normalized_q)
    normalized_q = re.sub(r'\bwork\s+from\s+home\b', 'remote', normalized_q)
    normalized_q = re.sub(r'\bit[\s-]+support\b', 'itsupport', normalized_q)
    normalized_q = re.sub(r'\btech(?:nical)?[\s-]+support\b', 'itsupport', normalized_q)
    normalized_q = re.sub(r'\bhelp[\s-]+desk\b', 'helpdesk', normalized_q)
    normalized_q = re.sub(r'\bdesktop[\s-]+support\b', 'desktopsupport', normalized_q)
    normalized_q = re.sub(r'\bsystems?[\s-]+admin(?:istrator)?\b', 'sysadmin', normalized_q)
    normalized_q = re.sub(r'\bnetwork[\s-]+(?:technician|admin(?:istrator)?|engineer)\b', 'network', normalized_q)
    normalized_q = re.sub(r'\bcyber[\s-]+security\b', 'cybersecurity', normalized_q)
    normalized_q = re.sub(r'\bsoc[\s-]+analyst\b', 'soc', normalized_q)
    normalized_q = re.sub(r'\bsolutions?[\s-]+engineers?\b', 'solutionsengineer', normalized_q)
    normalized_q = re.sub(r'\bsolutions?[\s-]+consultants?\b', 'solutionsengineer', normalized_q)
    normalized_q = re.sub(r'\bsales[\s-]+engineers?\b', 'solutionsengineer', normalized_q)
    normalized_q = re.sub(r'\bpre[\s-]?sales[\s-]+engineers?\b', 'solutionsengineer', normalized_q)
    normalized_q = re.sub(r'[/,()"+-]', ' ', normalized_q)

    stop_words = {"and", "or", "the", "for", "with", "in", "level", "role", "position", "job", "jobs"}
    terms = [t for t in normalized_q.split() if len(t) > 1 and t not in stop_words]
    if not terms:
        return True

    loc_wp_lower = f"{location} {workplace_type} {tag_str}".lower()
    is_remote_job = "remote" in loc_wp_lower or "wfh" in loc_wp_lower or "anywhere" in loc_wp_lower

    for term in terms:
        if term in ("remote", "wfh", "telecommute") and is_remote_job:
            continue
        if not _term_matches(term, full_text, title=title, description=f"{tag_str} {description}"):
            return False
    return True


# Paid / paywalled / subscription-gated job boards excluded from all scrapers & aggregators
PAID_OR_PAYWALLED_DOMAINS = (
    "remoteok.com",
    "remoteok.io",
    "weworkremotely.com",
    "flexjobs.com",
    "virtualvocations.com",
    "theladders.com",
    "remotive.com",
    "remotive.io",
    "remote.co",
    "jobleads.com",
    "4dayweek.io",
    "workingnomads.com",
    "workingnomads.co",
    "dynamitejobs.com",
    "nodesk.co",
)

PAID_OR_PAYWALLED_SOURCES = {
    "remoteok",
    "remote_ok",
    "weworkremotely",
    "flexjobs",
    "virtualvocations",
    "theladders",
    "ladders",
    "remotive",
    "remote.co",
    "jobleads",
    "4dayweek",
    "workingnomads",
    "dynamitejobs",
}


def is_paid_or_paywalled_job(url: Optional[str] = None, source: Optional[str] = None) -> bool:
    """Returns True if a listing comes from a paid, subscription-gated, or paywalled job board."""
    src_low = (source or "").strip().lower()
    if src_low in PAID_OR_PAYWALLED_SOURCES:
        return True
    url_low = (url or "").strip().lower()
    if not url_low:
        return False
    return any(dom in url_low for dom in PAID_OR_PAYWALLED_DOMAINS)
