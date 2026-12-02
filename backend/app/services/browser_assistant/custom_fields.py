import logging
import re
import time
from typing import Any, Dict, List, Optional
from ..question_answerer import answer_single_question
from .dom_helpers import _highlight_manual_field

logger = logging.getLogger(__name__)


def fill_custom_fields(
    page: Any,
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
    Executes Section 6 of form discovery & autofill:
    - Labeled text inputs, textareas, native <select> dropdowns, and React/async comboboxes.
    - Closes lingering dropdowns/popovers cleanly at the end.
    Returns filled_count_delta.
    """
    filled_count = 0

    # 6. Inspect and answer remaining labeled text inputs, textareas, selects, and React/Custom comboboxes
    try:
        elements = target.locator(
            "input:visible:not([type='file']):not([type='radio']):not([type='checkbox']):not([type='hidden']):not([type='submit']):not([type='button']):not([type='search']), "
            "textarea:visible, select:visible, "
            "div[role='combobox']:visible, button[role='combobox']:visible, "
            "button[aria-haspopup='listbox']:visible, div[aria-haspopup='listbox']:visible"
        )
        el_count = min(elements.count(), 150)
        handled_containers = set()
        logger.debug(f"[LOOP START] total elements={el_count}")
        for i in range(el_count):
            el = elements.nth(i)
            el_id = ""
            try:
                if el.is_disabled():
                    continue
                if el.get_attribute("readonly") is not None and (el.get_attribute("role") or "").lower() != "combobox":
                    continue
                tag_name = (el.evaluate("el => el.tagName.toLowerCase()")) or "input"
                inp_type = (el.get_attribute("type") or "text").lower()
                role_attr = (el.get_attribute("role") or "").lower()
                aria_popup = (el.get_attribute("aria-haspopup") or "").lower()
                el_id = el.get_attribute("id") or ""
                is_combobox = role_attr == "combobox" or aria_popup == "listbox"

                # Deduplicate React-Select wrapper + inner <input role="combobox"> so each combobox is handled once
                if is_combobox:
                    container_sig = el.evaluate(r"""el => {
                        const c = el.closest('.select__control, [data-testid="field"], .application-question, [class*="select-container"]');
                        if (!c) return '';
                        if (!c.dataset.jpSig) c.dataset.jpSig = 'jp_' + Math.random().toString(36).slice(2, 9);
                        return c.dataset.jpSig;
                    }""")
                    if container_sig and container_sig in handled_containers:
                        continue
                    if container_sig:
                        handled_containers.add(container_sig)

                logger.debug(f"[LOOP ITEM] i={i}/{el_count}, tag={tag_name}, id={el_id}, role={role_attr}, combo={is_combobox}")

                is_req = (
                    el.get_attribute("required") is not None
                    or el.get_attribute("aria-required") == "true"
                )

                if tag_name in ("input", "textarea") and not is_combobox:
                    existing_val = (el.input_value() or "").strip()
                    if existing_val:
                        continue
                elif tag_name == "select":
                    cur_sel = el.evaluate(r"""el => {
                        const opt = el.options[el.selectedIndex];
                        const txt = opt ? (opt.text || '').trim().toLowerCase() : '';
                        const val = (el.value || '').trim();
                        const isPlaceholder = !val || !txt || /^(select|choose|--|please select|none|-+)$/i.test(txt) || txt.startsWith('select ') || txt.startsWith('choose ');
                        return { isPlaceholder, txt };
                    }""")
                    if not cur_sel.get("isPlaceholder"):
                        continue
                elif is_combobox:
                    existing_txt = (el.inner_text() or "").strip().lower()
                    if not existing_txt:
                        try:
                            existing_txt = el.evaluate(r"""el => {
                                const c = el.closest('.select__value-container, [class*="value-container"], .select__control');
                                if (!c) return '';
                                const singleVal = c.querySelector('.select__single-value, [class*="singleValue"], [class*="selected"]');
                                return singleVal ? (singleVal.innerText || '').trim() : '';
                            }""").lower()
                        except Exception:
                            pass
                    is_placeholder_cb = (
                        not existing_txt
                        or existing_txt in ("select", "select...", "select an option", "choose", "choose...", "--", "search", "type to search")
                        or existing_txt.startswith(("select ", "choose "))
                    )
                    if not is_placeholder_cb:
                        continue

                # Accurate, scoped label extraction (never climbs across whole form; never rejects labels containing "select"!)
                label_text = el.evaluate(
                    r"""el => {
                        const isPlaceholderOnly = (txt) => {
                            const t = (txt || '').trim().toLowerCase();
                            return !t || t.length < 2 || ['select', 'select...', 'select an option', 'select one', 'choose', 'choose...', 'choose an option', '--', 'search', 'textbox', 'combobox', 'option', 'please select'].includes(t);
                        };
                        // 1. Native el.labels
                        if (el.labels && el.labels.length > 0) {
                            const t = Array.from(el.labels).map(l => l.innerText).join(' ').trim();
                            if (!isPlaceholderOnly(t)) return t;
                        }
                        // 2. aria-labelledby (supports space-separated multi-ID lists!)
                        const ariaLbl = el.getAttribute('aria-labelledby');
                        if (ariaLbl) {
                            const parts = ariaLbl.split(/\s+/).map(id => document.getElementById(id)?.innerText?.trim()).filter(Boolean);
                            const joined = parts.join(' ').trim();
                            if (!isPlaceholderOnly(joined)) return joined;
                        }
                        // 3. aria-label (unless placeholder-only)
                        const aria = (el.getAttribute('aria-label') || '').trim();
                        if (!isPlaceholderOnly(aria)) return aria;
                        // 4. label[for=id]
                        if (el.id) {
                            try {
                                const forLbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
                                if (forLbl && !isPlaceholderOnly(forLbl.innerText)) return forLbl.innerText.trim();
                            } catch (e) {}
                        }
                        // 5. Closest fieldset > legend
                        const fs = el.closest('fieldset');
                        if (fs) {
                            const leg = fs.querySelector('legend');
                            if (leg && !isPlaceholderOnly(leg.innerText)) return leg.innerText.trim();
                        }
                        // 6. Scoped field-container walk (STOP before crossing <form>/<section>/<main> or multi-field wrappers!)
                        let cur = el.parentElement;
                        for (let k = 0; k < 8 && cur && !['FORM', 'BODY', 'MAIN', 'SECTION'].includes(cur.tagName); k++) {
                            // Stop if this wrapper contains more than 1 distinct top-level input/select/textarea/combobox
                            const siblingControls = cur.querySelectorAll('input:not([type="hidden"]):not([type="radio"]):not([type="checkbox"]), textarea, select, [role="combobox"], [aria-haspopup="listbox"]');
                            const distinctControls = new Set(Array.from(siblingControls).map(c => c.closest('.select__control') || c));
                            if (distinctControls.size > 1) break;

                            const candidates = cur.querySelectorAll('label, legend, [data-testid*="label"], [class*="label"], [class*="question"], h3, h4, h5, h6, p');
                            for (const c of candidates) {
                                if (c === el || el.contains(c)) continue;
                                // Only take text that precedes the control or wraps it cleanly
                                const ht = (c.innerText || '').trim();
                                if (!isPlaceholderOnly(ht) && ht !== (el.innerText || '').trim() && ht.length <= 320) {
                                    return ht;
                                }
                            }
                            // Check immediate preceding label-like sibling
                            if (cur.previousElementSibling) {
                                const prevTag = cur.previousElementSibling.tagName;
                                if (['LABEL', 'SPAN', 'P', 'H3', 'H4', 'H5', 'DIV'].includes(prevTag) &&
                                    !cur.previousElementSibling.querySelector('input, select, textarea, [role="combobox"]')) {
                                    const prevTxt = (cur.previousElementSibling.innerText || '').trim();
                                    if (!isPlaceholderOnly(prevTxt) && prevTxt.length <= 300) {
                                        return prevTxt;
                                    }
                                }
                            }
                            cur = cur.parentElement;
                        }
                        return (el.getAttribute('placeholder') || el.getAttribute('name') || el.getAttribute('id') || '').trim();
                    }"""
                )
                label_clean = (label_text or "").replace("*", "").strip()
                if "*" in (label_text or ""):
                    is_req = True

                if not label_clean or len(label_clean) < 2 or label_clean.lower() in ("select", "choose", "first option", "select..."):
                    raw_id = (el.get_attribute("id") or el.get_attribute("name") or "").replace("_", " ").replace("-", " ")
                    if any(k in raw_id.lower() for k in ("race", "ethnicity", "hispanic", "veteran", "disability", "gender", "pronoun", "country", "state", "city", "school", "degree", "major", "salary")):
                        label_clean = raw_id

                # Sanitize EEO select labels on Lever / Greenhouse so option text never pollutes the label
                raw_name = (el.get_attribute("name") or "").lower()
                raw_id_attr = (el.get_attribute("id") or "").lower()
                if "eeo[race]" in raw_name or "race" in raw_id_attr or "job_application_race" in raw_name:
                    label_clean = "Race"
                elif "eeo[gender]" in raw_name or "gender" in raw_id_attr or "job_application_gender" in raw_name:
                    label_clean = "Gender"
                elif "eeo[veteran]" in raw_name or "veteran" in raw_id_attr:
                    label_clean = "Veteran status"
                elif "eeo[disability]" in raw_name or "disability" in raw_id_attr:
                    label_clean = "Disability status"

                if not label_clean or len(label_clean) < 2:
                    continue

                options_list: Optional[List[str]] = None
                menu_locators: List[Any] = []
                combobox_opened = False

                if tag_name == "select":
                    options_list = el.evaluate(
                        "el => Array.from(el.options).map(o => o.text.trim()).filter(Boolean)"
                    )
                elif is_combobox:
                    # Open combobox FIRST so we can read its actual options and pass them to answer_single_question!
                    try:
                        el.scroll_into_view_if_needed(timeout=1500)
                        el.click(force=True, timeout=1200)
                        combobox_opened = True
                        time.sleep(0.3)
                    except Exception as click_err:
                        logger.debug(f"[COMBOBOX OPEN ERR] {el_id}: {click_err}")

                    aria_ctrl = el.get_attribute("aria-controls") or el.get_attribute("aria-owns") or ""
                    if aria_ctrl:
                        menu_locators.append(target.locator(f"#{aria_ctrl}"))
                    if el_id:
                        menu_locators.append(target.locator(f"#{el_id}-list"))
                    menu_locators.append(target.locator("[role='listbox']:visible, .select__menu:visible, ul[data-testid='menuList']:visible").first)

                    for m_loc in menu_locators:
                        try:
                            opts_found = m_loc.locator("[role='option'], li, div[data-testid='menuListLabel'], .select__option").all_inner_texts()
                            cleaned_opts = [o.strip() for o in opts_found if o and o.strip()]
                            if cleaned_opts:
                                options_list = cleaned_opts
                                break
                        except Exception:
                            pass

                effective_ftype = (
                    "combobox" if is_combobox else
                    ("number" if inp_type == "number" else
                     ("date" if inp_type == "date" else
                      ("url" if inp_type == "url" else tag_name)))
                )

                qa = answer_single_question(
                    question_text=label_clean,
                    job_data=job_data,
                    profile_data=profile_data,
                    candidate_skills=candidate_skills,
                    app_kit=app_kit,
                    options=options_list,
                    field_type=effective_ftype,
                    required=is_req,
                )
                logger.debug(f"[LOOP QA] {el_id or label_clean[:30]}: ans={qa.get('answer')}, conf={qa.get('confidence')}")
                discovered_qa.append(qa)

                # NEVER paste low-confidence guesses or generic essays into unrecognized fields!
                ans_val = (qa.get("answer") or "").strip()
                if qa["confidence"] == "manual_needed" or not ans_val:
                    if combobox_opened:
                        try:
                            el.press("Escape")
                            el.blur()
                        except Exception:
                            pass
                    if is_req or qa["confidence"] == "manual_needed":
                        if is_req:
                            unanswered_required.append(label_clean)
                        manual_review_fields.append(label_clean)
                        _highlight_manual_field(el, label_clean)
                    continue

                # Type-safe formatting guards before filling
                if effective_ftype == "number":
                    num_clean = re.sub(r"[^0-9.]", "", ans_val.split("-")[0])
                    if not num_clean:
                        if is_req:
                            unanswered_required.append(label_clean)
                        _highlight_manual_field(el, label_clean)
                        continue
                    ans_val = num_clean
                elif effective_ftype == "date" and not re.match(r"^\d{4}-\d{2}-\d{2}$", ans_val):
                    if is_req:
                        unanswered_required.append(label_clean)
                    _highlight_manual_field(el, label_clean)
                    continue
                elif effective_ftype == "url" and not ans_val.lower().startswith(("http://", "https://")):
                    ans_val = "https://" + ans_val

                logger.debug(f"[LOOP APPLYING] {el_id}: role={role_attr}, ans={ans_val}")
                if tag_name == "select":
                    sel_done = False
                    try:
                        el.select_option(label=ans_val, timeout=1500)
                        sel_done = True
                        filled_count += 1
                    except Exception:
                        pass
                    if not sel_done:
                        try:
                            matched_val = el.evaluate(r"""(sel, targetText) => {
                                const opts = Array.from(sel.options);
                                const targetLower = String(targetText).toLowerCase().trim();
                                const exact = opts.find(o => o.text.trim().toLowerCase() === targetLower);
                                if (exact) return exact.value || exact.text;
                                const partial = opts.find(o => {
                                    const t = o.text.trim().toLowerCase();
                                    return t && (t.includes(targetLower) || targetLower.includes(t));
                                });
                                if (partial) return partial.value || partial.text;
                                return null;
                            }""", str(ans_val))
                            if matched_val is not None:
                                el.select_option(value=matched_val, timeout=1500)
                                filled_count += 1
                            elif is_req:
                                unanswered_required.append(label_clean)
                                _highlight_manual_field(el, label_clean)
                        except Exception as sel_err:
                            logger.debug(f"[SELECT FALLBACK ERR] {el_id}: {sel_err}")
                elif is_combobox:
                    opt_loc = None

                    def _find_matching_option(loc_list: List[Any], search_val: str) -> Any:
                        sv_low = search_val.strip().lower()
                        for m_loc in loc_list:
                            try:
                                opt_els = m_loc.locator("[role='option'], li, div[data-testid='menuListLabel'], .select__option")
                                o_cnt = min(opt_els.count(), 40)
                                exact_el = None
                                partial_el = None
                                for oi in range(o_cnt):
                                    cand = opt_els.nth(oi)
                                    if not cand.is_visible():
                                        continue
                                    otxt = (cand.inner_text() or "").strip().lower()
                                    if not otxt:
                                        continue
                                    if otxt == sv_low:
                                        exact_el = cand
                                        break
                                    if not partial_el and (sv_low in otxt or otxt in sv_low):
                                        partial_el = cand
                                if exact_el is not None:
                                    return exact_el
                                if partial_el is not None:
                                    return partial_el
                            except Exception:
                                pass
                        return None

                    opt_loc = _find_matching_option(menu_locators, str(ans_val))

                    # Async/searchable combobox (e.g. School or Location): type search term to load options
                    if opt_loc is None and tag_name == "input":
                        try:
                            search_term = str(ans_val).split(",")[0].strip()
                            if search_term:
                                el.press_sequentially(search_term, delay=35)
                                time.sleep(0.45)
                                aria_ctrl_after = el.get_attribute("aria-controls") or el.get_attribute("aria-owns") or ""
                                if aria_ctrl_after:
                                    menu_locators.insert(0, target.locator(f"#{aria_ctrl_after}"))
                                opt_loc = _find_matching_option(menu_locators, search_term)
                        except Exception as type_err:
                            logger.debug(f"[COMBOBOX TYPE ERR] {el_id}: {type_err}")

                    if opt_loc is not None:
                        try:
                            opt_loc.click(force=True, timeout=1500)
                            filled_count += 1
                            time.sleep(0.25)
                        except Exception as e:
                            logger.debug(f"[COMBOBOX FILL error] {el_id}: {e}")
                            try:
                                el.press("Escape")
                                el.blur()
                            except Exception:
                                pass
                    else:
                        logger.debug(f"[COMBOBOX NO OPT_LOC FOUND] {el_id}: ans={ans_val}")
                        # Always close menu cleanly so an open dropdown NEVER blocks clicks below!
                        try:
                            if tag_name == "input":
                                el.fill("", timeout=800)
                            el.press("Escape")
                            el.blur()
                        except Exception:
                            pass
                        if is_req:
                            unanswered_required.append(label_clean)
                            manual_review_fields.append(label_clean)
                            _highlight_manual_field(el, label_clean)
                else:
                    el.fill(str(ans_val), timeout=1500)
                    filled_count += 1
            except Exception as item_err:
                logger.debug(f"[LOOP ITEM ERROR] i={i}, id={el_id}: {item_err}")
                try:
                    page.keyboard.press("Escape")
                except Exception:
                    pass
    except Exception as e:
        logger.debug(f"Custom field discovery error: {e}")

    # Close any lingering dropdowns / popovers / sticky focus so user clicks (CAPTCHAs & Submit) are never obstructed
    try:
        page.keyboard.press("Escape")
        target.evaluate("() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); }")
    except Exception:
        pass

    return filled_count
