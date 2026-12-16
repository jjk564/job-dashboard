import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple
import httpx
from .packet_exporter import BASE_DIR
from .profile_helpers import _extract_current_company, _match_option
from .engine import answer_single_question
from ..hadoku_client import sanitize_false_bachelor_claims

logger = logging.getLogger(__name__)


def extract_custom_questions_from_description(description: str) -> List[str]:
    """
    Scans a job description for embedded application questions (e.g. 'In your application, please answer...').
    """
    if not description:
        return []
    questions: List[str] = []
    for line in description.splitlines():
        clean = line.strip().lstrip("-*•0123456789.) ").strip()
        if 15 <= len(clean) <= 180 and clean.endswith("?"):
            low = clean.lower()
            if any(w in low for w in ("you", "your", "experience", "why", "how", "what", "describe", "tell us", "have you", "are you", "do you")):
                if clean not in questions:
                    questions.append(clean)
    return questions[:6]


def generate_comprehensive_qa_bundle(
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]] = None,
    app_kit: Optional[Dict[str, Any]] = None,
    extra_questions: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Generates a complete bank of tailored answers for standard ATS screening questions
    plus any role-specific questions extracted from the job description or live ATS form.
    """
    company = job_data.get("company") or "this company"
    job_title = job_data.get("title") or "this role"

    standard_questions = [
        f"Why are you interested in the {job_title} role at {company}?",
        "Are you legally authorized to work in the United States?",
        "Will you now or in the future require visa sponsorship for employment?",
        "What are your salary / compensation expectations?",
        "What is your notice period / earliest available start date?",
        "Describe a relevant technical project or system you built and your impact.",
        "How many years of relevant technical experience do you have?",
        "Are you open to the workplace arrangement (Remote / Hybrid / Onsite) for this role?",
        "LinkedIn Profile URL",
        "GitHub / Code Repository URL",
        "Portfolio / Personal Website URL",
    ]

    desc_questions = extract_custom_questions_from_description(job_data.get("description") or "")
    standard_set = {q.strip().lower() for q in standard_questions}
    all_questions: List[str] = []
    seen = set()

    for q in standard_questions + desc_questions + (extra_questions or []):
        q_norm = q.strip().lower()
        if q_norm and q_norm not in seen:
            seen.add(q_norm)
            all_questions.append(q.strip())

    # Include any additional screening Q&As from Hadoku application_kit
    if app_kit and isinstance(app_kit.get("screening_answers"), list):
        for item in app_kit["screening_answers"]:
            kq = (item.get("q") or "").strip()
            if kq and kq.lower() not in seen:
                seen.add(kq.lower())
                all_questions.append(kq)

    bundle: List[Dict[str, Any]] = []
    used_projects: Set[str] = set()
    for q_text in all_questions:
        is_std = q_text.strip().lower() in standard_set
        ans_item = answer_single_question(
            question_text=q_text,
            job_data=job_data,
            profile_data=profile_data,
            candidate_skills=candidate_skills,
            app_kit=app_kit,
            required=is_std,
        )
        if ans_item.get("confidence") == "needs_generation":
            ans_item = generate_tailored_answer_for_question(
                question_text=q_text,
                job_data=job_data,
                profile_data=profile_data,
                candidate_skills=candidate_skills,
                field_type="textarea",
                required=is_std,
                exclude_projects=used_projects,
            )
            if ans_item.get("matched_project"):
                used_projects.add(ans_item["matched_project"])
        if isinstance(ans_item.get("answer"), str) and ans_item["answer"]:
            ans_item["answer"] = sanitize_false_bachelor_claims(ans_item["answer"])
        bundle.append(ans_item)

    return bundle


# ============================================================================
# On-Demand Resume-Grounded / AI Answer Generator for Unanswered Questions
# ============================================================================

_NEVER_FABRICATE_PATTERNS = (
    "social security", "ssn", "driver's license", "drivers license", "passport",
    "bank account", "routing number", "date of birth", "dob", "birth date",
    "employee id", "student id", "license number", "bar number", "npi number",
    "supervisor phone", "manager phone", "reference phone", "reference email",
    "emergency contact", "password", "pin code", "verification code",
)

_UNHELD_CREDENTIAL_PATTERNS = (
    r"\bcpa\b", r"\bcfa\b", r"\bfsa\b", r"\basa\b", r"\bactuar(?:y|ial)\b",
    r"\bph\.?d\.?\b", r"\bdoctorate\b", r"\bmaster'?s\b", r"\bmba\b",
    r"\bj\.?d\.?\b", r"\bm\.?d\.?\b", r"\br\.?n\.?\b", r"\bseries\s*(?:6|7|63|65|66)\b",
    r"\bpe\s+license\b", r"\bprofessional\s+engineer\s+license\b",
    r"\btop\s+secret\b", r"\bts/sci\b", r"\bactive\s+(?:dod|security)\s+clearance\b",
    r"\bcissp\b", r"\baws\s+solutions\s+architect\b", r"\bpmp\b",
)

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "have", "your", "you", "are",
    "what", "when", "where", "which", "who", "why", "how", "about", "into", "over",
    "please", "describe", "explain", "share", "tell", "give", "example", "using",
    "used", "use", "work", "working", "role", "position", "company", "team", "experience",
    "would", "could", "should", "been", "being", "their", "they", "them", "our", "any",
    "all", "more", "most", "some", "such", "than", "then", "also", "other", "make",
    "like", "time", "briefly", "detail", "details", "include", "including", "answer",
    "question", "provide", "list", "does", "did", "can", "will", "not", "yes", "but",
    "whether", "professionally", "through", "coursework", "personal", "projects",
    "building", "built", "worked", "applications", "application", "platform", "platforms",
}

# Canonical tech & platform entities: (Display Name, question_regexes, resume_match_terms)
_TECH_ENTITIES: List[Tuple[str, Tuple[str, ...], Tuple[str, ...]]] = [
    ("Android", (r"\bandroid\b", r"\bkotlin\b", r"\bjetpack\s+compose\b", r"\bcamerax\b"), ("android", "kotlin", "jetpack compose", "camerax", "ml kit")),
    ("iOS", (r"\bios\b", r"\bswift\b", r"\bswiftui\b", r"\bobjective-c\b", r"\bxcode\b"), ("ios", "swift", "swiftui", "objective-c", "xcode")),
    ("Flutter", (r"\bflutter\b", r"\bdart\b"), ("flutter", "dart")),
    ("React Native", (r"\breact\s+native\b",), ("react native",)),
    ("Python", (r"\bpython\b",), ("python",)),
    ("TypeScript", (r"\btypescript\b",), ("typescript",)),
    ("JavaScript", (r"\bjavascript\b", r"\bjs\b"), ("javascript",)),
    ("React", (r"\breact(?:\.js|js)?\b",), ("react",)),
    ("FastAPI", (r"\bfastapi\b",), ("fastapi",)),
    ("Node.js", (r"\bnode(?:\.js|js)\b",), ("node.js", "nodejs", "node")),
    ("Next.js", (r"\bnext(?:\.js|js)\b",), ("next.js", "nextjs")),
    ("Django", (r"\bdjango\b",), ("django",)),
    ("Flask", (r"\bflask\b",), ("flask",)),
    ("Java", (r"\bjava\b",), ("java",)),
    ("C# / .NET", (r"\bc#\b", r"\bcsharp\b", r"\.net\b", r"\bdotnet\b"), ("c#", ".net", "dotnet")),
    ("Go", (r"\bgolang\b", r"\bgo\s+(?:language|programming|backend|services)\b"), ("golang",)),
    ("Rust", (r"\brust\b",), ("rust",)),
    ("C++", (r"\bc\+\+\b",), ("c++",)),
    ("SQL", (r"\bsql\b", r"\bsqlite\b", r"\bpostgres(?:ql)?\b", r"\bmysql\b"), ("sql", "sqlite", "postgresql", "postgres", "supabase")),
    ("GraphQL", (r"\bgraphql\b",), ("graphql",)),
    ("REST APIs", (r"\brest\s*apis?\b", r"\bapis?\b"), ("rest", "fastapi", "api")),
    ("Chrome Extensions", (r"\bchrome\s+extension\b", r"\bbrowser\s+extension\b", r"\bmanifest\s*v3\b"), ("chrome", "extension", "manifest v3")),
    ("Playwright", (r"\bplaywright\b", r"\bautomated\s+testing\b", r"\be2e\s+testing\b"), ("playwright", "pytest")),
    ("Three.js / WebGL", (r"\bthree\.?js\b", r"\bwebgl\b", r"\b3d\b"), ("three.js", "webgl", "3d")),
    ("Pandas / Quantitative Data", (r"\bpandas\b", r"\bnumpy\b", r"\bquant(?:itative)?\b", r"\btrading\b", r"\bfinance\b"), ("pandas", "alpaca", "yfinance", "trading", "ema")),
    ("Cybersecurity / Log Analysis", (r"\bcybersecurity\b", r"\bsecurity\b", r"\bsiem\b", r"\bthreat\b", r"\blog\s+analy", r"\bincident\s+response\b"), ("cybersecurity", "threat", "auth.log", "security", "folium")),
    ("Docker", (r"\bdocker\b", r"\bcontainer(?:s|ization)?\b"), ("docker",)),
    ("Kubernetes", (r"\bkubernetes\b", r"\bk8s\b"), ("kubernetes", "k8s")),
    ("AWS", (r"\baws\b", r"\bamazon\s+web\s+services\b"), ("aws",)),
    ("Azure", (r"\bazure\b",), ("azure",)),
    ("GCP", (r"\bgcp\b", r"\bgoogle\s+cloud\b"), ("gcp", "google cloud")),
    ("Linux", (r"\blinux\b", r"\bunix\b", r"\bbash\b"), ("linux", "bash")),
    ("AI / LLMs", (r"\bllms?\b", r"\bgenerative\s+ai\b", r"\bgenai\b", r"\bagentic\b", r"\bprompt\s+engineering\b", r"\brag\b", r"\bopenai\b", r"\bgemini\b"), ("ai", "llm", "ml kit", "token")),
    ("Machine Learning", (r"\bmachine\s+learning\b", r"\bpytorch\b", r"\btensorflow\b", r"\bml\s+kit\b"), ("ml kit", "machine learning", "pytorch", "tensorflow")),
    ("Dynamics 365 / Power Automate", (r"\bdynamics\s*365\b", r"\bpower\s+automate\b", r"\bsharepoint\b", r"\bcrm\b"), ("dynamics 365", "power automate", "sharepoint", "crm")),
    ("IT / Endpoint / Networking", (r"\bactive\s+directory\b", r"\bmicrosoft\s*365\b", r"\bm365\b", r"\bvpn\b", r"\bhelp\s*desk\b", r"\bnetworking\b", r"\bhardware\b"), ("active directory", "microsoft 365", "vpn", "hardware", "diagnostics", "geek squad")),
]

# Domain synonym clusters used to boost project/role relevance scoring
_DOMAIN_BOOSTS: List[Tuple[Tuple[str, ...], Tuple[str, ...], int]] = [
    (("android", "mobile", "kotlin", "jetpack", "camerax", "ml kit", "barcode", "phone app", "smartphone", "ios"), ("android", "kotlin", "jetpack compose", "camerax", "snoozeshield"), 10),
    (("chrome", "extension", "browser", "scraping", "playwright", "autofill", "ats", "job"), ("jobpulse", "chrome", "playwright", "mv3", "extension"), 8),
    (("3d", "webgl", "three.js", "telemetry", "psutil", "kernel", "os", "token", "monitoring", "observability"), ("nexus", "three.js", "webgl", "psutil", "telemetry"), 8),
    (("trading", "quant", "quantitative", "finance", "financial", "stock", "options", "alpaca", "pandas", "algorithmic", "market", "math"), ("trading", "alpaca", "pandas", "ema", "rsi", "yfinance"), 8),
    (("security", "cyber", "cybersecurity", "threat", "log", "logs", "siem", "brute", "intrusion", "attack", "soc", "incident"), ("threat", "auth.log", "folium", "cybersecurity", "brute-force"), 8),
    (("desktop", "habit", "gui", "tkinter", "customtkinter", "flet", "supabase", "pyinstaller", "executable"), ("tabit", "customtkinter", "flet", "supabase", "pyinstaller"), 8),
    (("hardware", "diagnostics", "repair", "crm", "dynamics", "power automate", "sharepoint", "sla", "ticket", "operations"), ("hyperice", "dynamics 365", "power automate", "hardware"), 8),
    (("it", "support", "helpdesk", "endpoint", "vpn", "wifi", "wi-fi", "active directory", "microsoft 365", "customer", "field"), ("geek squad", "best buy", "endpoint", "microsoft 365", "vpn"), 8),
]


def _truncate_cleanly(text: str, max_length: Optional[int]) -> str:
    """Trims text to <= max_length at a clean sentence or word boundary."""
    clean = (text or "").strip()
    if not max_length or max_length <= 0 or len(clean) <= max_length:
        return clean

    # Try trimming at the last sentence boundary that fits
    window = clean[:max_length]
    last_sent = max(window.rfind(". "), window.rfind("! "), window.rfind("? "))
    if last_sent >= int(max_length * 0.45):
        return window[: last_sent + 1].strip()
    if window.endswith((".", "!", "?")):
        return window.strip()

    # Fallback: trim at last word boundary and end with a period
    cutoff = max(1, max_length - 1)
    word_cut = clean[:cutoff].rsplit(" ", 1)[0].rstrip(",;:-— ")
    if word_cut:
        return word_cut + "."
    return clean[:max_length].strip()


def _extract_resume_evidence(
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]] = None,
) -> Dict[str, Any]:
    """Parses master_resume_text into structured projects, roles, skills, bullets, and tech tags."""
    resume = (profile_data.get("master_resume_text") or "").strip()
    summary = (profile_data.get("summary") or "").strip()
    title = (profile_data.get("title") or "Software Engineer").strip()
    current_company = _extract_current_company(profile_data)

    skill_names: List[str] = []
    if candidate_skills:
        for s in candidate_skills:
            if isinstance(s, dict) and s.get("name"):
                skill_names.append(str(s["name"]).strip())
            elif hasattr(s, "name") and getattr(s, "name"):
                skill_names.append(str(getattr(s, "name")).strip())
            elif isinstance(s, str) and s.strip():
                skill_names.append(s.strip())

    projects: List[Dict[str, Any]] = []
    roles: List[Dict[str, Any]] = []
    education_lines: List[str] = []
    cert_lines: List[str] = []

    if resume:
        section = ""
        cur_item: Optional[Dict[str, Any]] = None

        def _parse_tech_tags(header: str) -> List[str]:
            tags: List[str] = []
            for m in re.findall(r"\(([^)]+)\)", header):
                for part in re.split(r"[,/|]", m):
                    t = part.strip()
                    if t and len(t) <= 40 and not re.search(r"\b20\d\d\b", t):
                        tags.append(t)
            return tags

        def _flush():
            nonlocal cur_item
            if not cur_item:
                return
            bullets = [ln.strip() for ln in cur_item["lines"] if ln.strip()]
            body = " ".join(bullets).strip()
            raw_title = cur_item["title"]
            short_name = raw_title.split("—")[0].split("–")[0].split("(")[0].split("|")[0].strip()
            tech_tags = _parse_tech_tags(raw_title)
            entry = {
                "title": raw_title,
                "short_name": short_name or raw_title,
                "tech_tags": tech_tags,
                "bullets": bullets,
                "body": body,
                "first_sentence": (bullets[0] if bullets else "").strip(),
                "search_text": f"{raw_title} {body}".lower(),
            }
            if cur_item["kind"] == "project":
                projects.append(entry)
            elif cur_item["kind"] == "role":
                roles.append(entry)
            cur_item = None

        for raw_ln in resume.splitlines():
            ln = raw_ln.strip().lstrip("-•* ").strip()
            if not ln:
                continue
            up = ln.upper().strip("#* :")
            if up in ("PROFESSIONAL SUMMARY", "SUMMARY", "OBJECTIVE"):
                _flush(); section = "summary"; continue
            if up in ("TECHNICAL SKILLS", "SKILLS", "CORE COMPETENCIES"):
                _flush(); section = "skills"; continue
            if up in ("TECHNICAL PROJECTS", "PROJECTS", "KEY PROJECTS"):
                _flush(); section = "projects"; continue
            if up in ("PROFESSIONAL EXPERIENCE", "WORK EXPERIENCE", "EXPERIENCE", "EMPLOYMENT"):
                _flush(); section = "experience"; continue
            if up in ("EDUCATION",):
                _flush(); section = "education"; continue
            if up in ("CERTIFICATIONS", "CERTIFICATES"):
                _flush(); section = "certs"; continue

            if section == "skills":
                if "certif" in ln.lower():
                    cert_lines.append(ln.split(":", 1)[-1].strip())
                if ":" in ln:
                    for tok in ln.split(":", 1)[-1].split(","):
                        t = tok.strip()
                        if t and t not in skill_names:
                            skill_names.append(t)
            elif section == "projects":
                if ("—" in ln or " – " in ln or ("(" in ln and ")" in ln and len(ln) < 160)) and not ln.endswith("."):
                    _flush()
                    cur_item = {"kind": "project", "title": ln, "lines": []}
                elif cur_item:
                    cur_item["lines"].append(ln)
            elif section == "experience":
                if "|" in ln and len(ln) < 120 and not ln.endswith("."):
                    if cur_item and not cur_item["lines"]:
                        cur_item["title"] = f"{cur_item['title']} ({ln})"
                    else:
                        _flush()
                        cur_item = {"kind": "role", "title": ln, "lines": []}
                elif cur_item:
                    cur_item["lines"].append(ln)
            elif section == "education":
                education_lines.append(sanitize_false_bachelor_claims(ln))
            elif section == "certs":
                cert_lines.append(ln)
        _flush()

    clean_resume = sanitize_false_bachelor_claims(resume)
    clean_summary = sanitize_false_bachelor_claims(summary)
    corpus_lower = f"{clean_resume}\n{clean_summary}\n{' '.join(skill_names)}".lower()
    return {
        "title": title,
        "summary": clean_summary,
        "current_company": current_company,
        "skills": skill_names,
        "projects": projects,
        "roles": roles,
        "education": "; ".join(education_lines[:2])
        or "Associates in Liberal Studies from Middlesex Community College; undergraduate coursework toward a Bachelor's in Mathematics at University of Massachusetts Lowell",
        "certifications": "; ".join(cert_lines[:2]),
        "corpus_lower": corpus_lower,
    }


def _tokenize_meaningful(text: str) -> Set[str]:
    words = re.findall(r"[a-z0-9+#./-]+", (text or "").lower())
    return {w for w in words if len(w) >= 2 and w not in _STOPWORDS}


def _analyze_question_entities(q_low: str, ev: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extracts explicit tech/platform entities mentioned in the question, splits them into
    `present` (evidenced in the candidate's resume) vs `missing` (not yet in the resume),
    and identifies sub-question intents.
    """
    corpus = ev.get("corpus_lower") or ""
    present: List[str] = []
    missing: List[str] = []
    present_terms: List[str] = []

    for display_name, q_pats, resume_terms in _TECH_ENTITIES:
        if any(re.search(pat, q_low) for pat in q_pats):
            matched_term = next(
                (t for t in resume_terms if re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", corpus)),
                None,
            )
            if matched_term:
                present.append(display_name)
                present_terms.extend(resume_terms)
            else:
                missing.append(display_name)

    return {
        "present": present,
        "missing": missing,
        "present_terms": list(dict.fromkeys(present_terms)),
        "asks_which_platform": any(k in q_low for k in ("which platform", "what platform", "android and/or ios", "ios and/or android", "android or ios", "ios or android")),
        "asks_what_built": any(k in q_low for k in ("what did you build", "what have you built", "have you built", "describe a project", "tell us about your experience building", "project or system")),
        "asks_motivation": any(k in q_low for k in ("why do you want", "why are you interested", "what excites you", "why this role", "what draws you", "passionate about", "passion for")),
        "asks_what_failed": any(k in q_low for k in ("didn't work", "did not work", "didn’t work", "went wrong", "what you changed", "mistake", "unexpected")),
    }


def _score_evidence_items(
    items: List[Dict[str, Any]],
    q_low: str,
    q_tokens: Set[str],
    job_tokens: Set[str],
    entity_info: Dict[str, Any],
    exclude_names: Optional[Set[str]] = None,
) -> List[Tuple[int, int, Dict[str, Any]]]:
    """
    Ranks projects or roles by question-specific relevance (`q_score`) plus a bounded
    job-description tie-breaker (`total_score`), returning `(total_score, q_score, item)`.
    Keeping `q_score` separate prevents job-description overlap from hijacking non-technical
    or behavioral prompts.
    """
    scored: List[Tuple[int, int, Dict[str, Any]]] = []
    excl = {n.lower() for n in (exclude_names or set())}
    present_terms = entity_info.get("present_terms") or []

    for item in items:
        stext = item.get("search_text") or ""
        itoks = _tokenize_meaningful(stext)
        q_score = len(itoks & q_tokens) * 3

        # Direct match on entities explicitly asked about in the question
        for term in present_terms:
            if re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", stext):
                q_score += 6

        # Domain synonym boosts
        for q_kws, item_kws, boost in _DOMAIN_BOOSTS:
            if any(re.search(r"(?<![a-z0-9])" + re.escape(qk) + r"(?![a-z0-9])", q_low) for qk in q_kws):
                if any(ik in stext for ik in item_kws):
                    q_score += boost

        total_score = q_score + min(4, len(itoks & job_tokens))

        # Batch diversity: gently deprioritize already-cited projects when other relevant ones exist
        sname = (item.get("short_name") or "").lower()
        if sname and sname in excl:
            total_score -= 8

        scored.append((total_score, q_score, item))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return scored


_SUBJECT_STARTERS = (
    "i ", "i'm ", "i’ve ", "i've ", "my ", "we ", "our ", "this ", "the ", "a ", "an ",
    "in ", "at ", "across ", "while ", "through ", "by ", "during ",
)

_ACTION_VERB_RE = re.compile(
    r"^(?:[a-z]{3,}ed|built|led|wrote|ran|drove|set|held|made|took|grew|cut|oversaw)\b",
    re.IGNORECASE,
)


def _format_bullet_prose(bullet: str) -> str:
    """Converts a resume bullet into clean, grammatical first-person prose."""
    b = (bullet or "").strip().lstrip("-•* ").strip().rstrip(".")
    if not b:
        return ""
    low = b.lower()
    if low.startswith(_SUBJECT_STARTERS):
        return b + "."
    first_word = b.split(" ", 1)[0]
    if _ACTION_VERB_RE.match(first_word):
        return f"I {b[0].lower() + b[1:]}."
    return b + "."


def _compose_project_answer(
    top_proj: Dict[str, Any],
    entity_info: Dict[str, Any],
    company: str,
    job_title: str,
    second_proj: Optional[Dict[str, Any]] = None,
    include_closing: bool = True,
) -> str:
    """Composes a specific, natural 3–4 sentence first-person answer grounded in the matched project's real bullets."""
    present = entity_info.get("present") or []
    missing = entity_info.get("missing") or []
    asks_platform = entity_info.get("asks_which_platform", False)
    asks_what_failed = entity_info.get("asks_what_failed", False)

    pname = top_proj.get("short_name") or "my project"
    tech_tags = top_proj.get("tech_tags") or []
    stack_str = ", ".join(tech_tags[:6])
    bullets = top_proj.get("bullets") or []

    sentences: List[str] = []

    # 1. Direct opener answering platform/tech presence + honest gaps
    if present and missing:
        pres_str = " and ".join(present[:3])
        miss_str = " or ".join(missing[:2])
        if asks_platform:
            sentences.append(
                f"My hands-on experience is on {pres_str}—I haven't shipped a {miss_str} app yet, though I'm eager to pick it up."
            )
        else:
            sentences.append(
                f"My hands-on experience is with {pres_str} (I haven't used {miss_str} in production yet)."
            )
    elif present and asks_platform:
        pres_str = " and ".join(present[:3])
        sentences.append(f"I have hands-on experience building on {pres_str}.")

    # 2. Core project description from real bullets
    if bullets:
        first_b = bullets[0].strip().rstrip(".")
        lead_verb = first_b[0].lower() + first_b[1:] if first_b else "built an end-to-end application"
        if stack_str:
            sentences.append(f"Specifically, I built {pname} using {stack_str}, where I {lead_verb}.")
        else:
            sentences.append(f"Specifically, in {pname}, I {lead_verb}.")

        # Add 1-2 additional distinct bullets for concrete depth
        max_extra = 2 if asks_what_failed else 3
        for extra_b in bullets[1:max_extra]:
            prose = _format_bullet_prose(extra_b)
            if prose and prose not in sentences:
                sentences.append(prose)
    else:
        if stack_str:
            sentences.append(f"I built {pname} using {stack_str}.")
        else:
            sentences.append(f"I built {pname} as an end-to-end engineering project.")

    # 3. Optional second project if only 1 bullet existed on the first (and not asking for a post-mortem reflection)
    if len(bullets) <= 1 and not asks_what_failed and second_proj and second_proj.get("first_sentence"):
        p2_name = second_proj.get("short_name") or "another project"
        p2_b = second_proj["first_sentence"].strip().rstrip(".")
        sentences.append(f"I also built {p2_name}, where I {p2_b[0].lower() + p2_b[1:]}.")

    # 3b. If the prompt explicitly asks what didn't work / what changed, address that sub-question directly
    if asks_what_failed:
        sentences.append(
            "Early on, naive heuristics and brittle selectors broke silently on edge-case inputs, so I replaced them with explicit schema validation, deterministic verification checks, and an automated regression test suite to catch failures immediately."
        )

    # 4. Crisp role tie-in
    if include_closing and company and company.lower() not in ("your team", "this company"):
        sentences.append(
            f"That end-to-end engineering experience maps directly to what I'd bring to the {job_title} role at {company}."
        )

    return " ".join(s.strip() for s in sentences if s.strip())


def generate_tailored_answer_for_question(
    question_text: str,
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]] = None,
    options: Optional[List[str]] = None,
    field_type: str = "text",
    required: bool = True,
    max_length: Optional[int] = None,
    exclude_projects: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """
    Generates a tailored, resume-grounded answer for ANY custom/unanswered screening question
    (open-ended textareas, short text prompts, technical Yes/No, proficiency/years selects).
    Never fabricates sensitive IDs or unheld credentials.
    """
    q_raw = (question_text or "").strip()
    q_low = " ".join(q_raw.lower().split())
    ftype = (field_type or "text").lower().strip()

    # 1. Never fabricate sensitive personal identifiers
    if any(p in q_low for p in _NEVER_FABRICATE_PATTERNS):
        return {
            "question": q_raw,
            "answer": "",
            "category": "sensitive",
            "confidence": "manual_needed",
            "source": "skipped_sensitive",
        }

    # 2. First check deterministic Q&A engine (if it already knows a high-confidence factual answer, use it!)
    base = answer_single_question(
        question_text=q_raw,
        job_data=job_data,
        profile_data=profile_data,
        candidate_skills=candidate_skills,
        options=options,
        field_type=ftype,
        required=required,
    )
    if (
        base.get("confidence") == "high"
        and base.get("category") not in ("technical_open_ended", "custom", "motivation")
        and (base.get("answer") or not required)
    ):
        return {**base, "source": "rule_engine"}

    ev = _extract_resume_evidence(profile_data, candidate_skills)
    company = (job_data.get("company") or "your team").strip()
    job_title = (job_data.get("title") or ev["title"]).strip()
    job_desc = (job_data.get("description") or "").strip()
    corpus = ev["corpus_lower"]

    # Helper: Yes/No option check
    is_yes_no_opts = bool(
        options
        and len(options) <= 5
        and any(re.search(r"\byes\b", o.lower()) for o in options)
        and any(re.search(r"\bno\b", o.lower()) for o in options)
    )

    # Check if asking about a completed Bachelor's / 4-year degree (candidate holds an Associate's + credits toward a Bachelor's in Mathematics)
    asks_bachelor_degree = bool(
        re.search(r"\bbachelor'?s?\b|\bb\.?s\.?\s+degree\b|\bb\.?a\.?\s+degree\b|\b(?:4|four)[\s-]year\s+degree\b", q_low)
        and not any(
            k in q_low
            for k in (
                "associate", "or equivalent", "or related experience", "or experience",
                "credits", "coursework", "pursuing", "in progress",
            )
        )
    )
    if asks_bachelor_degree:
        if options:
            assoc_opt = _match_option(
                options,
                [
                    "associates / technical degree", "associate's / technical degree",
                    "associate's degree", "associates degree", "associate degree",
                    "associate of arts", "associate of science", "associates", "associate's",
                    "associate", "2-year", "some college",
                ],
            )
            if assoc_opt:
                return {"question": q_raw, "answer": assoc_opt, "category": "education", "confidence": "ai_draft", "source": "resume_synthesizer"}
            no_opt = _match_option(options, ["no", "none", "not applicable", "n/a", "0"])
            if no_opt:
                return {"question": q_raw, "answer": no_opt, "category": "education", "confidence": "ai_draft", "source": "resume_synthesizer"}
        if ftype == "textarea":
            bachelor_clarification = _truncate_cleanly(
                "No — my highest completed degree is an Associate's degree in Liberal Studies from Middlesex Community College, "
                "and I have completed undergraduate credits toward a Bachelor's in Mathematics at the University of Massachusetts Lowell.",
                max_length,
            )
            return {
                "question": q_raw,
                "answer": bachelor_clarification,
                "category": "education",
                "confidence": "ai_draft",
                "source": "resume_synthesizer",
            }
        return {"question": q_raw, "answer": "No", "category": "education", "confidence": "ai_draft", "source": "resume_synthesizer"}

    # Check if asking about credentials/degrees NOT in resume
    asks_unheld_cred = any(re.search(pat, q_low) for pat in _UNHELD_CREDENTIAL_PATTERNS)
    if asks_unheld_cred:
        if options:
            opt = _match_option(options, ["no", "none", "not applicable", "n/a", "0"])
            if opt:
                return {"question": q_raw, "answer": opt, "category": "credentials", "confidence": "ai_draft", "source": "resume_synthesizer"}
        if ftype in ("radio", "select", "combobox", "checkbox") or "?" in q_raw:
            return {"question": q_raw, "answer": "No", "category": "credentials", "confidence": "ai_draft", "source": "resume_synthesizer"}

    # Check work-experience Company / Organization field (e.g. UKG/UltiPro)
    if re.search(r"^(?:\*\s*)?company\s*/\s*organization$|^organization\s*/\s*company$", q_low):
        return {
            "question": q_raw,
            "answer": ev["current_company"] or "Hyperice",
            "category": "experience",
            "confidence": "ai_draft",
            "source": "resume_synthesizer",
        }

    # Analyze entities & skill overlap
    q_tokens = _tokenize_meaningful(q_raw)
    entity_info = _analyze_question_entities(q_low, ev)
    matched_resume_skills = [
        sk for sk in ev["skills"]
        if sk and len(sk) >= 2 and re.search(r"(?<![a-z0-9])" + re.escape(sk.lower()) + r"(?![a-z0-9])", q_low)
    ]
    has_resume_match = bool(matched_resume_skills or entity_info["present"])

    # 3. Multiple-Choice / Select / Radio / Combobox / Checkbox questions
    if options or ftype in ("select", "combobox", "radio", "checkbox"):
        # 3a. Years / Proficiency / Level dropdowns
        if options and any(re.search(r"\b(year|years|beginner|intermediate|advanced|expert|proficient|novice|none)\b", o.lower()) for o in options):
            if has_resume_match:
                opt = _match_option(options, ["1-3", "2-3", "1-2", "2-4", "2+", "1+", "2", "3", "intermediate", "proficient", "working knowledge", "moderate"])
            else:
                opt = _match_option(options, ["0", "none", "less than 1", "0-1", "beginner", "basic", "familiar", "no experience"])
            if opt:
                return {"question": q_raw, "answer": opt, "category": "experience", "confidence": "ai_draft", "source": "resume_synthesizer"}

        # 3b. Yes/No screening questions
        if is_yes_no_opts or ftype == "checkbox":
            positive_willingness = any(k in q_low for k in (
                "willing to", "comfortable with", "comfortable working", "able to", "open to",
                "interested in", "excited about", "collaborate", "fast-paced", "learn new",
                "work independently", "cross-functional", "customer", "problem", "troubleshoot",
                "travel occasionally", "hybrid", "remote", "team environment",
            ))
            negative_flag = any(k in q_low for k in (
                "have you ever been terminated", "fired", "disciplined", "sanctioned",
                "debarred", "excluded from", "conflict of interest", "competitor",
                "non-compete", "non-disclosure", "nda", "felony", "conviction",
            ))
            if negative_flag:
                ans = _match_option(options, ["no", "never", "none"]) or "No"
            elif has_resume_match or positive_willingness:
                ans = _match_option(options, ["yes", "i agree", "true"]) or "Yes"
            else:
                ans = _match_option(options, ["no", "none", "not applicable"]) or "No"
            return {"question": q_raw, "answer": ans, "category": "screening", "confidence": "ai_draft", "source": "resume_synthesizer"}

        # 3c. Generic multi-option dropdown: pick best semantic option matching resume/profile
        if options:
            cleaned_opts = [o.strip() for o in options if o and o.strip() and not o.strip().lower().startswith(("select", "choose", "--"))]
            best_opt = None
            best_score = 0
            for opt in cleaned_opts:
                otoks = _tokenize_meaningful(opt)
                score = sum(2 for t in otoks if t in corpus) + sum(1 for t in otoks if t in q_tokens)
                if score > best_score:
                    best_score = score
                    best_opt = opt
            if best_opt and best_score >= 2:
                return {"question": q_raw, "answer": best_opt, "category": "screening", "confidence": "ai_draft", "source": "resume_synthesizer"}
            fallback_opt = _match_option(options, ["other", "intermediate", "yes", "associate", "united states"])
            if fallback_opt:
                return {"question": q_raw, "answer": fallback_opt, "category": "screening", "confidence": "ai_draft", "source": "resume_synthesizer"}

    # 4. Numeric input (e.g., "Years of experience with Python")
    if ftype == "number":
        if "year" in q_low or "experience" in q_low:
            if any(k in q_low for k in ("python", "javascript", "typescript", "sql", "git", "software", "programming", "troubleshooting", "it", "support")):
                return {"question": q_raw, "answer": "3", "category": "experience", "confidence": "ai_draft", "source": "resume_synthesizer"}
            if has_resume_match:
                return {"question": q_raw, "answer": "2", "category": "experience", "confidence": "ai_draft", "source": "resume_synthesizer"}
            return {"question": q_raw, "answer": "0", "category": "experience", "confidence": "ai_draft", "source": "resume_synthesizer"}
        return {"question": q_raw, "answer": "", "category": "custom", "confidence": "manual_needed", "source": "skipped_number"}

    # 5. Open-ended textarea OR custom text screening question -> Intent & Entity-Aware Synthesis!
    job_tokens = _tokenize_meaningful(f"{job_title} {job_desc}")
    scored_projects = _score_evidence_items(ev["projects"], q_low, q_tokens, job_tokens, entity_info, exclude_projects)
    scored_roles = _score_evidence_items(ev["roles"], q_low, q_tokens, job_tokens, entity_info)

    top_proj_score, top_proj_q_score, top_proj = scored_projects[0] if scored_projects else (0, 0, None)
    second_proj = scored_projects[1][2] if len(scored_projects) > 1 else None
    top_role_score, top_role_q_score, top_role = scored_roles[0] if scored_roles else (0, 0, None)

    matched_project_name = top_proj["short_name"] if top_proj else ""
    is_short_input = (
        (ftype != "textarea")
        and len(q_raw) < 70
        and not any(w in q_low for w in ("describe", "explain", "tell us", "why", "how have", "what excites", "what interests", "share", "which platform"))
    )

    asks_non_work = any(
        k in q_low
        for k in (
            "non-work", "non work", "outside of work", "unrelated to work",
            "not work-related", "not related to work", "outside your job",
            "for fun", "free time", "hobbies", "hobby", "personal interest",
        )
    )
    asks_self_taught = any(
        k in q_low
        for k in (
            "taught yourself", "teach yourself", "self-taught", "learned on your own",
            "learn on your own", "figuring it out", "figure it out", "how did you learn",
            "how do you learn", "learn a new skill", "learn a new topic", "learn a new technology",
            "recently learned", "picked up quickly",
        )
    )

    # 5a. Behavioral / AI-Product Case-Study Scenarios
    if (
        any(k in q_low for k in ("adoption", "mandate", "mandates", "low usage", "aren't using", "not using"))
        and any(k in q_low for k in ("feature", "product", "leadership", "manager", "users", "genai", "ai"))
    ):
        ans = (
            "I would push back on both shipping more features and issuing top-down mandates until we diagnose why users are staying away. "
            "First, I'd pair usage telemetry (drop-off points, latency, error/fallback rates, and repeat usage) with quick 15-minute interviews across both power users and non-adopters to isolate the real friction—whether it's workflow disruption, output trust/accuracy, discoverability, or slow response times. "
            "Adding features onto a workflow people don't trust only increases bloat, while mandates create shadow workarounds. "
            "Instead, I'd align the PM and leadership around a focused 1–2 week experiment fixing the #1 friction point and measure whether organic repeat usage climbs before expanding scope."
        )
        matched_project_name = ""
    elif (
        any(k in q_low for k in ("production bug", "prod bug", "refactor", "ship it", "hotfix"))
        and any(k in q_low for k in ("demo", "hours", "deadline", "client", "refactor", "production", "ship"))
    ):
        ans = (
            "No—I would not ship an unvetted large AI-suggested refactor right before a critical client demo. "
            "Broad refactors under time pressure introduce unpredictable regressions across unrelated paths, and an AI agent optimizing for cleanliness often misses subtle production invariants. "
            "Instead, I'd reproduce the bug deterministically, isolate the smallest surgical fix (or a safe feature-flag/graceful fallback) that resolves the failure mode without expanding blast radius, verify it with a targeted regression test against the exact demo flow, and confirm clean rollback readiness. "
            "Once the demo succeeds, I'd evaluate the refactor properly in a separate PR with thorough code review and staging verification."
        )
        matched_project_name = ""
    elif any(k in q_low for k in ("pull request", "reviewing this code", "code review", "logic drift", "lazy pattern", "passes all existing unit tests", "500-line")):
        ans = (
            "Passing existing unit tests is only a baseline—unit tests can miss new edge cases, or an AI agent can satisfy them with brittle workarounds. "
            "I review large AI PRs top-down: first checking architectural invariants (data contracts, state transitions, error boundaries, and security/auth checks) before reading line-by-line. "
            "I specifically hunt for silent exception swallowing, overly broad try/except blocks, duplicated logic, hallucinated defaults, N+1 queries, race conditions, and tests that mock away real behavior. "
            "Finally, I run adversarial edge-case inputs locally and ask for the PR to be split into smaller, cohesive commits if it mixes refactoring with behavior changes."
        )
        matched_project_name = ""
    elif any(k in q_low for k in ("same mistake", "repeatedly making", "mental model", "future iterations", "agent's mental model", "prevent the agent")):
        ans = (
            "When an AI agent repeats the same mistake, fixing the output manually only treats the symptom—you have to fix the context and feedback loop shaping the agent's decisions. "
            "First, I inspect the trajectory to find the root cause: missing repo conventions, ambiguous specs, stale examples, or lack of deterministic verification. "
            "Then I encode the invariant where the agent reliably reads it (persistent project rules like AGENTS.md, concise counter-examples, and structured schemas), and pair it with an automated guardrail—a linter rule, type check, or regression test—so the agent gets immediate failure feedback if it tries the bad pattern again."
        )
        matched_project_name = ""

    # 5b. Non-Work / Personal Topic & Self-Learning Process (MUST never dump work experience bullets!)
    elif asks_non_work:
        if asks_self_taught or any(k in q_low for k in ("complex", "topic", "process", "explain", "learned", "learn", "skill")):
            ans = (
                "Outside of work, I recently taught myself quaternion mathematics and 3D rigid-body collision physics while tinkering with hobby game development. "
                "Standard Euler angles kept causing gimbal lock where 3D rotations behaved unpredictably, so I broke the topic down from first principles: "
                "I started by building visual intuition with 2D complex-number rotations before stepping up to 4D quaternions, worked through linear algebra derivations with pen-and-paper test cases, "
                "and built a tiny interactive sandbox to watch single-axis rotations succeed or fail in real time. "
                "Whenever my mental model broke, I isolated one variable at a time—checking unit-norm drift and boundary angles—until I could accurately predict the outcome before running a test."
            )
        else:
            ans = (
                "Outside of work, I enjoy tinkering with hobby game-development mechanics, strategy and probability puzzles, and hands-on PC/electronics builds. "
                "I like taking apart complex systems—whether tuning a home hardware setup or modeling expected-value trade-offs in strategy games—to see how small parameter changes ripple through the whole system."
            )
        matched_project_name = ""

    # 5c. Self-Taught Skill / Learning Process (when no specific tech stack was explicitly requested)
    elif asks_self_taught and not entity_info["present"] and not entity_info["missing"]:
        ans = (
            "When I teach myself an unfamiliar topic, I start with primary documentation to map the underlying mental model, then build a minimal sandbox that forces me to confront real edge cases early. "
            "For example, when I taught myself Chrome Manifest V3 extension architecture and Shadow DOM event propagation on my own, surface-level tutorials didn't cover nested web components—so I created small local HTML test pages, "
            "isolated one failure mode at a time with automated Playwright checks, and verified how different frameworks reconciled input state under the hood. "
            "Turning abstract documentation into tight, observable test loops is my go-to process for figuring out complex new subjects quickly."
        )
        matched_project_name = ""

    # 5d. Motivation / "Why this role / Why this company?"
    elif entity_info["asks_motivation"]:
        if top_proj and top_proj.get("first_sentence"):
            pname = top_proj["short_name"]
            stack = ", ".join((top_proj.get("tech_tags") or [])[:4])
            first_b = top_proj["first_sentence"].rstrip(".")
            ans = (
                f"I'm excited about the {job_title} role at {company} because it aligns directly with the full-stack and automation systems I enjoy building most. "
                f"For example, in {pname}" + (f" ({stack})" if stack else "") + f", I {first_b[0].lower() + first_b[1:]}. "
                f"Combining that end-to-end engineering background with my operational workflow experience at {ev['current_company'] or 'Hyperice'} and my Associate's degree alongside undergraduate Mathematics coursework at UMass Lowell, "
                f"I'm eager to contribute reliable, high-impact software to {company}'s team."
            )
        else:
            skills_preview = ", ".join(ev["skills"][:5]) or "Python, TypeScript, React, FastAPI, and SQL"
            ans = (
                f"I'm drawn to {company}'s engineering focus and the opportunity to contribute to the {job_title} role using my hands-on experience in {skills_preview}. "
                f"I enjoy owning systems end-to-end—from clean backend APIs and data models to intuitive interfaces and automated testing—and I'd love to bring that energy to {company}."
            )

    # 5e. Strong Question-Specific Technical Entity / Platform / Project Match
    elif (
        entity_info["present"]
        or entity_info["asks_which_platform"]
        or entity_info["asks_what_built"]
        or top_proj_q_score >= 6
        or top_role_q_score >= 8
    ) and (top_proj or top_role):
        # Only cite a professional IT/operations role when the QUESTION ITSELF strongly targets IT/CRM/hardware work
        if top_role and top_role_q_score >= 8 and top_role_q_score > top_proj_q_score + 3 and not entity_info["asks_which_platform"]:
            r_bullets = top_role.get("bullets") or []
            r_title = top_role.get("short_name") or "my current role"
            first_p = _format_bullet_prose(r_bullets[0]) if r_bullets else "I handled hands-on diagnostics and workflow automation."
            second_p = _format_bullet_prose(r_bullets[1]) if len(r_bullets) > 1 else ""
            lead = f"In my role at {r_title}, I {first_p[2:]}" if first_p.startswith("I ") else f"In my role at {r_title}, {first_p}"
            ans = " ".join(
                p for p in [lead, second_p, f"That hands-on operational experience prepares me well for the {job_title} role at {company}."] if p
            )
            matched_project_name = r_title
        elif top_proj:
            ans = _compose_project_answer(
                top_proj=top_proj,
                entity_info=entity_info,
                company=company,
                job_title=job_title,
                second_proj=second_proj,
            )
        else:
            ans = ""

    # 5f. Question asks ONLY about technologies/platforms NOT in the candidate's resume -> honest pivot!
    elif entity_info["missing"] and not entity_info["present"]:
        miss_str = " and ".join(entity_info["missing"][:3])
        if top_proj:
            pname = top_proj["short_name"]
            stack = ", ".join((top_proj.get("tech_tags") or [])[:4])
            first_b = (top_proj.get("first_sentence") or "").rstrip(".")
            ans = (
                f"I haven't worked with {miss_str} in production yet, so I want to be upfront about that. "
                f"My closest transferable experience is building {pname}"
                + (f" ({stack})" if stack else "")
                + (f", where I {first_b[0].lower() + first_b[1:]}. " if first_b else ". ")
                + f"I ramp up quickly on new stacks by building end-to-end projects with automated tests, and I'd be excited to bring that same rigor to {miss_str} on {company}'s {job_title} team."
            )
        else:
            ans = (
                f"I haven't worked directly with {miss_str} in production yet, though I have strong full-stack foundations in Python, TypeScript, React, and SQL "
                f"and ramp up quickly on new ecosystems through hands-on, test-driven projects."
            )

    # 5g. Data Analysis / Messy Datasets / Analytical Problem-Solving
    elif any(
        k in q_low
        for k in (
            "messy data", "analyze data", "data analysis", "dataset", "data-driven",
            "data to make", "data to solve", "anomaly", "anomalies", "actionable insight",
            "insights from data", "analytical problem", "analytical approach",
        )
    ):
        ans = (
            "When working with an unfamiliar or messy dataset, I start by profiling schema completeness, distributions, and outliers before jumping into summary metrics. "
            "For example, while analyzing 86,000+ raw authentication log lines and noisy multi-source market and job feeds in Python, SQL, and Pandas, "
            "I first isolated malformed timestamps, duplicate records, and anomalous spikes—spot-checking raw sample rows so collection artifacts wouldn't skew conclusions. "
            "From there, I structured clean SQLite tables and surfaced the highest-signal patterns visually so decisions could be backed by trustworthy numbers."
        )
        matched_project_name = "Automated Threat Intelligence Log Analyzer"

    # 5h. Behavioral Mistake / Failure / Setback / Lesson Learned
    elif any(
        k in q_low
        for k in (
            "mistake", "time you failed", "failure", "went wrong", "didn't work",
            "did not work", "didn’t work", "setback", "lesson learned", "tough lesson",
        )
    ):
        ans = (
            "On an early version of my multi-source data pipeline, I relied on brittle page-layout assumptions without strict schema assertions, which caused silent partial records when an upstream layout changed. "
            "Once I caught the discrepancy during a spot check, I owned the fix end-to-end: I added explicit Pydantic/SQLite validation gates that quarantined malformed rows loudly instead of writing bad data, "
            "and built deterministic fixture tests covering real upstream edge cases. "
            "It taught me that silent data corruption is far costlier than a loud failure, so I now design validation and observability in from day one."
        )
        matched_project_name = ""

    # 5i. Prioritization / Competing Deadlines / Ambiguity
    elif any(
        k in q_low
        for k in (
            "prioritize", "competing priorities", "multiple deadlines", "tight deadline",
            "ambiguous", "ambiguity", "unclear requirements", "shifting priorities",
        )
    ):
        ans = (
            "When juggling competing priorities or ambiguous requirements, I triage work by user/SLA impact, urgency, and dependency risk first. "
            "At Hyperice, managing RMA diagnostics and Dynamics 365 ticket queues under strict SLAs taught me to surface blockers early, "
            "time-box investigation of unknowns into quick validation checks, and align with stakeholders on what 'good enough to unblock' looks like before over-optimizing. "
            "Keeping work visible in small, verifiable milestones lets me adapt smoothly when priorities shift without dropping commitments."
        )
        matched_project_name = ""

    # 5j. Weakness / Area for Improvement / Constructive Feedback (kept distinct from Strengths!)
    elif any(
        k in q_low
        for k in (
            "weakness", "area for improvement", "areas for improvement",
            "working to improve", "constructive feedback", "critical feedback",
        )
    ):
        ans = (
            "Earlier on, I sometimes spent too long polishing edge-case architecture before putting a working v1 in front of users or teammates. "
            "To improve on that, I started time-boxing initial builds around the core happy path and must-have data invariants first, shipping a clean vertical slice early, "
            "and letting real feedback guide where deeper optimization actually pays off."
        )
        matched_project_name = ""

    # 5k. Collaboration / Stakeholder / Customer / Teamwork / Conflict / Communication prompts
    elif any(k in q_low for k in ("collaborat", "cross-functional", "stakeholder", "teamwork", "conflict", "disagree", "communicate", "communication", "customer", "client", "mentor", "feedback")):
        ans = (
            "In my roles at Hyperice and Best Buy Geek Squad, I regularly bridged technical root-cause diagnostics with clear, empathetic communication for non-technical users and cross-functional teammates. "
            "At Hyperice, I partner across service and operations workflows using Dynamics 365 CRM, SharePoint, and Power Automate to improve ticket routing and SLA tracking, "
            "translating day-to-day user pain points into streamlined automated workflows. I value crisp written documentation, constructive code reviews, and aligning technical trade-offs directly to user outcomes."
        )
        matched_project_name = "Hyperice"

    # 5l. Strengths / Career Goals / 5 Years / Ownership / Why Hire You prompts
    elif any(k in q_low for k in ("strength", "career goal", "5 years", "five years", "next step", "looking for in your next", "what are you looking for", "why should we hire", "unique", "stand out", "value")):
        ans = (
            f"My core strength is combining full-stack Python, SQL, and TypeScript engineering with a diagnostic, root-cause mindset honed through real-world hardware and operations systems work. "
            f"I take end-to-end ownership—from structuring clean data models and FastAPI backends to building intuitive interfaces and automated test suites—so solutions stay accurate and maintainable. "
            f"I'm excited to grow within {company}'s {job_title} team, contributing reliable execution right away while deepening my domain impact over the long term."
        )
        matched_project_name = ""

    # 5m. General open-ended technical challenge / project prompt -> compose directly from top-ranked project
    else:
        if is_short_input:
            matched_list = ", ".join(matched_resume_skills[:4] or ev["skills"][:4]) or "Python, TypeScript, React, FastAPI, SQL"
            pname = top_proj["short_name"] if top_proj else "full-stack systems"
            ans = f"{ev['title']} experienced in {matched_list} ({pname}, {ev['education']})"
        elif top_proj:
            ans = _compose_project_answer(
                top_proj=top_proj,
                entity_info=entity_info,
                company=company,
                job_title=job_title,
                second_proj=second_proj,
            )
        else:
            matched_list = ", ".join(matched_resume_skills[:4] or ev["skills"][:4]) or "Python, TypeScript, React, FastAPI, and SQL"
            ans = (
                f"Drawing on my background in {matched_list} and {ev['education']}, I approach engineering problems systematically—pairing clean architecture with automated testing and real-world diagnostics. "
                f"I'm ready to bring this disciplined, user-focused approach to the {job_title} role at {company}."
            )

    ans = _truncate_cleanly(sanitize_false_bachelor_claims(ans), max_length)

    return {
        "question": q_raw,
        "answer": ans,
        "category": "ai_generated",
        "confidence": "ai_draft",
        "source": "resume_synthesizer",
        "matched_project": matched_project_name,
    }


