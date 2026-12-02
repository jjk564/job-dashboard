from typing import Any, Dict, List, Optional
from .page_gates import inspect_page_and_gates
from .contact_and_uploads import fill_contact_and_uploads
from .choice_fields import fill_choice_fields
from .custom_fields import fill_custom_fields


def _fill_form_sync(
    page: Any,
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]] = None,
    app_kit: Optional[Dict[str, Any]] = None,
    files: Optional[Dict[str, str]] = None,
    job_url: Optional[str] = None,
    **kwargs,
) -> Dict[str, Any]:
    """
    Synchronous Playwright form discovery and autofill routine (executed inside worker thread).
    Never interacts with or attempts to solve any CAPTCHA challenge.
    """
    unanswered_required: List[str] = []
    manual_review_fields: List[str] = []
    discovered_qa: List[Dict[str, Any]] = []

    gates = inspect_page_and_gates(page, job_data)
    target = gates["target"]

    contact_filled, resume_uploaded, cover_letter_uploaded = fill_contact_and_uploads(
        target=target,
        profile_data=profile_data,
        files=files,
        unanswered_required=unanswered_required,
    )

    choice_filled = fill_choice_fields(
        target=target,
        job_data=job_data,
        profile_data=profile_data,
        candidate_skills=candidate_skills,
        app_kit=app_kit,
        discovered_qa=discovered_qa,
        unanswered_required=unanswered_required,
        manual_review_fields=manual_review_fields,
    )

    custom_filled = fill_custom_fields(
        page=page,
        target=target,
        job_data=job_data,
        profile_data=profile_data,
        candidate_skills=candidate_skills,
        app_kit=app_kit,
        discovered_qa=discovered_qa,
        unanswered_required=unanswered_required,
        manual_review_fields=manual_review_fields,
    )

    filled_count = contact_filled + choice_filled + custom_filled

    return {
        "target": target,
        "filled_count": filled_count,
        "resume_uploaded": resume_uploaded,
        "cover_letter_uploaded": cover_letter_uploaded,
        "has_captcha": gates["has_captcha"],
        "login_wall": gates["login_wall"],
        "is_closed_posting": gates["is_closed_posting"],
        "unanswered_required": list(dict.fromkeys(unanswered_required)),
        "manual_review_fields": list(dict.fromkeys(manual_review_fields)),
        "bot_traps": gates["bot_traps"],
        "discovered_qa": discovered_qa,
    }
