"""
SWE Framing & 'Airtight Builds' Proof Generator for High-Signal Mode.

Leads applications and outreach with production-style code, APIs, data pipelines,
tests, and measurable outcomes from the candidate's featured PortfolioProjects
instead of generic IT/support framing.
"""
import re
from typing import Any, Dict, List, Optional


STARTER_BUILDS: List[Dict[str, Any]] = [
    {
        "name": "JobPulse",
        "tagline": "Local-First Autonomous Job Pipeline, Multi-Board Aggregator & ATS Copilot",
        "problem_statement": "Eliminates repetitive job-search friction and low-signal applying by unifying 15+ ATS/job boards, deterministic ATS fit scoring, bot-trap detection, and Playwright autofill in a privacy-first local stack.",
        "architecture_summary": "FastAPI async REST backend with SQLite WAL concurrency, orthogonal IC/Manager role classifier, concurrent httpx scrapers, Playwright browser copilot, and React + TypeScript + Tailwind SPA.",
        "tech_stack": ["Python", "FastAPI", "SQLite", "SQLAlchemy", "React", "TypeScript", "Playwright", "REST API", "Pytest"],
        "github_url": "https://github.com/jjk564/JobPulse",
        "live_url": "",
        "test_proof": "Automated pytest unit/API suite + frontend theme-token lint & TypeScript build verification",
        "measurable_outcomes": "Aggregates 15+ career portals concurrently, scores roles deterministically, and cuts manual application prep time by 70%+.",
        "is_featured": True,
        "display_order": 1,
    },
    {
        "name": "Alpaca Trading Bot",
        "tagline": "Automated Equities & Signal Execution Pipeline via Alpaca API",
        "problem_statement": "Automates repeatable market data ingestion, strategy evaluation, and risk-guarded order execution without manual chart-watching.",
        "architecture_summary": "Modular Python data pipeline using alpaca-py and pandas with strict .env secret isolation, structured logging, risk controls, and automated scheduled workflows.",
        "tech_stack": ["Python", "pandas", "alpaca-py", "REST API", "Automation", "Data Pipelines", "GitHub Actions"],
        "github_url": "https://github.com/jjk564/alpaca-trading-bot",
        "live_url": "",
        "test_proof": "Paper-trading verification, environment guardrails, and deterministic backtest checks",
        "measurable_outcomes": "Fully automated end-to-end signal evaluation and order execution with zero hardcoded credentials.",
        "is_featured": True,
        "display_order": 2,
    },
    {
        "name": "Nexus Master OS",
        "tagline": "Unified Personal Operations & Automation Command Center",
        "problem_statement": "Consolidates fragmented personal/engineering workflows, automation scripts, and operational telemetry into a single extensible system.",
        "architecture_summary": "Componentized workflow architecture combining API integrations, local data persistence, and task automation scripts.",
        "tech_stack": ["Python", "SQL", "TypeScript", "API Integration", "Automation", "Systems Design"],
        "github_url": "https://github.com/jjk564",
        "live_url": "",
        "test_proof": "Modular component checks and reproducible local setup",
        "measurable_outcomes": "Centralizes daily operational workflows and reduces context-switching across tools.",
        "is_featured": True,
        "display_order": 3,
    },
]


def rank_projects_for_job(
    projects: List[Dict[str, Any]],
    job_title: str,
    job_description: str,
    max_projects: int = 3,
) -> List[Dict[str, Any]]:
    """Scores and ranks featured PortfolioProjects by relevance to a job posting."""
    if not projects:
        return []

    haystack = f"{job_title or ''} {job_description or ''}".lower()
    scored = []
    for proj in projects:
        if not proj.get("is_featured", True):
            continue
        score = 0
        stack = proj.get("tech_stack") or []
        matched_terms = []
        for tech in stack:
            t_norm = str(tech).strip().lower()
            if not t_norm:
                continue
            if re.search(rf"\b{re.escape(t_norm)}\b", haystack):
                score += 10
                matched_terms.append(tech)
            elif len(t_norm) > 3 and t_norm in haystack:
                score += 6
                matched_terms.append(tech)

        # Bonus for runnable proof / tests / outcomes
        if proj.get("github_url"):
            score += 3
        if proj.get("live_url"):
            score += 4
        if proj.get("test_proof"):
            score += 3
        if proj.get("measurable_outcomes"):
            score += 2

        scored.append((score, -(proj.get("display_order") or 0), proj, matched_terms))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    result = []
    for score, _, proj, matched_terms in scored[:max_projects]:
        copy = dict(proj)
        copy["_match_score"] = score
        copy["_matched_terms"] = matched_terms
        result.append(copy)
    return result


