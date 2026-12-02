import asyncio
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from ..email_code_reader import poll_for_security_code_sync
from ..question_answerer import PACKETS_DIR
from .ats_resolver import classify_ats_url
from .dom_helpers import _dismiss_cookie_banners, _fill_greenhouse_security_code_sync
from .form_filler import _fill_form_sync

logger = logging.getLogger(__name__)


def _attempt_submission_sync(
    job_url: str,
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]],
    app_kit: Optional[Dict[str, Any]],
    files: Optional[Dict[str, str]],
    headless: bool,
    require_full_qa_confidence: bool,
    imap_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Runs synchronous Playwright inside a dedicated worker thread."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--start-maximized"] if not headless else None,
            ignore_default_args=["--enable-automation", "--no-sandbox"],
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36" if headless else None,
        )
        page = context.new_page()
        try:
            resp = page.goto(job_url, timeout=14000, wait_until="domcontentloaded")
            page.set_default_timeout(2500)
            if resp and resp.status >= 400:
                browser.close()
                return {
                    "submitted": False,
                    "status_target": "TO_APPLY",
                    "autopilot_status": "needs_manual_apply",
                    "reason": f"Need to Apply: Posting returned HTTP {resp.status} (Tailored Resume, Cover Letter & Q&A ready)",
                    "filled_count": 0,
                    "discovered_qa": [],
                    "bot_traps": [],
                }

            time.sleep(1.5)
            fill_res = _fill_form_sync(
                page=page,
                job_data=job_data,
                profile_data=profile_data,
                candidate_skills=candidate_skills,
                app_kit=app_kit,
                files=files,
            )
            target = fill_res["target"]
            found_traps = fill_res.get("bot_traps") or []

            if fill_res["is_closed_posting"]:
                browser.close()
                return {
                    "submitted": False,
                    "status_target": "REJECTED",
                    "autopilot_status": "expired",
                    "reason": "Posting closed: External career page indicates this posting is closed, removed, or redirected",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                    "bot_traps": found_traps,
                }

            human_traps = [t for t in found_traps if t.get("type") == "human_check"]
            if human_traps:
                trap_action = human_traps[0].get("action_required") or "Employer attention-check instruction detected"
                browser.close()
                return {
                    "submitted": False,
                    "status_target": "TO_APPLY",
                    "autopilot_status": "needs_manual_apply",
                    "reason": f"⚠️ Bot Trap Detected: {trap_action}",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                    "bot_traps": found_traps,
                }

            if fill_res["login_wall"]:
                browser.close()
                return {
                    "submitted": False,
                    "status_target": "TO_APPLY",
                    "autopilot_status": "needs_manual_apply",
                    "reason": "Need to Apply: Portal requires candidate account login / password (documents & Q&A ready)",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                    "bot_traps": found_traps,
                }

            if fill_res["has_captcha"]:
                browser.close()
                return {
                    "submitted": False,
                    "status_target": "TO_APPLY",
                    "autopilot_status": "needs_manual_apply",
                    "reason": "Need to Apply: CAPTCHA verification challenge requires manual completion (documents & Q&A ready)",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                    "bot_traps": found_traps,
                }

            if require_full_qa_confidence and fill_res["unanswered_required"]:
                missing_str = ", ".join(fill_res["unanswered_required"][:2])
                browser.close()
                return {
                    "submitted": False,
                    "status_target": "TO_APPLY",
                    "autopilot_status": "needs_manual_apply",
                    "reason": f"Need to Apply: Required field(s) need manual entry ({missing_str}) — Tailored Resume, Cover Letter & Q&A ready",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                    "bot_traps": found_traps,
                }

            if fill_res["filled_count"] < 2:
                browser.close()
                return {
                    "submitted": False,
                    "status_target": "TO_APPLY",
                    "autopilot_status": "needs_manual_apply",
                    "reason": "Need to Apply: Multi-step or custom career portal without direct single-page ATS form (Tailored Resume, Cover Letter & Q&A ready)",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                }

            _dismiss_cookie_banners(page)
            submit_btn = target.locator(
                "button[type='submit']:visible, input[type='submit']:visible, "
                "button:has-text('Submit Application'):visible, button:has-text('Submit application'):visible, "
                "button:has-text('Submit'):visible"
            ).first

            if submit_btn.count() == 0:
                browser.close()
                return {
                    "submitted": False,
                    "status_target": "TO_APPLY",
                    "autopilot_status": "needs_manual_apply",
                    "reason": f"Need to Apply: Pre-filled {fill_res['filled_count']} fields, but final Submit button requires manual review",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                }

            submit_click_ts = time.time()
            try:
                submit_btn.scroll_into_view_if_needed(timeout=2000)
                submit_btn.click(timeout=3000)
            except Exception:
                submit_btn.click(force=True, timeout=3000)

            confirmation_signals = (
                "thank you for applying",
                "application has been submitted",
                "application submitted",
                "we have received your application",
                "your application has been received",
                "thanks for applying",
                "your application was sent",
                "all done",
                "thank you for your interest",
                "application received",
                "submission successful",
            )
            confirmed = False
            has_security_code = False
            after_html = ""

            # Poll for up to 10 seconds for confirmation redirect or security code box
            for _ in range(20):
                time.sleep(0.5)
                try:
                    curr_url = (page.url or "").lower()
                    if any(k in curr_url for k in ("/confirmation", "confirm", "thank_you", "thanks", "success")):
                        confirmed = True
                        break
                    after_html = (target.content() or "").lower()
                    if any(sig in after_html for sig in confirmation_signals):
                        confirmed = True
                        break
                    if "security-input-0" in after_html or target.locator("#security-input-0:visible").count() > 0 or "verification code" in after_html or "security code" in after_html:
                        has_security_code = True
                        break
                except Exception:
                    pass

            if not after_html:
                try:
                    after_html = (target.content() or "").lower()
                except Exception:
                    after_html = ""

            # If Greenhouse requested an 8-character email security code, attempt automatic retrieval!
            if not confirmed and has_security_code:
                icfg = imap_config or {}
                has_imap = bool(icfg.get("imap_email") and icfg.get("imap_password"))
                wait_secs = 28 if has_imap else 3
                code = poll_for_security_code_sync(
                    imap_server=icfg.get("imap_server") or "imap.gmail.com",
                    imap_email=icfg.get("imap_email"),
                    imap_password=icfg.get("imap_password"),
                    min_timestamp=submit_click_ts - 15,
                    max_wait_seconds=wait_secs,
                )
                if code:
                    if _fill_greenhouse_security_code_sync(target, code):
                        # Poll up to 8 seconds for confirmation after code verification
                        for _ in range(16):
                            time.sleep(0.5)
                            try:
                                curr_url = (page.url or "").lower()
                                if any(k in curr_url for k in ("/confirmation", "confirm", "thank_you", "thanks", "success")):
                                    confirmed = True
                                    break
                                after_code_html = (target.content() or "").lower()
                                if any(sig in after_code_html for sig in confirmation_signals):
                                    confirmed = True
                                    break
                            except Exception:
                                pass

                        if confirmed:
                            browser.close()
                            return {
                                "submitted": True,
                                "status_target": "APPLIED",
                                "autopilot_status": "auto_applied",
                                "reason": f"Autonomously submitted application + verified 8-char email security code ({fill_res['filled_count']} fields)",
                                "filled_count": fill_res["filled_count"],
                                "discovered_qa": fill_res["discovered_qa"],
                            }

            has_captcha_after = (
                ("recaptcha" in after_html and ("challenge" in after_html or "verify" in after_html))
                or "challenges.cloudflare.com" in after_html
                or "turnstile" in after_html
                or "cf-turnstile" in after_html
                or target.locator("iframe[src*='challenges.cloudflare.com']").count() > 0
            )
            browser.close()

            if confirmed:
                return {
                    "submitted": True,
                    "status_target": "APPLIED",
                    "autopilot_status": "auto_applied",
                    "reason": f"Autonomously submitted application ({fill_res['filled_count']} fields + tailored resume & cover letter)",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                }
            elif has_security_code:
                return {
                    "submitted": False,
                    "status_target": "TO_APPLY",
                    "autopilot_status": "needs_manual_apply",
                    "reason": f"Need to Apply: ATS sent a one-time email verification code after pre-filling {fill_res['filled_count']} fields (configure Gmail App Password in Autopilot or click Open with Auto-Fill)",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                }
            elif has_captcha_after:
                return {
                    "submitted": False,
                    "status_target": "TO_APPLY",
                    "autopilot_status": "needs_manual_apply",
                    "reason": f"Need to Apply: ATS triggered a Cloudflare / CAPTCHA human verification check on submit after pre-filling {fill_res['filled_count']} fields (click Open with Auto-Fill to submit in 1 click)",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                }
            else:
                return {
                    "submitted": False,
                    "status_target": "TO_APPLY",
                    "autopilot_status": "needs_manual_apply",
                    "reason": f"Need to Apply: Pre-filled {fill_res['filled_count']} fields + Resume PDF, awaiting final human submit check",
                    "filled_count": fill_res["filled_count"],
                    "discovered_qa": fill_res["discovered_qa"],
                }
        except Exception as inner_e:
            try:
                browser.close()
            except Exception:
                pass
            err_msg = str(inner_e).splitlines()[0][:100] if str(inner_e) else "Navigation timeout"
            return {
                "submitted": False,
                "status_target": "TO_APPLY",
                "autopilot_status": "needs_manual_apply",
                "reason": f"Need to Apply: External career portal required manual navigation ({err_msg}) — Tailored Resume, Cover Letter & Q&A ready",
                "filled_count": 0,
                "discovered_qa": [],
            }


