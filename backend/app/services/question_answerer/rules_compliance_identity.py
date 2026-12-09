import re
from typing import Any, Dict, Optional
from .profile_helpers import QuestionContext, _match_option


def match_compliance_and_identity(ctx: QuestionContext) -> Optional[Dict[str, Any]]:
    """
    Evaluates Rules 0.0 through 4 in strict priority order:
    0.0 Restrictive Covenants -> 0. Consent/SMS -> 1. Referral -> 2. Contact -> 3. Links -> 4. Work Auth.
    """
    q_raw = ctx.q_raw
    q = ctx.q
    ftype = ctx.ftype
    required = ctx.required
    options = ctx.options
    job_data = ctx.job_data
    full_name = ctx.full_name
    first_name = ctx.first_name
    last_name = ctx.last_name
    email = ctx.email
    phone = ctx.phone
    linkedin = ctx.linkedin
    github = ctx.github
    portfolio = ctx.portfolio
    work_auth = ctx.work_auth
    master_resume = ctx.master_resume
    summary = ctx.summary
    is_yes_no_options = ctx.is_yes_no_options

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

    # 0.1 Conditional "If yes / If so / If applicable" Follow-Up Guard
    # Prevents optional/conditional follow-up textareas (e.g. "If yes, please provide name(s) and relationship(s)",
    # "If you answered yes above, please explain") from falling through to the open-ended AI project-pitch drafter!
    is_conditional_followup = bool(
        re.search(
            r"^\s*if\s+(?:yes|so|applicable|you\s+(?:answered|selected|checked)\s+yes)\b"
            r"|\bif\s+yes\s*,\s*(?:please\s+)?(?:provide|list|specify|explain|describe|state|give|share|enter)\b",
            q,
        )
    )
    if is_conditional_followup and not any(
        tech_k in q for tech_k in ("project", "github", "portfolio", "technical", "software", "programming", "experience with")
    ):
        if options is not None:
            opt = _match_option(options, ["n/a", "not applicable", "none", "no"])
            if opt:
                return {"question": q_raw, "answer": opt, "category": "conditional_na", "confidence": "high"}
        if not required:
            return {"question": q_raw, "answer": "", "category": "conditional_skip", "confidence": "high"}
        return {"question": q_raw, "answer": "N/A", "category": "conditional_na", "confidence": "high"}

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

    return None
