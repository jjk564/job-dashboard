import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from ..question_answerer import _extract_current_company

logger = logging.getLogger(__name__)


def fill_contact_and_uploads(
    target: Any,
    profile_data: Dict[str, Any],
    files: Optional[Dict[str, str]],
    unanswered_required: List[str],
) -> Tuple[int, bool, bool]:
    """
    Executes Sections 3, 4, and 4.5:
    - Fills standard contact fields and location typeahead.
    - Uploads tailored Resume & Cover Letter PDFs (plus Cover Letter textarea fallback).
    Returns (filled_count_delta, resume_uploaded, cover_letter_uploaded).
    """
    filled_count = 0
    resume_uploaded = False
    cover_letter_uploaded = False

    # 3. Fill standard contact fields (strict selectors so unrelated custom/referral boxes are never overwritten!)
    full_name = (profile_data.get("full_name") or "").strip()
    parts = full_name.split()
    first_name = parts[0] if parts else ""
    last_name = " ".join(parts[1:]) if len(parts) > 1 else ""
    email = (profile_data.get("email") or "").strip()
    phone = (profile_data.get("phone") or "").strip()
    location = (profile_data.get("location") or "").strip()
    company = _extract_current_company(profile_data)
    linkedin = (profile_data.get("linkedin_url") or "").strip()
    github = (profile_data.get("github_url") or "").strip()
    portfolio = (profile_data.get("portfolio_url") or github or linkedin).strip()

    has_split_name = False
    try:
        has_split_name = target.locator(
            'input[name*="first_name" i]:visible, input[id*="first_name" i]:visible, '
            'input[name*="firstname" i]:visible, input[id*="firstname" i]:visible, '
            'input[autocomplete="given-name"]:visible'
        ).count() > 0
    except Exception:
        pass

    field_mappings = [
        (
            'input[name*="first_name" i], input[id*="first_name" i], '
            'input[name*="firstname" i], input[id*="firstname" i], input[autocomplete="given-name"]',
            first_name,
            ("refer", "manager", "supervisor", "emergency"),
        ),
        (
            'input[name*="last_name" i], input[id*="last_name" i], '
            'input[name*="lastname" i], input[id*="lastname" i], input[autocomplete="family-name"]',
            last_name,
            ("refer", "manager", "supervisor", "emergency"),
        ),
        (
            'input[name="name" i], input[id="name" i], input[autocomplete="name"], input[name*="full_name" i], input[id*="full_name" i]',
            "" if has_split_name else full_name,
            ("refer", "company", "employer", "school", "university", "manager", "emergency"),
        ),
        (
            'input[type="email"], input[name="email" i], input[id="email" i], input[autocomplete="email"]',
            email,
            ("refer", "manager", "supervisor", "emergency"),
        ),
        (
            'input[type="tel"], input[name="phone" i], input[id="phone" i], input[autocomplete="tel"]',
            phone,
            ("refer", "manager", "supervisor", "emergency", "country", "ext", "code"),
        ),
        (
            'input[name="org" i], input[name*="current_company" i], input[id*="current_company" i], '
            'input[name*="current_employer" i], input[id*="current_employer" i]',
            company,
            ("refer", "website", "url", "search"),
        ),
        (
            'input[name*="linkedin" i], input[id*="linkedin" i], input[placeholder*="linkedin" i]',
            linkedin,
            ("how did you", "hear", "source", "refer"),
        ),
        (
            'input[name*="github" i], input[id*="github" i], input[placeholder*="github" i]',
            github,
            ("how did you", "hear", "source", "refer"),
        ),
        (
            'input[id*="portfolio" i], input[placeholder*="portfolio" i], input[name*="portfolio" i], '
            'input[name*="personal_website" i], input[id*="personal_website" i]',
            portfolio,
            ("company website", "how did you", "hear", "source"),
        ),
    ]

    for selector, val, exclude_terms in field_mappings:
        if not val:
            continue
        try:
            locs = target.locator(selector)
            cnt = min(locs.count(), 5)
            for idx_m in range(cnt):
                loc = locs.nth(idx_m)
                if not loc.is_visible() or loc.is_disabled():
                    continue
                if loc.get_attribute("readonly") is not None:
                    continue
                # Guard against matching referral/unrelated inputs
                ctx_hint = loc.evaluate("""el => {
                    const lbl = (el.labels && el.labels.length) ? Array.from(el.labels).map(l => l.innerText).join(' ') : '';
                    return `${el.id || ''} ${el.name || ''} ${el.placeholder || ''} ${el.getAttribute('aria-label') || ''} ${lbl}`.toLowerCase();
                }""")
                if any(ex in ctx_hint for ex in exclude_terms):
                    continue
                current_val = (loc.input_value() or "").strip()
                if not current_val:
                    loc.fill(val, timeout=1500)
                    filled_count += 1
                    break
        except Exception:
            pass

    # Location field handling with typeahead commit (supports Lever, Greenhouse, Ashby, and Google Places)
    clean_location = re.sub(r"[\(\[\{].*?[\)\]\}]", "", location).split("-")[0].strip() or "Boston, MA"
    loc_type_str = clean_location.replace("Massachusetts", "MA").strip()
    if clean_location:
        try:
            loc_input = target.locator(
                '#location-input:visible, input[name="location"]:visible, '
                'input[name*="candidate_location" i]:visible, input[id*="candidate_location" i]:visible, '
                'input[id="location"]:visible, input[placeholder*="location" i]:visible'
            ).first
            if loc_input.count() > 0 and not loc_input.is_disabled() and loc_input.get_attribute("readonly") is None:
                current_loc_val = (loc_input.input_value() or "").strip()
                if not current_loc_val:
                    loc_input.click()
                    # Use press_sequentially with clean location string to trigger Lever / Google Places / Ashby typeahead
                    try:
                        loc_input.press_sequentially(loc_type_str, delay=60)
                    except Exception:
                        loc_input.fill(loc_type_str)
                    filled_count += 1
                    time.sleep(0.9)
                    try:
                        suggs = target.locator(
                            '.dropdown-location:visible, #location-0:visible, .dropdown-results:visible, '
                            '.pac-item:visible, .location-typeahead-list li:visible, '
                            '[role="listbox"] [role="option"]:visible, .select__option:visible, '
                            '[class*="suggestion"]:visible'
                        )
                        sugg_count = suggs.count()
                        if sugg_count > 0:
                            best_sugg = None
                            for s_idx in range(min(5, sugg_count)):
                                s_el = suggs.nth(s_idx)
                                s_txt = (s_el.inner_text() or "").lower()
                                if any(tok in s_txt for tok in ("ma", "massachusetts", "usa", "united states")):
                                    best_sugg = s_el
                                    break
                            (best_sugg or suggs.first).click(timeout=1500)
                        else:
                            loc_input.fill(clean_location)
                            loc_input.dispatch_event("change")
                            loc_input.press("Escape")
                            loc_input.blur()
                    except Exception:
                        try:
                            loc_input.press("Escape")
                            loc_input.dispatch_event("change")
                            loc_input.blur()
                        except Exception:
                            pass
        except Exception as loc_err:
            logger.debug(f"[LOCATION FILL ERR]: {loc_err}")

    if not phone:
        try:
            phone_loc = target.locator('input[type="tel"]:visible, input[name*="phone" i]:visible, input[id*="phone" i]:visible').first
            if phone_loc.count() > 0:
                is_phone_req = (
                    phone_loc.get_attribute("required") is not None
                    or phone_loc.get_attribute("aria-required") == "true"
                )
                if is_phone_req:
                    unanswered_required.append("Phone Number (missing in My Profile)")
        except Exception:
            pass

    # 4. Upload Tailored Resume & Cover Letter PDFs to `<input type="file">`
    if files:
        resume_pdf = files.get("resume_pdf")
        cover_pdf = files.get("cover_letter_pdf")

        # Fallback to legacy file paths if primary candidate-named files don't exist
        if resume_pdf and not os.path.exists(resume_pdf):
            resume_pdf = files.get("legacy_resume_pdf")
        if cover_pdf and not os.path.exists(cover_pdf):
            cover_pdf = files.get("legacy_cover_letter_pdf")

        try:
            file_inputs = target.locator('input[type="file"]')
            total_files = file_inputs.count()
            # Avature / multi-step resume-method chooser (e.g. "Choose an option to apply: Copy & Paste | From Device")
            if total_files == 0 and resume_pdf and os.path.exists(resume_pdf):
                try:
                    method_btn = target.locator(
                        "a:has-text('From Device'):visible, button:has-text('From Device'):visible, "
                        "a:has-text('Upload from Device'):visible, button:has-text('Upload from Device'):visible, "
                        "a:has-text('Upload Resume'):visible, button:has-text('Upload Resume'):visible"
                    ).first
                    if method_btn.count() > 0:
                        method_btn.click(timeout=2500)
                        time.sleep(1.0)
                        file_inputs = target.locator('input[type="file"]')
                        total_files = file_inputs.count()
                except Exception as method_err:
                    logger.debug(f"Resume method chooser click skipped: {method_err}")
            logger.debug(f"Detected {total_files} file inputs on application page")

            resume_inp = None
            cover_inp = None
            has_cover_textarea = False

            if total_files > 0:
                has_cover_textarea = target.locator(
                    'textarea[id*="cover" i], textarea[name*="cover" i], '
                    'textarea[placeholder*="cover" i], textarea[aria-label*="cover" i]'
                ).count() > 0

                # Inspect each input's attributes and surrounding DOM container text
                meta_list = []
                for idx in range(total_files):
                    el = file_inputs.nth(idx)
                    meta = el.evaluate("""el => {
                        const id = (el.id || '').toLowerCase();
                        const name = (el.name || '').toLowerCase();
                        const aria = (el.getAttribute('aria-label') || '').toLowerCase();
                        const accept = (el.getAttribute('accept') || '').toLowerCase();

                        // Detect image-only inputs (e.g. Workable candidate avatar or profile picture)
                        const isImageOnly = Boolean(
                            accept && !accept.includes('pdf') && !accept.includes('doc') && !accept.includes('text') &&
                            (accept.includes('image') || accept.includes('.jpg') || accept.includes('.png') || accept.includes('.gif'))
                        );

                        let container = '';
                        const uiEl = el.closest('[data-ui], [data-testid], [class*="field"], [class*="upload"], section, form');
                        if (uiEl) {
                            container += ' ' + (uiEl.getAttribute('data-ui') || '');
                            container += ' ' + (uiEl.getAttribute('data-testid') || '');
                            container += ' ' + (uiEl.getAttribute('aria-label') || '');
                            const lbl = uiEl.querySelector('label, h1, h2, h3, h4, h5, h6, legend, [class*="label"], [class*="title"]');
                            if (lbl) container += ' ' + (lbl.innerText || '');
                        }
                        let cur = el.parentElement;
                        for (let k = 0; k < 3 && cur; k++) {
                            const t = (cur.innerText || '').slice(0, 150);
                            if (t) container += ' ' + t;
                            cur = cur.parentElement;
                        }
                        const dataUi = (el.getAttribute('data-ui') || (uiEl ? uiEl.getAttribute('data-ui') : '') || '').toLowerCase();
                        return { id, name, aria, accept, dataUi, isImageOnly, container: container.toLowerCase() };
                    }""")
                    meta_list.append({"index": idx, "locator": el, **meta})

                # Exclude image/avatar uploads from candidate document consideration
                doc_inputs = [m for m in meta_list if not m["isImageOnly"] and m.get("dataUi") not in ("avatar", "photo") and not any(k in m["container"] for k in ("avatar", "headshot"))]
                if not doc_inputs:
                    doc_inputs = meta_list

                # Phase 0: Explicit data-ui="resume" / data-ui="cover_letter" (Workable mandatory field vs top Autofill banner)
                for m in doc_inputs:
                    if m.get("dataUi") == "resume" and resume_inp is None:
                        resume_inp = m["locator"]
                    elif m.get("dataUi") == "cover_letter" and cover_inp is None and not has_cover_textarea:
                        cover_inp = m["locator"]

                # Phase 1: Semantic matching via keywords
                for m in doc_inputs:
                    haystack = f"{m['id']} {m['name']} {m['aria']} {m['container']}"
                    if any(w in haystack for w in ("cover letter", "cover_letter", "coverletter", "cover")):
                        if cover_inp is None and not has_cover_textarea:
                            cover_inp = m["locator"]
                    elif any(w in haystack for w in ("resume", "résumé", "cv", "curriculum")):
                        if resume_inp is None:
                            resume_inp = m["locator"]

                # Phase 2: Positional / count fallback
                if len(doc_inputs) == 1:
                    if resume_inp is None:
                        resume_inp = doc_inputs[0]["locator"]
                elif len(doc_inputs) >= 2:
                    if resume_inp is None and cover_inp is not None:
                        for m in doc_inputs:
                            if m["locator"] != cover_inp:
                                resume_inp = m["locator"]
                                break
                    elif cover_inp is None and resume_inp is not None and not has_cover_textarea:
                        for m in doc_inputs:
                            if m["locator"] != resume_inp:
                                cover_inp = m["locator"]
                                break
                    elif resume_inp is None and cover_inp is None:
                        resume_inp = doc_inputs[0]["locator"]
                        if not has_cover_textarea:
                            cover_inp = doc_inputs[1]["locator"]

            # Upload Resume PDF
            if resume_pdf and os.path.exists(resume_pdf) and resume_inp is not None:
                try:
                    resume_inp.set_input_files(resume_pdf, timeout=3000)
                    resume_uploaded = True
                    filled_count += 1
                    logger.info(f"Resume uploaded successfully: {os.path.basename(resume_pdf)}")
                    time.sleep(0.5)
                except Exception as e:
                    logger.debug(f"Resume upload error: {e}")

            # Upload Cover Letter PDF (only if dedicated cover_inp exists and no cover letter textarea was present)
            if cover_pdf and os.path.exists(cover_pdf):
                cl_uploaded = False
                if cover_inp is not None:
                    try:
                        cover_inp.set_input_files(cover_pdf, timeout=3000)
                        cl_uploaded = True
                        cover_letter_uploaded = True
                        filled_count += 1
                        logger.info(f"Cover letter uploaded successfully: {os.path.basename(cover_pdf)}")
                        time.sleep(0.5)
                    except Exception as e:
                        logger.debug(f"Cover letter initial upload error: {e}")

                # If primary attempt failed (e.g. dynamic unmount shifted elements), re-query only if explicit cover input exists
                if not cl_uploaded and not has_cover_textarea:
                    try:
                        remaining_inputs = target.locator('input[type="file"]')
                        rem_count = remaining_inputs.count()
                        if rem_count > 1:
                            for r_idx in range(rem_count):
                                r_el = remaining_inputs.nth(r_idx)
                                r_text = r_el.evaluate("""el => {
                                    const p = el.closest('div, section, fieldset, li, tr, form') || el.parentElement;
                                    return `${el.id} ${el.name} ${el.getAttribute('aria-label') || ''} ${p ? p.innerText : ''}`.toLowerCase();
                                }""")
                                if any(w in r_text for w in ("cover", "letter")):
                                    r_el.set_input_files(cover_pdf, timeout=3000)
                                    cover_letter_uploaded = True
                                    filled_count += 1
                                    logger.info(f"Cover letter uploaded via fallback: {os.path.basename(cover_pdf)}")
                                    break
                    except Exception as e:
                        logger.debug(f"Cover letter fallback upload error: {e}")

        except Exception as e:
            logger.debug(f"File upload discovery/upload error: {e}")

        # Section 4.5: Cover Letter Textarea Fallback (if no file input or file input failed)
        if not cover_letter_uploaded:
            try:
                cl_textarea = target.locator(
                    'textarea[id*="cover" i], textarea[name*="cover" i], '
                    'textarea[placeholder*="cover" i], textarea[aria-label*="cover" i]'
                ).first
                if cl_textarea.count() > 0 and not (cl_textarea.input_value() or "").strip():
                    txt_path = files.get("cover_letter_txt") or files.get("cover_letter_md")
                    cl_text = ""
                    if txt_path and os.path.exists(txt_path):
                        with open(txt_path, "r", encoding="utf-8") as f:
                            cl_text = f.read().strip()
                    if cl_text:
                        cl_textarea.fill(cl_text, timeout=2000)
                        cover_letter_uploaded = True
                        filled_count += 1
                        logger.info("Cover letter filled into textarea")
            except Exception as e:
                logger.debug(f"Cover letter textarea fill error: {e}")

    return (filled_count, resume_uploaded, cover_letter_uploaded)
