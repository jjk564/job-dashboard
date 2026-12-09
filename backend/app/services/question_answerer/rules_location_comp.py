import re
from datetime import date, timedelta
from typing import Any, Dict, Optional
from .profile_helpers import QuestionContext, _match_option


def match_location_and_comp(ctx: QuestionContext) -> Optional[Dict[str, Any]]:
    """
    Evaluates Rules 4.5 through 8 in strict priority order:
    4.5 Workday Work Experience Cards -> 5. Location/Address/Citizenship/Connectivity ->
    6. Compensation -> 7. Availability/Start Date -> 8. Years of Experience.
    """
    q_raw = ctx.q_raw
    q = ctx.q
    ftype = ctx.ftype
    required = ctx.required
    options = ctx.options
    job_data = ctx.job_data
    profile_data = ctx.profile_data
    app_kit = ctx.app_kit
    location = ctx.location
    clean_location = ctx.clean_location
    city_only = ctx.city_only
    state_full = ctx.state_full
    state_abbr = ctx.state_abbr
    current_company = ctx.current_company
    desired_salary = ctx.desired_salary
    notice_period = ctx.notice_period
    skill_map = ctx.skill_map
    is_yes_no_options = ctx.is_yes_no_options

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

    # Workable / ATS "Address" fields that explicitly ask for city, region/state, and country
    if any(k in q for k in ("city, region, and country", "city, state, and country", "city, region and country", "city, state and country")):
        crc = f"{city_only}, {state_abbr}, United States".strip(", ") if (city_only and state_abbr) else (clean_location or "Weymouth, MA, United States")
        return {
            "question": q_raw,
            "answer": crc,
            "category": "location",
            "confidence": "high",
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

    # City and State combined field (MUST run before separate State / City rules!)
    if any(k in q for k in ("city and state", "city & state", "city, state", "city/state", "city / state")):
        raw_cs = f"{city_only}, {state_abbr}".strip(", ") if (city_only and state_abbr) else (clean_location or "Weymouth, MA")
        city_state = re.sub(r"\s+\d{5}(?:-\d{4})?$", "", raw_cs).strip()
        opt = _match_option(options, [city_state, clean_location, f"{city_only}, {state_full}"])
        return {
            "question": q_raw,
            "answer": opt or city_state,
            "category": "location",
            "confidence": "high",
        }

    # Time Zone questions (Candidate is based in Massachusetts -> Eastern Time Zone / ET)
    if "time zone" in q or "timezone" in q:
        asks_eastern = any(k in q for k in ("eastern", " est", "(est", " edt", "(edt", "u.s. time zone", "us time zone", "united states time zone", "north american time zone"))
        asks_other_tz = any(k in q for k in ("central time", "central timezone", " cst", " cdt", "mountain time", "mountain timezone", " mst", " mdt", "pacific time", "pacific timezone", " pst", " pdt", "alaska", "hawaii", "emea", "apac", "cet", "gmt", "bst", "ist"))
        if is_yes_no_options or q.startswith(("are you", "do you", "can you", "is your")):
            if asks_other_tz and not asks_eastern:
                ans_tz = _match_option(options, ["no"]) or "No"
            elif asks_eastern:
                ans_tz = _match_option(options, ["yes"]) or "Yes"
            else:
                ans_tz = _match_option(options, ["yes"]) or "Yes"
            return {
                "question": q_raw,
                "answer": ans_tz,
                "category": "location",
                "confidence": "high",
            }
        opt = _match_option(options, ["eastern", "est", "edt", "et", "america/new_york", "utc-5", "gmt-5"])
        return {
            "question": q_raw,
            "answer": opt or "Eastern Time (ET)",
            "category": "location",
            "confidence": "high",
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
    # Distinguish "Is required rate hourly or annually?" / pay frequency dropdowns BEFORE numeric salary rules!
    if any(k in q for k in (
        "hourly or annual", "hourly or annually", "hourly or salary",
        "annual or hourly", "annually or hourly", "pay frequency", "pay period", "rate type",
    )) or ("hourly" in q and ("annual" in q or "yearly" in q or "salary" in q)):
        opt = _match_option(options, ["annually", "annual", "yearly", "salary", "per year", "year"])
        return {
            "question": q_raw,
            "answer": opt or "Annually",
            "category": "compensation",
            "confidence": "high",
        }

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
        "be paid", "pay range", "pay rate", "required pay", "required rate", "desired rate",
        "expected rate", "rate of pay", "wage",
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
                sal_ans = "$75,000"
        if ftype == "number" or "hourly" in q:
            nums = [int(n) for n in re.findall(r"\d+", sal_ans.replace(",", "")) if int(n) >= 1000]
            if "hourly" in q:
                hr_val = str(round((nums[0] if nums else 75000) / 2080))
                return {"question": q_raw, "answer": hr_val if ftype == "number" else f"${hr_val}/hr", "category": "compensation", "confidence": "high"}
            num_val = str(nums[0]) if nums else "75000"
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
    if not is_edu_or_part_date and any(k in q for k in ("notice period", "when can you start", "start date", "earliest start", "availability", "available to start", "available for", "date available", "available date")):
        asks_calendar_date = (
            ftype == "date"
            or (
                not options
                and not is_yes_no_options
                and any(k in q for k in ("date available", "available date", "earliest start date", "available start date", "yyyy-mm-dd"))
            )
        )
        if asks_calendar_date:
            iso_date = (date.today() + timedelta(days=14)).isoformat()
            return {"question": q_raw, "answer": iso_date, "category": "availability", "confidence": "high"}
        opt = _match_option(options, ["yes", "2 weeks", "two weeks", notice_period, "1-2 weeks", "2-4 weeks", "immediately", "immediate", "less than 2 weeks"])
        return {
            "question": q_raw,
            "answer": opt or ("Yes" if "available for" in q or is_yes_no_options else (notice_period or "2 weeks")),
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

    return None
