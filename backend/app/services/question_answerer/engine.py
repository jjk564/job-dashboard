import re
from typing import Any, Dict, List, Optional
from .profile_helpers import (
    QuestionContext,
    _extract_current_company,
    _parse_profile_location_parts,
)
from .rules_compliance_identity import match_compliance_and_identity
from .rules_location_comp import match_location_and_comp
from .rules_education_eeo_open import match_education_eeo_and_open


def answer_single_question(
    question_text: str,
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]] = None,
    app_kit: Optional[Dict[str, Any]] = None,
    options: Optional[List[str]] = None,
    field_type: str = "text",
    required: bool = True,
) -> Dict[str, Any]:
    """
    Evaluates a single application form question or field label and returns:
      {
        "question": str,
        "answer": str,
        "category": str,
        "confidence": "high" | "medium" | "manual_needed"
      }
    """
    q_raw = (question_text or "").strip()
    # Normalize identifier-style fallback labels like "first-name-input", "firstName", "last_name"
    # Note: only split camelCase when starting with lowercase (e.g. firstName, confirmEmail) so
    # capitalized brand names like "LinkedIn", "GitHub", "GitLab" are never split.
    q_clean = q_raw
    if q_clean and " " not in q_clean:
        has_delim = any(ch in q_clean for ch in ("-", "_"))
        is_lower_camel = bool(re.match(r"^[a-z]+[A-Z]", q_clean))
        if has_delim or is_lower_camel:
            q_clean = re.sub(r"\be-mail\b", "email", q_clean, flags=re.IGNORECASE)
            q_clean = re.sub(r"\bh-1b\b", "h1b", q_clean, flags=re.IGNORECASE)
            if is_lower_camel:
                q_clean = re.sub(r"([a-z])([A-Z])", r"\1 \2", q_clean)
            if has_delim:
                q_clean = re.sub(r"[-_]+", " ", q_clean)
    q = " ".join(q_clean.lower().split())
    # Strip leading/trailing ATS badge noise like "* Address 1", "(required)", "(optional)", "required", "optional", "*", ":"
    q = re.sub(r"\s*\((?:required|optional)\)\s*", " ", q)
    q = re.sub(r"[\s*:]+(?:required|optional)\s*$", "", q)
    q = re.sub(r"^[\s*:]+|[\s*:]+$", "", q).strip()
    ftype = (field_type or "text").lower().strip()

    full_name = (profile_data.get("full_name") or "").strip()
    name_parts = full_name.split()
    first_name = name_parts[0] if name_parts else ""
    last_name = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""
    email = (profile_data.get("email") or "").strip()
    phone = (profile_data.get("phone") or "").strip()
    location = (profile_data.get("location") or "Remote, US").strip()
    clean_location, city_only, state_full, state_abbr = _parse_profile_location_parts(location)
    title = (profile_data.get("title") or "Software Engineer").strip()
    current_company = _extract_current_company(profile_data)
    summary = (profile_data.get("summary") or "").strip()
    linkedin = (profile_data.get("linkedin_url") or "").strip()
    github = (profile_data.get("github_url") or "").strip()
    portfolio = (profile_data.get("portfolio_url") or github or linkedin).strip()
    work_auth = (profile_data.get("work_authorization") or "Authorized to work in the US without sponsorship").strip()
    desired_salary = (profile_data.get("desired_salary") or "").strip()
    notice_period = (profile_data.get("notice_period") or "2 weeks").strip()
    master_resume = (profile_data.get("master_resume_text") or "").strip()

    company = (job_data.get("company") or "the company").strip()
    job_title = (job_data.get("title") or title).strip()

    # Skill names and proficiency map
    skill_map: Dict[str, str] = {}
    if candidate_skills:
        for s in candidate_skills:
            if isinstance(s, dict):
                skill_map[s.get("name", "").lower()] = s.get("proficiency", "intermediate")
            elif hasattr(s, "name"):
                skill_map[getattr(s, "name", "").lower()] = getattr(s, "proficiency", "intermediate")
            elif isinstance(s, str):
                skill_map[s.lower()] = "intermediate"

    matched_skills = []
    fb = job_data.get("fit_breakdown")
    if isinstance(fb, dict):
        matched_skills = fb.get("matched_skills") or []
    if not matched_skills and skill_map:
        matched_skills = list(skill_map.keys())[:5]
    skills_str = ", ".join(matched_skills[:4]) if matched_skills else "Python, TypeScript, SQL, and modern systems"

    # Helper to determine if options look like a Yes/No choice
    is_yes_no_options = bool(
        options
        and len(options) <= 4
        and any(re.search(r"\byes\b", o.lower()) for o in options)
        and any(re.search(r"\bno\b", o.lower()) for o in options)
    )

    ctx = QuestionContext(
        q_raw=q_raw,
        q=q,
        ftype=ftype,
        required=required,
        options=options,
        job_data=job_data,
        profile_data=profile_data,
        app_kit=app_kit,
        full_name=full_name,
        first_name=first_name,
        last_name=last_name,
        email=email,
        phone=phone,
        location=location,
        clean_location=clean_location,
        city_only=city_only,
        state_full=state_full,
        state_abbr=state_abbr,
        title=title,
        current_company=current_company,
        summary=summary,
        linkedin=linkedin,
        github=github,
        portfolio=portfolio,
        work_auth=work_auth,
        desired_salary=desired_salary,
        notice_period=notice_period,
        master_resume=master_resume,
        company=company,
        job_title=job_title,
        skill_map=skill_map,
        skills_str=skills_str,
        is_yes_no_options=is_yes_no_options,
    )

    # Open-Ended Narrative / Behavioral / Technical Essay Guard:
    # Multi-sentence or narrative prompts (e.g. ZipRecruiter's "Tell us about an LLM-powered application
    # or agent you built... Include something that didn't work as expected and what you changed.") MUST
    # route straight to the Question-Aware Generator instead of colliding with short form-field substring
    # rules like "ged" (in "changed"), "email", "location", "country", "race" (in "trace"), or "degree".
    is_conditional_if_yes = bool(
        re.search(
            r"^\s*if\s+(?:yes|so|applicable|you\s+(?:answered|selected|checked)\s+yes)\b"
            r"|\bif\s+yes\s*,\s*(?:please\s+)?(?:provide|list|specify|explain|describe|state|give|share|enter)\b",
            q,
        )
    )
    is_cover_or_summary = bool(
        re.search(r"^\s*(?:cover\s+letter|professional\s+summary|profile\s+summary|summary|bio)\b", q)
    )
    is_narrative_essay_prompt = (
        options is None
        and ftype in ("textarea", "text")
        and not is_conditional_if_yes
        and not is_cover_or_summary
        and (
            bool(
                re.search(
                    r"\b(?:tell\s+us\s+about|tell\s+me\s+about|walk\s+us\s+through|walk\s+me\s+through|"
                    r"describe\s+(?:a|an|the|how|your)|give\s+(?:us\s+)?an\s+example|share\s+an\s+example|"
                    r"what\s+problem\s+did\s+it\s+solve|how\s+did\s+you\s+handle|didn['’]?t\s+work\s+as\s+expected|"
                    r"most\s+challenging\s+(?:project|problem|bug|system)|explain\s+how\s+you\s+(?:built|designed|solved))\b",
                    q,
                )
            )
            or (
                ftype == "textarea"
                and len(q) >= 110
                and (q_raw.count("?") + q_raw.count(".")) >= 2
                and not any(
                    legal_k in q
                    for legal_k in (
                        "non-compete", "noncompete", "non-disclosure", "restrictive covenant",
                        "sponsorship", "authorized to work", "privacy policy", "terms and conditions",
                        "certify that", "background check", "disability", "veteran",
                    )
                )
            )
        )
    )
    if is_narrative_essay_prompt:
        return {
            "question": q_raw,
            "answer": "",
            "category": "technical_open_ended",
            "confidence": "needs_generation",
        }

    res = match_compliance_and_identity(ctx)
    if res is not None:
        return res

    res = match_location_and_comp(ctx)
    if res is not None:
        return res

    return match_education_eeo_and_open(ctx)
