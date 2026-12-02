"""
Playwright ATS Form Automation & Assisted Application Engine for JobPulse.

Re-exports all public and internal helper symbols so existing imports
(`from app.services.browser_assistant import ...`) continue working unchanged.
"""
from .ats_resolver import (
    AUTH_GATED_DOMAINS,
    DIRECT_ATS_DOMAINS,
    classify_ats_url,
    is_direct_ats_url,
    resolve_direct_ats_url,
)
from .dom_helpers import (
    _dismiss_cookie_banners,
    _fill_greenhouse_security_code_sync,
    _highlight_manual_field,
    _select_active_form_target,
)
from .form_filler import _fill_form_sync
from .submission import (
    _attempt_submission_sync,
    attempt_autonomous_submission,
    launch_assisted_application,
    launch_speedrun_queue,
)
