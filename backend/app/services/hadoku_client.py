"""
Unified client for the Hadoku ecosystem services:
1. Hadoku Vault Credential Loader (.devvault.local.json / HADOKU_USER_KEY / HADOKU_SERVICE_KEY)
2. Hadoku Resume Service (https://hadoku.me/resume/api/*)
   - /tailored-resume, /cover-letter, /application-extras, /variants, /resume.pdf
   - Local ResumeBlock chunker compatible with @wolffm/resume-bot blocks.json schema
3. Hadoku Scraper & JobPlatform Workers (https://scraper.hadoku.me/api/v1/jobboards/* & https://hadoku.me/jobplatform/api/*)
   - /probe, /match, /targets, /search, and /jobplatform/api/jobs corpus sync
"""
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

HADOKU_BASE_URL = os.environ.get("HADOKU_BASE_URL", "https://hadoku.me").rstrip("/")
RESUME_API_BASE = os.environ.get("HADOKU_RESUME_API_URL", f"{HADOKU_BASE_URL}/resume/api").rstrip("/")
JOBPLATFORM_API_BASE = os.environ.get("HADOKU_JOBPLATFORM_API_URL", f"{HADOKU_BASE_URL}/jobplatform/api").rstrip("/")
SCRAPER_API_BASE = os.environ.get("HADOKU_SCRAPER_API_URL", "https://scraper.hadoku.me").rstrip("/")

# Repo root where `npx @hadoku/dev-vault login` writes `.devvault.local.json`
REPO_ROOT = Path(__file__).resolve().parents[3]
DEVVAULT_LOCAL_PATH = REPO_ROOT / ".devvault.local.json"


def sanitize_false_bachelor_claims(text: str) -> str:
    """
    Guarantees generated resumes, cover letters, and screening answers NEVER claim or imply
    the candidate holds a completed Bachelor's degree (BA/BS/Mathematics degree).
    Preserves truthful statements such as 'credits toward a Bachelor's in Mathematics'
    or 'I do not hold a Bachelor's degree'.
    """
    if not text or not isinstance(text, str):
        return text

    out = text
    # 1. Explicit UMass Lowell resume education lines
    out = re.sub(
        r"(\*\*University of Massachusetts(?:\s*[-–—,]?\s*Lowell)?\*\*\s*[—–-]\s*)(?:B\.?A\.?|B\.?S\.?|Bachelor(?:'s)?(?:\s+of\s+(?:Arts|Science))?(?:\s+degree)?)\s+in\s+Mathematics\b",
        r"\1Undergraduate Coursework in Mathematics (Credits toward Bachelor's)",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"(University of Massachusetts(?:\s*[-–—,]?\s*Lowell)?\s*,\s*)(?:B\.?A\.?|B\.?S\.?|Bachelor(?:'s)?(?:\s+of\s+(?:Arts|Science))?(?:\s+degree)?)\s+in\s+Mathematics\b",
        r"\1Undergraduate Coursework in Mathematics (Credits toward Bachelor's)",
        out,
        flags=re.IGNORECASE,
    )

    # 2. Specific prose phrases from legacy templates / cached answers
    out = re.sub(
        r"\bmy\s+Mathematics\s+degree\s+from\s+(?:UMass\s+Lowell|University\s+of\s+Massachusetts\s+Lowell)\b",
        "my Associate's degree alongside undergraduate Mathematics coursework at UMass Lowell",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\bmy\s+Mathematics\s+degree\b",
        "my undergraduate Mathematics coursework",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\ba\s+Mathematics\s+degree\b",
        "undergraduate coursework in Mathematics",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"paired\s+with\s+a\s+B\.?A\.?\s+in\s+Mathematics",
        "paired with an Associate's degree and undergraduate coursework in Mathematics",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"and\s+a\s+(?:B\.?A\.?|B\.?S\.?)\s+in\s+Mathematics",
        "and undergraduate coursework in Mathematics",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"with\s+a\s+(?:B\.?A\.?|B\.?S\.?)\s+in\s+Mathematics",
        "with an analytical Mathematics background",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"in\s+a\s+(?:B\.?A\.?|B\.?S\.?)\s+in\s+Mathematics",
        "in undergraduate Mathematics coursework",
        out,
        flags=re.IGNORECASE,
    )

    # 3. Remaining BA / B.A. / BS / B.S. / Bachelor of Arts|Science in Mathematics
    out = re.sub(
        r"\b(?:a\s+|my\s+)?(?:B\.?A\.?|B\.?S\.?|Bachelor\s+of\s+(?:Arts|Science))\s+in\s+Mathematics\b",
        "undergraduate coursework in Mathematics",
        out,
        flags=re.IGNORECASE,
    )

    # 4. 'Bachelor's [degree] in Mathematics' ONLY when NOT preceded by 'toward(s) [a]' or negation
    def _replace_bachelor_in_math(match: re.Match) -> str:
        prefix = out[max(0, match.start() - 32):match.start()].lower()
        if re.search(r"\b(?:toward|towards|pursuing|not\s+have|not\s+hold|don't\s+have|don't\s+hold|do\s+not\s+have|do\s+not\s+hold|without|no)\s*$", prefix):
            return match.group(0)
        return "undergraduate coursework toward a Bachelor's in Mathematics"

    out = re.sub(
        r"\b(?:a\s+|my\s+)?Bachelor'?s?(?:\s+degree)?\s+in\s+Mathematics\b",
        _replace_bachelor_in_math,
        out,
        flags=re.IGNORECASE,
    )

    # 5. Direct possessive/verb claims ('my Bachelor's degree', 'I hold/earned/have a Bachelor's degree') when not negated
    out = re.sub(
        r"\bmy\s+Bachelor'?s?(?:\s+degree)?\b",
        "my Associate's degree",
        out,
        flags=re.IGNORECASE,
    )

    def _replace_verb_bachelor(match: re.Match) -> str:
        prefix = out[max(0, match.start() - 20):match.start()].lower()
        if re.search(r"\b(?:not|don't|do\s+not|never|didn't|did\s+not)\s+$", prefix):
            return match.group(0)
        verb = match.group(1)
        return f"{verb} an Associate's degree"

    out = re.sub(
        r"\b(hold|holds|holding|earned|completed|possess|received|have)\s+a\s+Bachelor'?s?(?:\s+degree)?\b",
        _replace_verb_bachelor,
        out,
        flags=re.IGNORECASE,
    )

    return out


