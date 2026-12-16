import logging
import re
import httpx
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


def _clean_matched_skills(matched_skills: list[str], limit: int = 4) -> list[str]:
    from .hadoku_client import format_skill_display
    out: List[str] = []
    seen = set()
    for s in (matched_skills or []):
        disp = format_skill_display(s)
        if disp and disp.lower() not in seen:
            seen.add(disp.lower())
            out.append(disp)
            if len(out) >= limit:
                break
    return out


def generate_offline_template(
    doc_type: str,
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    matched_skills: list[str],
    tone: str = "professional"
) -> str:
    """Generates high-quality, resume-grounded documents without external API calls."""
    from .hadoku_client import (
        chunk_resume_into_blocks,
        assemble_local_tailored_resume,
        format_company_display,
    )

    candidate_name = profile_data.get("full_name") or "Candidate"
    candidate_email = profile_data.get("email") or "candidate@email.com"
    candidate_phone = profile_data.get("phone") or ""
    raw_loc = profile_data.get("location") or "Remote"
    candidate_location = re.sub(r"\s*\(remote\)\s*", "", raw_loc, flags=re.IGNORECASE).strip() or "Remote"
    candidate_title = profile_data.get("title") or "Software Engineer"
    candidate_summary = profile_data.get("summary") or "Experienced engineer committed to building scalable, reliable applications."

    raw_company = job_data.get("company") or "the Team"
    company = format_company_display(raw_company)
    job_title = job_data.get("title") or "Software Engineer"
    clean_skills = _clean_matched_skills(matched_skills, limit=5)
    skills_highlight = ", ".join(clean_skills[:4]) if clean_skills else "Python, TypeScript, React, and SQL"

    if doc_type == "cover_letter":
        contact_items = [p for p in [candidate_location, candidate_email, candidate_phone, profile_data.get("linkedin_url", ""), profile_data.get("github_url", "")] if p and str(p).strip()]
        contact_line = " | ".join(contact_items)

        # Pull top 2 matching projects from master_resume_text when available so cover letters cite real proof
        blocks = chunk_resume_into_blocks(
            master_resume_text=profile_data.get("master_resume_text") or "",
            full_name=candidate_name,
            title=candidate_title,
            summary=candidate_summary,
        )
        proj_blocks = [b for b in blocks if b["type"] == "project"]
        jd_low = f"{job_title} {job_data.get('description') or ''}".lower()
        jd_words = set(re.findall(r"[a-z0-9+#.-]{2,}", jd_low))
        proj_blocks.sort(
            key=lambda b: len(jd_words.intersection(set(re.findall(r"[a-z0-9+#.-]{2,}", f"{b['title']} {b['content']}".lower())))),
            reverse=True,
        )

        proof_lines: List[str] = []
        for pb in proj_blocks[:2]:
            short_proj = pb["title"].split("—")[0].split("(")[0].strip()
            first_bullet = re.sub(r"^[-•*]\s*", "", (pb["content"].splitlines()[0] if pb["content"] else "")).strip()
            if short_proj and first_bullet:
                proof_lines.append(f"- **{short_proj}:** {first_bullet}")

        if not proof_lines:
            proof_lines = [
                f"- **End-to-End Engineering:** Hands-on experience leveraging {skills_highlight} to deliver tested, production-grade systems.",
                "- **Architecture & Reliability:** Designing maintainable APIs, clean interfaces, and automated test suites with an emphasis on developer velocity.",
            ]
        proof_md = "\n".join(proof_lines)

        return f"""# {candidate_name}
**{candidate_title}**
{contact_line}

Dear Hiring Team at {company},

I am writing to apply for the **{job_title}** role at {company}. With a background in **{skills_highlight}** and hands-on experience building full-stack software, automation pipelines, and diagnostic tooling, I am excited by the technical challenges on your team.

{candidate_summary} Representative examples of systems I have designed and shipped include:

{proof_md}

Alongside software development, my enterprise diagnostic and workflow automation work—paired with an Associate's degree and undergraduate coursework in Mathematics—has shaped a disciplined, root-cause approach to debugging, testing, and cross-functional collaboration.

Thank you for your time and consideration. I look forward to discussing how my engineering experience can contribute to {company}'s upcoming goals.

Sincerely,
**{candidate_name}**
"""

    elif doc_type == "resume_bullets":
        skills_str = ", ".join(clean_skills[:5]) if clean_skills else "Python, TypeScript, and modern cloud architecture"
        return f"""# Tailored Resume Highlights for {job_title} at {company}

### Targeted Summary Statement
{candidate_title} with proven expertise in **{skills_str}**. Adept at designing scalable distributed systems, boosting system reliability, and shipping high-value features in fast-paced environments.

### Recommended Targeted Bullet Points
- Architected and delivered core platform services utilizing **{skills_highlight}**, resulting in improved throughput and reduced latency.
- Spearheaded adoption of best engineering practices, automated testing, and CI/CD pipelines across the technical stack.
- Collaborated across product and engineering teams to translate ambiguous requirements into maintainable, performant software solutions.
- Championed code quality, modular architecture, and documentation to accelerate developer onboarding and project velocity.

### Keywords to Ensure on Resume:
{", ".join(f"`{s}`" for s in (clean_skills or ["Python", "TypeScript", "SQL"]))}
"""

    elif doc_type == "pitch":
        return f"""# Elevator Pitch & Networking Note

**Subject**: {candidate_name} — Quick note regarding {job_title} at {company}

Hi {job_data.get('contact_person') or 'there'},

I noticed {company} is looking for a **{job_title}**, and given my background in {candidate_title} with focus on **{skills_highlight}**, I wanted to reach out directly.

{candidate_summary} I would love to learn more about the team's technical priorities and share how my experience could help accelerate your roadmap.

Best regards,  
{candidate_name}  
{candidate_email}
"""

    elif doc_type == "tailored_resume":
        blocks = chunk_resume_into_blocks(
            master_resume_text=profile_data.get("master_resume_text") or "",
            full_name=candidate_name,
            title=candidate_title,
            summary=candidate_summary,
            email=candidate_email,
            phone=candidate_phone,
            location=candidate_location,
            linkedin_url=profile_data.get("linkedin_url") or "",
            github_url=profile_data.get("github_url") or "",
            skills=clean_skills,
        )
        return assemble_local_tailored_resume(
            blocks=blocks,
            job_title=job_title,
            company=company,
            job_description=job_data.get("description") or "",
            matched_skills=clean_skills,
        )

    elif doc_type == "application_kit":
        return f"""# Full Application Kit — {job_title} at {company}

### Why {company} Hook
I am drawn to {company}'s engineering culture and the opportunity to contribute to **{job_title}** using my background in **{skills_highlight}**.

### Recruiter Intro Email
Hi Hiring Team, I recently applied for the **{job_title}** role at {company}. With hands-on experience in {skills_highlight}, I would love to share how I can help your team hit its upcoming milestones.

### LinkedIn Connection Note (<300 chars)
Hi! I just applied for the {job_title} role at {company}. Given my background in {skills_highlight}, I'd love to connect and learn more about the team's priorities!

### Screening Answers
- **Why are you interested in this role?** Opportunity to apply my expertise in {skills_highlight} to high-impact problems at {company}.
- **Work Authorization:** {profile_data.get('work_authorization') or 'Authorized to work in the US'}
- **Target Compensation:** {profile_data.get('desired_salary') or 'Open / Competitive'}
- **Availability / Notice Period:** {profile_data.get('notice_period') or '2 weeks'}
"""

    return f"Document type '{doc_type}' generated for {job_title} at {company}."

