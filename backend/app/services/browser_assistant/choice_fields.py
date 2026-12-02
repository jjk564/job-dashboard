import logging
from typing import Any, Dict, List, Optional
from ..question_answerer import answer_single_question
from .dom_helpers import _highlight_manual_field

logger = logging.getLogger(__name__)


def fill_choice_fields(
    target: Any,
    job_data: Dict[str, Any],
    profile_data: Dict[str, Any],
    candidate_skills: Optional[List[Any]],
    app_kit: Optional[Dict[str, Any]],
    discovered_qa: List[Dict[str, Any]],
    unanswered_required: List[str],
    manual_review_fields: List[str],
) -> int:
    """
    Executes Sections 5, 5.5, and 5.7:
    - Native <input type="radio"> groups
    - Custom button-based radio / Yes-No toggle groups
    - Consent / Privacy / SMS checkboxes (never touching CAPTCHA checkboxes)
    Returns filled_count_delta.
    """
    filled_count = 0

    # 5. Discover and answer Radio Button groups (`input[type="radio"]`)
    try:
        radios = target.locator("input[type='radio']")
        r_count = min(radios.count(), 120)
        radio_groups: Dict[str, List[Dict[str, Any]]] = {}
        for i in range(r_count):
            r_el = radios.nth(i)
            r_name = r_el.get_attribute("name") or f"group_{i}"
            info = r_el.evaluate(
                """el => {
                    const isChecked = Boolean(el.checked);
                    let optLabel = '';
                    if (el.labels && el.labels.length > 0) {
                        optLabel = Array.from(el.labels).map(l => l.innerText).join(' ').trim();
                    }
                    if (!optLabel) {
                        optLabel = (
                            el.closest('[role="radio"]')?.innerText ||
                            el.closest('[data-testid*="radio-label"]')?.innerText ||
                            el.closest('label')?.innerText ||
                            el.getAttribute('aria-label') ||
                            el.value ||
                            ''
                        ).trim();
                    }
                    if (!optLabel && el.parentElement) {
                        optLabel = (el.parentElement.innerText || '').trim();
                    }
                    let promptText = '';
                    // 1. Check fieldset > legend
                    const fs = el.closest('fieldset');
                    if (fs) {
                        const leg = fs.querySelector('legend');
                        if (leg && leg.innerText.trim()) promptText = leg.innerText.trim();
                    }
                    // 2. Check [role="radiogroup"] aria-labelledby / aria-label
                    if (!promptText) {
                        const rg = el.closest('[role="radiogroup"]');
                        if (rg) {
                            const lblBy = rg.getAttribute('aria-labelledby');
                            if (lblBy) {
                                const parts = lblBy.split(/\\s+/).map(id => document.getElementById(id)?.innerText?.trim()).filter(Boolean);
                                if (parts.length) promptText = parts.join(' ');
                            }
                            if (!promptText && rg.getAttribute('aria-label')) {
                                promptText = rg.getAttribute('aria-label').trim();
                            }
                        }
                    }
                    // 3. Scoped field-container walk (never cross <form> / <section> boundaries)
                    if (!promptText) {
                        let cur = el.parentElement;
                        for (let k = 0; k < 8 && cur && !['FORM', 'BODY', 'MAIN', 'SECTION'].includes(cur.tagName); k++) {
                            const isField = (
                                cur.getAttribute('data-testid') === 'field' ||
                                cur.classList.contains('application-question') ||
                                cur.classList.contains('eun831x1') ||
                                /(?:field|question|form-group|form-item)/i.test(String(cur.className || ''))
                            );
                            if (isField) {
                                const lbl = cur.querySelector('legend, label:not(:has(input[type="radio"])), [class*="label"]:not(:has(input)), [class*="question-text"], p, h3, h4, h5');
                                if (lbl) {
                                    const txt = (lbl.innerText || '').trim();
                                    if (txt && txt.length > 2 && txt.toLowerCase() !== optLabel.toLowerCase()) {
                                        promptText = txt;
                                        break;
                                    }
                                }
                                if (cur.previousElementSibling) {
                                    const prev = (cur.previousElementSibling.innerText || '').trim();
                                    if (prev && prev.length > 2 && prev.length < 300 && prev.toLowerCase() !== optLabel.toLowerCase()) {
                                        promptText = prev;
                                        break;
                                    }
                                }
                                break;
                            }
                            cur = cur.parentElement;
                        }
                    }
                    const isReq = el.hasAttribute('required') || el.getAttribute('aria-required') === 'true' || (promptText && promptText.includes('*'));
                    return { optLabel, promptText, isReq, isChecked };
                }"""
            )
            radio_groups.setdefault(r_name, []).append({"index": i, **info})

        for r_name, items in radio_groups.items():
            # Skip radio groups that already have a selection
            if any(it.get("isChecked") for it in items):
                continue
            prompt = next((it["promptText"] for it in items if it.get("promptText")), r_name).replace("*", "").strip()
            options_list = [it["optLabel"] for it in items if it.get("optLabel")]
            is_req = any(it.get("isReq") for it in items)

            qa = answer_single_question(
                question_text=prompt,
                job_data=job_data,
                profile_data=profile_data,
                candidate_skills=candidate_skills,
                app_kit=app_kit,
                options=options_list,
                field_type="radio",
                required=is_req,
            )
            discovered_qa.append(qa)

            if qa["confidence"] == "manual_needed" or not (qa.get("answer") or "").strip():
                if is_req:
                    unanswered_required.append(prompt)
                manual_review_fields.append(prompt)
                _highlight_manual_field(radios.nth(items[0]["index"]), prompt)
                continue

            desired_ans = (qa.get("answer") or "").strip().lower()
            matched_item = next(
                (it for it in items if it["optLabel"].lower() == desired_ans),
                None,
            )
            if not matched_item:
                matched_item = next(
                    (it for it in items if desired_ans in it["optLabel"].lower() or it["optLabel"].lower() in desired_ans),
                    None,
                )
            if not matched_item and desired_ans.startswith("yes"):
                matched_item = next(
                    (it for it in items if "yes" in it["optLabel"].lower() or it["optLabel"].lower() == "true"),
                    None,
                )

            if matched_item:
                checked_ok = False
                try:
                    r_loc = radios.nth(matched_item["index"])
                    r_loc.evaluate("el => (el.closest('[role=\"radio\"]') || el.closest('label') || el).click()")
                    checked_ok = True
                    filled_count += 1
                except Exception:
                    pass

                if not checked_ok:
                    try:
                        r_loc = radios.nth(matched_item["index"])
                        r_loc.check(force=True, timeout=1000)
                        checked_ok = True
                        filled_count += 1
                    except Exception:
                        pass

                if not checked_ok:
                    try:
                        lbl_text = matched_item["optLabel"]
                        click_target = target.locator(
                            f"text='{lbl_text}':visible, label:has-text('{lbl_text}'):visible"
                        ).first
                        if click_target.count() > 0:
                            click_target.click(force=True, timeout=1000)
                            filled_count += 1
                    except Exception:
                        pass
            elif is_req:
                unanswered_required.append(prompt)
                manual_review_fields.append(prompt)
                _highlight_manual_field(radios.nth(items[0]["index"]), prompt)
    except Exception as e:
        logger.debug(f"Radio group discovery error: {e}")

    # 5.5 Custom Button-based Radio / Yes-No Toggle Groups (Ashby, Workable, Greenhouse React, Lever)
    try:
        custom_groups = target.locator(
            "[role='radiogroup']:visible, "
            "[class*='yesno' i]:visible, "
            "[class*='yes-no' i]:visible, "
            "[data-testid*='yes-no' i]:visible, "
            "[data-testid*='boolean' i]:visible"
        )
        cg_count = min(custom_groups.count(), 40)
        for g_idx in range(cg_count):
            grp = custom_groups.nth(g_idx)
            try:
                # Skip if this group already wraps native <input type="radio"> handled above
                if grp.locator("input[type='radio']").count() > 0:
                    continue
                btns = grp.locator("button:visible, [role='radio']:visible")
                b_cnt = btns.count()
                if b_cnt < 2 or b_cnt > 10:
                    continue
                g_info = grp.evaluate("""el => {
                    const opts = Array.from(el.querySelectorAll('button, [role="radio"]'))
                        .filter(b => b.offsetParent !== null)
                        .map(b => ({
                            text: (b.innerText || b.getAttribute('aria-label') || '').trim(),
                            active: b.getAttribute('aria-checked') === 'true' || b.getAttribute('aria-pressed') === 'true' || /active|selected|checked/i.test(String(b.className || ''))
                        }));
                    let prompt = '';
                    const lblBy = el.getAttribute('aria-labelledby');
                    if (lblBy) {
                        prompt = lblBy.split(/\\s+/).map(id => document.getElementById(id)?.innerText?.trim()).filter(Boolean).join(' ');
                    }
                    if (!prompt && el.getAttribute('aria-label')) prompt = el.getAttribute('aria-label').trim();
                    if (!prompt) {
                        let cur = el.parentElement;
                        for (let k = 0; k < 5 && cur && !['FORM', 'BODY', 'MAIN', 'SECTION'].includes(cur.tagName); k++) {
                            const lbl = cur.querySelector('label, legend, [class*="label"], [class*="question"], p, h3, h4');
                            if (lbl && !el.contains(lbl) && (lbl.innerText || '').trim().length > 2) {
                                prompt = lbl.innerText.trim();
                                break;
                            }
                            cur = cur.parentElement;
                        }
                    }
                    const isReq = el.getAttribute('aria-required') === 'true' || (prompt && prompt.includes('*'));
                    return { opts, prompt, isReq };
                }""")
                opts_meta = g_info.get("opts") or []
                if any(o.get("active") for o in opts_meta):
                    continue
                prompt = (g_info.get("prompt") or "").replace("*", "").strip()
                opt_texts = [o["text"] for o in opts_meta if o.get("text")]
                if not prompt or len(opt_texts) < 2:
                    continue
                qa = answer_single_question(
                    question_text=prompt,
                    job_data=job_data,
                    profile_data=profile_data,
                    candidate_skills=candidate_skills,
                    app_kit=app_kit,
                    options=opt_texts,
                    field_type="radio",
                    required=bool(g_info.get("isReq")),
                )
                discovered_qa.append(qa)
                if qa["confidence"] == "manual_needed" or not (qa.get("answer") or "").strip():
                    if g_info.get("isReq"):
                        unanswered_required.append(prompt)
                    manual_review_fields.append(prompt)
                    _highlight_manual_field(grp, prompt)
                    continue
                desired = (qa.get("answer") or "").strip().lower()
                target_idx = next((idx for idx, txt in enumerate(opt_texts) if txt.lower() == desired), None)
                if target_idx is None:
                    target_idx = next((idx for idx, txt in enumerate(opt_texts) if desired in txt.lower() or txt.lower() in desired), None)
                if target_idx is not None:
                    btns.nth(target_idx).click(timeout=1500)
                    filled_count += 1
            except Exception as cg_err:
                logger.debug(f"[CUSTOM RADIO ERR] idx={g_idx}: {cg_err}")
    except Exception as e:
        logger.debug(f"Custom radio group error: {e}")

    # 5.7 Checkboxes (Privacy Policy, Terms, GDPR, Certifications, SMS Consent)
    try:
        checkboxes = target.locator("input[type='checkbox'], [role='checkbox']:visible")
        cb_count = min(checkboxes.count(), 40)
        for c_idx in range(cb_count):
            cb = checkboxes.nth(c_idx)
            try:
                cb_info = cb.evaluate("""el => {
                    const isInput = el.tagName.toLowerCase() === 'input';
                    const isChecked = isInput ? Boolean(el.checked) : (el.getAttribute('aria-checked') === 'true');
                    const isDisabled = isInput ? Boolean(el.disabled) : (el.getAttribute('aria-disabled') === 'true');
                    const idStr = `${el.id || ''} ${el.name || ''} ${el.className || ''}`.toLowerCase();
                    // Never touch CAPTCHA checkboxes!
                    const isCaptcha = idStr.includes('captcha') || idStr.includes('turnstile') || Boolean(el.closest('.g-recaptcha, .h-captcha, .cf-turnstile'));
                    let labelText = '';
                    if (isInput && el.labels && el.labels.length > 0) {
                        labelText = Array.from(el.labels).map(l => l.innerText).join(' ').trim();
                    }
                    if (!labelText) {
                        const lbl = el.closest('label');
                        if (lbl) labelText = (lbl.innerText || '').trim();
                    }
                    if (!labelText && el.getAttribute('aria-label')) {
                        labelText = el.getAttribute('aria-label').trim();
                    }
                    if (!labelText && el.parentElement) {
                        labelText = (el.parentElement.innerText || '').trim().slice(0, 260);
                    }
                    const isReq = el.hasAttribute('required') || el.getAttribute('aria-required') === 'true' || labelText.includes('*');
                    return { isInput, isChecked, isDisabled, isCaptcha, labelText, isReq };
                }""")
                if cb_info.get("isCaptcha") or cb_info.get("isChecked") or cb_info.get("isDisabled"):
                    continue
                cb_label = (cb_info.get("labelText") or "").replace("*", "").strip()
                if not cb_label or len(cb_label) < 3:
                    continue
                qa = answer_single_question(
                    question_text=cb_label,
                    job_data=job_data,
                    profile_data=profile_data,
                    candidate_skills=candidate_skills,
                    app_kit=app_kit,
                    options=["Yes", "No"],
                    field_type="checkbox",
                    required=bool(cb_info.get("isReq")),
                )
                ans_low = (qa.get("answer") or "").strip().lower()
                if qa["confidence"] != "manual_needed" and ans_low in ("yes", "true", "i agree", "i acknowledge", "i consent", "accept", "agree"):
                    try:
                        if cb_info.get("isInput"):
                            cb.check(force=True, timeout=1200)
                        else:
                            cb.click(force=True, timeout=1200)
                        filled_count += 1
                    except Exception:
                        try:
                            cb.evaluate("el => (el.closest('label') || el).click()")
                            filled_count += 1
                        except Exception:
                            pass
                elif cb_info.get("isReq") and qa["confidence"] == "manual_needed":
                    unanswered_required.append(cb_label[:80])
                    manual_review_fields.append(cb_label[:80])
                    _highlight_manual_field(cb, cb_label[:80])
            except Exception as cb_err:
                logger.debug(f"[CHECKBOX ERR] idx={c_idx}: {cb_err}")
    except Exception as e:
        logger.debug(f"Checkbox discovery error: {e}")

    return filled_count