def generate_swe_framed_resume(
    profile: Dict[str, Any],
    skills: List[Dict[str, Any]],
    top_projects: List[Dict[str, Any]],
    job: Dict[str, Any],
    matched_skills: List[str],
) -> str:
    """
    Generates an SWE-first tailored resume brief leading with production code,
    APIs, data pipelines, tests, and Airtight Builds proof.
    """
    name = profile.get("full_name") or "Candidate"
    email = profile.get("email") or ""
    location = profile.get("location") or "Remote"
    github = profile.get("github_url") or ""
    linkedin = profile.get("linkedin_url") or ""
    job_title = job.get("title") or "Software Engineer"
    company = job.get("company") or "Target Company"
    tier = job.get("target_tier") or "tier_1_swe"

    skill_names = matched_skills or [s.get("name", "") for s in skills[:8] if s.get("name")]
    core_stack = ", ".join(skill_names[:8]) if skill_names else "Python, SQL, REST APIs, FastAPI, React, TypeScript, Automation"

    headline = (
        "Software & Automation Engineer | Python, SQL, REST APIs & Production Systems"
        if tier == "tier_1_swe"
        else "Hybrid Software & Systems Engineer | Python, APIs, Automation & Hardware-Software Diagnostics"
    )

    contact_parts = [p for p in [location, email, github, linkedin] if p]
    contact_line = " | ".join(contact_parts)

    project_sections = []
    for proj in top_projects[:3]:
        links = " | ".join(
            part
            for part in [
                f"[GitHub]({proj['github_url']})" if proj.get("github_url") else "",
                f"[Live Proof]({proj['live_url']})" if proj.get("live_url") else "",
            ]
            if part
        )
        stack_str = ", ".join(proj.get("tech_stack") or [])
        lines = [f"### {proj['name']} — {proj.get('tagline') or 'Production Engineering Build'}"]
        if links:
            lines.append(f"**Proof**: {links}")
        if stack_str:
            lines.append(f"**Stack**: `{stack_str}`")
        if proj.get("problem_statement"):
            lines.append(f"- **Problem**: {proj['problem_statement']}")
        if proj.get("architecture_summary"):
            lines.append(f"- **Architecture**: {proj['architecture_summary']}")
        if proj.get("test_proof"):
            lines.append(f"- **Verification & Quality**: {proj['test_proof']}")
        if proj.get("measurable_outcomes"):
            lines.append(f"- **Outcome**: {proj['measurable_outcomes']}")
        project_sections.append("\n".join(lines))

    projects_md = (
        "\n\n".join(project_sections)
        if project_sections
        else "_Add 2-3 Airtight Builds in the High-Signal tab to automatically inject architecture and runnable proof here._"
    )

    bridge_note = (
        "- **Systems Reliability & Diagnostics Edge**: Hands-on production hardware/device diagnostics and root-cause troubleshooting translated directly into resilient API error handling, observability, and automated testing."
        if tier == "tier_2_hybrid"
        else "- **Production Engineering Mindset**: Focuses on clean service boundaries, async I/O, automated pytest verification, and measurable operational impact."
    )

    return f"""# {name}
**{headline}**  
{contact_line}

---

## Targeted Engineering Summary — {job_title} at {company}
Builder-first engineer focused on **{core_stack}**, shipping end-to-end backend services, data pipelines, and automation systems with verifiable GitHub proof and automated tests.
{bridge_note}

## Featured Engineering Builds (Airtight Proof)
{projects_md}

## Priority Keywords Matched for {company}
{", ".join(f"`{s}`" for s in skill_names[:12]) if skill_names else "`Python`, `SQL`, `API`, `Automation`"}
"""