def _resolve_llm_credentials(ai_config: Optional[Dict[str, Any]] = None) -> Tuple[str, str, str]:
    """
    Resolves (provider, api_key, model) in priority order:
    1. Persisted DB AutopilotConfig (`ai_config`)
    2. Process environment variables
    3. `backend/.env` file
    Returns ("", "", "") if no live LLM provider is configured.
    """
    cfg = ai_config or {}
    cfg_provider = (cfg.get("ai_provider") or "").strip().lower()
    cfg_key = (cfg.get("qa_api_key") or "").strip()
    cfg_model = (cfg.get("qa_model") or "").strip()

    # Local Ollama needs no API key when explicitly selected
    if cfg_provider == "ollama":
        return ("ollama", "", cfg_model or os.environ.get("OLLAMA_MODEL") or "llama3.1")

    if cfg_provider in ("gemini", "openai", "anthropic") and cfg_key:
        default_models = {
            "gemini": "gemini-2.0-flash",
            "openai": "gpt-4o-mini",
            "anthropic": "claude-3-5-haiku-latest",
        }
        return (cfg_provider, cfg_key, cfg_model or default_models[cfg_provider])

    # Check environment variables
    env_vals: Dict[str, str] = {
        "GEMINI_API_KEY": os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "",
        "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY") or "",
        "ANTHROPIC_API_KEY": os.environ.get("ANTHROPIC_API_KEY") or "",
    }

    # Check backend/.env so adding a key doesn't require restarting the shell
    if not any(env_vals.values()):
        env_path = BASE_DIR / ".env"
        if env_path.exists():
            try:
                for ln in env_path.read_text(encoding="utf-8").splitlines():
                    ln = ln.strip()
                    if not ln or ln.startswith("#") or "=" not in ln:
                        continue
                    k, v = ln.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k in ("GEMINI_API_KEY", "GOOGLE_API_KEY") and v and not env_vals["GEMINI_API_KEY"]:
                        env_vals["GEMINI_API_KEY"] = v
                    elif k == "OPENAI_API_KEY" and v and not env_vals["OPENAI_API_KEY"]:
                        env_vals["OPENAI_API_KEY"] = v
                    elif k == "ANTHROPIC_API_KEY" and v and not env_vals["ANTHROPIC_API_KEY"]:
                        env_vals["ANTHROPIC_API_KEY"] = v
            except Exception:
                pass

    if env_vals["GEMINI_API_KEY"]:
        return ("gemini", env_vals["GEMINI_API_KEY"], cfg_model or "gemini-2.0-flash")
    if env_vals["OPENAI_API_KEY"]:
        return ("openai", env_vals["OPENAI_API_KEY"], cfg_model or "gpt-4o-mini")
    if env_vals["ANTHROPIC_API_KEY"]:
        return ("anthropic", env_vals["ANTHROPIC_API_KEY"], cfg_model or "claude-3-5-haiku-latest")

    return ("", "", "")


