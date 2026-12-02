import json
import logging
import os
import re
from typing import Any, Dict, List, Optional
import httpx
from .packet_exporter import BASE_DIR
from .profile_helpers import _extract_current_company, _match_option
from .engine import answer_single_question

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
}


def _extract_resume_evidence(
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]] = None,
) -> Dict[str, Any]:
    """Parses master_resume_text into structured projects, roles, skills, and education."""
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

    projects: List[Dict[str, str]] = []
    roles: List[Dict[str, str]] = []
    education_lines: List[str] = []
    cert_lines: List[str] = []

    if resume:
        section = ""
        cur_item: Optional[Dict[str, Any]] = None

        def _flush():
            nonlocal cur_item
            if not cur_item:
                return
            body = " ".join(cur_item["lines"]).strip()
            entry = {
                "title": cur_item["title"],
                "body": body,
                "first_sentence": (cur_item["lines"][0] if cur_item["lines"] else "").strip(),
                "search_text": f"{cur_item['title']} {body}".lower(),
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
                # Project header lines usually contain em-dash or parenthesized stack and are shorter than bullets
                if ("—" in ln or " – " in ln or ("(" in ln and ")" in ln and len(ln) < 150)) and not ln.endswith("."):
                    _flush()
                    cur_item = {"kind": "project", "title": ln, "lines": []}
                elif cur_item:
                    cur_item["lines"].append(ln)
            elif section == "experience":
                if "|" in ln and len(ln) < 110 and not ln.endswith("."):
                    if cur_item and not cur_item["lines"]:
                        # Second header line (Role | Dates)
                        cur_item["title"] = f"{cur_item['title']} ({ln})"
                    else:
                        _flush()
                        cur_item = {"kind": "role", "title": ln, "lines": []}
                elif cur_item:
                    cur_item["lines"].append(ln)
            elif section == "education":
                education_lines.append(ln)
            elif section == "certs":
                cert_lines.append(ln)
        _flush()

    corpus_lower = f"{resume}\n{summary}\n{' '.join(skill_names)}".lower()
    return {
        "title": title,
        "summary": summary,
        "current_company": current_company,
        "skills": skill_names,
        "projects": projects,
        "roles": roles,
        "education": "; ".join(education_lines[:2]) or "BA in Mathematics from University of Massachusetts Lowell",
        "certifications": "; ".join(cert_lines[:2]),
        "corpus_lower": corpus_lower,
    }


def _tokenize_meaningful(text: str) -> set:
    words = re.findall(r"[a-z0-9+#./-]+", (text or "").lower())
    return {w for w in words if len(w) >= 2 and w not in _STOPWORDS}


def generate_tailored_answer_for_question(
    question_text: str,
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]] = None,
    options: Optional[List[str]] = None,
    field_type: str = "text",
    required: bool = True,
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

    # 2. First check deterministic Q&A engine (if it already knows a high-confidence answer, use it!)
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
        and base.get("category") not in ("technical_open_ended", "custom")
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

    # Check keyword overlap between question and candidate's actual resume/skills
    q_tokens = _tokenize_meaningful(q_raw)
    matched_resume_skills = [
        sk for sk in ev["skills"]
        if sk and len(sk) >= 2 and re.search(r"(?<![a-z0-9])" + re.escape(sk.lower()) + r"(?![a-z0-9])", q_low)
    ]
    # Domain synonym bridges
    domain_matches = []
    for kw in (
        "ai", "llm", "llms", "agent", "agents", "agentic", "prompt", "automation", "automate",
        "full-stack", "fullstack", "full stack", "backend", "frontend", "web", "api", "apis",
        "rest", "python", "typescript", "javascript", "react", "fastapi", "sql", "sqlite",
        "postgres", "postgresql", "playwright", "pytest", "testing", "qa", "debugging",
        "diagnostics", "hardware", "networking", "vpn", "security", "cybersecurity",
        "linux", "windows", "active directory", "microsoft 365", "dynamics", "sharepoint",
        "power automate", "git", "github", "pandas", "numpy", "data", "math", "mathematics",
        "quantitative", "chrome extension", "browser", "kotlin", "android", "ml", "machine learning",
        "product", "software", "engineering", "agile", "scrum", "ci/cd", "telemetry", "monitoring",
    ):
        if re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", q_low):
            if kw in corpus or kw in ("ai", "llm", "llms", "agent", "agents", "agentic", "prompt", "full-stack", "fullstack", "full stack", "backend", "frontend", "web", "apis", "testing", "qa", "debugging", "security", "data", "math", "product", "software", "engineering", "agile", "scrum", "ci/cd", "ml", "machine learning"):
                domain_matches.append(kw)

    has_resume_match = bool(matched_resume_skills or domain_matches)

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
                # Specific unfamiliar requirement -> honest "No"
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
            # Fallback to neutral / positive option if available
            fallback_opt = _match_option(options, ["other", "intermediate", "yes", "bachelor", "united states"])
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

    # 5. Open-ended textarea OR custom text screening question -> synthesize tailored answer from Justin's REAL resume!
    scored_projects = []
    job_tokens = _tokenize_meaningful(f"{job_title} {job_desc}")
    for proj in ev["projects"]:
        ptoks = _tokenize_meaningful(proj["search_text"])
        score = len(ptoks & q_tokens) * 3 + len(ptoks & job_tokens)
        scored_projects.append((score, proj))
    scored_projects.sort(key=lambda x: x[0], reverse=True)
    top_proj = scored_projects[0][1] if scored_projects else None
    second_proj = scored_projects[1][1] if len(scored_projects) > 1 else None

    scored_roles = []
    for rl in ev["roles"]:
        rtoks = _tokenize_meaningful(rl["search_text"])
        score = len(rtoks & q_tokens) * 3 + len(rtoks & job_tokens)
        scored_roles.append((score, rl))
    scored_roles.sort(key=lambda x: x[0], reverse=True)
    top_role = scored_roles[0][1] if scored_roles else None  # noqa: F841

    # Helper to cleanly strip parenthesized stack from project title for prose
    def _short_proj_name(proj_dict: Optional[Dict[str, str]]) -> str:
        if not proj_dict:
            return "my full-stack automation platform"
        return proj_dict["title"].split("—")[0].split("(")[0].strip()

    proj1_name = _short_proj_name(top_proj)
    proj1_detail = ((top_proj or {}).get("first_sentence") or "architected a production-grade Python/FastAPI and React/TypeScript platform").rstrip(".")
    proj2_name = _short_proj_name(second_proj)
    proj2_detail = ((second_proj or {}).get("first_sentence") or "").rstrip(".")

    is_short_input = (ftype != "textarea") and len(q_raw) < 70 and not any(w in q_low for w in ("describe", "explain", "tell us", "why", "how have", "what excites", "what interests", "share"))

    # 5a. Scenario-Specific Engineering & AI-Product Prompts (evaluated BEFORE generic AI/software buckets!)

    # Scenario 1: Low feature adoption / PM wants more features / Leadership wants mandates
    if (
        any(k in q_low for k in ("adoption", "mandate", "mandates", "low usage", "aren't using", "not using"))
        and any(k in q_low for k in ("feature", "product", "leadership", "manager", "users", "genai", "ai"))
    ):
        ans = (
            "I would push back on both shipping more features and issuing top-down mandates until we diagnose why 80% of users are staying away. "
            "First, I'd pair usage telemetry (drop-off points, latency, error/fallback rates, and repeat usage) with quick 15-minute interviews across both the 20% power users and non-adopters to isolate the real friction—whether it's workflow disruption, output trust/accuracy, discoverability, or slow response times. "
            "Adding features onto a workflow people don't trust only increases bloat, while mandates create shadow workarounds and resentment. "
            "Instead, I'd align the PM and leadership around a focused 1–2 week experiment fixing the #1 friction point (for example, embedding the AI directly into users' existing workflow with transparent citations/undo controls) and measure whether organic repeat usage climbs before expanding scope."
        )
    # Scenario 2: Production bug + risky AI refactor + tight demo/deadline ("Ship it?")
    elif (
        any(k in q_low for k in ("production bug", "prod bug", "refactor", "ship it", "hotfix"))
        and any(k in q_low for k in ("demo", "hours", "deadline", "client", "refactor", "production", "ship"))
    ):
        ans = (
            "No—I would not ship an unvetted 200-line AI-suggested refactor two hours before a critical client demo. "
            "Large refactors under time pressure introduce unpredictable regressions across unrelated paths, and an AI agent optimizing for cleanliness often misses subtle production invariants. "
            "Instead, I'd reproduce the bug deterministically, isolate the smallest surgical fix (or a safe feature-flag/graceful fallback) that resolves the failure mode without expanding blast radius, verify it with a targeted regression test against the exact demo flow, and confirm clean rollback readiness. "
            "Once the demo succeeds, I'd evaluate the 200-line refactor properly in a separate PR with thorough code review, edge-case tests, and staging verification."
        )
    # Scenario 3: Reviewing a large AI-generated PR that passes existing unit tests (logic drift / lazy patterns)
    elif (
        any(k in q_low for k in ("pull request", "reviewing this code", "code review", "logic drift", "lazy pattern", "passes all existing unit tests", "500-line"))
    ):
        ans = (
            "Passing existing unit tests is only a baseline—unit tests can miss new edge cases, or worse, an AI agent can satisfy them with brittle workarounds. "
            "I review large AI PRs top-down: first checking the architectural diff and invariants (data contracts, state transitions, error boundaries, and security/auth checks) before reading line-by-line. "
            "I specifically hunt for common AI failure modes: silent exception swallowing, overly broad try/except blocks, duplicated logic instead of reusing existing helpers, hallucinated defaults, N+1 queries, race conditions, and tests that mock away the real behavior. "
            "Finally, I run targeted adversarial edge-case inputs locally (empty/malformed payloads, retries, concurrency), verify diffs don't silently alter unrelated contracts, and ask for the PR to be split into smaller, cohesive commits if it mixes refactoring with behavior changes."
        )
    # Scenario 4: Fixing an AI agent's repeated mistakes / mental model / harness engineering
    elif (
        any(k in q_low for k in ("same mistake", "repeatedly making", "mental model", "future iterations", "agent's mental model", "prevent the agent"))
    ):
        ans = (
            "When an AI agent repeats the same mistake, fixing the output manually only treats the symptom—you have to fix the context and feedback loop shaping the agent's decisions. "
            "First, I inspect the trajectory to find the root cause: missing repo conventions, ambiguous specs, stale examples in context, or lack of deterministic verification. "
            "Then I encode the invariant where the agent reliably reads it (persistent project rules like AGENTS.md, concise few-shot counter-examples showing the anti-pattern vs. preferred pattern, and structured schemas), and pair it with an automated guardrail—a linter rule, type check, or regression test—so the agent gets immediate, unambiguous failure feedback if it tries the bad pattern again. "
            "Finally, I add that failure case to a lightweight eval suite so future prompt or model updates don't silently regress."
        )
    # Scenario 5: Technically challenging project + creative solutions + engineering tradeoffs
    elif (
        any(k in q_low for k in ("challenging project", "technical challenge", "creative solution", "tradeoff", "trade-off", "tradeoffs", "most complex"))
    ):
        ans = (
            f"One of my most technically challenging projects was building {proj1_name}, where I {proj1_detail[0].lower() + proj1_detail[1:] if proj1_detail else 'engineered an end-to-end full-stack platform'}. "
            "A major technical hurdle in my JobPulse automation platform was reliably interacting with heterogeneous, dynamically hydrated web forms (nested Shadow DOM web components, cross-origin iframes, React controlled inputs, and async loading overlays) without triggering bot-detection or interfering with native browser security checks. "
            "Rather than relying on brittle headless scrapers, I built a Manifest V3 Chrome Extension paired with a local FastAPI backend and deep Shadow DOM traversal, using native editing events and state-signature tracking so frameworks stayed in sync. "
            "The key tradeoff was choosing a local-first architecture (127.0.0.1 loopback + SQLite WAL + human-in-the-loop review) over a cloud-hosted headless service: that traded away remote background execution, but delivered zero credential leakage, native browser compatibility, and deterministic 35-test Pytest/Playwright reliability."
        )
    # 5b. General AI / LLM / Agent / Automation / Product Engineering background prompts
    elif any(k in q_low for k in ("ai", "llm", "agent", "prompt", "automation", "automate", "generative", "machine learning", "ml", "ai product")):
        ans = (
            f"I build end-to-end AI-assisted products and workflow automation using Python, FastAPI, React, TypeScript, and SQLite. "
            f"Most recently, I created JobPulse—an autonomous job-search copilot and Manifest V3 Chrome Extension with multi-board scraping, "
            f"ATS fit-scoring, prompt-injection/bot-trap detection, automated Playwright/Pytest verification, and tailored document generation—"
            f"and Nexus Master OS, which includes an AI token-usage telemetry pipeline for local LLM logs alongside real-time host monitoring. "
            f"At Hyperice, I also model IT workflow automation with Microsoft Dynamics 365 CRM and Power Automate, which gives me practical "
            f"instincts for shipping reliable, user-facing AI tools for {company}'s {job_title} team."
        )
    # 5c. Debugging / Challenge / Difficult Problem / Failure / Architecture prompts
    elif any(k in q_low for k in ("challenge", "challenging", "difficult", "problem", "bug", "debug", "failure", "mistake", "obstacle", "complex", "architected", "built")):
        ans = (
            f"One of the most complex technical challenges I solved was building {proj1_name}, where I {proj1_detail[0].lower() + proj1_detail[1:] if proj1_detail else 'engineered an end-to-end system'}. "
            f"To keep the architecture reliable under real-world edge cases, I paired strict input/boundary validation with automated Pytest and Playwright integration tests "
            f"so regressions were caught immediately before release. Breaking ambiguous failures down systematically—from root-cause diagnostics through clean, testable fixes—"
            f"is the same engineering rigor I would bring to the {job_title} role at {company}."
        )
    # 5c. Collaboration / Stakeholder / Customer / Teamwork / Communication prompts
    elif any(k in q_low for k in ("collaborat", "cross-functional", "stakeholder", "teamwork", "conflict", "communicate", "communication", "customer", "client", "mentor", "feedback")):
        ans = (
            f"In my roles at Hyperice and Best Buy Geek Squad, I regularly bridged technical root-cause diagnostics with clear, empathetic communication for non-technical users and cross-functional teammates. "
            f"At Hyperice, I partner across service and operations workflows using Dynamics 365 CRM, SharePoint, and Power Automate to improve ticket routing and SLA tracking, "
            f"translating day-to-day user pain points into streamlined automated workflows. I value crisp written documentation, constructive code reviews, and aligning technical trade-offs directly to user outcomes."
        )
    # 5d. Data / Quantitative / Math / Analytics / SQL / Financial / Actuarial-adjacent prompts
    elif any(k in q_low for k in ("data", "analytic", "quant", "math", "statistic", "sql", "pipeline", "etl", "model", "metric", "report", "dashboard", "insurance", "risk", "healthcare")):
        ans = (
            f"With a BA in Mathematics from UMass Lowell and hands-on Python/SQL engineering experience, I love turning messy real-world data into dependable software and actionable insights. "
            f"I built an Algorithmic Trading Bot in Python, Pandas, and SQLite executing quantitative momentum (EMA/RSI/RVOL) strategies with live telemetry, as well as a Threat Intelligence Log Analyzer "
            f"that parses 86,000+ security log lines via regex and enriches them in SQLite with interactive visualizations. That blend of mathematical rigor and full-stack software delivery fits the analytical precision needed for {job_title} at {company}."
        )
    # 5e. Security / IT / Infrastructure / Systems / Reliability prompts
    elif any(k in q_low for k in ("security", "cyber", "network", "infrastructure", "systems", "endpoint", "cloud", "devops", "reliab", "monitor", "observability")):
        ans = (
            f"I hold the Google Cybersecurity Professional Certificate and combine hands-on IT/endpoint security experience (Active Directory, Microsoft 365, VPNs, OS patching, and network diagnostics) "
            f"with systems-level software engineering. In Nexus Master OS, I enforced a strict 127.0.0.1 loopback boundary with real-time psutil CPU/RAM/socket telemetry, and I built an Automated Threat Intelligence Log Analyzer "
            f"processing 86,000+ auth.log lines to flag brute-force activity and enrich attacker IPs. Security-first design and observable, testable systems are central to how I build."
        )
    # 5f. Strengths / Weaknesses / Goals / Career / Growth / Leadership / Ownership prompts
    elif any(k in q_low for k in ("strength", "weakness", "career goal", "5 years", "five years", "next step", "looking for in your next", "what are you looking for", "why should we hire", "unique", "stand out", "value")):
        ans = (
            f"My core strength is combining full-stack Python/TypeScript product engineering with a diagnostic, root-cause mindset honed through real-world hardware and IT systems work. "
            f"I take end-to-end ownership—from architecting FastAPI/SQLite backends and React interfaces to writing automated Playwright/Pytest suites—so features ship cleanly and stay maintainable. "
            f"I'm excited to grow within {company}'s {job_title} team, contributing immediately to production AI and software workflows while deepening my impact on scalable product architecture."
        )
    # 5g. Generic open-ended or custom short prompt -> ground directly in top matched resume project + skills
    else:
        matched_list = ", ".join(matched_resume_skills[:4] or [s for s in ev["skills"][:4]]) or "Python, TypeScript, React, FastAPI, and SQL"
        if is_short_input:
            ans = f"{ev['title']} experienced in {matched_list} ({proj1_name}, {ev['education']})"
        else:
            extra_proj = f" I also built {proj2_name} ({proj2_detail[:150].rstrip('.')})." if (second_proj and proj2_detail) else ""
            ans = (
                f"Drawing on my background in {matched_list} and {ev['education']}, I approach this hands-on through production projects and real-world diagnostics. "
                f"For example, in {proj1_name}, I {proj1_detail[0].lower() + proj1_detail[1:] if proj1_detail else 'built an end-to-end software solution'}.{extra_proj} "
                f"Combined with my operational workflow automation experience at Hyperice, I'm ready to apply this same disciplined, user-focused engineering to the {job_title} role at {company}."
            )

    return {
        "question": q_raw,
        "answer": ans,
        "category": "ai_generated",
        "confidence": "ai_draft",
        "source": "resume_synthesizer",
    }