async def generate_ai_document(
    doc_type: str,
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    matched_skills: list[str],
    tone: str = "professional",
    custom_instructions: Optional[str] = None,
    provider: str = "template",
    api_key: Optional[str] = None,
) -> tuple[str, str]:
    """Generates document via Hadoku Resume service, template, or LLM API (Gemini, OpenAI, Ollama)."""

    # 0. Hadoku Resume Service (https://hadoku.me/resume/api/*)
    if provider in ("hadoku", "hadoku-resume"):
        from .hadoku_client import (
            get_hadoku_user_key,
            generate_hadoku_tailored_resume,
            generate_hadoku_cover_letter,
            generate_hadoku_application_extras,
        )
        if get_hadoku_user_key(api_key):
            job_title = job_data.get("title") or "Software Engineer"
            company = job_data.get("company") or "Company"
            description = job_data.get("description") or f"{job_title} at {company}"
            try:
                if doc_type == "cover_letter":
                    res = await generate_hadoku_cover_letter(
                        job_title=job_title,
                        company=company,
                        description=description,
                        tone="formal" if tone == "professional" else "conversational",
                        explicit_key=api_key,
                    )
                    if res and res.get("cover_letter_markdown"):
                        return res["cover_letter_markdown"], "hadoku-resume"

                elif doc_type == "tailored_resume":
                    res = await generate_hadoku_tailored_resume(
                        job_title=job_title,
                        company=company,
                        description=description,
                        tailor=True,
                        explicit_key=api_key,
                    )
                    if res and res.get("resume_markdown"):
                        return res["resume_markdown"], "hadoku-resume"

                elif doc_type in ("application_kit", "pitch", "resume_bullets"):
                    # First fetch or assemble resume markdown to ground the application extras
                    tailored = await generate_hadoku_tailored_resume(
                        job_title=job_title,
                        company=company,
                        description=description,
                        tailor=True,
                        explicit_key=api_key,
                    )
                    resume_md = (
                        (tailored or {}).get("resume_markdown")
                        or profile_data.get("master_resume_text")
                        or generate_offline_template("tailored_resume", job_data, profile_data, matched_skills, tone)
                    )
                    extras = await generate_hadoku_application_extras(
                        job_title=job_title,
                        company=company,
                        description=description,
                        resume_markdown=resume_md,
                        job_location=job_data.get("location"),
                        workplace_type=job_data.get("workplace_type"),
                        explicit_key=api_key,
                    )
                    if extras:
                        if doc_type == "pitch":
                            pitch_md = (
                                f"### Recruiter Intro Email\n{extras.get('intro_email', '')}\n\n"
                                f"### LinkedIn Connection Note (<300 chars)\n{extras.get('linkedin_note', '')}\n\n"
                                f"### Why {company} Hook\n{extras.get('why_hook', '')}"
                            )
                            return pitch_md.strip(), "hadoku-resume"
                        elif doc_type == "resume_bullets":
                            tp = "\n".join(f"- {pt}" for pt in (extras.get("talking_points") or []))
                            bullets_md = (
                                f"### Recruiter Phone Screen Talking Points\n{tp}\n\n"
                                f"### Why {company} Hook\n{extras.get('why_hook', '')}"
                            )
                            return bullets_md.strip(), "hadoku-resume"
                        else:
                            qa_lines = "\n".join(
                                f"- **{item.get('q')}**\n  {item.get('a')}"
                                for item in (extras.get("screening_answers") or [])
                            )
                            tp_lines = "\n".join(f"- {pt}" for pt in (extras.get("talking_points") or []))
                            kit_md = (
                                f"# Hadoku Application Kit: {job_title} at {company}\n\n"
                                f"## Why {company} Hook\n{extras.get('why_hook', '')}\n\n"
                                f"## Recruiter Outreach Email\n{extras.get('intro_email', '')}\n\n"
                                f"## LinkedIn Connection Note\n`{extras.get('linkedin_note', '')}`\n\n"
                                f"## Expected Compensation Line\n{extras.get('salary_line', '')}\n\n"
                                f"## Recruiter Screen Talking Points\n{tp_lines}\n\n"
                                f"## Pre-Drafted Screening Answers\n{qa_lines}\n\n"
                                f"## Cover Letter\n{extras.get('cover_letter_markdown', '')}"
                            )
                            return kit_md.strip(), "hadoku-resume"
            except Exception as e:
                logger.warning(f"Hadoku resume service error ({doc_type}): {e}. Falling back to local generator.")

    # 1. Fallback / default to fast local template
    if provider == "template" or not provider:
        content = generate_offline_template(doc_type, job_data, profile_data, matched_skills, tone)
        return content, "template"

    # Resolve credentials from explicit api_key, environment, or backend/.env
    from .question_answerer.tailored_qa import _resolve_llm_credentials
    resolved_prov, resolved_key, resolved_model = _resolve_llm_credentials(
        {"ai_provider": provider, "qa_api_key": api_key or ""}
    )
    active_provider = provider if provider in ("ollama", "gemini", "openai", "anthropic") else resolved_prov
    active_key = api_key or resolved_key

    # Build a 100% factual baseline draft so LLMs tailor prose without inventing employers, dates, or degrees
    from .hadoku_client import sanitize_false_bachelor_claims
    factual_baseline = sanitize_false_bachelor_claims(
        generate_offline_template(doc_type, job_data, profile_data, matched_skills, tone)
    )
    master_resume = sanitize_false_bachelor_claims((profile_data.get("master_resume_text") or "")[:4500])
    clean_skills = _clean_matched_skills(matched_skills, limit=8)

    prompt_text = (
        f"You are an elite technical resume and cover-letter editor.\n"
        f"Task: Produce a polished, recruiter-ready {doc_type.replace('_', ' ')} in clean Markdown for the target role below.\n"
        "Strict Guardrails:\n"
        "1. NEVER invent employers, job titles, dates, degrees, certifications, metrics, or technologies not evidenced in the Candidate Master Resume.\n"
        "2. CRITICAL EDUCATION RULE: The candidate does NOT hold a Bachelor's degree (no BA, B.A., BS, B.S., or Bachelor's). Their highest completed degree is an Associate's degree (Middlesex Community College), alongside undergraduate credits/coursework toward a Bachelor's in Mathematics at University of Massachusetts Lowell. NEVER claim or imply they hold a Bachelor's or Mathematics degree.\n"
        "3. For resumes: use clean `## Section` headings (Professional Summary, Technical Skills, Technical Projects, Professional Experience, Education), `### Entry` subheadings, and `- ` bullet points. Never print debug labels like 'Targeted Summary (Role @ slug)' or duplicate stacked headings.\n"
        "4. Tailor the summary and bullet emphasis toward the target job description while preserving 100% factual accuracy.\n"
        "5. Return ONLY the clean Markdown document with no surrounding commentary or code fences.\n\n"
        f"Tone: {tone}\n"
        f"Target Role: {job_data.get('title')} at {job_data.get('company')}\n"
        f"Matched Skills: {', '.join(clean_skills)}\n"
        f"Job Description:\n{(job_data.get('description') or '')[:2500]}\n\n"
        f"Candidate Master Resume:\n{master_resume}\n\n"
        f"Structured Factual Baseline:\n{factual_baseline}\n"
        + (f"\nAdditional Instructions: {custom_instructions}\n" if custom_instructions else "")
    )

    # 2. Ollama local model
    if active_provider == "ollama":
        try:
            model_name = resolved_model if resolved_prov == "ollama" and resolved_model else "llama3.1"
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.post(
                    "http://localhost:11434/api/generate",
                    json={"model": model_name, "prompt": prompt_text, "stream": False}
                )
                if res.status_code == 200:
                    gen = (res.json().get("response") or "").strip()
                    if gen:
                        cleaned = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", gen, flags=re.IGNORECASE).strip()
                        return sanitize_false_bachelor_claims(cleaned), "ollama"
        except Exception as e:
            logger.warning(f"Ollama generation failed: {e}. Falling back to template.")

    # 3. Gemini API
    if active_provider == "gemini" and active_key:
        try:
            model_name = resolved_model if resolved_prov == "gemini" and resolved_model else "gemini-2.0-flash"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={active_key}"
            async with httpx.AsyncClient(timeout=22.0) as client:
                res = await client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": prompt_text}]}],
                        "generationConfig": {"temperature": 0.35},
                    }
                )
                if res.status_code == 200:
                    data = res.json()
                    generated = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                    generated = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", generated, flags=re.IGNORECASE).strip()
                    if generated:
                        return sanitize_false_bachelor_claims(generated), "gemini"
        except Exception as e:
            logger.warning(f"Gemini API failed: {e}. Falling back to template.")

    # 4. OpenAI API
    if active_provider == "openai" and active_key:
        try:
            model_name = resolved_model if resolved_prov == "openai" and resolved_model else "gpt-4o-mini"
            url = "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {active_key}"}
            async with httpx.AsyncClient(timeout=22.0) as client:
                res = await client.post(
                    url,
                    headers=headers,
                    json={
                        "model": model_name,
                        "messages": [{"role": "user", "content": prompt_text}],
                        "temperature": 0.35,
                    }
                )
                if res.status_code == 200:
                    data = res.json()
                    generated = data["choices"][0]["message"]["content"].strip()
                    generated = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", generated, flags=re.IGNORECASE).strip()
                    if generated:
                        return sanitize_false_bachelor_claims(generated), "openai"
        except Exception as e:
            logger.warning(f"OpenAI API failed: {e}. Falling back to template.")

    # 5. Anthropic API
    if active_provider == "anthropic" and active_key:
        try:
            model_name = resolved_model if resolved_prov == "anthropic" and resolved_model else "claude-3-5-haiku-latest"
            async with httpx.AsyncClient(timeout=22.0) as client:
                res = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": active_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": model_name,
                        "max_tokens": 2200,
                        "temperature": 0.35,
                        "messages": [{"role": "user", "content": prompt_text}],
                    },
                )
                if res.status_code == 200:
                    blocks = res.json().get("content") or []
                    generated = "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
                    generated = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", generated, flags=re.IGNORECASE).strip()
                    if generated:
                        return sanitize_false_bachelor_claims(generated), "anthropic"
        except Exception as e:
            logger.warning(f"Anthropic API failed: {e}. Falling back to template.")

    # Fallback
    return factual_baseline, "template (fallback)"