async def attempt_autonomous_submission(
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]] = None,
    app_kit: Optional[Dict[str, Any]] = None,
    files: Optional[Dict[str, str]] = None,
    headless: bool = True,
    auto_submit: bool = True,
    require_full_qa_confidence: bool = True,
    imap_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Attempts to autonomously fill and submit a job application via Playwright in a worker thread.
    """
    job_url = (job_data.get("url") or "").strip()
    url_info = classify_ats_url(job_url)
    if not url_info["can_auto_attempt"]:
        return {
            "submitted": False,
            "status_target": "TO_APPLY",
            "autopilot_status": "needs_manual_apply",
            "reason": f"Need to Apply: {url_info['reason']}",
            "filled_count": 0,
            "discovered_qa": [],
        }

    if not (profile_data.get("full_name") or "").strip() or not (profile_data.get("email") or "").strip():
        return {
            "submitted": False,
            "status_target": "TO_APPLY",
            "autopilot_status": "needs_manual_apply",
            "reason": "Need to Apply: Candidate profile is missing Full Name or Email (documents & Q&A pre-generated)",
            "filled_count": 0,
            "discovered_qa": [],
        }

    if not auto_submit:
        return {
            "submitted": False,
            "status_target": "TO_APPLY",
            "autopilot_status": "needs_manual_apply",
            "reason": "Need to Apply: Auto-submit disabled (Tailored Resume, Cover Letter & Q&A ready)",
            "filled_count": 0,
            "discovered_qa": [],
        }

    target_loc = (profile_data.get("location") or "").strip() or "Boston, MA"
    job_loc = (job_data.get("location") or "").strip()
    wp = (job_data.get("workplace_type") or "").strip().lower()
    title = (job_data.get("title") or "").strip()
    from ..location_matcher import is_job_in_range
    if not is_job_in_range(
        job_location=job_loc,
        target_location=target_loc,
        radius_miles=50,
        workplace_type=wp,
        include_remote=True,
        title=title,
    ):
        return {
            "submitted": False,
            "status_target": "TO_APPLY",
            "autopilot_status": "needs_manual_apply",
            "reason": f"Need to Apply: Job is {wp or 'on-site'} in {job_loc or 'unspecified location'}, outside your 50-mile commute radius from {target_loc} (remote or local commute only)",
            "filled_count": 0,
            "discovered_qa": [],
        }

    try:
        import playwright  # noqa: F401
    except ImportError:
        return {
            "submitted": False,
            "status_target": "TO_APPLY",
            "autopilot_status": "needs_manual_apply",
            "reason": "Need to Apply: Playwright browser engine not installed (Tailored Resume, Cover Letter & Q&A ready)",
            "filled_count": 0,
            "discovered_qa": [],
        }

    try:
        return await asyncio.to_thread(
            _attempt_submission_sync,
            job_url,
            job_data,
            profile_data,
            candidate_skills,
            app_kit,
            files,
            headless,
            require_full_qa_confidence,
            imap_config,
        )
    except Exception as e:
        err_str = str(e) or type(e).__name__
        logger.warning(f"Autonomous Playwright runner fallback: {err_str}")
        return {
            "submitted": False,
            "status_target": "TO_APPLY",
            "autopilot_status": "needs_manual_apply",
            "reason": f"Need to Apply: Browser session fallback ({err_str[:90]}) — Tailored Resume, Cover Letter & Q&A pre-generated",
            "filled_count": 0,
            "discovered_qa": [],
        }


async def launch_assisted_application(
    job_url: str,
    profile_data: Dict[str, Any],
    job_data: Optional[Dict[str, Any]] = None,
    candidate_skills: Optional[List[Any]] = None,
    app_kit: Optional[Dict[str, Any]] = None,
    files: Optional[Dict[str, str]] = None,
    imap_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Launches a visible Chromium session on the user's interactive desktop to pre-fill
    standard ATS form fields, upload tailored Resume & Cover Letter PDFs, and answer custom
    screening questions. Leaves the browser window open for user review and final submission.
    """
    if not job_url:
        return {"success": False, "message": "No application URL provided."}

    try:
        import playwright  # noqa: F401
    except ImportError:
        return {
            "success": False,
            "message": "Playwright is not installed. Please run 'pip install playwright && playwright install chromium'.",
        }

    PACKETS_DIR.mkdir(parents=True, exist_ok=True)
    payload_path = PACKETS_DIR / "assisted_launch.json"
    payload_path.write_text(
        json.dumps(
            {
                "job_id": (job_data or {}).get("id"),
                "job_url": job_url,
                "job_data": job_data or {"url": job_url},
                "profile_data": profile_data,
                "candidate_skills": candidate_skills or [],
                "app_kit": app_kit,
                "files": files,
                "imap_config": imap_config or {},
            }
        ),
        encoding="utf-8",
    )

    runner_script = Path(__file__).resolve().parent.parent / "assisted_runner.py"

    if os.name == "nt":
        python_exe = sys.executable
        pythonw_exe = Path(python_exe).parent / "pythonw.exe"
        exe_to_use = str(pythonw_exe if pythonw_exe.exists() else python_exe)
        DETACHED_PROCESS = 0x00000008
        CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        CREATE_NO_WINDOW = 0x08000000
        flags = CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS | CREATE_NO_WINDOW
        try:
            subprocess.Popen(
                [exe_to_use, str(runner_script), str(payload_path)],
                cwd=str(runner_script.parents[2]),
                creationflags=flags,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
            return {
                "success": True,
                "message": f"Visible Chromium browser window opened on your desktop for {job_url}. Pre-filling fields, tailored PDF resume & cover letter, and screening answers now!",
            }
        except Exception as e:
            logger.warning(f"Detached interactive runner launch error: {e}")

    # Fallback: launch in background thread
    from ..assisted_runner import run_interactive_browser
    asyncio.create_task(asyncio.to_thread(run_interactive_browser, str(payload_path)))

    return {
        "success": True,
        "message": f"Assisted browser session opened for {job_url}. Tailored resume, cover letter, and screening answers pre-filled for your review.",
    }


async def launch_speedrun_queue(
    jobs_payload: List[Dict[str, Any]],
    imap_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Launches the desktop browser in Speed-Run queue mode, processing each job
    sequentially with a top-floating HUD for one-click verification and advancement.
    """
    if not jobs_payload:
        return {"success": False, "message": "No jobs provided for Speed-Run queue.", "count": 0}

    try:
        import playwright  # noqa: F401
    except ImportError:
        return {
            "success": False,
            "message": "Playwright is not installed. Please run 'pip install playwright && playwright install chromium'.",
            "count": 0,
        }

    PACKETS_DIR.mkdir(parents=True, exist_ok=True)
    payload_path = PACKETS_DIR / "speedrun_launch.json"
    payload_path.write_text(
        json.dumps(
            {
                "mode": "speed_run",
                "jobs": jobs_payload,
                "imap_config": imap_config or {},
            }
        ),
        encoding="utf-8",
    )

    runner_script = Path(__file__).resolve().parent.parent / "assisted_runner.py"

    if os.name == "nt":
        python_exe = sys.executable
        pythonw_exe = Path(python_exe).parent / "pythonw.exe"
        exe_to_use = str(pythonw_exe if pythonw_exe.exists() else python_exe)
        DETACHED_PROCESS = 0x00000008
        CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        CREATE_NO_WINDOW = 0x08000000
        flags = CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS | CREATE_NO_WINDOW
        try:
            subprocess.Popen(
                [exe_to_use, str(runner_script), str(payload_path)],
                cwd=str(runner_script.parents[2]),
                creationflags=flags,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
            return {
                "success": True,
                "message": f"⚡ Speed-Run started with {len(jobs_payload)} job(s)! Browser opened on desktop.",
                "count": len(jobs_payload),
            }
        except Exception as e:
            logger.warning(f"Detached Speed-Run launch error: {e}")

    # Fallback: launch in background thread
    from ..assisted_runner import run_interactive_browser
    asyncio.create_task(asyncio.to_thread(run_interactive_browser, str(payload_path)))

    return {
        "success": True,
        "message": f"⚡ Speed-Run started with {len(jobs_payload)} job(s) in background task.",
        "count": len(jobs_payload),
    }