async def _call_llm_for_answers(
    fields_spec: List[Dict[str, Any]],
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    ai_config: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, str], str]:
    """
    Calls the configured LLM provider (Gemini, OpenAI, Anthropic, or local Ollama)
    to generate bespoke JSON answers grounded in the candidate's full resume.
    Returns (answers_by_id, provider_name).
    """
    provider, api_key, model = _resolve_llm_credentials(ai_config)
    if not provider or not fields_spec:
        return ({}, "")

    resume_excerpt = sanitize_false_bachelor_claims(
        (profile_data.get("master_resume_text") or profile_data.get("summary") or "")[:4500]
    )
    prompt = (
        "You are helping a real job applicant answer screening questions on a job application.\n"
        "Strict Rules:\n"
        "1. Stay 100% truthful to the candidate's resume below. Never invent employers, degrees, credentials, or experience.\n"
        "2. CRITICAL EDUCATION RULE: The candidate does NOT hold a Bachelor's degree. Their highest completed degree is an Associate's degree (Middlesex Community College), plus undergraduate credits/coursework toward a Bachelor's in Mathematics at University of Massachusetts Lowell. NEVER claim or imply they have a Bachelor's degree, BA, B.A., BS, B.S., or Mathematics degree.\n"
        "3. Answer EVERY sub-part of multi-part questions directly (e.g., if asked 'Android and/or iOS? Which platform and what did you build?', explicitly state Android only, note no iOS yet, and cite the SnoozeShield Android project with its real stack).\n"
        "4. Cite specific, concrete projects and roles from the resume that best match EACH individual question. Never repeat the same project or boilerplate phrasing across multiple questions.\n"
        "5. If `options` is provided, return ONE exact string copied verbatim from `options`.\n"
        "6. If `max_length` is provided, strictly stay under `max_length` characters.\n"
        "7. For open-ended textareas without a tight `max_length`, write 3–4 crisp, natural, first-person sentences.\n"
        "8. For NDA / non-compete / restrictive covenant questions, answer No.\n"
        "9. Return ONLY a valid JSON object mapping each field `id` to its string answer.\n\n"
        f"Target Role: {job_data.get('title')} at {job_data.get('company')}\n"
        f"Job Description: {(job_data.get('description') or '')[:1800]}\n"
        f"Candidate Resume:\n{resume_excerpt}\n\n"
        f"Fields to answer:\n{json.dumps(fields_spec, ensure_ascii=False)}"
    )

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            raw_text = ""
            if provider == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
                r = await client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
                    },
                )
                if r.status_code == 200:
                    raw_text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                else:
                    logger.warning(f"Gemini Q&A request failed ({r.status_code}): {r.text[:200]}")

            elif provider == "openai":
                r = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": model,
                        "response_format": {"type": "json_object"},
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.4,
                    },
                )
                if r.status_code == 200:
                    raw_text = r.json()["choices"][0]["message"]["content"]
                else:
                    logger.warning(f"OpenAI Q&A request failed ({r.status_code}): {r.text[:200]}")

            elif provider == "anthropic":
                r = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": model,
                        "max_tokens": 1500,
                        "temperature": 0.4,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                if r.status_code == 200:
                    blocks = r.json().get("content") or []
                    raw_text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
                else:
                    logger.warning(f"Anthropic Q&A request failed ({r.status_code}): {r.text[:200]}")

            elif provider == "ollama":
                ollama_url = os.environ.get("OLLAMA_URL") or "http://localhost:11434/api/chat"
                r = await client.post(
                    ollama_url,
                    json={
                        "model": model,
                        "format": "json",
                        "stream": False,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                if r.status_code == 200:
                    raw_text = (r.json().get("message") or {}).get("content", "")
                else:
                    logger.warning(f"Ollama Q&A request failed ({r.status_code}): {r.text[:200]}")

            if raw_text:
                cleaned_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.IGNORECASE)
                parsed = json.loads(cleaned_json)
                if isinstance(parsed, dict):
                    llm_answers = {
                        str(k): v.strip()
                        for k, v in parsed.items()
                        if isinstance(v, str) and v.strip()
                    }
                    return (llm_answers, provider)
    except Exception as e:
        logger.warning(f"LLM ({provider}) screening-answer generation failed, using local synthesizer: {e}")

    return ({}, "")


async def generate_answers_for_unanswered_fields(
    fields: List[Dict[str, Any]],
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]] = None,
    page_text: str = "",
    ai_config: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Batch-generates tailored, resume-grounded answers for unanswered screening questions.
    Uses Gemini / OpenAI / Anthropic / local Ollama if configured in DB Settings or .env,
    and seamlessly falls back to the entity-aware offline Resume Synthesizer.
    """
    if not fields:
        return []

    fields_spec = [
        {
            "id": f.get("id"),
            "question": f.get("label"),
            "field_type": f.get("field_type", "text"),
            "options": f.get("options"),
            "max_length": f.get("max_length"),
        }
        for f in fields
        if not any(p in (f.get("label") or "").lower() for p in _NEVER_FABRICATE_PATTERNS)
    ]

    llm_answers, llm_provider = await _call_llm_for_answers(
        fields_spec=fields_spec,
        job_data=job_data,
        profile_data=profile_data,
        ai_config=ai_config,
    )

    out: List[Dict[str, Any]] = []
    used_long_answers: Set[str] = set()
    used_projects: Set[str] = set()

    for fld in fields:
        fid = str(fld.get("id") or "")
        lbl = fld.get("label") or ""
        opts = fld.get("options")
        ftype = fld.get("field_type") or "text"
        req = bool(fld.get("required", True))
        max_len = fld.get("max_length")

        if fid in llm_answers and not any(p in lbl.lower() for p in _NEVER_FABRICATE_PATTERNS):
            ans_str = llm_answers[fid]
            if opts:
                matched = _match_option(opts, [ans_str])
                if matched:
                    ans_str = matched
            else:
                ans_str = _truncate_cleanly(sanitize_false_bachelor_claims(ans_str), max_len)
            out.append({
                "id": fid,
                "label": lbl,
                "answer": ans_str,
                "confidence": "ai_draft",
                "category": "ai_generated",
                "source": f"llm:{llm_provider}",
            })
            continue

        gen = generate_tailored_answer_for_question(
            question_text=lbl,
            job_data=job_data,
            profile_data=profile_data,
            candidate_skills=candidate_skills,
            options=opts,
            field_type=ftype,
            required=req,
            max_length=max_len,
            exclude_projects=used_projects,
        )
        ans_text = (gen.get("answer") or "").strip()
        if gen.get("matched_project"):
            used_projects.add(gen["matched_project"])

        # Never paste the exact same long paragraph into multiple distinct essay/textarea questions!
        if ftype == "textarea" and len(ans_text) > 90:
            norm_key = " ".join(ans_text.lower().split())[:160]
            if norm_key in used_long_answers:
                out.append({
                    "id": fid,
                    "label": lbl,
                    "answer": "",
                    "confidence": "manual_needed",
                    "category": "custom",
                    "source": "skipped_duplicate",
                })
                continue
            used_long_answers.add(norm_key)

        out.append({
            "id": fid,
            "label": lbl,
            "answer": ans_text,
            "confidence": gen.get("confidence", "manual_needed"),
            "category": gen.get("category", "ai_generated"),
            "source": gen.get("source", "resume_synthesizer"),
        })

    return out
