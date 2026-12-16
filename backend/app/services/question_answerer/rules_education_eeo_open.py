import re
from typing import Any, Dict
from .profile_helpers import QuestionContext, _match_option


def match_education_eeo_and_open(ctx: QuestionContext) -> Dict[str, Any]:
    """
    Evaluates Rules 9 through 17 in strict priority order:
    9. Education -> 9.5 Workday Skills/Exp -> 10. Current Company/Title ->
    11. ADA/Background -> 12. EEO -> 13-16. Motivation/Technical/Culture/Hadoku -> 17. Safe Fallback.
    """
    q_raw = ctx.q_raw
    q = ctx.q
    ftype = ctx.ftype
    options = ctx.options
    app_kit = ctx.app_kit
    title = ctx.title
    current_company = ctx.current_company
    summary = ctx.summary
    company = ctx.company
    job_title = ctx.job_title
    skill_map = ctx.skill_map
    skills_str = ctx.skills_str
    is_yes_no_options = ctx.is_yes_no_options

    # 9. Education / Degree / University / School / Discipline / Start & End Dates
    # Primary school: University of Massachusetts Lowell (2016 - 2018, default Jan 1)
    # Secondary school: Middlesex Community College (2015 - 2026, default Jan 1)
    is_secondary_school = any(k in q for k in ("middlesex", "school 2", "education 2", "college 2", "secondary school"))
    edu_start_year = "2015" if is_secondary_school else "2016"
    edu_end_year = "2026" if is_secondary_school else "2018"

    if (
        re.search(r"\bhigh[\s-]school\b|\bged\b", q)
        and not any(k in q for k in ("highest", "associate", "bachelor", "master", "phd", "doctorate", "education level"))
        and not (options and any(any(d in (o or "").lower() for d in ("associate", "bachelor", "master")) for o in options))
    ):
        opt = _match_option(options, ["yes", "completed", "graduated"])
        return {"question": q_raw, "answer": opt or "Yes", "category": "education", "confidence": "high"}

    if q in ("school", "university", "college", "school name", "university name", "institution") or (
        any(k in q for k in ("school", "university", "institution"))
        and not is_yes_no_options
        and "do you have" not in q
        and not any(k in q for k in ("highest", "degree", "education level", "level of education"))
        and not ("high school" in q and "name" not in q)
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
    if any(k in q for k in ("highest level of education", "highest degree", "degree", "education level", "bachelor", "college")):
        asks_yes_no_degree = is_yes_no_options or q.startswith((
            "do you have", "do you hold", "do you possess",
            "have you completed", "have you earned", "have you obtained", "have you received",
            "did you complete", "did you earn", "did you obtain", "did you receive", "did you graduate",
            "are you a graduate",
        ))
        if asks_yes_no_degree:
            # Candidate's highest achieved degree is an Associates degree (not a completed Bachelor's / Master's / PhD)
            asks_bachelor_or_higher = any(k in q for k in ("bachelor", "b.s.", "b.a.", "4-year", "four-year", "master", "phd", "doctorate"))
            if asks_bachelor_or_higher and not any(k in q for k in ("associate", "high school", "equivalent", "or equivalent", "in progress", "pursuing", "credits", "coursework")):
                opt = _match_option(options, ["no"])
                return {"question": q_raw, "answer": opt or "No", "category": "education", "confidence": "high"}
            opt = _match_option(options, ["yes"])
            return {"question": q_raw, "answer": opt or "Yes", "category": "education", "confidence": "high"}
        # Highest academically achieved level is Associates / Technical Degree
        opt = _match_option(
            options,
            [
                "associates / technical degree", "associate's / technical degree",
                "associate's degree", "associates degree", "associate degree",
                "associate of arts", "associate of science", "associates", "associate's",
                "associate", "a.a.", "a.s.", "aa", "as", "2-year", "some college",
            ],
        ) or _match_option(options, ["associate", "college", "yes"])
        return {
            "question": q_raw,
            "answer": opt or "Associates Degree",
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
        "relatives or friends", "friends or relatives", "friends or family", "family or friends",
        "any relatives", "relatives employed", "relative employed", "friends employed",
        "family member employed", "know anyone who works", "know anyone employed",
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
        why_hook = (app_kit or {}).get("why_hook")
        if why_hook:
            return {
                "question": q_raw,
                "answer": why_hook,
                "category": "motivation",
                "confidence": "high",
            }
        # Route open-ended motivation questions to the question-aware generator instead of generic boilerplate
        return {
            "question": q_raw,
            "answer": "",
            "category": "motivation",
            "confidence": "needs_generation",
        }

    # Dedicated Professional Summary / Profile Summary / Bio rule (MUST be separate from Cover Letter!)
    if (
        q in ("summary", "professional summary", "profile summary", "bio", "short bio", "about me")
        or (ftype == "textarea" and any(k in q for k in ("professional summary", "profile summary", "executive summary", "career summary", "short bio")) and "cover letter" not in q)
        or (ftype == "textarea" and re.search(r"^\s*summary\b", q) and "cover" not in q)
    ):
        clean_summary = (summary or "").strip()
        if not clean_summary:
            clean_summary = (
                f"{title} specializing in {skills_str}, building reliable backend services, "
                f"automated tooling, and full-stack software applications."
            )
        return {
            "question": q_raw,
            "answer": clean_summary,
            "category": "summary",
            "confidence": "high",
        }

    if any(k in q for k in (
        "cover letter", "additional information", "anything else",
        "note to hiring", "message to hiring", "message to the hiring",
        "hiring manager", "hiring team", "about your interest",
        "interest working", "interest in working",
    )):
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

    # 14. Technical Project / Experience Open-Ended Prompts -> delegate to Question-Aware Generator
    if any(k in q for k in (
        "describe a project", "technical project", "relevant project", "project or system",
        "challenging problem", "technical challenge", "tell us about", "proud of", "have you built",
    )):
        return {
            "question": q_raw,
            "answer": "",
            "category": "technical_open_ended",
            "confidence": "needs_generation",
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
            return {
                "question": q_raw,
                "answer": "",
                "category": "technical_open_ended",
                "confidence": "needs_generation",
            }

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
