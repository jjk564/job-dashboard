import logging
import time
from typing import Any

logger = logging.getLogger(__name__)


def _select_active_form_target(page: Any) -> Any:
    """
    If the page embeds an ATS application form inside an iframe (Greenhouse, Ashby, Lever,
    Workable, BambooHR, JazzHR, Breezy, etc.), returns that Frame; otherwise checks whether
    any non-CAPTCHA iframe hosts the application form when the main page has no inputs.
    """
    ats_iframe_hints = (
        "greenhouse.io/embed",
        "ashbyhq.com",
        "lever.co",
        "workable.com",
        "bamboohr.com",
        "breezy.hr",
        "applytojob.com",
        "jazzhr.com",
        "recruitee.com",
        "jobvite.com",
        "dover.com",
        "pinpointhq.com",
        "gem.com",
    )
    captcha_iframe_hints = ("recaptcha", "hcaptcha", "turnstile", "challenges.cloudflare.com", "arkoselabs")
    try:
        for frame in page.frames:
            if frame == page.main_frame:
                continue
            f_url = (frame.url or "").lower()
            if any(c in f_url for c in captcha_iframe_hints):
                continue
            if any(d in f_url for d in ats_iframe_hints):
                return frame
        # Fallback: if main page has no form inputs, find any non-CAPTCHA iframe with form inputs
        main_inputs = page.locator("form input:visible, input[type='email']:visible, input[type='file']").count()
        if main_inputs == 0:
            best_frame = None
            best_count = 0
            for frame in page.frames:
                if frame == page.main_frame:
                    continue
                f_url = (frame.url or "").lower()
                if not f_url or f_url == "about:blank" or any(c in f_url for c in captcha_iframe_hints):
                    continue
                try:
                    cnt = frame.locator("form input, input[type='email'], input[type='file'], textarea").count()
                    if cnt > best_count:
                        best_count = cnt
                        best_frame = frame
                except Exception:
                    pass
            if best_frame is not None and best_count >= 2:
                return best_frame
    except Exception:
        pass
    return page


def _dismiss_cookie_banners(page: Any) -> None:
    """Dismisses floating cookie consent banners that might overlay the Submit button."""
    cookie_selectors = [
        "button:has-text('Accept all')",
        "button:has-text('Accept All')",
        "button:has-text('Accept cookies')",
        "button:has-text('Decline all')",
        "button:has-text('Got it')",
        "button:has-text('I agree')",
    ]
    for sel in cookie_selectors:
        try:
            btn = page.locator(sel).first
            if btn.count() > 0 and btn.is_visible():
                btn.click(timeout=1200)
                time.sleep(0.3)
                break
        except Exception:
            pass


def _highlight_manual_field(loc_el: Any, reason_label: str) -> None:
    try:
        loc_el.evaluate(
            """(el, lbl) => {
                const box = el.closest('[role="radiogroup"], .select__control, fieldset') || el;
                box.style.outline = '2px dashed #f59e0b';
                box.style.outlineOffset = '2px';
                box.setAttribute('data-jobpulse-needs-input', lbl || 'Needs review');
                if (!box.title) box.title = 'JobPulse left this blank for you to verify: ' + (lbl || '');
            }""",
            reason_label[:100],
        )
    except Exception:
        pass


def _fill_greenhouse_security_code_sync(target: Any, code: str) -> bool:
    """
    Fills Greenhouse's 8-character split security code inputs (#security-input-0 .. #security-input-7)
    (or a single security code input) and clicks the Submit Application button.
    """
    clean_code = (code or "").strip()
    if not clean_code:
        return False

    try:
        box0 = target.locator("#security-input-0:visible")
        if box0.count() > 0:
            for idx, ch in enumerate(clean_code[:8]):
                box = target.locator(f"#security-input-{idx}:visible")
                if box.count() > 0:
                    box.fill(ch, timeout=1000)
            time.sleep(0.3)
            submit_btn = target.locator(
                "button[type='submit']:visible, input[type='submit']:visible, "
                "button:has-text('Submit Application'):visible, button:has-text('Submit application'):visible"
            ).first
            if submit_btn.count() > 0:
                try:
                    submit_btn.click(timeout=3000)
                except Exception:
                    submit_btn.click(force=True, timeout=3000)
            return True
    except Exception as e:
        logger.debug(f"Greenhouse security code fill error: {e}")

    return False