def generate_proof_cover_letter(
    profile: Dict[str, Any],
    top_projects: List[Dict[str, Any]],
    job: Dict[str, Any],
    matched_skills: List[str],
) -> str:
    """Generates a concise, proof-first cover letter citing real builds instead of fluff."""
    name = profile.get("full_name") or "Candidate"
    email = profile.get("email") or ""
    github = profile.get("github_url") or ""
    job_title = job.get("title") or "Software Engineer"
    company = job.get("company") or "the team"
    skills_str = ", ".join(matched_skills[:5]) if matched_skills else "Python, SQL, APIs, and automation"

    lead_proj = top_projects[0] if top_projects else None
    second_proj = top_projects[1] if len(top_projects) > 1 else None

    proof_bullets = []
    if lead_proj:
        link_str = f" ({lead_proj['github_url']})" if lead_proj.get("github_url") else ""
        proof_bullets.append(
            f"- **{lead_proj['name']}**{link_str}: {lead_proj.get('architecture_summary') or lead_proj.get('tagline')} "
            f"{lead_proj.get('measurable_outcomes') or ''}".strip()
        )
    if second_proj:
        link_str = f" ({second_proj['github_url']})" if second_proj.get("github_url") else ""
        proof_bullets.append(
            f"- **{second_proj['name']}**{link_str}: {second_proj.get('architecture_summary') or second_proj.get('tagline')} "
            f"{second_proj.get('measurable_outcomes') or ''}".strip()
        )
    if not proof_bullets:
        proof_bullets.append(
            f"- Built end-to-end software and automation systems using **{skills_str}** with clean architecture and automated tests."
        )

    proof_block = "\n".join(proof_bullets)

    return f"""Hi {company} Engineering & Hiring Team,

I just applied for the **{job_title}** role at **{company}** because my hands-on engineering work in **{skills_str}** aligns directly with what your team is building.

Rather than just listing tools, here is concrete proof of how I build and ship:
{proof_block}

My background also combines deep technical troubleshooting and hardware/systems diagnostics with modern software engineering—which means I debug fast, design for edge cases, and take full ownership from local prototype to tested system.

I would welcome a brief conversation about how I can contribute to {company}'s roadmap.

Best regards,  
**{name}**  
{email}{f' | {github}' if github else ''}
"""


def generate_outreach_draft(
    profile: Dict[str, Any],
    top_project: Optional[Dict[str, Any]],
    job: Dict[str, Any],
    contact_role: str = "engineer",
    contact_name: str = "",
) -> str:
    """Generates a concise, high-signal warm outreach DM/email tailored to contact_role."""
    sender = profile.get("full_name") or "Candidate"
    github = profile.get("github_url") or ""
    company = job.get("company") or "your team"
    job_title = job.get("title") or "Software Engineer"
    matched = job.get("matched_skills") or []
    skills_str = ", ".join(matched[:3]) if matched else "Python, SQL, and APIs"
    greeting = f"Hi {contact_name}," if contact_name and contact_name.strip() else "Hi there,"

    proj_blurb = ""
    if top_project:
        url = top_project.get("live_url") or top_project.get("github_url") or github
        proj_blurb = f"I recently built {top_project['name']} ({top_project.get('tagline') or 'production Python/API system'})"
        if url:
            proj_blurb += f" — {url}"
    elif github:
        proj_blurb = f"You can see my recent engineering builds at {github}"

    role_norm = (contact_role or "engineer").lower()

    if role_norm == "recruiter":
        return (
            f"{greeting} I just applied for the {job_title} opening at {company}. "
            f"My focus is {skills_str}, and {proj_blurb or 'I have deployed Python/API projects with automated tests'}. "
            f"Would love to connect if you're supporting this search—happy to share a quick 2-line fit summary. — {sender}"
        )

    if role_norm == "hiring_manager":
        return (
            f"{greeting}\n\n"
            f"I saw your team just opened the {job_title} role at {company} and applied directly. "
            f"My recent work centers on {skills_str}. {proj_blurb}.\n\n"
            f"Given my mix of hands-on systems troubleshooting and backend/automation engineering, "
            f"I'd love to share how I can help your team ship faster. Open to a quick 10-minute chat?\n\n"
            f"Best,\n{sender}"
        )

    # Default: peer engineer outreach
    return (
        f"{greeting} I noticed {company} is hiring for {job_title} and saw you're on the engineering team. "
        f"I've been building with {skills_str} — {proj_blurb or 'shipping backend & automation services with pytest coverage'}. "
        f"Would love to hear what the team's biggest technical focus is right now (and if you have any tips for standing out on the application). "
        f"Thanks either way! — {sender}"
    )