def get_hadoku_user_key(explicit_key: Optional[str] = None) -> Optional[str]:
    """
    Resolves the Hadoku service/friend credential in priority order:
    1. Explicitly supplied key (e.g., from request header/body)
    2. Environment variable (HADOKU_USER_KEY or HADOKU_SERVICE_KEY)
    3. Local `.devvault.local.json` minted by `npx @hadoku/dev-vault login`
    Never logs the key value.
    """
    if explicit_key and explicit_key.strip():
        return explicit_key.strip()

    env_key = os.environ.get("HADOKU_USER_KEY") or os.environ.get("HADOKU_SERVICE_KEY")
    if env_key and env_key.strip():
        return env_key.strip()

    try:
        if DEVVAULT_LOCAL_PATH.exists():
            data = json.loads(DEVVAULT_LOCAL_PATH.read_text(encoding="utf-8"))
            key = data.get("key")
            if isinstance(key, str) and key.strip():
                return key.strip()
    except Exception as e:
        logger.debug(f"Could not read .devvault.local.json: {e}")

    return None


def _auth_headers(explicit_key: Optional[str] = None) -> Dict[str, str]:
    key = get_hadoku_user_key(explicit_key)
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if key:
        headers["X-User-Key"] = key
    return headers


# ============================================================================
# 1. Hadoku Resume Service Client (/resume/api/*)
# ============================================================================

async def check_hadoku_services_health(explicit_key: Optional[str] = None) -> Dict[str, Any]:
    """Checks connectivity and auth status across resume-api, jobplatform-worker, and scraper.hadoku.me."""
    key = get_hadoku_user_key(explicit_key)
    headers = _auth_headers(explicit_key)
    status_report: Dict[str, Any] = {
        "vault_key_configured": bool(key),
        "vault_key_source": (
            "env"
            if (os.environ.get("HADOKU_USER_KEY") or os.environ.get("HADOKU_SERVICE_KEY"))
            else (".devvault.local.json" if DEVVAULT_LOCAL_PATH.exists() and key else "none")
        ),
        "resume_api": {"online": False, "status": None},
        "jobplatform_api": {"online": False, "status": None},
        "scraper_api": {"online": False, "active_targets": 0},
    }

    async with httpx.AsyncClient(timeout=8.0) as client:
        try:
            r_res = await client.get(f"{RESUME_API_BASE}/health", headers=headers)
            status_report["resume_api"] = {
                "online": r_res.status_code == 200,
                "status": r_res.status_code,
            }
        except Exception as e:
            status_report["resume_api"]["error"] = str(e)

        try:
            r_jp = await client.get(f"{JOBPLATFORM_API_BASE}/health", headers=headers)
            status_report["jobplatform_api"] = {
                "online": r_jp.status_code == 200,
                "status": r_jp.status_code,
            }
        except Exception as e:
            status_report["jobplatform_api"]["error"] = str(e)

        if key:
            try:
                r_sc = await client.get(
                    f"{SCRAPER_API_BASE}/api/v1/jobboards/targets?active_only=true",
                    headers=headers,
                )
                if r_sc.status_code == 200:
                    body = r_sc.json()
                    count = (body.get("data") or {}).get("count", 0)
                    status_report["scraper_api"] = {
                        "online": True,
                        "status": 200,
                        "active_targets": count,
                    }
                else:
                    status_report["scraper_api"] = {
                        "online": False,
                        "status": r_sc.status_code,
                        "active_targets": 0,
                    }
            except Exception as e:
                status_report["scraper_api"]["error"] = str(e)

    return status_report