async def generate_answers_for_unanswered_fields(
    fields: List[Dict[str, Any]],
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]] = None,
    page_text: str = "",
) -> List[Dict[str, Any]]:
    """
    Batch-generates tailored, resume-grounded answers for unanswered screening questions.
    Uses Gemini / OpenAI if an API key is configured in the environment, and seamlessly
    falls back to the local Resume-Grounded Synthesizer so it works 100% reliably offline.
    """
    if not fields:
        return []

    llm_answers: Dict[str, str] = {}
    gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    openai_key = os.environ.get("OPENAI_API_KEY")
    # Also check backend/.env so adding a key doesn't require restarting the shell
    if not (gemini_key or openai_key):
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
                    if k in ("GEMINI_API_KEY", "GOOGLE_API_KEY") and v and not gemini_key:
                        gemini_key = v
                    elif k == "OPENAI_API_KEY" and v and not openai_key:
                        openai_key = v
            except Exception:
                pass

    if gemini_key or openai_key:
        resume_excerpt = (profile_data.get("master_resume_text") or profile_data.get("summary") or "")[:3500]
        fields_spec = [
            {
                "id": f.get("id"),
                "question": f.get("label"),
                "field_type": f.get("field_type", "text"),
                "options": f.get("options"),
            }
            for f in fields
            if not any(p in (f.get("label") or "").lower() for p in _NEVER_FABRICATE_PATTERNS)
        ]
        if fields_spec:
            prompt = (
                "You are helping a real job applicant answer remaining screening questions on a job application.\n"
                "Rules:\n"
                "- Stay 100% truthful to the candidate's resume below. Never invent credentials, degrees, or employers.\n"
                "- If `options` is provided, return ONE exact string copied verbatim from `options`.\n"
                "- For open-ended textareas, write 3-4 crisp, natural, first-person sentences citing concrete projects/experience from the resume.\n"
                "- For NDA / non-compete / restrictive covenant questions, answer No.\n"
                "- Return ONLY a valid JSON object mapping each field `id` to its string answer.\n\n"
                f"Target Role: {job_data.get('title')} at {job_data.get('company')}\n"
                f"Job Description: {(job_data.get('description') or '')[:1500]}\n"
                f"Candidate Resume:\n{resume_excerpt}\n\n"
                f"Fields to answer:\n{json.dumps(fields_spec, ensure_ascii=False)}"
            )
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    raw_text = ""
                    if gemini_key:
                        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}"
                        r = await client.post(
                            url,
                            json={
                                "contents": [{"parts": [{"text": prompt}]}],
                                "generationConfig": {"responseMimeType": "application/json"},
                            },
                        )
                        if r.status_code == 200:
                            raw_text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    elif openai_key:
                        r = await client.post(
                            "https://api.openai.com/v1/chat/completions",
                            headers={"Authorization": f"Bearer {openai_key}"},
                            json={
                                "model": "gpt-4o-mini",
                                "response_format": {"type": "json_object"},
                                "messages": [{"role": "user", "content": prompt}],
                                "temperature": 0.4,
                            },
                        )
                        if r.status_code == 200:
                            raw_text = r.json()["choices"][0]["message"]["content"]

                    if raw_text:
                        cleaned_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.IGNORECASE)
                        parsed = json.loads(cleaned_json)
                        if isinstance(parsed, dict):
                            for k, v in parsed.items():
                                if isinstance(v, str) and v.strip():
                                    llm_answers[str(k)] = v.strip()
            except Exception as e:
                logger.warning(f"LLM screening-answer generation failed, using local synthesizer: {e}")

    out: List[Dict[str, Any]] = []
    used_long_answers: set = set()
    for fld in fields:
        fid = str(fld.get("id") or "")
        lbl = fld.get("label") or ""
        opts = fld.get("options")
        ftype = fld.get("field_type") or "text"
        req = bool(fld.get("required", True))

        if fid in llm_answers and not any(p in lbl.lower() for p in _NEVER_FABRICATE_PATTERNS):
            ans_str = llm_answers[fid]
            if opts:
                matched = _match_option(opts, [ans_str])
                if matched:
                    ans_str = matched
            out.append({
                "id": fid,
                "label": lbl,
                "answer": ans_str,
                "confidence": "ai_draft",
                "category": "ai_generated",
                "source": "llm",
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
        )
        ans_text = (gen.get("answer") or "").strip()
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
