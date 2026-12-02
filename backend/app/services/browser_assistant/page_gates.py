import time
from typing import Any, Dict
from ..bot_trap_detector import detect_bot_traps, merge_bot_traps
from .dom_helpers import _dismiss_cookie_banners, _select_active_form_target


def inspect_page_and_gates(page: Any, job_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Executes Sections 1 & 2 of form discovery:
    1. Clicks initial 'Apply' button if form inputs are not yet visible.
    2. Detects CAPTCHA challenges, login walls, bot traps, and expired/closed postings.
    """
    _dismiss_cookie_banners(page)
    target = _select_active_form_target(page)

    # 1. If the page has an 'Apply' / 'Apply for this job' button and no visible form inputs yet, click it
    try:
        input_count = target.locator("form input, input[type='email'], input[type='file']").count()
        if input_count == 0:
            apply_btn = page.locator(
                "a:has-text('Apply for this job'), button:has-text('Apply for this job'), "
                "a:has-text('Apply Now'), button:has-text('Apply Now'), "
                "a:has-text('Apply'), button:has-text('Apply')"
            ).first
            if apply_btn.count() > 0 and apply_btn.is_visible():
                apply_btn.click(timeout=3500)
                time.sleep(1.5)
                _dismiss_cookie_banners(page)
                target = _select_active_form_target(page)
    except Exception:
        pass

    # 2. Check for login wall or visible CAPTCHA gate
    page_content_low = ""
    try:
        page_content_low = (target.content() or "").lower()
    except Exception:
        pass

    captcha_selectors = [
        "iframe[src*='recaptcha']:visible",
        "iframe[src*='hcaptcha']:visible",
        "iframe[src*='turnstile']:visible",
        ".g-recaptcha:visible",
        ".h-captcha:visible",
        ".cf-turnstile:visible",
    ]
    has_captcha = False
    for sel in captcha_selectors:
        try:
            loc = target.locator(sel)
            if loc.count() > 0:
                # Note: Invisible reCAPTCHA badge (size=invisible) does not block click unless a challenge popup opens;
                # check if it's an interactive checkbox challenge
                src_attr = (loc.first.get_attribute("src") or "").lower()
                if "size=invisible" not in src_attr:
                    has_captcha = True
                    break
        except Exception:
            pass

    if "verify you are human" in page_content_low or "cf-browser-verification" in page_content_low:
        has_captcha = True

    # Use visible body text (excluding script tags) to avoid false positives on i18n translation JSON bundles
    visible_body_text = ""
    raw_visible_text = ""
    try:
        raw_visible_text = target.inner_text("body") or ""
        visible_body_text = raw_visible_text.lower()
    except Exception:
        raw_visible_text = ""
        visible_body_text = page_content_low

    # Live scan for bot traps / human-read instructions on the ATS page + job description
    live_traps = detect_bot_traps(
        description=job_data.get("description") or "",
        page_text=raw_visible_text,
    )
    detected_bot_traps = merge_bot_traps(job_data.get("bot_traps"), live_traps)

    curr_target_url = (getattr(target, "url", "") or (page.url if page else "")).lower()
    apply_url = (job_data.get("apply_url") or job_data.get("url") or "").lower()
    redirected_away = ("gh_jid=" in apply_url and "gh_jid=" not in curr_target_url and "/jobs/" not in curr_target_url)

    is_closed_posting = redirected_away or (
        any(
            phrase in visible_body_text
            for phrase in (
                "no longer open",
                "no longer accepting applications",
                "position has been filled",
                "job is no longer available",
                "posting has expired",
                "posting is closed",
                "position is closed",
                "page not found",
                "404 not found",
            )
        )
    )

    login_wall = False
    try:
        pw_inputs = target.locator("input[type='password']:visible")
        if pw_inputs.count() > 0:
            login_wall = True
    except Exception:
        pass

    return {
        "target": target,
        "has_captcha": has_captcha,
        "bot_traps": detected_bot_traps,
        "is_closed_posting": is_closed_posting,
        "login_wall": login_wall,
    }