async def generate_hadoku_tailored_resume(
    job_title: str,
    company: str,
    description: str,
    profile_type: Optional[str] = None,
    tailor: bool = True,
    explicit_key: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Calls POST https://hadoku.me/resume/api/tailored-resume
    Returns { "resume_markdown": str, "blocks_used": List[str], "cached": bool }
    """
    key = get_hadoku_user_key(explicit_key)
    if not key:
        return None

    payload: Dict[str, Any] = {
        "job_title": job_title,
        "company": company,
        "description": description or f"{job_title} at {company}",
        "tailor": tailor,
    }
    if profile_type:
        payload["profile_type"] = profile_type

    async with httpx.AsyncClient(timeout=45.0) as client:
        res = await client.post(
            f"{RESUME_API_BASE}/tailored-resume",
            headers=_auth_headers(key),
            json=payload,
        )
        if res.status_code == 200:
            data = res.json()
            if isinstance(data, dict) and isinstance(data.get("resume_markdown"), str):
                data["resume_markdown"] = sanitize_false_bachelor_claims(data["resume_markdown"])
            return data
        logger.warning(f"hadoku-resume /tailored-resume returned {res.status_code}: {res.text[:250]}")
        return None


async def generate_hadoku_cover_letter(
    job_title: str,
    company: str,
    description: str,
    tone: str = "conversational",
    explicit_key: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Calls POST https://hadoku.me/resume/api/cover-letter
    Returns { "cover_letter_markdown": str, "cached": bool }
    """
    key = get_hadoku_user_key(explicit_key)
    if not key:
        return None

    mapped_tone = "formal" if tone in ("formal", "professional") else "conversational"
    payload = {
        "job_title": job_title,
        "company": company,
        "description": description or f"{job_title} at {company}",
        "tone": mapped_tone,
    }

    async with httpx.AsyncClient(timeout=40.0) as client:
        res = await client.post(
            f"{RESUME_API_BASE}/cover-letter",
            headers=_auth_headers(key),
            json=payload,
        )
        if res.status_code == 200:
            data = res.json()
            if isinstance(data, dict) and isinstance(data.get("cover_letter_markdown"), str):
                data["cover_letter_markdown"] = sanitize_false_bachelor_claims(data["cover_letter_markdown"])
            return data
        logger.warning(f"hadoku-resume /cover-letter returned {res.status_code}: {res.text[:250]}")
        return None


async def generate_hadoku_application_extras(
    job_title: str,
    company: str,
    description: str,
    resume_markdown: str,
    job_location: Optional[str] = None,
    workplace_type: Optional[str] = None,
    explicit_key: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Calls POST https://hadoku.me/resume/api/application-extras
    Returns {
      "cover_letter_markdown", "intro_email", "why_hook",
      "screening_answers": [{"q", "a"}], "salary_line",
      "linkedin_note", "talking_points": [str],
      "standard_fields", "contact", "cached"
    }
    """
    key = get_hadoku_user_key(explicit_key)
    if not key:
        return None

    payload: Dict[str, Any] = {
        "job_title": job_title,
        "company": company,
        "description": description or f"{job_title} at {company}",
        "resume_markdown": sanitize_false_bachelor_claims(resume_markdown),
    }
    if job_location:
        payload["job_location"] = job_location
    if workplace_type:
        payload["workplace_type"] = workplace_type

    async with httpx.AsyncClient(timeout=45.0) as client:
        res = await client.post(
            f"{RESUME_API_BASE}/application-extras",
            headers=_auth_headers(key),
            json=payload,
        )
        if res.status_code == 200:
            data = res.json()
            if isinstance(data, dict):
                for str_key in ("cover_letter_markdown", "intro_email", "why_hook", "linkedin_note"):
                    if isinstance(data.get(str_key), str):
                        data[str_key] = sanitize_false_bachelor_claims(data[str_key])
                if isinstance(data.get("talking_points"), list):
                    data["talking_points"] = [
                        sanitize_false_bachelor_claims(tp) if isinstance(tp, str) else tp
                        for tp in data["talking_points"]
                    ]
                if isinstance(data.get("screening_answers"), list):
                    for item in data["screening_answers"]:
                        if isinstance(item, dict) and isinstance(item.get("a"), str):
                            item["a"] = sanitize_false_bachelor_claims(item["a"])
            return data
        logger.warning(f"hadoku-resume /application-extras returned {res.status_code}: {res.text[:250]}")
        return None


async def mint_hadoku_resume_variant(
    label: str,
    markdown: str,
    cover_letter_markdown: Optional[str] = None,
    company: Optional[str] = None,
    job_title: Optional[str] = None,
    ttl_days: int = 365,
    explicit_key: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Calls POST https://hadoku.me/resume/api/variants to mint a shareable packet link
    (https://hadoku.me/resume?v={slug}) and server-rendered PDF (https://hadoku.me/resume/api/resume.pdf?v={slug}).
    """
    key = get_hadoku_user_key(explicit_key)
    if not key:
        return None

    payload: Dict[str, Any] = {
        "label": label,
        "markdown": markdown,
        "ttl_days": ttl_days,
    }
    if cover_letter_markdown:
        payload["cover_letter_markdown"] = cover_letter_markdown
    if company:
        payload["company"] = company
    if job_title:
        payload["job_title"] = job_title

    async with httpx.AsyncClient(timeout=25.0) as client:
        res = await client.post(
            f"{RESUME_API_BASE}/variants",
            headers=_auth_headers(key),
            json=payload,
        )
        if res.status_code in (200, 201):
            data = res.json()
            slug = data.get("slug")
            if slug:
                return {
                    "slug": slug,
                    "label": data.get("label", label),
                    "created_at": data.get("created_at"),
                    "url": f"{HADOKU_BASE_URL}/resume?v={slug}",
                    "pdf_url": f"{RESUME_API_BASE}/resume.pdf?v={slug}",
                    "json_url": f"{RESUME_API_BASE}/resume?v={slug}",
                }
        logger.warning(f"hadoku-resume /variants returned {res.status_code}: {res.text[:250]}")
        return None


# ============================================================================
# 2. Local Resume Chunker & Role-Aware Assembler (`ResumeBlock` format)
# ============================================================================

_CANONICAL_SKILL_CASING: Dict[str, str] = {
    "python": "Python",
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "js": "JavaScript",
    "ts": "TypeScript",
    "sql": "SQL",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "mysql": "MySQL",
    "sqlite": "SQLite",
    "nosql": "NoSQL",
    "mongodb": "MongoDB",
    "redis": "Redis",
    "supabase": "Supabase",
    "fastapi": "FastAPI",
    "react": "React",
    "reactjs": "React",
    "nextjs": "Next.js",
    "next.js": "Next.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "tailwind": "Tailwind CSS",
    "tailwindcss": "Tailwind CSS",
    "tailwind css": "Tailwind CSS",
    "three.js": "Three.js",
    "threejs": "Three.js",
    "webgl": "WebGL",
    "html": "HTML5",
    "html5": "HTML5",
    "css": "CSS3",
    "css3": "CSS3",
    "graphql": "GraphQL",
    "rest": "REST APIs",
    "rest api": "REST APIs",
    "rest apis": "REST APIs",
    "api": "REST APIs",
    "apis": "REST APIs",
    "websockets": "WebSockets",
    "websocket": "WebSockets",
    "sqlalchemy": "SQLAlchemy",
    "pydantic": "Pydantic",
    "asyncio": "AsyncIO",
    "playwright": "Playwright",
    "pytest": "Pytest",
    "selenium": "Selenium",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "folium": "Folium",
    "kotlin": "Kotlin",
    "android": "Android",
    "ios": "iOS",
    "java": "Java",
    "c++": "C++",
    "c#": "C#",
    ".net": ".NET",
    "go": "Go",
    "golang": "Go",
    "rust": "Rust",
    "bash": "Bash",
    "powershell": "PowerShell",
    "linux": "Linux",
    "unix": "Unix",
    "windows": "Windows",
    "windows server": "Windows Server",
    "active directory": "Active Directory",
    "m365": "Microsoft 365",
    "microsoft 365": "Microsoft 365",
    "office 365": "Microsoft 365",
    "dynamics 365": "Dynamics 365",
    "sharepoint": "SharePoint",
    "power automate": "Power Automate",
    "servicenow": "ServiceNow",
    "jira": "Jira",
    "git": "Git",
    "github": "GitHub",
    "github actions": "GitHub Actions",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "aws": "AWS",
    "gcp": "GCP",
    "azure": "Azure",
    "terraform": "Terraform",
    "dns": "DNS",
    "dhcp": "DHCP",
    "tcp/ip": "TCP/IP",
    "vpn": "VPN",
    "vpns": "VPNs",
    "wireshark": "Wireshark",
    "snort": "Snort",
    "siem": "SIEM",
    "soc": "SOC",
    "it support": "IT Support",
    "help desk": "Help Desk",
    "desktop support": "Desktop Support",
    "cybersecurity": "Cybersecurity",
    "information security": "Information Security",
    "endpoint security": "Endpoint Security",
    "networking": "Network Diagnostics",
    "automation": "Workflow Automation",
    "data processing": "Data Pipelines",
    "ai": "AI / LLM Workflows",
    "llm": "LLMs",
    "llms": "LLMs",
    "machine learning": "Machine Learning",
    "ml": "Machine Learning",
}

_KNOWN_SLUG_COMPANIES: Dict[str, str] = {
    "veeamsoftware": "Veeam Software",
    "andurilindustries": "Anduril Industries",
    "m3usa": "M3 USA",
    "palantirtechnologies": "Palantir Technologies",
    "crowdstrike": "CrowdStrike",
    "cloudflare": "Cloudflare",
    "databricks": "Databricks",
    "datadog": "Datadog",
    "hubspot": "HubSpot",
    "smartsheet": "Smartsheet",
    "draftkings": "DraftKings",
}


def format_skill_display(raw_skill: str) -> str:
    """Normalizes raw lowercase matcher keywords (e.g. 'python', 'it support', 'm365') into crisp display casing."""
    s = (raw_skill or "").strip()
    if not s:
        return ""
    low = s.lower()
    if low in _CANONICAL_SKILL_CASING:
        return _CANONICAL_SKILL_CASING[low]
    # Keep strings that already include mixed case (e.g., 'FastAPI', 'TypeScript')
    if any(ch.isupper() for ch in s[1:]):
        return s
    return " ".join(w.upper() if w.lower() in ("it", "ai", "ml", "ui", "ux", "qa", "os", "db", "ip", "api", "sql", "aws", "gcp") else w.capitalize() for w in s.split())


def format_company_display(raw_company: str) -> str:
    """Cleans lowercase merged ATS board slugs (e.g. 'veeamsoftware' -> 'Veeam Software') while preserving normal names."""
    c = (raw_company or "").strip()
    if not c:
        return "the Hiring Team"
    low = c.lower()
    if low in _KNOWN_SLUG_COMPANIES:
        return _KNOWN_SLUG_COMPANIES[low]
    if " " not in c and c.islower() and c.isalpha():
        for suffix in ("software", "industries", "technologies", "systems", "labs", "health", "security", "analytics", "robotics", "ai"):
            if low.endswith(suffix) and len(low) > len(suffix) + 2:
                prefix = low[: -len(suffix)]
                return f"{prefix.capitalize()} {'AI' if suffix == 'ai' else suffix.capitalize()}"
        return c.capitalize()
    return c


def _ensure_markdown_bullets(lines: List[str]) -> str:
    """Formats plain-text sentence lines into clean Markdown bullet points (`- ...`)."""
    out: List[str] = []
    for raw in lines:
        ln = raw.strip()
        if not ln:
            continue
        ln = re.sub(r"^[-•*]\s*", "", ln).strip()
        if ln:
            out.append(f"- {ln}")
    return "\n".join(out)


def _format_skills_lines(body: str) -> str:
    """Bolds `Category:` prefixes on skills lines for clean Markdown & PDF hierarchy."""
    formatted: List[str] = []
    for raw in body.splitlines():
        ln = raw.strip()
        if not ln:
            continue
        if ":" in ln and not ln.startswith("**"):
            cat, rest = ln.split(":", 1)
            if len(cat.strip()) <= 38:
                formatted.append(f"**{cat.strip()}:** {rest.strip()}")
                continue
        formatted.append(ln)
    return "\n".join(formatted)


def _split_projects_section(body: str, start_idx: int) -> List[Dict[str, Any]]:
    """Splits a TECHNICAL PROJECTS section body into individual project ResumeBlocks."""
    blocks: List[Dict[str, Any]] = []
    paragraphs = re.split(r"\n\s*\n", body.strip())
    idx = start_idx

    for para in paragraphs:
        lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
        if not lines:
            continue
        # Detect if multiple projects were adjacent without blank lines
        sub_items: List[Tuple[str, List[str]]] = []
        cur_title: Optional[str] = None
        cur_bullets: List[str] = []

        for ln in lines:
            clean_ln = re.sub(r"^#{1,4}\s*", "", ln).strip()
            is_proj_header = (
                not ln.startswith(("-", "•", "*"))
                and not clean_ln.endswith(".")
                and (
                    "—" in clean_ln
                    or " – " in clean_ln
                    or ("(" in clean_ln and clean_ln.endswith(")") and len(clean_ln) < 165)
                )
            )
            if is_proj_header:
                if cur_title:
                    sub_items.append((cur_title, cur_bullets))
                cur_title = clean_ln
                cur_bullets = []
            else:
                if cur_title is None:
                    cur_title = clean_ln
                else:
                    cur_bullets.append(clean_ln)

        if cur_title:
            sub_items.append((cur_title, cur_bullets))

        for title_line, b_lines in sub_items:
            full_text_low = f"{title_line} {' '.join(b_lines)}".lower()
            detected_tags = ["section:projects", "tier:1"]
            for kw in (
                "python", "sql", "sqlite", "postgresql", "typescript", "javascript", "react",
                "fastapi", "playwright", "pytest", "chrome", "three.js", "webgl", "psutil",
                "kotlin", "android", "jetpack compose", "ml kit", "pandas", "alpaca",
                "folium", "security", "auth.log", "supabase", "pyinstaller", "customtkinter",
            ):
                if kw in full_text_low:
                    detected_tags.append(kw.replace(" ", "-"))

            short_slug = re.sub(r"[^a-z0-9]+", "-", title_line.split("—")[0].split("(")[0].lower()).strip("-")[:28] or f"proj-{idx}"
            content_md = _ensure_markdown_bullets(b_lines) if b_lines else title_line
            blocks.append({
                "id": f"project-{short_slug}-{idx}",
                "type": "project",
                "tags": detected_tags,
                "title": title_line[:160],
                "content": content_md,
                "priority": 84 - min(idx, 10),
            })
            idx += 1

    return blocks


def _split_experience_section(body: str, start_idx: int) -> List[Dict[str, Any]]:
    """Splits a PROFESSIONAL EXPERIENCE section body into individual role ResumeBlocks."""
    blocks: List[Dict[str, Any]] = []
    paragraphs = re.split(r"\n\s*\n", body.strip())
    idx = start_idx

    for para in paragraphs:
        lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
        if not lines:
            continue

        # Support multi-role blocks even if separated without blank lines
        roles: List[Tuple[str, Optional[str], List[str]]] = []
        i = 0
        while i < len(lines):
            ln = re.sub(r"^#{1,4}\s*", "", lines[i]).strip()
            is_company_or_role_hdr = ("|" in ln and not ln.endswith(".") and len(ln) < 120 and not ln.startswith(("-", "•", "*")))
            if is_company_or_role_hdr:
                company_line = ln
                role_line: Optional[str] = None
                if i + 1 < len(lines):
                    nxt = lines[i + 1].strip()
                    if "|" in nxt and not nxt.endswith(".") and len(nxt) < 120 and not nxt.startswith(("-", "•", "*")):
                        role_line = nxt
                        i += 1
                i += 1
                b_lines: List[str] = []
                while i < len(lines):
                    cand = lines[i].strip()
                    cand_clean = re.sub(r"^#{1,4}\s*", "", cand).strip()
                    if "|" in cand_clean and not cand_clean.endswith(".") and len(cand_clean) < 120 and not cand.startswith(("-", "•", "*")):
                        break
                    b_lines.append(cand)
                    i += 1
                roles.append((company_line, role_line, b_lines))
            else:
                if roles:
                    roles[-1][2].append(ln)
                else:
                    roles.append((ln, None, lines[i + 1 :]))
                    break
                i += 1

        for comp_hdr, role_sub, b_lines in roles:
            content_parts: List[str] = []
            if role_sub:
                content_parts.append(f"*{role_sub}*")
            if b_lines:
                content_parts.append(_ensure_markdown_bullets(b_lines))
            content_md = "\n".join(content_parts).strip()

            full_low = f"{comp_hdr} {role_sub or ''} {' '.join(b_lines)}".lower()
            detected_tags = ["section:experience-primary"]
            for kw in ("dynamics 365", "power automate", "sharepoint", "microsoft 365", "windows", "vpn", "security", "hardware", "qa"):
                if kw in full_low:
                    detected_tags.append(kw.replace(" ", "-"))

            short_slug = re.sub(r"[^a-z0-9]+", "-", comp_hdr.split("|")[0].lower()).strip("-")[:28] or f"exp-{idx}"
            blocks.append({
                "id": f"experience-{short_slug}-{idx}",
                "type": "experience",
                "tags": detected_tags,
                "title": comp_hdr[:120],
                "content": content_md,
                "priority": 88 - min(idx, 8),
            })
            idx += 1

    return blocks


def chunk_resume_into_blocks(
    master_resume_text: str,
    full_name: str = "Candidate",
    title: str = "Software Engineer",
    summary: str = "",
    email: str = "",
    phone: str = "",
    location: str = "",
    linkedin_url: str = "",
    github_url: str = "",
    skills: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Separates a candidate's master resume + profile into structured `ResumeBlock`
    chunks matching `@wolffm/resume-bot` (`hadoku-resume-bot/src/builder/api.ts`):
      { id, type: 'header'|'summary'|'experience'|'project'|'skills'|'education', tags: [], title, content, priority }
    """
    blocks: List[Dict[str, Any]] = []

    # 1. Header block (always included)
    clean_loc = re.sub(r"\s*\(remote\)\s*", "", (location or "").strip(), flags=re.IGNORECASE).strip()
    contact_parts = [p.strip() for p in [clean_loc, email, phone, linkedin_url, github_url] if p and p.strip()]
    header_md = f"# {full_name}\n**{title}**"
    if contact_parts:
        header_md += "\n" + " | ".join(contact_parts)
    blocks.append({
        "id": "header-main",
        "type": "header",
        "tags": ["always", "section:header"],
        "title": f"{full_name} Header",
        "content": header_md,
        "priority": 100,
    })

    has_parsed_skills_section = False
    has_parsed_summary_section = False

    # 2. Parse sections from master_resume_text into granular blocks
    raw_text = (master_resume_text or "").strip()
    if raw_text:
        sections = re.split(r"\n(?=#{1,3}\s+|[A-Z][A-Z\s/&]{3,}:?\n)", raw_text)
        idx = 1
        for sec in sections:
            sec_clean = sec.strip()
            if not sec_clean or len(sec_clean) < 15:
                continue
            lines = sec_clean.splitlines()
            heading = re.sub(r"^#{1,4}\s*", "", lines[0]).strip().rstrip(":")
            body = "\n".join(lines[1:]).strip() if len(lines) > 1 else sec_clean
            h_low = heading.lower()

            if any(k in h_low for k in ("project", "portfolio", "open source", "built")):
                proj_blocks = _split_projects_section(body, idx)
                if proj_blocks:
                    blocks.extend(proj_blocks)
                    idx += len(proj_blocks)
                    continue

            if any(k in h_low for k in ("experience", "employment", "work history")):
                exp_blocks = _split_experience_section(body, idx)
                if exp_blocks:
                    blocks.extend(exp_blocks)
                    idx += len(exp_blocks)
                    continue

            if any(k in h_low for k in ("educat", "universit", "degree", "b.s", "m.s", "bachelor", "master")):
                edu_lines = []
                for ln in body.splitlines():
                    ln_s = sanitize_false_bachelor_claims(ln.strip().lstrip("-•* ").strip())
                    if not ln_s:
                        continue
                    if "," in ln_s and not ln_s.startswith("**"):
                        inst, deg = ln_s.split(",", 1)
                        edu_lines.append(sanitize_false_bachelor_claims(f"- **{inst.strip()}** — {deg.strip()}"))
                    else:
                        edu_lines.append(sanitize_false_bachelor_claims(f"- {ln_s}"))
                blocks.append({
                    "id": f"education-main-{idx}",
                    "type": "education",
                    "tags": ["always", "section:education"],
                    "title": "Education",
                    "content": "\n".join(edu_lines) if edu_lines else sanitize_false_bachelor_claims(body),
                    "priority": 65,
                })
                idx += 1
                continue

            if any(k in h_low for k in ("skill", "technolog", "stack", "certificat", "tool")):
                has_parsed_skills_section = True
                blocks.append({
                    "id": f"skills-master-{idx}",
                    "type": "skills",
                    "tags": ["always", "section:skills"],
                    "title": "Technical Skills",
                    "content": _format_skills_lines(body),
                    "priority": 80,
                })
                idx += 1
                continue

            if any(k in h_low for k in ("summar", "profile", "objective", "about")):
                has_parsed_summary_section = True
                blocks.append({
                    "id": f"summary-master-{idx}",
                    "type": "summary",
                    "tags": ["section:summary"],
                    "title": "Professional Summary",
                    "content": body,
                    "priority": 92,
                })
                idx += 1
                continue

            # Generic fallback section
            slug_id = re.sub(r"[^a-z0-9]+", "-", h_low).strip("-")[:28] or f"block-{idx}"
            blocks.append({
                "id": f"experience-{slug_id}-{idx}",
                "type": "experience",
                "tags": ["section:experience-primary"],
                "title": heading[:80],
                "content": body,
                "priority": 82,
            })
            idx += 1

    # 3. Include profile summary block as an alternate variant (or primary if master resume had none)
    if summary and summary.strip():
        blocks.append({
            "id": "summary-primary",
            "type": "summary",
            "tags": ["section:summary", "variant:summary"],
            "title": f"{title} Summary",
            "content": summary.strip(),
            "priority": 89 if has_parsed_summary_section else 92,
        })

    # 4. Fallback skills block ONLY when master_resume_text did not already provide a rich Technical Skills section
    if skills and not has_parsed_skills_section:
        clean_skills = []
        seen_sk = set()
        for sk in skills:
            disp = format_skill_display(sk)
            if disp and disp.lower() not in seen_sk:
                seen_sk.add(disp.lower())
                clean_skills.append(disp)
        if clean_skills:
            blocks.append({
                "id": "skills-core",
                "type": "skills",
                "tags": ["always", "section:skills"],
                "title": "Core Technical Skills",
                "content": "**Core Technologies:** " + ", ".join(clean_skills),
                "priority": 75,
            })

    return blocks


def _classify_resume_focus(job_title: str, job_description: str) -> str:
    """Classifies target role focus to tailor headline, summary emphasis, skill ordering, and section order."""
    t_low = (job_title or "").lower()
    jd_low = f"{t_low} {(job_description or '')[:1500].lower()}"

    if any(k in t_low for k in ("help desk", "helpdesk", "it support", "desktop support", "field technician", "service desk", "it specialist", "system administrator", "systems administrator", "sysadmin", "network")):
        return "it_ops"
    if any(k in t_low for k in ("security", "cyber", "soc ", "infosec", "threat", "iam")):
        return "security"
    if any(k in t_low for k in ("android", "mobile", "kotlin")):
        return "mobile"
    if any(k in t_low for k in ("data", "quant", "analytics", "machine learning", "ml ", "ai ", "automation")):
        return "ai_data"
    if any(k in jd_low for k in ("active directory", "help desk", "service desk", "endpoint support", "ticketing")) and "software engineer" not in t_low and "developer" not in t_low:
        return "it_ops"
    return "swe"


def _reorder_skills_for_focus(skills_md: str, focus: str) -> str:
    """Orders skill categories so the most relevant lines appear at the top for the target role."""
    lines = [ln.strip() for ln in skills_md.splitlines() if ln.strip()]
    if len(lines) <= 2:
        return skills_md

    def _line_rank(ln: str) -> int:
        low = ln.lower()
        if focus in ("it_ops", "security"):
            if "certif" in low:
                return 0
            if "it, security" in low or "infrastructure" in low:
                return 1
            if "language" in low:
                return 2
            if "backend" in low or "automation" in low:
                return 3
            return 4
        else:
            if "language" in low:
                return 0
            if "framework" in low:
                return 1
            if "backend" in low or "data" in low or "automation" in low:
                return 2
            if "it, security" in low or "infrastructure" in low:
                return 3
            if "certif" in low:
                return 4
            return 5

    return "\n".join(sorted(lines, key=_line_rank))


def _tailor_summary_for_job(
    base_summary: str,
    focus: str,
    matched_skills: Optional[List[str]],
) -> str:
    """Crafts a natural, truthful, recruiter-ready summary tailored to the role's technical focus."""
    clean_matched: List[str] = []
    seen = set()
    for s in (matched_skills or []):
        disp = format_skill_display(s)
        if disp and disp.lower() not in seen:
            seen.add(disp.lower())
            clean_matched.append(disp)

    if focus == "security":
        return (
            "Security-focused Software Engineer and IT professional holding an Associate's degree and a Google Cybersecurity Professional Certificate, "
            "with undergraduate coursework in Mathematics. Experienced in Python security automation, threat-log parsing, network/VPN diagnostics, "
            "endpoint hardening, and local-first systems architecture across Windows and Linux environments."
        )
    if focus == "it_ops":
        return (
            "Enterprise IT and Systems Engineering professional combining hands-on endpoint administration, hardware/PCB root-cause diagnostics, "
            "and workflow automation across Microsoft 365, Dynamics 365 CRM, Active Directory, Power Automate, and Python. "
            "Holds an Associate's degree and a Google Cybersecurity Professional Certificate, with undergraduate coursework in Mathematics."
        )
    if focus == "ai_data":
        focus_skills = ", ".join(clean_matched[:4]) if len(clean_matched) >= 2 else "Python, FastAPI, TypeScript, SQL, and Playwright"
        return (
            f"Software & Automation Engineer with an analytical Mathematics background specializing in {focus_skills}. "
            "Proven track record architecting AI-assisted workflow platforms, multi-source async data pipelines, "
            "quantitative trading engines, and automated Pytest/Playwright verification suites."
        )
    if focus == "mobile":
        return (
            "Full-Stack and Mobile Software Engineer experienced in Kotlin, Jetpack Compose, Android CameraX, Google ML Kit, "
            "Python (FastAPI), TypeScript, and React. Builds resilient, test-backed client and backend systems grounded in "
            "undergraduate Mathematics coursework and hands-on hardware/device diagnostics."
        )

    # Default SWE focus
    if len(clean_matched) >= 3:
        stack_highlight = ", ".join(clean_matched[:5])
        return (
            f"Full-Stack Software Engineer with an analytical Mathematics background building production-grade web applications, async APIs, "
            f"and developer automation using {stack_highlight}. Combines end-to-end architecture and automated testing "
            "(Pytest, Playwright) with deep systems troubleshooting and Google Cybersecurity fundamentals."
        )
    return sanitize_false_bachelor_claims(base_summary)


def assemble_local_tailored_resume(
    blocks: List[Dict[str, Any]],
    job_title: str,
    company: str,
    job_description: str,
    matched_skills: Optional[List[str]] = None,
) -> str:
    """
    Selects and orders the most relevant ResumeBlocks for a target job posting,
    producing clean, recruiter-ready Markdown with zero duplicate headers or raw debug tags.
    """
    focus = _classify_resume_focus(job_title, job_description)
    jd_lower = f"{job_title} {company} {job_description}".lower()
    jd_words = set(re.findall(r"[a-z0-9+#.-]{2,}", jd_lower))

    # Domain synonym boosts so individual projects rank accurately for specialized roles
    domain_boost_rules = [
        (("security", "cyber", "soc", "threat", "siem", "log", "infosec", "incident", "firewall"), ("threat", "auth.log", "security", "loopback", "folium"), 26.0),
        (("android", "mobile", "kotlin", "camerax", "compose", "ios"), ("snoozeshield", "kotlin", "android", "jetpack"), 32.0),
        (("quant", "trading", "finance", "fintech", "financial", "data", "analytics", "pandas"), ("trading", "alpaca", "pandas", "ema", "ledger"), 24.0),
        (("ai", "llm", "agent", "automation", "qa", "playwright", "testing", "scraping", "browser", "extension"), ("jobpulse", "playwright", "chrome", "telemetry", "token"), 22.0),
        (("fullstack", "full-stack", "react", "typescript", "fastapi", "frontend", "backend", "web"), ("nexus", "jobpulse", "fastapi", "react", "typescript"), 18.0),
        (("desktop", "windows", "gui", "packaging", "cloud", "supabase"), ("tabit", "supabase", "pyinstaller", "customtkinter"), 14.0),
    ]

    def score_block(b: Dict[str, Any]) -> float:
        if "always" in b.get("tags", []):
            return 1000.0 + b.get("priority", 50)
        b_text = f"{b.get('title', '')} {b.get('content', '')}".lower()
        text_words = set(re.findall(r"[a-z0-9+#.-]{2,}", b_text))
        overlap = len(jd_words.intersection(text_words))
        score = float(b.get("priority", 50)) + (overlap * 3.5)
        for q_terms, b_terms, boost in domain_boost_rules:
            if any(qt in jd_lower for qt in q_terms) and any(bt in b_text for bt in b_terms):
                score += boost
        return score

    headers = [b for b in blocks if b["type"] == "header"]
    summaries = sorted([b for b in blocks if b["type"] == "summary"], key=score_block, reverse=True)[:1]
    # Preserve chronological order for professional experience, relevance order for top 4 projects
    experiences = [b for b in blocks if b["type"] == "experience"][:3]
    projects = sorted([b for b in blocks if b["type"] == "project"], key=score_block, reverse=True)[:4]
    skill_blocks = [b for b in blocks if b["type"] == "skills"][:1]
    education = [b for b in blocks if b["type"] == "education"][:1]

    # Tailor header subtitle subtly to match role family while staying 100% truthful
    role_headlines = {
        "swe": "Software Engineer",
        "ai_data": "Software & Automation Engineer",
        "security": "Cybersecurity & Software Engineer",
        "it_ops": "IT Systems & Automation Specialist",
        "mobile": "Software Engineer — Mobile & Full-Stack",
    }
    target_headline = role_headlines.get(focus, "Software Engineer")

    parts: List[str] = []
    for h in headers:
        h_lines = h["content"].splitlines()
        if len(h_lines) >= 2 and h_lines[1].startswith("**"):
            h_lines[1] = f"**{target_headline}**"
        parts.append("\n".join(h_lines))

    base_sum = summaries[0]["content"] if summaries else ""
    tailored_sum = _tailor_summary_for_job(base_sum, focus, matched_skills)
    if tailored_sum:
        parts.append(f"## Professional Summary\n{tailored_sum}")

    if skill_blocks:
        reordered_skills = _reorder_skills_for_focus(skill_blocks[0]["content"], focus)
        parts.append(f"## Technical Skills\n{reordered_skills}")

    exp_section = (
        "## Professional Experience\n"
        + "\n\n".join(f"### {b['title']}\n{b['content']}" for b in experiences)
        if experiences
        else ""
    )
    proj_section = (
        "## Technical Projects\n"
        + "\n\n".join(f"### {b['title']}\n{b['content']}" for b in projects)
        if projects
        else ""
    )

    # Lead with Technical Projects for SWE/AI/Mobile roles, or Professional Experience for IT/Security Ops roles
    if focus in ("it_ops",):
        if exp_section:
            parts.append(exp_section)
        if proj_section:
            parts.append(proj_section)
    else:
        if proj_section:
            parts.append(proj_section)
        if exp_section:
            parts.append(exp_section)

    if education:
        parts.append("## Education\n" + "\n\n".join(b["content"] for b in education))

    return "\n\n".join(parts)


# ============================================================================
# 3. Hadoku Scraper & JobPlatform Client (scraper.hadoku.me & hadoku.me/jobplatform/api)
# ============================================================================

async def match_companies_on_scraper(
    names: List[str],
    providers: Optional[List[str]] = None,
    explicit_key: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Calls POST https://scraper.hadoku.me/api/v1/jobboards/match
    Given company names (e.g., ["Stripe", "Linear"]), returns the best matched ATS board:
      [{ query, matched, ats, slug, company_name, n_jobs, sample_titles, domain }]
    """
    key = get_hadoku_user_key(explicit_key)
    if not key or not names:
        return []

    payload: Dict[str, Any] = {"names": names}
    if providers:
        payload["providers"] = providers

    async with httpx.AsyncClient(timeout=20.0) as client:
        res = await client.post(
            f"{SCRAPER_API_BASE}/api/v1/jobboards/match",
            headers=_auth_headers(key),
            json=payload,
        )
        if res.status_code == 200:
            body = res.json()
            return (body.get("data") or {}).get("results", [])
        logger.warning(f"scraper /match returned {res.status_code}: {res.text[:250]}")
        return []


async def probe_slugs_on_scraper(
    slugs: List[str],
    providers: Optional[List[str]] = None,
    explicit_key: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Calls POST https://scraper.hadoku.me/api/v1/jobboards/probe
    Probes explicit slugs against Greenhouse, Ashby, and Lever.
    """
    key = get_hadoku_user_key(explicit_key)
    if not key or not slugs:
        return []

    payload: Dict[str, Any] = {"slugs": slugs}
    if providers:
        payload["providers"] = providers

    async with httpx.AsyncClient(timeout=20.0) as client:
        res = await client.post(
            f"{SCRAPER_API_BASE}/api/v1/jobboards/probe",
            headers=_auth_headers(key),
            json=payload,
        )
        if res.status_code == 200:
            body = res.json()
            return (body.get("data") or {}).get("results", [])
        logger.warning(f"scraper /probe returned {res.status_code}: {res.text[:250]}")
        return []


async def list_scraper_targets(
    active_only: bool = True,
    ats: Optional[str] = None,
    explicit_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Calls GET https://scraper.hadoku.me/api/v1/jobboards/targets
    Returns { count: int, targets: List[Dict] }
    """
    key = get_hadoku_user_key(explicit_key)
    if not key:
        return {"count": 0, "targets": []}

    params: Dict[str, Any] = {"active_only": str(active_only).lower()}
    if ats:
        params["ats"] = ats

    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.get(
            f"{SCRAPER_API_BASE}/api/v1/jobboards/targets",
            headers=_auth_headers(key),
            params=params,
        )
        if res.status_code == 200:
            body = res.json()
            return body.get("data") or {"count": 0, "targets": []}
        return {"count": 0, "targets": []}


async def trigger_scraper_run(explicit_key: Optional[str] = None) -> Dict[str, Any]:
    """
    Calls POST https://scraper.hadoku.me/api/v1/jobboards/search (fire-and-forget 202).
    """
    key = get_hadoku_user_key(explicit_key)
    if not key:
        return {"triggered": False, "error": "No Hadoku vault key configured (.devvault.local.json missing)"}

    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.post(
            f"{SCRAPER_API_BASE}/api/v1/jobboards/search",
            headers=_auth_headers(key),
            json={},
        )
        return {
            "triggered": res.status_code in (200, 202),
            "status_code": res.status_code,
            "response": res.json() if res.headers.get("content-type", "").startswith("application/json") else res.text[:200],
        }


async def fetch_hadoku_jobplatform_jobs(
    limit: int = 100,
    page: int = 1,
    workplace: Optional[str] = None,
    min_salary: Optional[int] = None,
    sort: str = "date",
    profile_id: Optional[str] = None,
    explicit_key: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Fetches scraped postings from https://hadoku.me/jobplatform/api/jobs (populated by hadoku-scrape
    across 200+ Greenhouse, Ashby, Lever, RemoteOK, Remotive, and Muse targets).
    Supports profile_id filtering/scoring (e.g., Early Career & Junior Tech profile).
    """
    headers = _auth_headers(explicit_key)
    params: Dict[str, Any] = {
        "limit": min(max(1, limit), 100),
        "page": max(1, page),
        "sort": sort,
    }
    if profile_id:
        params["profile_id"] = profile_id
    if workplace in ("remote", "hybrid", "onsite"):
        params["workplace"] = workplace
    if min_salary and min_salary > 0:
        params["min_salary"] = int(min_salary)

    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.get(
            f"{JOBPLATFORM_API_BASE}/jobs",
            headers=headers,
            params=params,
        )
        if res.status_code == 200:
            body = res.json()
            return (body.get("data") or {}).get("jobs", [])
        logger.debug(f"hadoku jobplatform /jobs returned {res.status_code}")
        return []
