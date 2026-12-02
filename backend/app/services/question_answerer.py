"""
Intelligent Application Question Answering & Document Export Engine for JobPulse Autopilot.

1. Answers standard and custom ATS screening questions (Greenhouse, Lever, Ashby, Workable, generic forms)
   using the candidate's Profile, Skills inventory, Master Resume, Job details, and Application Kit.
2. Assigns confidence scores ('high', 'medium', 'manual_needed') so Autopilot knows whether an application
   can be safely auto-submitted or should be routed to the 'Need to Apply' (TO_APPLY) stage.
3. Exports tailored resumes and cover letters to valid local .pdf, .txt, and .md files for ATS file upload fields.
"""
import os
import re
import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import httpx

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]
PACKETS_DIR = BASE_DIR / "generated_packets"


def _clean_markdown_to_plain(md_text: str) -> str:
    """Strips markdown syntax into clean plain text for PDF rendering and plain-text form fields."""
    if not md_text:
        return ""
    text = re.sub(r"^#{1,6}\s*", "", md_text, flags=re.MULTILINE)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"^---+\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def render_text_to_minimal_pdf(title: str, markdown_text: str) -> bytes:
    """
    Renders markdown/plain text into a valid, standard single-or-multi-line PDF 1.4 document
    using built-in Helvetica font with zero external binary dependencies.
    """
    plain = _clean_markdown_to_plain(markdown_text)
    raw_lines = plain.splitlines()
    wrapped_lines: List[str] = []
    for line in raw_lines:
        line_ascii = line.encode("latin-1", errors="replace").decode("latin-1")
        if len(line_ascii) <= 88:
            wrapped_lines.append(line_ascii)
        else:
            words = line_ascii.split(" ")
            curr = ""
            for w in words:
                if len(curr) + len(w) + 1 <= 88:
                    curr = f"{curr} {w}".strip()
                else:
                    if curr:
                        wrapped_lines.append(curr)
                    curr = w
            if curr:
                wrapped_lines.append(curr)

    # Fit up to 52 lines per page
    lines_per_page = 52
    pages_lines = [
        wrapped_lines[i : i + lines_per_page]
        for i in range(0, max(1, len(wrapped_lines)), lines_per_page)
    ]

    def _esc_pdf(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objects: List[bytes] = []

    # Object 1: Catalog
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

    # Object 2: Pages placeholder (filled after creating page objects)
    num_pages = len(pages_lines)
    first_page_obj_id = 4
    page_kids = " ".join(f"{first_page_obj_id + i * 2} 0 R" for i in range(num_pages))
    objects.append(
        f"2 0 obj\n<< /Type /Pages /Kids [{page_kids}] /Count {num_pages} >>\nendobj\n".encode("latin-1")
    )

    # Object 3: Font
    objects.append(
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    )

    for idx, p_lines in enumerate(pages_lines):
        page_obj_id = first_page_obj_id + idx * 2
        content_obj_id = page_obj_id + 1

        stream_cmds = ["BT", "/F1 10 Tf", "50 750 Td", "13 TL"]
        for line in p_lines:
            stream_cmds.append(f"({_esc_pdf(line)}) Tj T*")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")

        page_obj = (
            f"{page_obj_id} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_obj_id} 0 R >>\n"
            f"endobj\n"
        ).encode("latin-1")
        content_obj = (
            f"{content_obj_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )
        objects.append(page_obj)
        objects.append(content_obj)

    # Assemble PDF with xref table
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


def export_application_files(
    job_id: int,
    company: str,
    job_title: str,
    resume_markdown: str,
    cover_letter_markdown: str,
    candidate_name: Optional[str] = "Justin Kilpatrick",
) -> Dict[str, str]:
    """
    Writes tailored resume and cover letter files (.pdf, .md, .txt) to disk under
    backend/generated_packets/job_{job_id}/ with professional candidate naming
    (e.g., Justin_Kilpatrick_Resume.pdf) and backwards-compatible legacy aliases.
    """
    safe_company = re.sub(r"[^a-zA-Z0-9_-]+", "_", (company or "Company").strip())[:30].strip("_") or "Company"
    job_dir = PACKETS_DIR / f"job_{job_id}_{safe_company}"
    job_dir.mkdir(parents=True, exist_ok=True)

    raw_name = (candidate_name or "Justin Kilpatrick").strip()
    safe_name = re.sub(r"[^\w\s-]", "", raw_name).strip()
    name_slug = "_".join(safe_name.split()) if safe_name else "Justin_Kilpatrick"

    primary_resume_pdf = job_dir / f"{name_slug}_Resume.pdf"
    primary_resume_md = job_dir / f"{name_slug}_Resume.md"
    primary_resume_txt = job_dir / f"{name_slug}_Resume.txt"

    primary_cover_pdf = job_dir / f"{name_slug}_Cover_Letter.pdf"
    primary_cover_md = job_dir / f"{name_slug}_Cover_Letter.md"
    primary_cover_txt = job_dir / f"{name_slug}_Cover_Letter.txt"

    legacy_resume_pdf = job_dir / "Tailored_Resume.pdf"
    legacy_resume_md = job_dir / "Tailored_Resume.md"
    legacy_resume_txt = job_dir / "Tailored_Resume.txt"

    legacy_cover_pdf = job_dir / "Tailored_Cover_Letter.pdf"
    legacy_cover_md = job_dir / "Tailored_Cover_Letter.md"
    legacy_cover_txt = job_dir / "Tailored_Cover_Letter.txt"

    resume_txt_content = _clean_markdown_to_plain(resume_markdown or "")
    resume_pdf_bytes = render_text_to_minimal_pdf(f"Resume - {job_title}", resume_markdown or "")

    cover_txt_content = _clean_markdown_to_plain(cover_letter_markdown or "")
    cover_pdf_bytes = render_text_to_minimal_pdf(f"Cover Letter - {company}", cover_letter_markdown or "")

    primary_md = resume_markdown or ""
    primary_resume_md.write_text(primary_md, encoding="utf-8")
    primary_resume_txt.write_text(resume_txt_content, encoding="utf-8")
    primary_resume_pdf.write_bytes(resume_pdf_bytes)

    primary_cover_md.write_text(cover_letter_markdown or "", encoding="utf-8")
    primary_cover_txt.write_text(cover_txt_content, encoding="utf-8")
    primary_cover_pdf.write_bytes(cover_pdf_bytes)

    # Legacy aliases so existing references or tests never fail
    legacy_resume_md.write_text(primary_md, encoding="utf-8")
    legacy_resume_txt.write_text(resume_txt_content, encoding="utf-8")
    legacy_resume_pdf.write_bytes(resume_pdf_bytes)

    legacy_cover_md.write_text(cover_letter_markdown or "", encoding="utf-8")
    legacy_cover_txt.write_text(cover_txt_content, encoding="utf-8")
    legacy_cover_pdf.write_bytes(cover_pdf_bytes)

    return {
        "directory": str(job_dir),
        "resume_pdf": str(primary_resume_pdf),
        "resume_md": str(primary_resume_md),
        "resume_txt": str(primary_resume_txt),
        "cover_letter_pdf": str(primary_cover_pdf),
        "cover_letter_md": str(primary_cover_md),
        "cover_letter_txt": str(primary_cover_txt),
        "legacy_resume_pdf": str(legacy_resume_pdf),
        "legacy_cover_letter_pdf": str(legacy_cover_pdf),
    }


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
    notice_period = (profile_data.get("notice_period") or "Immediate / 2 weeks").strip()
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

    # 0.0 Restrictive Covenants: Non-Compete / Non-Disclosure (NDA) / Non-Solicit / Confidentiality Agreements
    # Evaluated FIRST (before Consent / Work Auth / Country / Current Employer / Essential Functions) so long
    # legal phrasing mentioning "current employer", "United States", "perform the duties of this position",
    # or "acknowledge/agree" can NEVER hijack an NDA / non-compete question into answering "Yes"!
    is_restrictive_covenant_q = (
        any(k in q for k in (
            "non-compete", "noncompete", "non-competition", "noncompetition",
            "non-disclosure", "nondisclosure", "non-solicit", "nonsolicit",
            "non-solicitation", "nonsolicitation", "restrictive covenant",
            "restrictive agreement", "post-employment restriction", "contractual restriction",
            "confidentiality agreement", "confidentiality obligation", "trade secret agreement",
            "agreement with a current or former employer", "agreement with any current or former employer",
            "agreement that would restrict", "agreement that would prevent", "agreement that would limit",
            "agreement that restricts", "agreement that prevents",
            "obligation to a current or former employer", "obligations to a current or former employer",
        ))
        or bool(re.search(r"\bndas?\b", q))
    )
    if is_restrictive_covenant_q:
        # Distinguish "willing to sign an NDA upon hire / as a condition of employment?" (Yes)
        # from "are you currently bound by / have you entered into an NDA / non-compete?" (No).
        is_willing_to_sign_future = any(k in q for k in (
            "willing to sign", "agree to sign", "willing to enter into", "will you sign",
            "as a condition of employment", "upon hire", "if hired", "if offered employment",
        )) and not any(k in q for k in (
            "currently bound", "have you entered", "have you signed", "are you subject",
            "are you bound", "are you party", "are you currently under", "under an nda",
            "under a non", "current or former employer", "previous employer", "prior employer",
        ))
        if is_willing_to_sign_future:
            opt = _match_option(options, ["yes", "i agree", "willing", "accept"])
            return {"question": q_raw, "answer": opt or "Yes", "category": "compliance", "confidence": "high"}
        opt = _match_option(options, ["no", "never", "none", "n/a", "neither", "not bound", "no, i am not"])
        return {
            "question": q_raw,
            "answer": opt or "No",
            "category": "compliance",
            "confidence": "high",
        }

    # 0. Consent / SMS / Email Communication Opt-In / Privacy Policy / Certification
    # Evaluated BEFORE contact/email/OPT rules so "receive email updates" or "opt out" never triggers email/visa rules!
    if any(k in q for k in (
        "text message", "text messages", "sms opt", "sms updates", "via sms", "by sms",
        "sms regarding", "sms message", "sms messages", "text or sms", "receive text message",
        "receive text", "text messaging", "email updates", "receive emails", "contact you via email",
        "contact you by email", "job alerts", "future opportunities", "talent network",
    )) or (re.search(r"\bsms\b", q) and any(k in q for k in ("reach out", "contact", "opt", "consent", "updates", "application"))):
        opt = _match_option(options, ["yes - i consent to receiving text messages", "yes - i consent", "i consent", "yes", "true", "agree", "accept"])
        return {
            "question": q_raw,
            "answer": opt or "Yes",
            "category": "consent",
            "confidence": "high",
        }
    if any(k in q for k in (
        "privacy policy", "privacy notice", "acknowledge", "certify that", "consent to",
        "terms and conditions", "terms of service", "agree to", "data processing",
        "gdpr", "candidate privacy", "i confirm that", "true and accurate",
    )):
        opt = _match_option(options, ["yes", "i agree", "i acknowledge", "i consent", "accept", "agree", "confirm"])
        return {
            "question": q_raw,
            "answer": opt or "Yes",
            "category": "consent",
            "confidence": "high",
        }

    # 1. Referral & "How did you hear about us?" (evaluated BEFORE LinkedIn/Website/Email/Name rules!)
    if any(k in q for k in (
        "refer you", "referred you", "referral name", "who referred", "were you referred",
        "employee referral", "referred by an employee", "referrer",
    )) or re.search(
        r"\breferred\s+by\b.*\b(?:employee|someone|name|team\s+member|colleague|friend)\b|\blist\s+their\s+name\b",
        q,
    ):
        if is_yes_no_options:
            opt = _match_option(options, ["no", "none", "neither"])
            return {"question": q_raw, "answer": opt or "No", "category": "referral", "confidence": "high"}
        if not required and options is None:
            return {"question": q_raw, "answer": "", "category": "referral", "confidence": "high"}
        opt = _match_option(options, ["no", "none", "n/a", "neither", "not applicable"])
        return {
            "question": q_raw,
            "answer": opt or "N/A",
            "category": "referral",
            "confidence": "high",
        }

    if any(k in q for k in (
        "how did you hear", "how did you learn about", "how did you first learn", "first learn about",
        "how did you find", "where did you see", "where did you hear", "where did you find",
        "where did you learn", "referred by", "application source", "job source",
    )) or (q in ("source", "referral source", "lead source") and "open source" not in q):
        src = job_data.get("source") or "Company Career Board"
        preferred = ["job board", "company website", "career page", "careers page", "linkedin", "indeed", "online job board", "other"]
        if src.lower() in ("linkedin", "indeed", "glassdoor", "ziprecruiter"):
            preferred.insert(0, src.lower())
        opt = _match_option(options, preferred)
        return {
            "question": q_raw,
            "answer": opt or (f"{src.title()}" if src.lower() in ("linkedin", "indeed", "glassdoor", "ziprecruiter") else "Company Career Page"),
            "category": "referral",
            "confidence": "high",
        }

    # 2. Standard Contact / Identity Fields
    if any(k in q for k in ("first name", "given name", "firstname")) and not any(x in q for x in ("refer", "manager", "supervisor", "emergency")):
        return {
            "question": q_raw,
            "answer": first_name,
            "category": "contact",
            "confidence": "high" if first_name else "manual_needed",
        }
    if any(k in q for k in ("last name", "family name", "surname", "lastname")) and not any(x in q for x in ("refer", "manager", "supervisor", "emergency")):
        return {
            "question": q_raw,
            "answer": last_name or first_name,
            "category": "contact",
            "confidence": "high" if (last_name or first_name) else "manual_needed",
        }
    if any(k in q for k in ("middle name", "middle initial")):
        return {
            "question": q_raw,
            "answer": "",
            "category": "contact",
            "confidence": "high",
        }
    if (
        q in ("name", "full name", "your name", "legal name", "candidate name", "applicant name")
        or any(k in q for k in ("legal name", "full name", "your full name", "candidate's name", "signature"))
    ) and not any(x in q for x in ("refer", "company", "employer", "school", "university", "manager", "supervisor", "emergency")):
        return {
            "question": q_raw,
            "answer": full_name,
            "category": "contact",
            "confidence": "high" if full_name else "manual_needed",
        }
    if "preferred name" in q or "nickname" in q:
        return {
            "question": q_raw,
            "answer": first_name or full_name,
            "category": "contact",
            "confidence": "high",
        }
    if "pronoun" in q:
        opt = _match_option(options, ["he/him/his", "he/him", "he / him", "he"])
        return {
            "question": q_raw,
            "answer": opt or "He/him/his",
            "category": "contact",
            "confidence": "high",
        }
    if "email" in q and not any(x in q for x in ("refer", "manager", "supervisor", "emergency", "receive", "consent", "subscribe", "alert")):
        return {
            "question": q_raw,
            "answer": email,
            "category": "contact",
            "confidence": "high" if email else "manual_needed",
        }
    if (
        re.match(
            r"^(?:name\s+)?(?:prefix|salutation|suffix|middle(?:\s+(?:name|initial))?|former\s+name|maiden\s+name|previous\s+name|other\s+name)\b",
            q,
        )
        or any(k in q for k in (
            "phone extension", "phone ext", "extension number",
            "secondary phone", "alternate phone", "other phone", "additional phone", "second phone",
        ))
    ):
        return {
            "question": q_raw,
            "answer": "",
            "category": "contact",
            "confidence": "high" if not required else "manual_needed",
        }
    if any(k in q for k in ("phone type", "phone device type", "device type", "type of phone", "number type")):
        opt = _match_option(options, ["mobile", "cell", "cellular", "personal", "home"])
        return {
            "question": q_raw,
            "answer": opt or "Mobile",
            "category": "contact",
            "confidence": "high",
        }
    if ("country code" in q or "dial code" in q or "calling code" in q) or ("country" in q and "phone" in q):
        opt = _match_option(options, ["united states (+1)", "united states +1", "+1", "us +1", "united states", "usa"])
        return {
            "question": q_raw,
            "answer": opt or "+1",
            "category": "contact",
            "confidence": "high",
        }
    if any(k in q for k in ("phone", "mobile", "telephone", "cell")) and not any(x in q for x in ("refer", "manager", "supervisor", "emergency", "extension", "ext", "type")):
        return {
            "question": q_raw,
            "answer": phone,
            "category": "contact",
            "confidence": "high" if phone else "manual_needed",
        }

    # 3. Links & Profiles (avoid matching open-ended questions that merely mention a platform)
    if "linkedin" in q and (len(q) <= 80 or any(w in q for w in ("url", "link", "profile", "account", "page"))):
        return {
            "question": q_raw,
            "answer": linkedin,
            "category": "links",
            "confidence": "high" if linkedin else ("medium" if not required else "manual_needed"),
        }
    if any(k in q for k in ("github", "gitlab", "bitbucket")) and (len(q) <= 85 or any(w in q for w in ("url", "link", "profile", "handle", "username", "repo"))):
        return {
            "question": q_raw,
            "answer": github,
            "category": "links",
            "confidence": "high" if github else ("medium" if not required else "manual_needed"),
        }
    if any(k in q for k in ("twitter", "x url", "x profile", "x handle", "dribbble", "behance", "instagram", "facebook", "stackoverflow", "stack overflow", "kaggle")):
        return {
            "question": q_raw,
            "answer": "",
            "category": "links",
            "confidence": "high" if not required else "manual_needed",
        }
    if any(k in q for k in ("portfolio", "personal website", "personal site", "other website", "other url", "website url", "blog")) or q in ("website", "url", "portfolio"):
        return {
            "question": q_raw,
            "answer": portfolio,
            "category": "links",
            "confidence": "high" if portfolio else "medium",
        }

    # 4. Work Authorization & Visa Sponsorship (evaluated before country/location so 'authorized to work in the United States' matches work auth)
    needs_sponsorship = "require sponsorship" in work_auth.lower() and "without" not in work_auth.lower()

    if any(k in q for k in (
        "export control", "export controls", "itar", "u.s. export", "us export",
        "u.s. person", "us person", "united states person",
        "title 22", "6010", "cfr 120", "120.15", "120.62", "15 cfr",
        "eligible under u.s. law to receive information",
    )):
        opt = _match_option(options, ["yes", "u.s. citizen", "us citizen", "u.s. person", "us person", "authorized", "permanent resident"])
        return {
            "question": q_raw,
            "answer": opt or "Yes",
            "category": "work_authorization",
            "confidence": "high",
        }

    # 4a. Positive "...without sponsorship" phrasing (e.g. "Are you eligible to work without required sponsorship?")
    is_work_without_sponsorship_q = (
        "without" in q
        and any(k in q for k in ("sponsorship", "visa"))
        and any(k in q for k in ("work", "employ", "eligible", "authorized", "able"))
    )
    if is_work_without_sponsorship_q:
        desired_auth = "No" if needs_sponsorship else "Yes"
        opt = _match_option(
            options,
            ["yes", "authorized", "u.s. citizen", "us citizen", "citizen", "permanent resident"]
            if desired_auth == "Yes"
            else ["no", "require sponsorship"],
        )
        return {
            "question": q_raw,
            "answer": opt or (desired_auth if options is not None or "?" in q_raw or ftype in ("select", "combobox", "radio") else work_auth),
            "category": "work_authorization",
            "confidence": "high",
        }

    # 4b. Questions asking if candidate requires sponsorship — MUST run BEFORE generic "work authorization" check,
    #     because sponsorship helper text frequently mentions "current work authorization" / OPT / CPT!
    has_negated_sponsorship = any(
        neg in q for neg in ("not require sponsorship", "no sponsorship", "don't require sponsorship", "do not require sponsorship")
    )
    if not has_negated_sponsorship and any(k in q for k in (
        "require sponsorship", "need sponsorship", "require visa", "require immigration",
        "sponsorship for employment", "sponsorship now or in the future",
        "sponsorship in the future", "in the future require sponsorship",
        "will you in the future require", "will you now or in the future require",
        "require any visa",
    )):
        desired = "Yes" if needs_sponsorship else "No"
        opt = _match_option(options, [desired, "no", "do not require", "not require"] if not needs_sponsorship else ["yes", "require"])
        return {
            "question": q_raw,
            "answer": opt or desired,
            "category": "work_authorization",
            "confidence": "high",
        }

    # 4c. Questions asking if the candidate is legally authorized/eligible to work
    if any(k in q for k in (
        "authorized to work", "legally authorized", "work authorization",
        "right to work", "eligible to work", "legally eligible",
        "legally permitted to work", "permitted to work",
    )):
        opt = _match_option(options, ["yes", "authorized", "u.s. citizen", "us citizen", "citizen", "permanent resident"])
        return {
            "question": q_raw,
            "answer": opt or ("Yes" if options is not None or "?" in q_raw or ftype in ("select", "combobox", "radio") else work_auth),
            "category": "work_authorization",
            "confidence": "high",
        }

    if (
        any(k in q for k in ("sponsorship", "h-1b", "h1b", "cpt", "immigration"))
        or ("visa" in q and not any(t in q for t in ("travel", "company events", "meet in person", "vaccinations")))
        or (re.search(r"\bopt\b", q) and not re.search(r"\bopt[- ](out|in)\b", q))
    ):
        desired = "Yes" if needs_sponsorship else "No"
        opt = _match_option(options, [desired, "no", "do not require", "not require"] if not needs_sponsorship else ["yes", "require"])
        return {
            "question": q_raw,
            "answer": opt or desired,
            "category": "work_authorization",
            "confidence": "high",
        }

    if any(k in q for k in ("security clearance", "active clearance", "ts/sci", "secret clearance")):
        has_clearance = "clearance" in master_resume.lower() or "clearance" in summary.lower()
        ans = "Yes" if has_clearance else "No"
        opt = _match_option(options, [ans, "none", "no"])
        return {
            "question": q_raw,
            "answer": opt or ans,
            "category": "work_authorization",
            "confidence": "high" if has_clearance else "medium",
        }

    # 4.5 Workday / ATS Structured Work Experience Card Fields (Work Experience 1 = Hyperice, Work Experience 2 = Best Buy)
    # Evaluated BEFORE Location & Education Date rules so "Location (Work Experience 1)" -> "Watertown, MA"
    # and "Work Experience 1 Start Month/Year" -> "11" / "2025" instead of home location or school dates!
    is_work_exp_1 = "work experience 1" in q or "workexperience-1" in q
    is_work_exp_2 = "work experience 2" in q or "workexperience-2" in q
    if is_work_exp_1 or is_work_exp_2:
        if any(k in q for k in ("currently work here", "current role", "present")):
            ans = "Yes" if is_work_exp_1 else "No"
            opt = _match_option(options, [ans.lower()])
            return {"question": q_raw, "answer": opt or ans, "category": "experience", "confidence": "high"}
        if any(k in q for k in ("job title", "title", "position", "role")) and "description" not in q:
            return {
                "question": q_raw,
                "answer": "Product Service Technician" if is_work_exp_1 else "Geek Squad Field Agent",
                "category": "experience",
                "confidence": "high",
            }
        if any(k in q for k in ("company", "employer", "organization")):
            return {
                "question": q_raw,
                "answer": (current_company or "Hyperice") if is_work_exp_1 else "Best Buy",
                "category": "experience",
                "confidence": "high",
            }
        if "location" in q:
            return {
                "question": q_raw,
                "answer": "Watertown, MA" if is_work_exp_1 else "Dedham, MA",
                "category": "experience",
                "confidence": "high",
            }
        if "start" in q or "from" in q:
            if "month" in q:
                return {"question": q_raw, "answer": "11" if is_work_exp_1 else "10", "category": "experience", "confidence": "high"}
            if "year" in q:
                return {"question": q_raw, "answer": "2025", "category": "experience", "confidence": "high"}
            return {"question": q_raw, "answer": "11/2025" if is_work_exp_1 else "10/2025", "category": "experience", "confidence": "high"}
        if "end" in q or "to" in q:
            if is_work_exp_1:
                return {"question": q_raw, "answer": "", "category": "experience", "confidence": "high"}
            if "month" in q:
                return {"question": q_raw, "answer": "10", "category": "experience", "confidence": "high"}
            if "year" in q:
                return {"question": q_raw, "answer": "2026", "category": "experience", "confidence": "high"}
            return {"question": q_raw, "answer": "10/2026", "category": "experience", "confidence": "high"}
        if any(k in q for k in ("description", "summary", "responsibilities", "duties")):
            desc_val = (
                "Executed systematic hardware diagnostics and root-cause analysis on complex electromechanical devices and PCBs. "
                "Administered Microsoft Dynamics 365 CRM workflows to optimize ticket routing, RMA tracking, and SLA adherence. "
                "Built IT workflow automation with Power Automate syncing CRM data with SharePoint and performed QA testing."
                if is_work_exp_1
                else "Administered endpoint environments, diagnosing Windows OS, Microsoft 365, and Teams software issues. "
                "Secured local networks, resolved Wi-Fi and VPN issues with high first-visit resolution rates, and implemented endpoint security patching."
            )
            return {"question": q_raw, "answer": desc_val, "category": "experience", "confidence": "high"}

    # 5. Location / Relocation / Country / City / State / Postal / Street
    if any(k in q for k in ("work environment", "work setting", "preferred work style", "workplace preference")):
        opt = _match_option(options, ["any of these", "any", "fully remote", "remote", "hybrid", "flexible"])
        return {
            "question": q_raw,
            "answer": opt or "Remote / Hybrid",
            "category": "location",
            "confidence": "high",
        }
    if any(k in q for k in ("relocat", "willing to move", "open to moving", "willing to move to")):
        willing_relocate = bool(profile_data.get("willing_to_relocate", False))
        if willing_relocate:
            opt = _match_option(options, ["yes", "open", "willing"])
            ans = opt or "Yes"
        else:
            opt = _match_option(options, ["no", "not willing", "unable", "decline", "prefer not"])
            ans = opt or "No"
        return {
            "question": q_raw,
            "answer": ans,
            "category": "location",
            "confidence": "high",
        }
    if any(k in q for k in (
        "commute to", "work on-site", "work onsite",
        "work in the office", "days a week", "in-office", "in office", "residing in",
        "hybrid schedule", "workplace arrangement", "work arrangement", "remote / hybrid",
    )):
        wp = (job_data.get("workplace_type") or "remote").lower()
        opt = _match_option(options, ["yes", "open", "willing"])
        return {
            "question": q_raw,
            "answer": opt or ("Yes" if wp in ("remote", "hybrid") or options is not None or "?" in q_raw else "Yes, open to hybrid / local commute"),
            "category": "location",
            "confidence": "high",
        }

    # Separate Zip / Postal Code field (never paste location or essay if unknown)
    if re.search(r"\b(?:zip|postal)(?:\s*/\s*(?:zip|postal))?\s*code\b|\bzipcode\b|^zip$|^postal$|^zip\s*/\s*postal$|^postal\s*/\s*zip$", q):
        zip_val = (profile_data.get("zip_code") or profile_data.get("postal_code") or "").strip()
        return {
            "question": q_raw,
            "answer": zip_val,
            "category": "location",
            "confidence": "high" if zip_val else "manual_needed",
        }

    # Optional Address Line 2 / Apt / Suite (skip silently if not required; never match "unit tests" or essays!)
    if (
        ftype != "textarea"
        and len(q) <= 55
        and "unit test" not in q
        and "business unit" not in q
        and re.search(r"\baddress\s*(?:line\s*)?2\b|\b(?:apt|apartment|suite|unit|bldg)\b", q)
    ):
        addr2_val = (profile_data.get("address_line_2") or "").strip()
        return {
            "question": q_raw,
            "answer": addr2_val,
            "category": "location",
            "confidence": "high" if (addr2_val or not required) else "manual_needed",
        }

    # Separate Street / Mailing Address field (strict — avoids "address a problem" or "address gaps")
    if re.search(r"\b(?:street|mailing|home|residential|physical|current)\s+address\b|^address(?:\s*(?:line\s*)?1)?$|^address\s*(?:line\s*)?1\b", q):
        addr_val = (profile_data.get("street_address") or "").strip()
        return {
            "question": q_raw,
            "answer": addr_val,
            "category": "location",
            "confidence": "high" if addr_val else "manual_needed",
        }

    # Separate State / Province field (strict — NEVER matches "please state your..." or "decline to state"!)
    if (
        q in (
            "state", "state/province", "state / province", "state/province/region",
            "state / province / region", "province", "state of residence", "us state",
            "state or province", "home state", "current state", "your state", "your current state",
            "your home state", "region/state",
        )
        or re.search(
            r"^(?:your\s+)?(?:current\s+|home\s+|mailing\s+|residential\s+)?state(?:\s*/\s*province(?:\s*/\s*region)?)?$|\b(?:which|what|your)\s+(?:current\s+|u\.?s\.?\s+)?state\b|\bstate\s*/\s*province\b|\bstate\s+of\s+residence\b|\bstate\s+or\s+province\b",
            q,
        )
    ):
        opt = _match_option(options, [state_full, state_abbr, "massachusetts", "ma"])
        return {
            "question": q_raw,
            "answer": opt or state_full or state_abbr or "Massachusetts",
            "category": "location",
            "confidence": "high",
        }

    # Separate City field
    if (
        q in (
            "city", "city/town", "city / town", "town", "town/city",
            "current city", "home city", "your city", "your current city", "your home city",
            "city of residence",
        )
        or re.search(
            r"^(?:your\s+)?(?:current\s+|home\s+|mailing\s+|residential\s+)?city(?:\s*/\s*town)?$|\b(?:which|what|your)\s+(?:current\s+)?city\b",
            q,
        )
    ):
        opt = _match_option(options, [city_only, clean_location, "boston"])
        return {
            "question": q_raw,
            "answer": opt or city_only or "Boston",
            "category": "location",
            "confidence": "high",
        }

    # Nationality / Citizenship (e.g. Canonical "Please indicate your nationality:*", "Country of citizenship")
    if any(k in q for k in ("nationality", "citizenship", "country of citizenship", "citizen of")):
        # Check if options look like demonyms ("American", "British", "Canadian") vs country names ("United States")
        opts_low = [o.lower().strip() for o in (options or []) if o]
        has_demonym = any(o in ("american", "british", "canadian", "indian", "german", "french") for o in opts_low)
        real_pats = (
            ["american", "united states", "united states of america", "u.s. citizen", "us citizen", "usa", "u.s.", "us"]
            if has_demonym or "nationality" in q
            else ["united states of america", "united states", "u.s. citizen", "us citizen", "american", "usa", "u.s.", "us"]
        )
        opt = _match_option(options, real_pats) or _match_option(options, ["prefer not to say", "decline to self-identify", "decline"])
        is_yn_cit = is_yes_no_options or any(k in q for k in ("are you a u.s. citizen", "are you a us citizen", "are you a citizen of the united states"))
        return {
            "question": q_raw,
            "answer": opt or ("Yes" if is_yn_cit else ("American" if "nationality" in q else "United States")),
            "category": "location",
            "confidence": "high",
        }

    if any(k in q for k in ("country", "united states", "reside in the us", "based in the us", "located in the us")):
        country_pats = []
        if state_full:
            country_pats.extend([
                f"united states of america - {state_full.lower()}",
                f"united states - {state_full.lower()}",
                f"usa - {state_full.lower()}",
                f"us - {state_full.lower()}",
            ])
        country_pats.extend(["united states of america", "united states", "usa", "u.s.", "us", "yes"])
        opt = _match_option(options, country_pats)
        is_yn_q = any(k in q for k in ("reside in", "based in", "located in", "are you in", "do you live in"))
        return {
            "question": q_raw,
            "answer": opt or ("Yes" if is_yn_q else "United States"),
            "category": "location",
            "confidence": "high",
        }

    if any(k in q for k in (
        "city, state", "city/state", "current location", "location",
        "place of residence", "residence", "where are you based",
        "where do you live", "where you live", "where are you located",
        "time zone", "timezone",
    )):
        if "time zone" in q or "timezone" in q:
            opt = _match_option(options, ["eastern", "est", "edt", "et", "utc-5", "america/new_york"])
            return {"question": q_raw, "answer": opt or "Eastern Time (ET)", "category": "location", "confidence": "high"}
        loc_val = clean_location or "Boston, MA"
        opt = _match_option(options, [loc_val, city_only, state_full, state_abbr, "boston", "massachusetts", "remote", "united states"])
        return {
            "question": q_raw,
            "answer": opt or loc_val,
            "category": "location",
            "confidence": "high" if location else "medium",
        }

    # Remote Connectivity / High-Speed Internet / Equipment Requirements
    if any(k in q for k in (
        "internet connection", "high-speed internet", "download and", "upload speeds",
        "mbps", "working remotely?", "meet this requirement while working remotely",
        "reliable high-speed", "vpn access", "home office",
    )):
        opt = _match_option(options, ["yes", "meet requirement", "agree", "i am able"])
        return {
            "question": q_raw,
            "answer": opt or "Yes",
            "category": "remote_requirements",
            "confidence": "high",
        }

    # 6. Compensation & Salary Expectations
    if any(k in q for k in ("salary expectations align", "align with the posted salary", "within the posted salary", "posted salary range", "salary expectations within", "comfortable with the salary", "comfortable with the compensation")):
        opt = _match_option(options, ["yes", "align", "agree"])
        return {
            "question": q_raw,
            "answer": opt or "Yes",
            "category": "compensation",
            "confidence": "high",
        }

    if any(k in q for k in (
        "salary", "compensation", "pay expectation", "desired pay", "hourly rate",
        "annual base", "expected pay", "base pay", "expect to be paid", "expected to be paid",
        "be paid", "pay range",
    )):
        if is_yes_no_options:
            opt_yn = _match_option(options, ["yes", "acceptable", "agree"])
            if opt_yn:
                return {"question": q_raw, "answer": opt_yn, "category": "compensation", "confidence": "high"}

        sal_ans = desired_salary
        if not sal_ans:
            s_min = job_data.get("salary_min")
            s_max = job_data.get("salary_max")
            if s_min and s_max:
                sal_ans = f"${int(s_min):,} - ${int(s_max):,}"
            elif s_min:
                sal_ans = f"${int(s_min):,}"
            elif app_kit and app_kit.get("salary_line"):
                sal_ans = app_kit["salary_line"]
            else:
                sal_ans = "$70,000"
        if ftype == "number" or "hourly" in q:
            nums = [int(n) for n in re.findall(r"\d+", sal_ans.replace(",", "")) if int(n) >= 1000]
            if "hourly" in q:
                hr_val = str(round((nums[0] if nums else 70000) / 2080))
                return {"question": q_raw, "answer": hr_val if ftype == "number" else f"${hr_val}/hr", "category": "compensation", "confidence": "high"}
            num_val = str(nums[0]) if nums else "70000"
            return {"question": q_raw, "answer": num_val, "category": "compensation", "confidence": "high"}
        return {
            "question": q_raw,
            "answer": sal_ans,
            "category": "compensation",
            "confidence": "high",
        }

    # 7. Notice Period / Start Date / Availability
    # Exclude education/history date components ("Start date year", "Start date month", "Start date day",
    # "School start date", "Education start date") so they fall through cleanly to Rule 9 Education Dates!
    is_edu_or_part_date = any(
        k in q for k in (
            "start date year", "start date month", "start date day",
            "start year", "start month", "start day",
            "end date year", "end date month", "end date day",
            "education start", "school start", "college start", "university start",
            "degree start", "middlesex", "lowell",
        )
    )
    if not is_edu_or_part_date and any(k in q for k in ("notice period", "when can you start", "start date", "earliest start", "availability", "available to start", "available for", "date available")):
        if ftype == "date":
            iso_date = (date.today() + timedelta(days=14)).isoformat()
            return {"question": q_raw, "answer": iso_date, "category": "availability", "confidence": "high"}
        opt = _match_option(options, ["yes", notice_period, "2 weeks", "two weeks", "immediately", "immediate", "1-2 weeks", "less than 2 weeks"])
        return {
            "question": q_raw,
            "answer": opt or ("Yes" if "available for" in q or is_yes_no_options else notice_period),
            "category": "availability",
            "confidence": "high",
        }

    if ftype == "date" and any(k in q for k in ("today", "date signed", "signature date", "current date")):
        return {"question": q_raw, "answer": date.today().isoformat(), "category": "compliance", "confidence": "high"}

    # 8. Years of Experience
    if any(k in q for k in ("years of experience", "how many years", "years working with", "years of professional", "years have you", "experience level")):
        years = "3"
        for sk_name, prof in skill_map.items():
            if sk_name and len(sk_name) >= 2 and re.search(r"\b" + re.escape(sk_name) + r"\b", q):
                years = "5" if prof == "expert" else ("3" if prof == "intermediate" else "1")
                break
        if is_yes_no_options:
            opt_yn = _match_option(options, ["yes"])
            return {"question": q_raw, "answer": opt_yn or "Yes", "category": "experience", "confidence": "high"}
        opt = _match_option(options, [f"{years}", f"{years} years", "3-5", "2-4", "1-3", "3+", "2+", "entry", "junior"])
        ans = opt or (years if ftype == "number" else f"{years}+ years")
        return {
            "question": q_raw,
            "answer": ans,
            "category": "experience",
            "confidence": "high",
        }

    # 9. Education / Degree / University / School / Discipline / Start & End Dates
    # Primary school: University of Massachusetts Lowell (2016 - 2018, default Jan 1)
    # Secondary school: Middlesex Community College (2015 - 2026, default Jan 1)
    is_secondary_school = any(k in q for k in ("middlesex", "school 2", "education 2", "college 2", "secondary school"))
    edu_start_year = "2015" if is_secondary_school else "2016"
    edu_end_year = "2026" if is_secondary_school else "2018"

    if any(k in q for k in ("high school", "ged", "high-school")):
        opt = _match_option(options, ["yes", "completed", "graduated"])
        return {"question": q_raw, "answer": opt or "Yes", "category": "education", "confidence": "high"}

    if q in ("school", "university", "college", "school name", "university name", "institution") or (
        any(k in q for k in ("school", "university", "institution"))
        and not is_yes_no_options
        and "do you have" not in q
        and not any(d in q for d in ("start date", "end date", "start year", "end year", "start month", "end month", "graduation", "grad date"))
    ):
        if is_secondary_school:
            opt = _match_option(
                options,
                ["middlesex community college", "middlesex community", "middlesex"],
            ) or _match_option(options, ["other"])
            return {
                "question": q_raw,
                "answer": opt or "Middlesex Community College",
                "category": "education",
                "confidence": "high",
            }
        opt = _match_option(
            options,
            [
                "university of massachusetts - lowell",
                "university of massachusetts lowell",
                "university of massachusetts, lowell",
                "university of massachusetts (lowell)",
                "umass lowell",
                "umass - lowell",
                "massachusetts - lowell",
                "massachusetts lowell",
                "lowell",
            ],
        ) or _match_option(options, ["university of massachusetts", "other"])
        return {
            "question": q_raw,
            "answer": opt or "University of Massachusetts Lowell",
            "category": "education",
            "confidence": "high",
        }
    if q in ("discipline", "major", "field of study", "area of study") or any(k in q for k in ("discipline", "field of study", "area of study", "major")):
        if is_secondary_school:
            opt = _match_option(options, ["liberal studies", "liberal arts", "general studies", "other"])
            return {
                "question": q_raw,
                "answer": opt or "Liberal Studies",
                "category": "education",
                "confidence": "high",
            }
        opt = _match_option(options, ["mathematics", "computer science", "math", "mathematics & computer science", "information technology", "software engineering", "engineering", "other"])
        return {
            "question": q_raw,
            "answer": opt or ("Mathematics" if "field of study" in q else "Mathematics & Computer Science"),
            "category": "education",
            "confidence": "high",
        }
    if any(k in q for k in ("start date year", "start year", "from year", "attended from year", "year started", "first year attended", "education 1 from", "education 2 from")):
        opt = _match_option(options, [edu_start_year])
        return {
            "question": q_raw,
            "answer": opt or edu_start_year,
            "category": "education",
            "confidence": "high",
        }
    if any(k in q for k in ("end date year", "end year", "graduation year", "year of graduation", "to year", "attended to year", "year ended", "year graduated", "last year attended", "education 1 to", "education 2 to", "actual or expected")):
        opt = _match_option(options, [edu_end_year])
        return {
            "question": q_raw,
            "answer": opt or edu_end_year,
            "category": "education",
            "confidence": "high",
        }
    if any(k in q for k in ("start date month", "start month", "end date month", "end month", "graduation month", "from month", "to month")):
        opt = _match_option(options, ["january", "jan", "01", "1"])
        return {
            "question": q_raw,
            "answer": opt or "January",
            "category": "education",
            "confidence": "high",
        }
    if any(k in q for k in ("start date day", "start day", "end date day", "end day", "graduation day")):
        opt = _match_option(options, ["1", "01"])
        return {
            "question": q_raw,
            "answer": opt or "1",
            "category": "education",
            "confidence": "high",
        }
    if any(k in q for k in ("education start date", "school start date", "college start date", "university start date", "degree start date", "attended from")):
        if ftype == "date":
            return {"question": q_raw, "answer": f"{edu_start_year}-01-01", "category": "education", "confidence": "high"}
        opt = _match_option(options, [f"january 1, {edu_start_year}", f"january {edu_start_year}", f"01/01/{edu_start_year}", f"{edu_start_year}-01-01", edu_start_year])
        return {
            "question": q_raw,
            "answer": opt or f"01/01/{edu_start_year}",
            "category": "education",
            "confidence": "high",
        }
    if any(k in q for k in ("graduation date", "grad date", "when did you graduate", "expected graduation", "date of graduation", "education end date", "school end date", "college end date", "university end date", "attended to")):
        if ftype == "date":
            return {"question": q_raw, "answer": f"{edu_end_year}-01-01", "category": "education", "confidence": "high"}
        opt = _match_option(options, [f"january 1, {edu_end_year}", f"january {edu_end_year}", f"01/01/{edu_end_year}", f"{edu_end_year}-01-01", edu_end_year, "graduated", "already graduated"])
        return {
            "question": q_raw,
            "answer": opt or f"January 1, {edu_end_year}",
            "category": "education",
            "confidence": "high",
        }
    if any(k in q for k in ("gpa", "grade point average", "cumulative gpa", "overall gpa")):
        opt = _match_option(options, ["3.5", "3.5 - 4.0", "3.0 - 3.5", "3.5+", "3.0+", "n/a", "na"])
        return {
            "question": q_raw,
            "answer": opt or "3.5",
            "category": "education",
            "confidence": "high",
        }
    if any(k in q for k in ("highest level of education", "degree", "education level", "bachelor", "college")):
        if is_yes_no_options or q.startswith(("do you have", "have you completed", "have you earned", "have you obtained")):
            opt = _match_option(options, ["yes"])
            return {"question": q_raw, "answer": opt or "Yes", "category": "education", "confidence": "high"}
        if is_secondary_school:
            opt = _match_option(
                options,
                [
                    "associates", "associate's", "associate's degree", "associates degree",
                    "associate of arts", "associate of science", "associate",
                    "a.a.", "a.s.", "aa", "as", "2-year",
                ],
            )
            return {
                "question": q_raw,
                "answer": opt or "Associates",
                "category": "education",
                "confidence": "high",
            }
        # Prefer Bachelor of Arts (actual BA in Mathematics degree) & generic Bachelor's / Bachelors
        # BEFORE broad "bachelor" so Workday never picks "Bachelor of Commerce" or "Bachelor of Architecture"!
        opt = _match_option(
            options,
            [
                "bachelor of arts", "bachelor of arts (b.a.)", "bachelor of arts (ba)",
                "bachelor's degree", "bachelors degree", "bachelor's", "bachelors",
                "b.a.", "ba", "bachelor of science", "b.s.", "bs",
                "4-year", "undergraduate",
            ],
        ) or _match_option(options, ["bachelor", "college", "yes"])
        return {
            "question": q_raw,
            "answer": opt or "Bachelor of Arts",
            "category": "education",
            "confidence": "high",
        }

    # 9.5 Workday / ATS Structured Work Experience & Skills Fields
    # Handles expanded Work Experience cards (Work Experience 1 = Hyperice, Work Experience 2 = Best Buy)
    # and Skills / "Type to Add Skills" inputs.
    if any(k in q for k in ("type to add skills", "add skills", "technical skills", "your skills")) or q == "skills":
        top_skills = [
            "Python", "TypeScript", "JavaScript", "React", "SQL", "FastAPI", "Git", "Linux",
        ]
        # Prefer skills from candidate's inventory when available
        if skill_map:
            ordered = []
            for preferred in ("python", "typescript", "javascript", "react", "sql", "fastapi", "git", "linux", "playwright", "pytest", "docker", "postgresql"):
                if preferred in skill_map:
                    ordered.append(preferred.upper() if preferred == "sql" else ("FastAPI" if preferred == "fastapi" else ("TypeScript" if preferred == "typescript" else ("JavaScript" if preferred == "javascript" else preferred.title()))))
            for sk in top_skills:
                if sk.lower() not in {x.lower() for x in ordered}:
                    ordered.append(sk)
            top_skills = ordered[:8]
        return {
            "question": q_raw,
            "answer": ", ".join(top_skills),
            "category": "skills",
            "confidence": "high",
        }

    if any(k in q for k in ("i currently work here", "currently work here")):
        opt = _match_option(options, ["yes", "true"])
        return {"question": q_raw, "answer": opt or "Yes", "category": "experience", "confidence": "high"}

    if q in ("role description", "job description", "position description", "responsibilities"):
        return {
            "question": q_raw,
            "answer": (
                "Executed systematic hardware diagnostics and root-cause analysis on complex electromechanical devices and PCBs. "
                "Administered Microsoft Dynamics 365 CRM workflows to optimize ticket routing, RMA tracking, and SLA adherence. "
                "Built IT workflow automation with Power Automate syncing CRM data with SharePoint and performed QA testing."
            ),
            "category": "experience",
            "confidence": "high",
        }

    # 10. Current Company / Current Title
    if any(k in q for k in (
        "current title", "current job title", "most recent title", "current role",
        "headline", "position title", "role title", "job title",
    )) or q in ("title", "position"):
        return {
            "question": q_raw,
            "answer": title,
            "category": "experience",
            "confidence": "high",
        }
    if any(k in q for k in (
        "current company", "current employer", "most recent employer", "most recent company",
        "company name", "employer name", "organization name", "business name",
        "name of employer", "name of company",
    )) or q in ("company", "employer", "organization"):
        return {
            "question": q_raw,
            "answer": current_company,
            "category": "experience",
            "confidence": "high",
        }

    # 11. Essential Job Functions (ADA) / Previously employed / Applied before / Government / Non-compete / Accommodations
    # MUST be evaluated BEFORE the general "accommodation" rule so "Can you perform the essential functions
    # with or without reasonable accommodation?" answers "Yes" (NOT "No"!).
    if any(k in q for k in (
        "essential functions", "essential duties", "essential job functions",
        "essential requirements of the", "independently perform",
        "perform the duties of the position", "perform the duties of this",
        "perform the job functions", "perform the tasks",
    )):
        opt = _match_option(options, ["yes", "i am able", "able", "agree"])
        return {
            "question": q_raw,
            "answer": opt or "Yes",
            "category": "compliance",
            "confidence": "high",
        }

    if any(k in q for k in ("accommodation", "accessible", "interview process more accessible", "accessible and inclusive")):
        opt = _match_option(options, ["i do not require accommodations", "no accommodations needed", "no", "none", "not require"])
        return {
            "question": q_raw,
            "answer": opt or "I do not require accommodations",
            "category": "accommodations",
            "confidence": "high",
        }
    if any(k in q for k in (
        "previously worked", "ever worked for", "ever worked at", "ever been employed",
        "previously employed", "previously been employed", "been employed at", "been employed by",
        "former employee", "applied before", "previously applied", "non-compete", "noncompete",
        "non-disclosure", "non-solicit", "restrictive covenant", "government official",
        "related to anyone", "family member working", "relative working", "conflict of interest",
        "affiliated with", "worked for us",
    )):
        opt = _match_option(options, ["no", "never", "none", "n/a", "neither"])
        return {
            "question": q_raw,
            "answer": opt or "No",
            "category": "compliance",
            "confidence": "high",
        }
    if any(k in q for k in ("at least 18", "18 years of age", "18 years old", "legal age")):
        opt = _match_option(options, ["yes"])
        return {
            "question": q_raw,
            "answer": opt or "Yes",
            "category": "compliance",
            "confidence": "high",
        }

    # Background Check / Drug Screening / Criminal History
    if any(k in q for k in ("background check", "background screening", "drug test", "drug screen", "substance test", "pre-employment background")):
        opt = _match_option(options, ["yes", "i agree", "willing", "consent", "accept"])
        return {
            "question": q_raw,
            "answer": opt or "Yes",
            "category": "background_check",
            "confidence": "high",
        }
    if any(k in q for k in ("convicted of a felony", "criminal conviction", "criminal history")):
        opt = _match_option(options, ["no", "decline", "prefer not"])
        return {
            "question": q_raw,
            "answer": opt or "No",
            "category": "background_check",
            "confidence": "high",
        }

    # 12. EEO / Voluntary Self-Identification (Gender, Race, Ethnicity, Veteran, Disability)
    # CRITICAL: Always match real candidate values BEFORE checking "Prefer not to say" / "Decline" fallbacks,
    # so exact-match Pass 1 on "Prefer not to say" NEVER overrides a real option like "White / European"!
    _EEO_DECLINE_FALLBACKS = [
        "decline to self-identify", "decline to state", "i do not wish to answer",
        "i don't wish to answer", "prefer not to say", "prefer not to answer",
        "choose not to disclose", "decline",
    ]

    if (re.search(r"\b(?:gender|sex)\b", q)) and "sexual orientation" not in q:
        opt = _match_option(options, ["male", "man", "cisgender male", "he/him", "he/him/his"]) or _match_option(options, _EEO_DECLINE_FALLBACKS)
        return {
            "question": q_raw,
            "answer": opt or "Male",
            "category": "eeo",
            "confidence": "high",
        }

    # Race / Ethnicity (evaluated before standalone Hispanic check so options containing Latino don't hijack Race)
    if any(k in q for k in ("race", "ethnicity", "ethnic origin", "racial", "demographic")):
        opt = _match_option(
            options,
            [
                "white (not hispanic or latino)", "white / european", "white/european",
                "white - european", "white (non-hispanic)", "white", "caucasian", "european",
            ],
        ) or _match_option(options, _EEO_DECLINE_FALLBACKS)
        return {
            "question": q_raw,
            "answer": opt or "White (Not Hispanic or Latino)",
            "category": "eeo",
            "confidence": "high",
        }

    # Hispanic / Latino ethnicity check (standalone question)
    if any(k in q for k in ("hispanic", "latino", "latinx")):
        opt = _match_option(
            options,
            ["no", "not hispanic", "not hispanic or latino", "no, i am not", "no, not hispanic"],
        ) or _match_option(options, _EEO_DECLINE_FALLBACKS)
        return {
            "question": q_raw,
            "answer": opt or "No",
            "category": "eeo",
            "confidence": "high",
        }

    # Veteran Status
    if any(k in q for k in ("veteran", "military")):
        opt = _match_option(
            options,
            [
                "i am not a protected veteran", "no, i am not a protected veteran", "not a protected veteran",
                "not a veteran", "i am not a veteran", "no",
            ],
        ) or _match_option(options, _EEO_DECLINE_FALLBACKS)
        return {
            "question": q_raw,
            "answer": opt or "I am not a protected veteran",
            "category": "eeo",
            "confidence": "high",
        }

    # Disability Status
    if any(k in q for k in ("disability", "handicap", "impairment")):
        opt = _match_option(
            options,
            [
                "no, i do not have a disability", "no, i don't have a disability",
                "no, i do not have a disability and have not had one in the past",
                "i do not have a disability", "no disability", "no",
            ],
        ) or _match_option(options, _EEO_DECLINE_FALLBACKS)
        return {
            "question": q_raw,
            "answer": opt or "No, I do not have a disability",
            "category": "eeo",
            "confidence": "high",
        }

    if any(k in q for k in ("sexual orientation", "lgbtq", "transgender")):
        opt = _match_option(
            options,
            [
                "no", "heterosexual", "straight",
                "decline to self-identify", "i do not wish to answer", "prefer not to say",
            ],
        )
        return {
            "question": q_raw,
            "answer": opt or "Decline to self-identify",
            "category": "eeo",
            "confidence": "high",
        }

    # 13. Motivation / Why This Company / Why This Role / Cover Letter / Summary
    if any(k in q for k in ("passionate about testing", "passionate about qa", "quality assurance", "passion for qa", "passion for testing", "testing and qa", "why qa", "why testing")):
        qa_ans = (
            "I am passionate about Testing and QA because robust quality engineering is what transforms complex software into reliable, trustworthy systems. "
            "I thrive on designing thorough test strategies, isolating edge cases early, and writing automated tests in Python and modern frameworks to ensure "
            "end-users experience seamless, defect-free products. Combining my hardware diagnostic precision with software quality methodologies gives me a natural "
            "drive for uncovering root causes and continuously elevating software reliability."
        )
        return {
            "question": q_raw,
            "answer": qa_ans,
            "category": "motivation",
            "confidence": "high",
        }

    if any(k in q for k in (
        "not obvious from your resume", "isn't obvious from your resume", "not on your resume",
        "share about yourself", "tell us something about yourself", "outside of your resume", "more about yourself",
    )):
        share_ans = (
            "Outside of my resume bullets, I have an innate curiosity for reverse-engineering complex systems and removing friction through automated tooling. "
            "Whether I am experimenting with local AI workflows, optimizing developer pipelines, or diagnosing intricate hardware-software interfaces, I bring "
            "a disciplined diagnostic mindset, strong technical empathy, and genuine enthusiasm for collaborative team problem-solving."
        )
        return {
            "question": q_raw,
            "answer": share_ans,
            "category": "about_me",
            "confidence": "high",
        }

    if any(k in q for k in ("why do you want", "why are you interested", "what excites you", "why this role", f"why {company.lower()}", "what draws you", "passionate about", "passion for")):
        why_ans = (
            (app_kit or {}).get("why_hook")
            or f"I am drawn to {company}'s technical mission and the opportunity to contribute to the {job_title} role using my hands-on experience in {skills_str}. {summary}".strip()
        )
        return {
            "question": q_raw,
            "answer": why_ans,
            "category": "motivation",
            "confidence": "high",
        }

    if any(k in q for k in (
        "cover letter", "additional information", "anything else",
        "note to hiring", "message to hiring", "message to the hiring",
        "hiring manager", "hiring team", "about your interest",
        "interest working", "interest in working",
    )) or (
        ftype == "textarea" and any(k in q for k in ("professional summary", "profile summary", "summary"))
    ):
        cl_ans = (
            (app_kit or {}).get("why_hook")
            or f"Thank you for considering my application for {job_title} at {company}. With strong experience in {skills_str}, I am excited to help deliver reliable, high-impact solutions for your team."
        )
        return {
            "question": q_raw,
            "answer": cl_ans,
            "category": "cover_letter",
            "confidence": "high",
        }

    # 14. Technical Project / Experience Open-Ended Prompts (only for textareas or explicit prompt questions, NOT Yes/No radios)
    if any(k in q for k in (
        "describe a project", "technical project", "relevant project", "project or system",
        "challenging problem", "technical challenge", "tell us about", "proud of", "have you built",
    )):
        proj_ans = (
            f"In my work as a {title}, I architected and delivered production systems leveraging {skills_str}—"
            f"focusing on reliability, automated testing, and clean API design. {summary}".strip()
        )
        return {
            "question": q_raw,
            "answer": proj_ans,
            "category": "technical_open_ended",
            "confidence": "high",
        }

    if "experience with" in q:
        if is_yes_no_options:
            # Check if any candidate skill matches the question
            has_skill = any(sk and len(sk) >= 2 and re.search(r"\b" + re.escape(sk) + r"\b", q) for sk in skill_map.keys())
            if has_skill:
                opt = _match_option(options, ["yes"])
                return {"question": q_raw, "answer": opt or "Yes", "category": "experience", "confidence": "high"}
            # Unknown skill Yes/No: don't guess!
            return {"question": q_raw, "answer": "", "category": "custom", "confidence": "manual_needed"}
        if ftype == "textarea":
            proj_ans = (
                f"In my work as a {title}, I have hands-on experience leveraging {skills_str} to design, test, "
                f"and ship reliable production software. {summary}".strip()
            )
            return {"question": q_raw, "answer": proj_ans, "category": "technical_open_ended", "confidence": "medium"}

    # 15. Specific Cultural / Ranking / Short Stints Custom Prompts
    if any(k in q for k in ("coffee", "wi-fi", "wifi")) and any(k in q for k in ("coworkers", "snacks", "being right")):
        ranking_ans = (
            "1. Wi-Fi: High-speed, reliable connectivity is foundational for remote engineering, team collaboration, and shipping code.\n"
            "2. Good coworkers: A supportive, communicative team drives collective problem-solving, code quality, and engineering velocity.\n"
            "3. Coffee: Essential fuel for sustained focus during deep engineering sessions.\n"
            "4. Snacks: Great productivity booster for long problem-solving stretches.\n"
            "5. Being right: Delivering the right technical solution for the team and product matters far more than individual ego."
        )
        return {
            "question": q_raw,
            "answer": ranking_ans,
            "category": "culture_fit",
            "confidence": "high",
        }

    if any(k in q for k in ("short stints", "gaps in your resume", "gap in employment", "clarify about your previous experience", "taken a break to travel")):
        gaps_ans = (
            "I have a continuous record of technical growth and hands-on engineering experience across hardware diagnostics, "
            "systems administration, and full-stack software development with no unexplained employment gaps."
        )
        return {
            "question": q_raw,
            "answer": gaps_ans,
            "category": "experience_clarification",
            "confidence": "high",
        }

    # 16. Check pre-drafted screening_answers from Hadoku application_kit
    if app_kit and app_kit.get("screening_answers"):
        for item in app_kit["screening_answers"]:
            kit_q = (item.get("q") or "").lower()
            kit_a = (item.get("a") or "").strip()
            if kit_q and kit_a and (kit_q in q or q in kit_q):
                return {
                    "question": q_raw,
                    "answer": kit_a,
                    "category": "screening",
                    "confidence": "high",
                }

    # 17. Unrecognized custom question: NEVER paste generic essays into short inputs or pick options[0] blindly!
    if options is not None or ftype in ("select", "combobox", "radio", "checkbox", "number", "date", "tel", "email", "url"):
        return {
            "question": q_raw,
            "answer": "",
            "category": "custom",
            "confidence": "manual_needed",
        }

    # For unrecognized short single-line text inputs, leave empty and flag manual_needed so we never put wrong info in a box!
    if ftype != "textarea":
        return {
            "question": q_raw,
            "answer": "",
            "category": "custom",
            "confidence": "manual_needed",
        }

    # For unrecognized open-ended textareas, provide a draft in Q&A bank but mark manual_needed so autofill flags it cleanly
    fallback_ans = (
        f"As a {title} with experience in {skills_str}, I have consistently delivered scalable, well-tested solutions "
        f"that align with {company}'s requirements for the {job_title} position."
    )
    return {
        "question": q_raw,
        "answer": fallback_ans,
        "category": "custom",
        "confidence": "manual_needed",
    }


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
            profile_data=profile_dict if "profile_dict" in locals() else profile_data,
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
                    for tok in ln.split(":", 1)[1].split(","):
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
    top_role = scored_roles[0][1] if scored_roles else None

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
