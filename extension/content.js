(() => {
  // Never run inside CAPTCHA, auth, tracker, or blank subframes
  if (window !== window.top) {
    const h = (window.location.hostname || '').toLowerCase();
    if (!h || /(recaptcha|hcaptcha|turnstile|captcha|doubleclick|googlesyndication|adsrvr|adnxs|casalemedia|googleapis\.com|facebook|linkedin\.com\/px)/i.test(h)) {
      return;
    }
  }
  if (window.__jobPulseExtensionLoaded) return;
  window.__jobPulseExtensionLoaded = true;
  const IS_IFRAME = window !== window.top;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let isFilling = false;
  let lastMatchedCtx = null;
  let stateHref = window.location.href;
  let uploadedKindsForHref = new Set();
  let seenFieldSigsForHref = new Set();
  let autoStepFillsForHref = 0;
  let lastAutoFillCompletedAt = 0;

  function syncPerHrefState() {
    if (window.location.href !== stateHref) {
      stateHref = window.location.href;
      uploadedKindsForHref = new Set();
      seenFieldSigsForHref = new Set();
      autoStepFillsForHref = 0;
      lastAutoFillCompletedAt = 0;
    }
  }

  function isExtensionContextValid() {
    try {
      return Boolean(typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.id);
    } catch (_) {
      return false;
    }
  }

  function sendBg(msg) {
    return new Promise((resolve) => {
      if (!isExtensionContextValid()) {
        resolve({ ok: false, invalidated: true, error: 'Extension was reloaded — refresh this tab to reconnect.' });
        return;
      }
      try {
        chrome.runtime.sendMessage(msg, (resp) => {
          try {
            if (chrome.runtime.lastError) {
              resolve({ ok: false, error: chrome.runtime.lastError.message });
            } else {
              resolve(resp || { ok: false, error: 'No response' });
            }
          } catch (err) {
            resolve({ ok: false, invalidated: true, error: String(err) });
          }
        });
      } catch (err) {
        resolve({ ok: false, invalidated: true, error: String(err) });
      }
    });
  }

  // ── Deep Shadow DOM & Same-Origin Iframe Traversal ──────────────────────
  function getAllRoots(root = document, visited = new Set()) {
    const roots = [];
    if (!root || visited.has(root)) return roots;
    visited.add(root);
    roots.push(root);

    let allEls;
    try {
      allEls = root.querySelectorAll('*');
    } catch (_) {
      return roots;
    }

    for (const el of allEls) {
      if (el.shadowRoot && !visited.has(el.shadowRoot)) {
        roots.push(...getAllRoots(el.shadowRoot, visited));
      }
      if (el.tagName === 'IFRAME') {
        try {
          const doc = el.contentDocument;
          if (doc && !visited.has(doc)) {
            roots.push(...getAllRoots(doc, visited));
          }
        } catch (_) {
          // Cross-origin iframe (e.g. CAPTCHA) — never touch!
        }
      }
    }
    return roots;
  }

  function querySelectorAllDeep(selector, root = document) {
    const results = [];
    const seen = new Set();
    for (const r of getAllRoots(root)) {
      let found;
      try {
        found = r.querySelectorAll(selector);
      } catch (_) {
        continue;
      }
      for (const el of found) {
        if (!seen.has(el)) {
          seen.add(el);
          results.push(el);
        }
      }
    }
    return results;
  }

  function getParentDeep(el) {
    if (!el) return null;
    if (el.parentElement) return el.parentElement;
    const root = el.getRootNode ? el.getRootNode() : null;
    if (root && root instanceof ShadowRoot && root.host) return root.host;
    return null;
  }

  function closestDeep(el, selector) {
    let cur = el;
    while (cur) {
      try {
        if (cur.matches && cur.matches(selector)) return cur;
      } catch (_) {}
      cur = getParentDeep(cur);
    }
    return null;
  }

  function getShadowHost(el) {
    const root = el?.getRootNode ? el.getRootNode() : null;
    return root && root instanceof ShadowRoot ? root.host : null;
  }

  function extractDeepText(root = document, maxLen = 12000) {
    const chunks = [];
    let total = 0;
    const bodyTxt = (document.body?.innerText || '').trim();
    if (bodyTxt) {
      chunks.push(bodyTxt);
      total += bodyTxt.length;
    }
    for (const r of getAllRoots(root)) {
      if (r === document || total >= maxLen) continue;
      try {
        const txt = (r.textContent || '').replace(/\s+/g, ' ').trim();
        if (txt && txt.length > 3 && !bodyTxt.includes(txt.slice(0, 60))) {
          chunks.push(txt);
          total += txt.length;
        }
      } catch (_) {}
    }
    return chunks.join('\n').slice(0, maxLen);
  }

  function isVisible(el) {
    if (!el || !el.isConnected) return false;
    try {
      const win = el.ownerDocument?.defaultView || window;
      const style = win.getComputedStyle(el);
      if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return false;
      if (style.display === 'contents') return true;
      const rect = el.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0;
    } catch (_) {
      return false;
    }
  }

  function isControlOrHostVisible(el) {
    if (!el || !el.isConnected) return false;
    if (isVisible(el)) return true;
    const host = getShadowHost(el);
    if (host && isVisible(host)) return true;
    const lbl = el.closest && el.closest('label');
    if (lbl && isVisible(lbl)) return true;
    return false;
  }

  function isAutoGeneratedId(str) {
    const s = (str || '').trim();
    if (!s) return true;
    if (/^(?:spl|oc|sr|mat|ng|mui|rc|react|downshift|headlessui|radix|aria)?[-_]?(?:input|field|textarea|select|control|option|combo|autocomplete|checkbox|radio|element|id)[-_]?\d+$/i.test(s)) {
      return true;
    }
    if (/^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(s)) return true;
    if (/^\d+$/.test(s)) return true;
    return false;
  }

  function isPlaceholderOnly(txt) {
    const t = (txt || '').trim().toLowerCase();
    return !t || t.length < 2 || [
      'select', 'select...', 'select an option', 'select one',
      'choose', 'choose...', 'choose an option', '--', 'search',
      'textbox', 'combobox', 'option', 'please select', 'type here',
      'enter value', 'none', 'optional', 'required'
    ].includes(t);
  }

  function cleanCandidateLabel(txt) {
    if (!txt) return '';
    return String(txt)
      .replace(/\s+/g, ' ')
      .replace(/\s*\((?:required|optional)\)\s*/gi, ' ')
      .replace(/[\s*:]+(?:required|optional)\s*$/i, '')
      .replace(/\s+(?:choose\.\.\.|select\.\.\.|select one|select an option)$/i, '')
      .replace(/^[\s*:]+|[\s*:]+$/g, '')
      .trim();
  }

  function isNonFormChromeControl(el, label = '') {
    if (!el) return true;
    if (closestDeep(el, 'header, nav, footer, [role="navigation"], [role="banner"], [role="menubar"], [role="toolbar"]')) {
      return true;
    }
    const sig = `${el.id || ''} ${el.name || ''} ${el.getAttribute?.('data-automation') || ''} ${el.getAttribute?.('data-test') || ''} ${label}`.toLowerCase();
    return /\b(language|locale|sign in|log in|sign out|my account|account menu|share|sort by|items per page|rows per page|page size|accessibility|dark mode|theme)\b/.test(sig);
  }

  function isPageBusyWithOverlay() {
    if (document.body?.getAttribute('aria-busy') === 'true') return true;
    const busyEls = querySelectorAllDeep(
      '[aria-busy="true"], .blockUI, .blockOverlay, .loading-overlay, .loading-indicator, .ukg-spinner, .us-loading, .us-overlay, .k-loading-mask, .k-loading-image, .modal-backdrop, [data-automation*="loading"], [class*="loading-mask"], [class*="loading-overlay"], [class*="page-loader"], [class*="busy-overlay"]'
    );
    if (busyEls.some(isVisible)) return true;
    // Detect UKG / UltiPro full-page dimmed scrims (fixed/absolute translucent overlay covering most of viewport)
    try {
      const vw = window.innerWidth || 1000;
      const vh = window.innerHeight || 700;
      const scrims = document.querySelectorAll('[class*="overlay" i], [class*="spinner" i], [class*="loader" i], [class*="mask" i], [class*="scrim" i], [class*="wait" i]');
      for (const s of scrims) {
        if (!isVisible(s)) continue;
        if (s.id === 'jobpulse-native-hud' || s.closest?.('#jobpulse-native-hud')) continue;
        const st = window.getComputedStyle(s);
        if (st.position !== 'fixed' && st.position !== 'absolute') continue;
        const r = s.getBoundingClientRect();
        if (r.width >= vw * 0.65 && r.height >= vh * 0.55) return true;
      }
    } catch (_) {}
    return false;
  }

  async function waitForOverlayToClear(maxMs = 3500, initialDelayMs = 300) {
    await sleep(initialDelayMs);
    const started = Date.now();
    while (Date.now() - started < maxMs) {
      if (!isPageBusyWithOverlay()) return;
      await sleep(250);
    }
  }

  function isMeaningfulAttrLabel(val) {
    const s = cleanCandidateLabel(val);
    if (!s || s.length < 2 || s.length > 140) return false;
    if (isPlaceholderOnly(s) || isAutoGeneratedId(s)) return false;
    return true;
  }

  function getHostSemanticAttr(host) {
    if (!host || !host.getAttribute) return '';
    // Priority 1: explicit human label attributes on custom web components (e.g. <spl-input label="First name">)
    for (const attr of ['label', 'aria-label', 'placeholder', 'data-label']) {
      const v = host.getAttribute(attr);
      if (isMeaningfulAttrLabel(v)) return cleanCandidateLabel(v);
    }
    // Priority 2: slotted <label> child in light DOM of the custom element
    try {
      const slotted = host.querySelector('label, [slot="label"], [class*="label"]');
      if (slotted) {
        const t = cleanCandidateLabel(slotted.innerText || slotted.textContent);
        if (t && !isPlaceholderOnly(t) && t.length <= 220) return t;
      }
    } catch (_) {}
    // Priority 3: aria-labelledby on the host
    const hostAriaBy = host.getAttribute('aria-labelledby');
    if (hostAriaBy) {
      const hRoot = host.getRootNode ? host.getRootNode() : document;
      const joined = hostAriaBy.split(/\s+/)
        .map((id) => (hRoot.getElementById?.(id) || document.getElementById(id))?.innerText?.trim())
        .filter(Boolean).join(' ');
      if (!isPlaceholderOnly(joined)) return cleanCandidateLabel(joined);
    }
    return '';
  }

  function getHostIdentifierAttr(host) {
    if (!host || !host.getAttribute) return '';
    for (const attr of ['data-test', 'data-qa', 'data-testid', 'data-automation-id', 'name', 'id']) {
      const v = host.getAttribute(attr);
      if (isMeaningfulAttrLabel(v)) return cleanCandidateLabel(v);
    }
    return '';
  }

  function extractLabel(el) {
    const root = el.getRootNode ? el.getRootNode() : document;

    // 1. Native el.labels
    if (el.labels && el.labels.length > 0) {
      const t = cleanCandidateLabel(Array.from(el.labels).map((l) => l.innerText || l.textContent).join(' '));
      if (!isPlaceholderOnly(t)) return t;
    }

    // 2. aria-labelledby (search inside el's own ShadowRoot first, then document)
    const ariaLbl = el.getAttribute('aria-labelledby');
    if (ariaLbl) {
      const joined = ariaLbl.split(/\s+/)
        .map((id) => {
          const target = (root.getElementById && root.getElementById(id)) || document.getElementById(id);
          return (target?.innerText || target?.textContent || '').trim();
        })
        .filter(Boolean).join(' ');
      if (!isPlaceholderOnly(joined)) return cleanCandidateLabel(joined);
    }

    // 3. Direct aria-label
    const aria = cleanCandidateLabel(el.getAttribute('aria-label') || '');
    if (!isPlaceholderOnly(aria)) return aria;

    // 4. label[for="..."] inside the same root (crucial for Shadow DOM!) or document
    if (el.id) {
      try {
        const esc = CSS.escape(el.id);
        const forLbl = (root.querySelector && root.querySelector(`label[for="${esc}"]`))
          || document.querySelector(`label[for="${esc}"]`);
        if (forLbl) {
          const t = cleanCandidateLabel(forLbl.innerText || forLbl.textContent);
          if (!isPlaceholderOnly(t)) return t;
        }
      } catch (_) {}
    }

    // 5. Shadow Host explicit human label (e.g. <spl-input label="First name"> or <spl-input><label>...)
    const host = getShadowHost(el);
    if (host) {
      const hostHuman = getHostSemanticAttr(host);
      if (hostHuman) return hostHuman;
      // Also check labels inside the same shadow root (e.g. <label class="spl-label">First name</label>)
      try {
        const shadowLbls = root.querySelectorAll('label, [part*="label"], [class*="label"]');
        for (const sl of shadowLbls) {
          if (sl === el || el.contains(sl)) continue;
          const t = cleanCandidateLabel(sl.innerText || sl.textContent);
          if (!isPlaceholderOnly(t) && t.length <= 240) return t;
        }
      } catch (_) {}
    }

    // 5.5 Ant Design form-item label (deeply nested .ant-row > .ant-form-item-label > label)
    const antItem = closestDeep(el, '.ant-form-item');
    if (antItem) {
      const antLbl = antItem.querySelector('.ant-form-item-label label, .ant-form-item-label');
      if (antLbl) {
        const t = cleanCandidateLabel(antLbl.innerText || antLbl.textContent);
        if (!isPlaceholderOnly(t)) return t;
      }
    }

    // 6. Fieldset legend (crossing shadow boundaries)
    const fs = closestDeep(el, 'fieldset');
    if (fs) {
      const leg = fs.querySelector('legend');
      if (leg) {
        const t = cleanCandidateLabel(leg.innerText || leg.textContent);
        if (!isPlaceholderOnly(t)) return t;
      }
    }

    // 7. Walk up ancestors (crossing shadow boundaries via getParentDeep!)
    let cur = getParentDeep(el);
    for (let k = 0; k < 10 && cur && !['FORM', 'BODY', 'MAIN', 'SECTION', 'HTML'].includes(cur.tagName); k++) {
      // Check if this ancestor is itself a custom element host with a label
      if (cur.tagName && cur.tagName.includes('-')) {
        const customHuman = getHostSemanticAttr(cur);
        if (customHuman) return customHuman;
      }

      // Stop if this container holds multiple distinct form controls
      try {
        const siblingControls = cur.querySelectorAll(
          'input:not([type="hidden"]):not([type="radio"]):not([type="checkbox"]), textarea, select, [role="combobox"], [aria-haspopup="listbox"], spl-input, spl-textarea, spl-select, spl-autocomplete'
        );
        const distinctControls = new Set(Array.from(siblingControls).map((c) => c.closest('.select__control') || c));
        if (distinctControls.size > 1) break;
      } catch (_) {}

      try {
        const candidates = cur.querySelectorAll(
          'label, legend, [data-testid*="label"], [data-test*="label"], [data-qa*="label"], [class*="label"], [class*="question"], [class*="title"], h3, h4, h5, p'
        );
        for (const c of candidates) {
          if (c === el || el.contains(c)) continue;
          const ht = cleanCandidateLabel(c.innerText || c.textContent);
          if (!isPlaceholderOnly(ht) && ht !== cleanCandidateLabel(el.innerText || '') && ht.length <= 320) {
            return ht;
          }
        }
      } catch (_) {}

      if (cur.previousElementSibling) {
        const prev = cur.previousElementSibling;
        if (['LABEL', 'SPAN', 'P', 'H3', 'H4', 'H5', 'DIV'].includes(prev.tagName) &&
            !prev.querySelector('input, select, textarea, [role="combobox"], spl-input, spl-select')) {
          const prevTxt = cleanCandidateLabel(prev.innerText || prev.textContent);
          if (!isPlaceholderOnly(prevTxt) && prevTxt.length <= 300) return prevTxt;
        }
      }
      cur = getParentDeep(cur);
    }

    // 8. Meaningful fallbacks: placeholder, then host semantic test/name attrs, then el attrs
    const ph = cleanCandidateLabel(el.getAttribute('placeholder') || '');
    if (isMeaningfulAttrLabel(ph)) return ph;

    // Walk up custom hosts for data-test / data-qa / name (e.g. <spl-input data-test="first-name-input">)
    let hCur = host || getParentDeep(el);
    for (let j = 0; j < 4 && hCur && !['FORM', 'BODY', 'MAIN', 'SECTION'].includes(hCur.tagName); j++) {
      const idAttr = getHostIdentifierAttr(hCur);
      if (idAttr) return idAttr;
      hCur = getParentDeep(hCur);
    }

    for (const attr of ['data-test', 'data-qa', 'data-testid', 'data-automation-id', 'name', 'id']) {
      const v = el.getAttribute(attr);
      if (isMeaningfulAttrLabel(v)) return cleanCandidateLabel(v);
    }

    return '';
  }

  function isAutocompleteInput(el) {
    const ariaControls = (el.getAttribute('aria-controls') || '').toLowerCase();
    const hasListboxControls = Boolean(
      ariaControls &&
      !/(error|invalid|help|hint|desc|msg|message|alert|tooltip|feedback)/i.test(ariaControls) &&
      (el.getAttribute('role') === 'combobox' || el.getAttribute('aria-expanded') !== null || el.getAttribute('aria-haspopup'))
    );
    return Boolean(
      el.getAttribute('role') === 'combobox' ||
      el.getAttribute('aria-autocomplete') ||
      hasListboxControls ||
      el.type === 'search' ||
      closestDeep(el, 'spl-autocomplete, [class*="autocomplete"], [data-test*="location"], [data-test*="city"]')
    );
  }

  function setNativeValue(el, val, skipBlur = false) {
    const strVal = String(val ?? '');
    const doc = el.ownerDocument || document;
    const win = doc.defaultView || window;
    const tag = el.tagName.toLowerCase();
    const proto = tag === 'textarea' ? win.HTMLTextAreaElement.prototype : win.HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;

    try {
      el.focus();
      el.dispatchEvent(new FocusEvent('focusin', { bubbles: true, composed: true }));
    } catch (_) {}

    // 1. Prefer Blink's native editing pipeline (execCommand('insertText')) so controlled React 16/17/18/19,
    //    React Hook Form, Formik, and ZipRecruiter inputs update their Main-World _valueTracker state even when
    //    executed from Chrome's Isolated World content script!
    let usedNativeExec = false;
    const inpType = (el.getAttribute('type') || 'text').toLowerCase();
    const supportsExecInsert = tag === 'textarea' || ['text', 'email', 'tel', 'url', 'search', 'password'].includes(inpType);
    if (supportsExecInsert) {
      try {
        if (typeof el.select === 'function') el.select();
        usedNativeExec = Boolean(doc.execCommand && doc.execCommand('insertText', false, strVal));
      } catch (_) {
        usedNativeExec = false;
      }
    }

    // 2. Fallback to native prototype value setter + synthetic beforeinput/input when execCommand didn't apply
    //    (e.g. date/number inputs, or Shadow DOM inputs that reject execCommand).
    if (!usedNativeExec || el.value !== strVal) {
      if (setter) {
        setter.call(el, strVal);
      } else {
        el.value = strVal;
      }
      // CRITICAL: composed: true allows events to cross Shadow DOM boundaries to Angular / Stencil / Lit hosts!
      try {
        el.dispatchEvent(new InputEvent('beforeinput', { bubbles: true, composed: true, inputType: 'insertText', data: strVal }));
        el.dispatchEvent(new InputEvent('input', { bubbles: true, composed: true, inputType: 'insertText', data: strVal }));
      } catch (_) {
        el.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
      }
    }

    el.dispatchEvent(new Event('change', { bubbles: true, composed: true }));
    el.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true, composed: true, key: 'Unidentified' }));
    if (!skipBlur) {
      // React's onBlur listens to focusout (which bubbles), plus real el.blur() triggers native validation
      el.dispatchEvent(new FocusEvent('focusout', { bubbles: true, composed: true }));
      el.dispatchEvent(new FocusEvent('blur', { bubbles: false, composed: true }));
      try { el.blur(); } catch (_) {}
    }

    // Sync Shadow Host wrapper property if custom component (e.g. <spl-input>, <spl-textarea>) didn't reflect it
    const host = getShadowHost(el);
    if (host && host.tagName && host.tagName.includes('-')) {
      try {
        if ('value' in host && String(host.value ?? '') !== strVal) {
          host.value = strVal;
          host.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
          host.dispatchEvent(new Event('change', { bubbles: true, composed: true }));
        }
      } catch (_) {}
    }
  }

  function highlightManual(el, label) {
    try {
      const box = closestDeep(el, '[role="radiogroup"], .select__control, fieldset, spl-input, spl-textarea, spl-select, spl-autocomplete') || el;
      box.style.outline = '2px dashed #f59e0b';
      box.style.outlineOffset = '2px';
      box.title = `JobPulse needs your input: ${label}`;
    } catch (_) {}
  }

  function highlightAiDraft(el, label) {
    try {
      const box = closestDeep(el, '[role="radiogroup"], .select__control, .ant-select, fieldset, spl-input, spl-textarea, spl-select, spl-autocomplete') || el;
      box.style.outline = '2px dashed #a855f7';
      box.style.outlineOffset = '2px';
      box.title = `JobPulse AI Draft — review before submitting: ${label}`;
    } catch (_) {}
  }

  async function trySelectAutocompleteSuggestion(el, answerText) {
    if (!isAutocompleteInput(el)) return;

    await sleep(450);
    const optEls = querySelectorAllDeep(
      '[role="option"], [role="listbox"] li, .pac-item, spl-dropdown-item, [class*="suggestion-item"], [class*="autocomplete-item"], ul[class*="dropdown"] li'
    ).filter(isVisible);
    if (optEls.length) {
      const ansLow = (answerText || '').toLowerCase().trim();
      const firstToken = ansLow.split(',')[0].trim();
      const best = optEls.find((o) => (o.innerText || o.textContent || '').trim().toLowerCase() === ansLow)
        || optEls.find((o) => firstToken && (o.innerText || o.textContent || '').trim().toLowerCase().includes(firstToken))
        || optEls[0];
      if (best) {
        best.click();
        await sleep(180);
      }
    }
    el.dispatchEvent(new FocusEvent('focusout', { bubbles: true, composed: true }));
    try { el.blur(); } catch (_) {}
  }

  async function attachFiles(
    job,
    scopeRoot = document,
    profile = null,
    defaultResumePdfUrl = null,
    defaultResumeFilename = 'Resume.pdf',
    referencesPdfUrl = null,
    referencesFilename = 'References.pdf'
  ) {
    let uploaded = 0;
    const effectiveResumePdfUrl = job?.resume_pdf_url || defaultResumePdfUrl || null;
    const effectiveResumeFilename = job?.resume_filename || defaultResumeFilename || 'Resume.pdf';
    const effectiveCoverPdfUrl = job?.cover_letter_pdf_url || null;
    const resumeTextFallback = (job?.resume_text || profile?.master_resume_text || '').trim();
    if (!effectiveResumePdfUrl && !effectiveCoverPdfUrl && !referencesPdfUrl && !resumeTextFallback) return 0;

    // Pierces Shadow DOM (e.g. SmartRecruiters <spl-dropzone> / <spl-file-picker>)
    const filterDocFileInputs = (root) =>
      querySelectorAllDeep('input[type="file"]', root).filter((inp) => {
        const accept = (inp.getAttribute('accept') || '').toLowerCase();
        if (accept && !accept.includes('pdf') && !accept.includes('doc') && (accept.includes('image') || accept.includes('.png') || accept.includes('.jpg'))) {
          return false;
        }
        return true;
      });

    // Pre-clean: if a References upload box currently holds a mismatched Cover_Letter.pdf / _Resume.pdf pill
    // (where ATS platforms like Workable unmount <input type="file"> until the trash button is clicked),
    // click the trash/delete button first so <input type="file"> remounts cleanly!
    if (referencesPdfUrl) {
      try {
        const wrappers = querySelectorAllDeep('[data-ui], .field, .form-group, fieldset, section, div', scopeRoot).filter((el) => {
          const t = (el.innerText || '').toLowerCase();
          if (t.length > 420 || !/\breferences?\b/.test(t)) return false;
          return t.includes('cover_letter.pdf') || t.includes('_resume.pdf');
        });
        // Pick the smallest matching wrapper so we only click the trash button inside the References field
        wrappers.sort((a, b) => (a.innerText || '').length - (b.innerText || '').length);
        const targetWrap = wrappers[0];
        if (targetWrap) {
          const trashBtn = targetWrap.querySelector(
            'button[aria-label*="delete" i], button[aria-label*="remove" i], [data-ui*="delete" i], [data-ui*="remove" i], button:last-of-type'
          );
          if (trashBtn) {
            trashBtn.click();
            await sleep(320);
          }
        }
      } catch (_) {}
    }

    let fileInputs = filterDocFileInputs(scopeRoot);
    if (!fileInputs.length && scopeRoot !== document) {
      fileInputs = filterDocFileInputs(document);
    }

    // Avature / multi-step resume-method chooser (e.g. jackhenry.avature.net/careers/ApplicationMethods:
    // "Choose an option to apply: Copy & Paste | From Device").
    // If no <input type="file"> is mounted yet and a visible navigation link for "From Device" / "Upload Resume"
    // exists, click it once so the upload step renders and we can attach the tailored PDF automatically.
    if (!fileInputs.length && effectiveResumePdfUrl && !uploadedKindsForHref.has('resume_method_clicked')) {
      const methodLinks = querySelectorAllDeep('a[href], button, [role="button"]', scopeRoot).filter((el) => {
        if (!isVisible(el)) return false;
        if (el.closest && el.closest('#jobpulse-native-hud')) return false;
        const txt = cleanCandidateLabel(el.innerText || el.textContent || el.getAttribute('aria-label') || '').toLowerCase();
        return /^(from device|upload from device|upload resume|upload your resume|upload cv|autofill with resume)$/.test(txt);
      });
      const navLink = methodLinks.find((el) => {
        if (el.tagName !== 'A') return false;
        const href = (el.getAttribute('href') || '').trim();
        return Boolean(href && href !== '#' && !href.toLowerCase().startsWith('javascript:'));
      });
      if (navLink) {
        uploadedKindsForHref.add('resume_method_clicked');
        try {
          navLink.click();
          await sleep(900);
          fileInputs = filterDocFileInputs(scopeRoot);
          if (!fileInputs.length && scopeRoot !== document) {
            fileInputs = filterDocFileInputs(document);
          }
        } catch (_) {}
      }
    }

    let resumeInput = null;
    let resumeContainer = null;
    let coverInput = null;
    let coverContainer = null;
    let referencesInput = null;
    let referencesContainer = null;
    const hasCoverTextarea = Boolean(
      querySelectorAllDeep('textarea', scopeRoot).find((ta) => {
        if (!isVisible(ta)) return false;
        const sig = `${ta.id} ${ta.name} ${ta.placeholder} ${extractLabel(ta)}`.toLowerCase();
        return sig.includes('cover') || sig.includes('hiring team') || sig.includes('message to');
      })
    );

    // If an explicit mandatory resume input exists (e.g. Workable input[data-ui="resume"]),
    // never let Workable's top "Autofill application" parser widget steal resumeInput!
    const explicitResumeInp = fileInputs.find((inp) => (inp.getAttribute('data-ui') || '').toLowerCase() === 'resume');

    for (const inp of fileInputs) {
      const dataUi = (inp.getAttribute('data-ui') || closestDeep(inp, '[data-ui]')?.getAttribute('data-ui') || '').toLowerCase();
      if (dataUi === 'avatar' || dataUi === 'photo') continue;
      if (explicitResumeInp && inp !== explicitResumeInp && (dataUi.includes('autofill') || dataUi.includes('import'))) {
        continue;
      }
      const host = getShadowHost(inp);
      // Prefer semantic field wrappers first; otherwise walk up to the largest ancestor that still
      // owns ONLY this single file input (handles ZipRecruiter/React dropzones & hidden Jobvite wrappers).
      let container =
        closestDeep(inp, '.file-upload, [data-ui="resume"], [data-ui="cover_letter"], .ant-form-item, [data-testid*="field"], .application-question, .field, .form-group, fieldset, spl-dropzone, spl-file-picker');
      if (!container) {
        let cur = getParentDeep(inp);
        let best = cur;
        for (let k = 0; k < 8 && cur && !['FORM', 'BODY', 'MAIN', 'SECTION', 'HTML'].includes(cur.tagName); k++) {
          const curDataUi = (cur.getAttribute?.('data-ui') || '').toLowerCase();
          if (curDataUi === 'section' || curDataUi === 'section-fields') break;
          const countInCur = querySelectorAllDeep('input[type="file"]', cur).length;
          if (countInCur > 1) break;
          // Stop before merging with other non-file form controls (e.g. a Cover Letter textarea at the top of Workable's Details section!)
          const otherControls = querySelectorAllDeep('input:not([type="file"]):not([type="hidden"]), textarea, select', cur).length;
          if (otherControls > 0) break;
          best = cur;
          cur = getParentDeep(cur);
        }
        container = best;
      }
      const fileLbl = extractLabel(inp);
      const prevSibTxt = (container?.previousElementSibling?.innerText || container?.previousElementSibling?.textContent || '').trim().slice(0, 120);
      const containerTxt = ((container?.innerText || '').trim() || (container?.textContent || '').replace(/\s+/g, ' ').trim()).slice(0, 320);
      const ownCtx = `${fileLbl} ${inp.id} ${inp.name} ${inp.getAttribute('aria-label') || ''} ${host?.getAttribute?.('data-test') || ''} ${host?.getAttribute?.('label') || ''} ${containerTxt}`.toLowerCase();
      const hasDocKeyword = (s) => /\b(resume|résumé|cv|cover|references?|transcripts?|diploma|writing\s+sample|portfolio)\b/i.test(s);
      // Only include previousElementSibling text if ownCtx has NO document label of its own (prevents a Cover Letter
      // field right above a References field from bleeding "cover letter" into References' ctx!).
      let ctx = hasDocKeyword(ownCtx) ? ownCtx : `${ownCtx} ${prevSibTxt.toLowerCase()}`;
      // If inner container only had "Click here to upload a file", check up to 2 outer wrappers for document labels
      if (!hasDocKeyword(ctx) && container) {
        let p = getParentDeep(container);
        for (let step = 0; step < 2 && p && !['FORM', 'BODY', 'MAIN', 'SECTION', 'HTML'].includes(p.tagName); step++) {
          const pDataUi = (p.getAttribute?.('data-ui') || '').toLowerCase();
          if (pDataUi === 'section' || pDataUi === 'section-fields') break;
          if (querySelectorAllDeep('input[type="file"]', p).length > 1) break;
          if (querySelectorAllDeep('input:not([type="file"]):not([type="hidden"]), textarea, select', p).length > 0) break;
          const pTxt = (p.innerText || p.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 260).toLowerCase();
          if (hasDocKeyword(pTxt)) {
            ctx += ` ${pTxt}`;
            container = p;
            break;
          }
          const pSib = (p.previousElementSibling?.innerText || '').trim().slice(0, 100).toLowerCase();
          ctx += ` ${pTxt} ${pSib}`;
          if (hasDocKeyword(ctx)) {
            container = p;
            break;
          }
          p = getParentDeep(p);
        }
      }
      if (ctx.includes('avatar') || ctx.includes('headshot') || ctx.includes('photo')) continue;
      if (explicitResumeInp && inp !== explicitResumeInp && /autofill\s+application|import\s+your\s+resume/i.test(ctx)) continue;
      // Ignore unrelated academic/sample uploads so we never dump Resume or Cover Letter into Transcripts / Writing Samples
      if (/\b(transcripts?|writing\s+sample|diploma|degree\s+certificate)\b/.test(ctx) && !/\b(resume|cover|references?)\b/.test(ownCtx)) {
        continue;
      }
      const isRefsCtx = /\breferences?\b/.test(ownCtx) || (/\breferences?\b/.test(ctx) && !/\b(resume|cv)\b/.test(ownCtx));
      const isCoverCtx = !isRefsCtx && (dataUi === 'cover_letter' || ctx.includes('cover letter') || ctx.includes('cover_letter') || /\bcover\b/.test(ctx));
      if (isRefsCtx && !referencesInput) {
        referencesInput = inp;
        referencesContainer = container;
      } else if (isCoverCtx && !coverInput) {
        coverInput = inp;
        coverContainer = container;
        coverInput.__jpIsRequired = Boolean(inp.required || inp.getAttribute('aria-required') === 'true' || ctx.includes('required'));
      } else if ((dataUi === 'resume' || ctx.includes('resume') || ctx.includes('résumé') || ctx.includes('cv') || ctx.includes('easy apply') || (ctx.includes('drop') && !isRefsCtx)) && !resumeInput) {
        resumeInput = inp;
        resumeContainer = container;
      }
    }
    if (!resumeInput && fileInputs.length > 0) {
      resumeInput = fileInputs.find((i) => i !== coverInput && i !== referencesInput) || null;
      if (resumeInput) {
        resumeContainer = closestDeep(resumeInput, '.file-upload, .ant-form-item, .field, .form-group, fieldset') || getParentDeep(resumeInput);
      }
    }

    async function buildPdfDataTransfer(pdfUrl, filename) {
      const res = await sendBg({ type: 'FETCH_PDF', url: pdfUrl });
      if (!res.ok || !res.base64) return null;
      const raw = atob(res.base64);
      const arr = new Uint8Array(raw.length);
      for (let i = 0; i < raw.length; i++) arr[i] = raw.charCodeAt(i);
      const file = new File([arr], filename || 'Resume.pdf', { type: 'application/pdf' });
      const dt = new DataTransfer();
      dt.items.add(file);
      return dt;
    }

    function dispatchDropOnZone(zoneEl, dt) {
      if (!zoneEl || !dt) return;
      try {
        for (const evName of ['dragenter', 'dragover', 'drop']) {
          const ev = new DragEvent(evName, { bubbles: true, cancelable: true, composed: true, dataTransfer: dt });
          zoneEl.dispatchEvent(ev);
        }
      } catch (_) {}
    }

    function hasMismatchedUploadedFile(containerEl, kind) {
      if (!containerEl || !kind) return false;
      const txt = (containerEl.innerText || containerEl.textContent || '').toLowerCase();
      if (kind === 'references' && (txt.includes('cover_letter.pdf') || txt.includes('_resume.pdf'))) return true;
      if (kind === 'cover' && (txt.includes('references.pdf') || txt.includes('_resume.pdf'))) return true;
      if (kind === 'resume' && (txt.includes('cover_letter.pdf') || txt.includes('references.pdf'))) return true;
      return false;
    }

    function isUploadConfirmedInContainer(containerEl, filename, kind = null) {
      if (!containerEl) return true;
      if (hasMismatchedUploadedFile(containerEl, kind)) return false;
      const txt = (containerEl.innerText || containerEl.textContent || '').toLowerCase();
      if (/please complete this mandatory field|this field is required|upload failed|error uploading/i.test(txt)) {
        return false;
      }
      const baseName = (filename || '').toLowerCase();
      if (baseName && txt.includes(baseName)) return true;
      // Strip helper lines mentioning file extensions ("Accepted file types: pdf...", ".pdf, .doc...") before checking for an uploaded filename
      const cleanedTxt = txt
        .replace(/accepted file types:[^\n]*/gi, '')
        .replace(/following formats:[^\n]*/gi, '');
      if (/[a-z0-9_-]+\.(pdf|docx?|rtf)\b/i.test(cleanedTxt)) {
        return true;
      }
      // Greenhouse React renders .file-upload__filename or a Remove/Delete button once a file is accepted
      if (containerEl.querySelector?.('.file-upload__filename, [class*="filename"], [aria-label*="remove" i], [aria-label*="delete" i], button[class*="remove" i]')) {
        return true;
      }
      return false;
    }

    function applyFilesToInput(inputEl, dt) {
      const tracker = inputEl._valueTracker;
      if (tracker && typeof tracker.setValue === 'function') {
        try { tracker.setValue(''); } catch (_) {}
      }
      const filesSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'files')?.set;
      if (filesSetter) {
        try { filesSetter.call(inputEl, dt.files); } catch (_) { inputEl.files = dt.files; }
      } else {
        inputEl.files = dt.files;
      }
      inputEl.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
      inputEl.dispatchEvent(new Event('change', { bubbles: true, composed: true }));
      const host = getShadowHost(inputEl);
      if (host) {
        host.dispatchEvent(new Event('change', { bubbles: true, composed: true }));
      }
    }

    async function setPdf(inputEl, pdfUrl, filename, kind, dropzoneEl = null) {
      if (!inputEl || !pdfUrl) return false;
      syncPerHrefState();
      const isGhFileUpload = Boolean(dropzoneEl?.classList?.contains('file-upload'));
      const isWorkableUpload = Boolean(
        (inputEl.getAttribute('data-ui') || '').toLowerCase() === 'resume'
        || (inputEl.getAttribute('data-ui') || '').toLowerCase() === 'cover_letter'
        || window.location.hostname.includes('workable.com')
      );
      const isVerifiableBox = isGhFileUpload || isWorkableUpload;
      // Never re-upload the same resume on the same page once confirmed!
      // ATS resume parsers (UKG/UltiPro, Workday, SmartRecruiters) clear input.files immediately after
      // accepting an upload; re-uploading triggers their loading scrim and wipes/re-renders address & zip fields!
      // If a mismatched file is currently sitting in this container (e.g. Cover_Letter.pdf in a References box),
      // click the container's Remove/Delete trash button first so Workable re-opens the file input!
      let targetInput = inputEl;
      if (dropzoneEl && hasMismatchedUploadedFile(dropzoneEl, kind)) {
        const delBtn = dropzoneEl.querySelector(
          'button[aria-label*="delete" i], button[aria-label*="remove" i], [data-ui*="delete" i], [data-ui*="remove" i], [data-ui*="clear" i], button:last-of-type'
        );
        if (delBtn) {
          try {
            delBtn.click();
            await sleep(300);
            const freshInp = dropzoneEl.querySelector('input[type="file"]');
            if (freshInp) targetInput = freshInp;
          } catch (_) {}
        }
      }

      if (kind === 'resume' && uploadedKindsForHref.has(kind)) {
        if (!isVerifiableBox || isUploadConfirmedInContainer(dropzoneEl, filename, kind)) return false;
      }
      if (targetInput.__jpUploaded) {
        if (!isVerifiableBox || isUploadConfirmedInContainer(dropzoneEl, filename, kind)) return false;
      }
      if (targetInput.files && targetInput.files.length > 0 && (!isVerifiableBox || isUploadConfirmedInContainer(dropzoneEl, filename, kind))) {
        return false;
      }
      const dt = await buildPdfDataTransfer(pdfUrl, filename);
      if (!dt) return false;

      applyFilesToInput(targetInput, dt);

      // If React dropzone, Workable box, or SSR-hydrated Greenhouse .file-upload missed the first change event,
      // wait briefly and retry once (plus synthetic drop fallback for React dropzones).
      const needsDropzoneCheck = Boolean(
        dropzoneEl && (
          isVerifiableBox
          || /click here to upload|upload a file|this field is required|please complete this mandatory field/i.test(dropzoneEl.innerText || '')
        )
      );
      if (needsDropzoneCheck) {
        await sleep(350);
        const confirmed = isUploadConfirmedInContainer(dropzoneEl, filename, kind);
        const stillEmpty = !confirmed && (isVerifiableBox || /click here to upload|upload a file|this field is required|please complete this mandatory field/i.test(dropzoneEl.innerText || ''));
        if (stillEmpty) {
          const retryInp = (dropzoneEl && dropzoneEl.querySelector('input[type="file"]')) || targetInput;
          applyFilesToInput(retryInp, dt);
          dispatchDropOnZone(dropzoneEl, dt);
          await sleep(200);
        }
      }

      const finalConfirmed = !isVerifiableBox || isUploadConfirmedInContainer(dropzoneEl, filename, kind) || Boolean(targetInput.files && targetInput.files.length > 0);
      if (finalConfirmed) {
        targetInput.__jpUploaded = true;
        if (kind) uploadedKindsForHref.add(kind);
      }
      return finalConfirmed;
    }

    if (resumeInput && effectiveResumePdfUrl) {
      if (await setPdf(resumeInput, effectiveResumePdfUrl, effectiveResumeFilename, 'resume', resumeContainer)) uploaded++;
    } else if (!resumeInput && resumeTextFallback && !uploadedKindsForHref.has('resume_paste')) {
      // Fallback for "Copy & Paste" resume textareas (e.g. Avature Copy & Paste resume step)
      const resumeTa = querySelectorAllDeep('textarea', scopeRoot).find((ta) => {
        if (!isVisible(ta) || (ta.value || '').trim()) return false;
        const sig = `${ta.id} ${ta.name} ${ta.placeholder} ${extractLabel(ta)}`.toLowerCase();
        return (sig.includes('resume') || sig.includes('résumé') || /\bcv\b/.test(sig) || sig.includes('paste')) && !sig.includes('cover');
      });
      if (resumeTa) {
        setNativeValue(resumeTa, resumeTextFallback);
        uploadedKindsForHref.add('resume_paste');
        uploaded++;
      }
    }
    if (coverInput && effectiveCoverPdfUrl && (!hasCoverTextarea || coverInput.__jpIsRequired)) {
      if (await setPdf(coverInput, effectiveCoverPdfUrl, job?.cover_letter_filename || 'Cover_Letter.pdf', 'cover', coverContainer)) uploaded++;
    }
    if (referencesInput && referencesPdfUrl) {
      if (await setPdf(referencesInput, referencesPdfUrl, referencesFilename || 'References.pdf', 'references', referencesContainer)) uploaded++;
    }

    // Fallback: ZipRecruiter / React dropzone without a mounted <input type="file"> inside the modal
    if (!coverInput && effectiveCoverPdfUrl) {
      const dropzones = querySelectorAllDeep('div, button, label, section', scopeRoot).filter((el) => {
        if (!isVisible(el) || el.__jpDropTried) return false;
        const txt = (el.innerText || '').trim();
        if (!txt || txt.length > 90) return false;
        return /click here to upload|upload a file|drop.*file/i.test(txt);
      });
      for (const dz of dropzones) {
        let p = getParentDeep(dz);
        let nearby = (dz.innerText || '').toLowerCase();
        for (let step = 0; step < 3 && p && !['FORM', 'BODY', 'MAIN', 'HTML'].includes(p.tagName); step++) {
          nearby += ' ' + (p.previousElementSibling?.innerText || '') + ' ' + (p.innerText || '').slice(0, 200);
          p = getParentDeep(p);
        }
        if (/\bcover\b/.test(nearby.toLowerCase())) {
          dz.__jpDropTried = true;
          const dt = await buildPdfDataTransfer(job.cover_letter_pdf_url, job.cover_letter_filename || 'Cover_Letter.pdf');
          if (dt) {
            dispatchDropOnZone(dz, dt);
            uploaded++;
            break;
          }
        }
      }
    }

    return uploaded;
  }

  function getActiveFormScope() {
    // If an application modal/dialog (e.g. ZipRecruiter Quick Apply, LinkedIn Easy Apply, Indeed Apply)
    // is open on top of a job board page, scope autofill strictly to that modal so background search bars
    // and page chrome are never touched!
    const dialogs = querySelectorAllDeep('[role="dialog"], [aria-modal="true"], dialog[open]').filter((d) => {
      if (!isVisible(d)) return false;
      if (d.id === 'jobpulse-native-hud' || (d.closest && d.closest('#jobpulse-native-hud'))) return false;
      const rect = d.getBoundingClientRect();
      if (rect.width < 220 || rect.height < 140) return false;
      const txt = (d.innerText || '').slice(0, 300).toLowerCase();
      if (/\bcookie\s+(?:settings|preferences|policy|consent)\b/.test(txt)) return false;
      const hasControls = querySelectorAllDeep(
        'input:not([type="hidden"]):not([type="submit"]):not([type="button"]), textarea, select, [role="combobox"], [role="radio"]',
        d
      ).some((c) => isControlOrHostVisible(c) || c.type === 'file');
      return hasControls;
    });
    return dialogs.length > 0 ? dialogs[dialogs.length - 1] : document;
  }

  function isSiteSearchBarInput(el) {
    if (!el) return true;
    // 1. Never type into header/nav/footer/search-landmark chrome (regardless of type="text" vs type="search"!)
    if (closestDeep(el, 'header, nav, footer, [role="search"], [role="navigation"], [role="banner"], [role="menubar"], [role="toolbar"]')) {
      return true;
    }

    // 2. Check enclosing <form> for site/job-search semantics (e.g. ZipRecruiter / Indeed top job search bar)
    const form = closestDeep(el, 'form');
    if (form) {
      const formSig = `${form.id || ''} ${form.className || ''} ${form.getAttribute('action') || ''} ${form.getAttribute('role') || ''} ${form.getAttribute('data-testid') || ''}`.toLowerCase();
      if (
        form.getAttribute('role') === 'search' ||
        /\/(?:jobs?-?search|search-?jobs?|search|find-?jobs?)\b/.test(formSig) ||
        /\b(?:search[-_]?bar|job[-_]?search|site[-_]?search|header[-_]?search|nav[-_]?search|search[-_]?form)\b/.test(formSig)
      ) {
        return true;
      }
      // If form has a "Search Jobs" / "Find Jobs" / "Search" submit button and NO Apply/Submit/Continue button, it's a search bar!
      const formBtns = Array.from(form.querySelectorAll('button, input[type="submit"]')).filter(isVisible);
      const hasSearchBtn = formBtns.some((b) => {
        const bt = cleanCandidateLabel(b.innerText || b.value || b.getAttribute('aria-label') || '').toLowerCase();
        return /^(search|search jobs|find jobs|search openings|filter jobs)$/.test(bt);
      });
      const hasApplyBtn = formBtns.some((b) => {
        const bt = cleanCandidateLabel(b.innerText || b.value || b.getAttribute('aria-label') || '').toLowerCase();
        return /\b(apply|submit|continue|next|save|finish|send)\b/.test(bt);
      });
      if (hasSearchBtn && !hasApplyBtn) return true;
    }

    // 3. Check container class/id for search-bar wrappers (even without <form>)
    if (closestDeep(el, '[class*="search-bar" i], [class*="search_bar" i], [class*="searchbar" i], [class*="job-search" i], [class*="job_search" i], [data-testid*="search-bar" i]')) {
      return true;
    }

    // 4. Check input's own name / placeholder / aria-label / label for job-search bar hints
    const nm = (el.getAttribute('name') || '').trim().toLowerCase();
    if (['search', 'q', 'query', 'keywords', 'keyword', 'search_term', 'search_query', 'job_search'].includes(nm)) {
      return true;
    }
    const hintSig = `${el.getAttribute('placeholder') || ''} ${el.getAttribute('aria-label') || ''} ${el.id || ''} ${el.getAttribute('data-testid') || ''}`.toLowerCase();
    if (/\b(job title,\s*keywords|keywords,\s*or\s*company|find\s+your\s+perfect\s+job|search\s+jobs|find\s+jobs|search\s+by\s+title|search\s+keyword|search\s+positions|city,\s*state,\s*(?:zip\s*code|zipcode|or\s*(?:zip|zipcode|remote)))\b/.test(hintSig)) {
      return true;
    }

    // 5. Extra check for type="search": allow only genuine form field autocompletes (like SmartRecruiters city/location)
    if ((el.getAttribute('type') || '').toLowerCase() === 'search') {
      const lbl = extractLabel(el).toLowerCase();
      if (!lbl || lbl === 'search' || lbl.includes('search jobs') || lbl.includes('keyword')) return true;
    }

    return false;
  }

  function isReactSelectInput(el) {
    if (!el || el.tagName !== 'INPUT') return false;
    return Boolean(
      el.classList?.contains('select__input') ||
      closestDeep(el, '.select__control, [class*="react-select"]')
    );
  }

  function isAntSelectControl(el) {
    if (!el) return false;
    return Boolean(
      el.classList?.contains('ant-select') ||
      el.classList?.contains('ant-select-selection-search-input') ||
      closestDeep(el, '.ant-select')
    );
  }

  function collectVisibleFormControls(scopeRoot = document) {
    const raw = querySelectorAllDeep(
      'input:not([type="file"]):not([type="radio"]):not([type="checkbox"]):not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="reset"]):not([type="image"]), textarea, select',
      scopeRoot
    );
    return raw.filter((el) => {
      if (!isVisible(el) || el.disabled || el.readOnly) return false;
      if (el.closest && el.closest('#jobpulse-native-hud')) return false;
      // Route React-Select & Ant Design <input role="combobox"> to Step 5 combobox handler
      // so we open the menu & read real options BEFORE matching instead of typing unverified strings!
      if (isReactSelectInput(el) || isAntSelectControl(el)) return false;
      if (isSiteSearchBarInput(el)) return false;
      return true;
    });
  }

  function findApplyCta() {
    const candidates = querySelectorAllDeep('a, button, ukg-button, [role="button"]').filter((el) => {
      if (!isVisible(el)) return false;
      if (el.closest && el.closest('#jobpulse-native-hud')) return false;
      return true;
    });
    let fallback = null;
    for (const el of candidates) {
      const txt = cleanCandidateLabel(el.innerText || el.textContent || el.getAttribute('aria-label') || '').toLowerCase();
      if (!txt || txt.length > 40) continue;
      const href = (el.getAttribute('href') || '').toLowerCase();
      if (/^(i'?m interested|1-?click apply|quick apply|easy apply|apply now|apply for this (job|role|position)|apply|start application)$/.test(txt)) {
        // Prefer direct ATS apply over smartr/linkedin login redirects
        if (href.includes('smartr.me') || href.includes('linkedin.com')) {
          if (!fallback) fallback = el;
          continue;
        }
        return el;
      }
    }
    return fallback;
  }

  function findLowestCommonAncestorDeep(elements) {
    if (!elements || !elements.length) return null;
    if (elements.length === 1) return getParentDeep(elements[0]);
    const chainOf = (el) => {
      const chain = [];
      let cur = el;
      while (cur) {
        chain.push(cur);
        cur = getParentDeep(cur);
      }
      return chain;
    };
    const firstChain = chainOf(elements[0]);
    const otherSets = elements.slice(1).map((e) => new Set(chainOf(e)));
    for (const node of firstChain) {
      if (otherSets.every((s) => s.has(node))) return node;
    }
    return getParentDeep(elements[0]);
  }

  function getRadioOptionLabel(el) {
    const host = getShadowHost(el);
    const candidates = [
      el.labels && el.labels[0] && (el.labels[0].innerText || el.labels[0].textContent),
      el.closest && el.closest('label') && (el.closest('label').innerText || el.closest('label').textContent),
      host && host.getAttribute && host.getAttribute('label'),
      host && (host.innerText || host.textContent),
      el.nextElementSibling && (el.nextElementSibling.innerText || el.nextElementSibling.textContent),
      el.getAttribute && el.getAttribute('aria-label'),
      el.innerText || el.textContent,
      el.value,
    ];
    for (const raw of candidates) {
      const cleaned = cleanCandidateLabel(raw);
      if (cleaned && !isAutoGeneratedId(cleaned)) return cleaned;
    }
    return '';
  }

  function extractRadioGroupPrompt(groupEl, controls, opts) {
    const optLowSet = new Set(
      (opts || []).map((o) => cleanCandidateLabel(o).toLowerCase()).filter(Boolean)
    );
    const allOptsJoined = (opts || []).map((o) => cleanCandidateLabel(o).toLowerCase()).filter(Boolean).join(' ');

    const isUsablePrompt = (txt) => {
      const c = cleanCandidateLabel(txt);
      if (!c || c.length < 3 || c.length > 420) return false;
      const low = c.toLowerCase();
      if (isPlaceholderOnly(low) || isAutoGeneratedId(c)) return false;
      if (optLowSet.has(low)) return false;
      if (allOptsJoined && (low === allOptsJoined || low.replace(/\s+/g, ' ') === allOptsJoined)) return false;
      if (['yes', 'no', 'true', 'false', 'yes no', 'no yes'].includes(low)) return false;
      return true;
    };

    const anchor = groupEl || findLowestCommonAncestorDeep(controls);
    if (!anchor) return '';

    // 1. Explicit legend / ARIA / custom-element label on the group container itself
    try {
      const leg = anchor.querySelector && anchor.querySelector('legend');
      if (leg && isUsablePrompt(leg.innerText || leg.textContent)) {
        return cleanCandidateLabel(leg.innerText || leg.textContent);
      }
    } catch (_) {}

    const ariaBy = anchor.getAttribute && anchor.getAttribute('aria-labelledby');
    if (ariaBy) {
      const aRoot = anchor.getRootNode ? anchor.getRootNode() : document;
      const joined = ariaBy.split(/\s+/)
        .map((id) => ((aRoot.getElementById && aRoot.getElementById(id)) || document.getElementById(id))?.innerText?.trim())
        .filter(Boolean).join(' ');
      if (isUsablePrompt(joined)) return cleanCandidateLabel(joined);
    }

    for (const attr of ['label', 'aria-label', 'data-label']) {
      const v = anchor.getAttribute && anchor.getAttribute(attr);
      if (isUsablePrompt(v)) return cleanCandidateLabel(v);
    }

    // 2. Walk up from the group container (crossing Shadow DOM boundaries) to find the question text above it
    const countGroupsIn = (node) => {
      try {
        const gNodes = querySelectorAllDeep('fieldset, [role="radiogroup"], spl-radio-group', node);
        if (gNodes.length > 1) return gNodes.length;
        const rNames = new Set(
          querySelectorAllDeep('input[type="radio"]', node).map((r) => r.name || '').filter(Boolean)
        );
        if (rNames.size > 1) return rNames.size;
      } catch (_) {}
      return 1;
    };

    let cur = anchor;
    for (let depth = 0; depth < 7 && cur && !['FORM', 'BODY', 'MAIN', 'HTML'].includes(cur.tagName); depth++) {
      if (depth > 0 && countGroupsIn(cur) > 1) break;

      // Check previous sibling of cur FIRST (most common: <div class="question-label">...</div><spl-radio-group>...</spl-radio-group>)
      let prev = cur.previousElementSibling;
      for (let p = 0; p < 2 && prev; p++) {
        if (!prev.querySelector?.('input, select, textarea, [role="radiogroup"], spl-radio-group, spl-radio')) {
          const pTxt = cleanCandidateLabel(prev.innerText || prev.textContent);
          if (isUsablePrompt(pTxt)) return pTxt;
        }
        prev = prev.previousElementSibling;
      }

      // Check heading / label / question children inside cur that don't wrap any radio control
      try {
        const cands = cur.querySelectorAll(
          'legend, label, [class*="question"], [class*="label"], [class*="title"], [data-test*="question"], [data-test*="label"], h2, h3, h4, h5, p, span, div'
        );
        for (const c of cands) {
          if (c === anchor && depth === 0) continue;
          if (c.querySelector('input, [role="radio"], [role="radiogroup"], spl-radio, spl-radio-group')) continue;
          if (closestDeep(c, 'spl-radio, [role="radio"]')) continue;
          const t = cleanCandidateLabel(c.innerText || c.textContent);
          if (isUsablePrompt(t)) return t;
        }
      } catch (_) {}

      cur = getParentDeep(cur);
    }

    return '';
  }

  async function waitForFormControls(maxMs = 5000) {
    const started = Date.now();
    while (Date.now() - started < maxMs) {
      const scope = getActiveFormScope();
      const ctrls = collectVisibleFormControls(scope);
      const files = querySelectorAllDeep('input[type="file"]', scope);
      const radios = querySelectorAllDeep('input[type="radio"], [role="radiogroup"], spl-radio-group, [role="radio"]', scope).filter(isControlOrHostVisible);
      const combos = querySelectorAllDeep('.ant-select, input.select__input, .select__control input[role="combobox"], div[role="combobox"], button[role="combobox"], button[aria-haspopup="listbox"], spl-select, spl-dropdown, ukg-select, ukg-dropdown', scope).filter((el) => isControlOrHostVisible(el) && !isNonFormChromeControl(el) && !isSiteSearchBarInput(el));
      if (ctrls.length > 0 || files.length > 0 || radios.length > 0 || combos.length > 0) {
        // Brief settle wait so sibling async fields finish mounting
        await sleep(450);
        return true;
      }
      await sleep(350);
    }
    return false;
  }

  async function expandWorkdayExperienceSections(scopeRoot = document) {
    // On Workday's "My Experience" step:
    // - Work Experience starts collapsed behind an "Add" button -> expand 1 entry (Hyperice) if 0 exist.
    // - Education starts collapsed behind "Add" -> expand 2 entries (UMass Lowell + Middlesex Community College)
    //   using "Add" then "Add Another" (capped at 2 so we never keep adding!).
    let expandedAny = false;
    const sectionSpecs = [
      {
        kind: 'work',
        targetCount: 1,
        sectionSel: '[data-automation-id="workExperienceSection"]',
        headingRe: /^work\s+experience$/i,
        cardHeadingRe: /^work\s+experience\s+\d+$/i,
        entrySel: '[data-automation-id^="workExperience-"], input[data-automation-id*="jobTitle"], input[name*="jobTitle"]',
      },
      {
        kind: 'edu',
        targetCount: 2,
        sectionSel: '[data-automation-id="educationSection"]',
        headingRe: /^education$/i,
        cardHeadingRe: /^education\s+\d+$/i,
        entrySel: '[data-automation-id^="education-"], input[data-automation-id*="school"], [data-automation-id*="degree"]',
      },
    ];

    const countMountedCards = (sec, spec) => {
      const headingCards = querySelectorAllDeep('h3, h4, legend', sec).filter((h) => (
        isVisible(h) && spec.cardHeadingRe.test((h.innerText || h.textContent || '').trim())
      )).length;
      if (headingCards > 0) return headingCards;
      const byAttr = sec.querySelectorAll(
        spec.kind === 'edu' ? '[data-automation-id^="education-"]' : '[data-automation-id^="workExperience-"]'
      ).length;
      if (byAttr > 0) return byAttr;
      return sec.querySelector(spec.entrySel) ? 1 : 0;
    };

    for (const spec of sectionSpecs) {
      let sec = scopeRoot.querySelector?.(spec.sectionSel) || null;
      if (!sec) {
        const headings = querySelectorAllDeep('h2, h3, h4, legend', scopeRoot).filter((h) => (
          isVisible(h) && spec.headingRe.test((h.innerText || h.textContent || '').trim())
        ));
        for (const h of headings) {
          let cur = h.parentElement;
          for (let d = 0; d < 3 && cur; d++) {
            const addBtn = Array.from(cur.querySelectorAll('button')).find((b) => (
              isVisible(b) && /^add(?:\s+another)?$/i.test((b.innerText || b.textContent || '').trim())
            ));
            if (addBtn) { sec = cur; break; }
            cur = cur.parentElement;
          }
          if (sec) break;
        }
      }
      if (!sec) continue;
      let existing = countMountedCards(sec, spec);
      let clicks = 0;
      while (existing < spec.targetCount && clicks < spec.targetCount) {
        const flagKey = `__jpAutoExpanded_${existing + 1}`;
        if (sec[flagKey]) break;
        const addBtn = sec.querySelector('button[data-automation-id="add-button"], button[data-automation-id="Add"]')
          || Array.from(sec.querySelectorAll('button')).find((b) => isVisible(b) && /^add(?:\s+another)?$/i.test((b.innerText || b.textContent || '').trim()));
        if (!addBtn || !isVisible(addBtn) || addBtn.disabled) break;
        sec[flagKey] = true;
        clicks++;
        try {
          addBtn.click();
          expandedAny = true;
          await sleep(520);
        } catch (_) {
          break;
        }
        const updatedCount = countMountedCards(sec, spec);
        if (updatedCount <= existing) break;
        existing = updatedCount;
      }
    }
    if (expandedAny) {
      await sleep(300);
    }
    return expandedAny;
  }

  function isWorkdaySkillsInput(el) {
    if (!el || el.tagName !== 'INPUT') return false;
    const inSkillsSec = Boolean(closestDeep(el, '[data-automation-id="skillsSection"], [data-automation-id*="skills"]'));
    const lbl = cleanCandidateLabel(extractLabel(el) || '').toLowerCase();
    const ph = (el.getAttribute('placeholder') || '').toLowerCase();
    return Boolean(
      (inSkillsSec && (el.getAttribute('data-automation-id') === 'searchBox' || lbl.includes('skill') || ph.includes('skill'))) ||
      lbl.includes('type to add skills') ||
      ph.includes('type to add skills')
    );
  }

  function fireWorkdayClick(targetEl) {
    if (!targetEl) return;
    try {
      targetEl.scrollIntoView?.({ block: 'nearest' });
    } catch (_) {}
    const evInit = { bubbles: true, cancelable: true, composed: true, view: window, button: 0, buttons: 1 };
    try { targetEl.dispatchEvent(new PointerEvent('pointerdown', evInit)); } catch (_) {}
    try { targetEl.dispatchEvent(new MouseEvent('mousedown', evInit)); } catch (_) {}
    try { targetEl.dispatchEvent(new PointerEvent('pointerup', { ...evInit, buttons: 0 })); } catch (_) {}
    try { targetEl.dispatchEvent(new MouseEvent('mouseup', { ...evInit, buttons: 0 })); } catch (_) {}
    try { targetEl.click(); } catch (_) {}
  }

  function findWorkdayOptionRow(matchEl) {
    if (!matchEl) return null;
    return (
      matchEl.closest?.('[data-automation-id="menuItem"], [role="option"], [role="menuitemcheckbox"], li')
      || matchEl.closest?.('[data-automation-id="promptLeafNode"]')
      || matchEl
    );
  }

  function clickWorkdayPromptMatch(matchEl) {
    if (!matchEl) return false;
    const row = findWorkdayOptionRow(matchEl);
    const cb =
      row?.querySelector?.('input[type="checkbox"], [role="checkbox"], [data-automation-id="checkbox"], [data-automation-id="checkboxPanel"]')
      || matchEl.querySelector?.('input[type="checkbox"], [role="checkbox"], [data-automation-id="checkbox"], [data-automation-id="checkboxPanel"]');
    if (cb) {
      fireWorkdayClick(cb);
      return true;
    }
    fireWorkdayClick(matchEl);
    if (row && row !== matchEl) {
      fireWorkdayClick(row);
    }
    return true;
  }

  function isWorkdayOptionSelected(matchEl) {
    if (!matchEl) return false;
    const row = findWorkdayOptionRow(matchEl);
    if (row?.getAttribute?.('aria-selected') === 'true' || row?.getAttribute?.('aria-checked') === 'true') return true;
    const cbInput = row?.querySelector?.('input[type="checkbox"]');
    if (cbInput && cbInput.checked) return true;
    const cbRole = row?.querySelector?.('[role="checkbox"]');
    if (cbRole && cbRole.getAttribute('aria-checked') === 'true') return true;
    return false;
  }

  async function fillWorkdaySkillsPicker(scopeRoot, skillsCsv) {
    const skillsList = (skillsCsv || '')
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 7);
    if (!skillsList.length) return 0;

    const skillsInputs = querySelectorAllDeep('input', scopeRoot).filter((el) => isVisible(el) && isWorkdaySkillsInput(el));
    if (!skillsInputs.length) return 0;
    const inp = skillsInputs[0];
    if (inp.__jpSkillsFilled) return 0;
    const sec =
      closestDeep(inp, '[data-automation-id="skillsSection"], [data-automation-id^="formField-skills"], [data-automation-id*="skills"]')
      || inp.parentElement?.parentElement;

    const countChips = () =>
      sec
        ? sec.querySelectorAll('[data-automation-id="selectedItem"], [data-automation-id="pill"], [class*="selectedItem"]').length
        : 0;

    // Skip if skills chips are already added
    if (countChips() >= 3) {
      inp.__jpSkillsFilled = true;
      return 0;
    }

    const OPT_SEL =
      '[data-automation-id="promptOption"], [data-automation-id="promptLeafNode"], [data-automation-id="menuItem"], [role="option"], [role="menuitemcheckbox"]';
    const normSkill = (s) => cleanCandidateLabel(s || '').toLowerCase().replace(/\s+/g, ' ').trim();
    const isNoiseOption = (txt) =>
      !txt || /^(loading\.{0,3}|searching\.{0,3}|no\s+matches\s+found|no\s+items|0\s+results|search\s+results?)$/i.test(txt);

    let added = 0;
    for (const skill of skillsList) {
      try {
        const chipsBefore = countChips();

        // Pick active popup searchBox if Workday mounted one inside responsiveMonikerPrompt, else main inp
        const popupPrompt = document.querySelector('[data-automation-id="responsiveMonikerPrompt"], [data-automation-id="activeListContainer"]');
        const popupInput = popupPrompt
          ? Array.from(popupPrompt.querySelectorAll('input[data-automation-id="searchBox"], input[type="text"], input[type="search"]')).find(isVisible)
          : null;
        const activeInp = popupInput || inp;

        try { activeInp.focus(); activeInp.click(); } catch (_) {}
        if ((activeInp.value || '').trim()) {
          setNativeValue(activeInp, '', true);
          await sleep(60);
        }
        setNativeValue(activeInp, skill, true);
        const enterInit = { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, charCode: 13, bubbles: true, composed: true, cancelable: true };
        activeInp.dispatchEvent(new KeyboardEvent('keydown', enterInit));
        activeInp.dispatchEvent(new KeyboardEvent('keypress', enterInit));
        activeInp.dispatchEvent(new KeyboardEvent('keyup', enterInit));

        // Poll up to ~1600ms for Workday's XHR skills search results to arrive and match the queried skill
        const skLow = normSkill(skill);
        let optEls = [];
        let match = null;
        for (let wait = 0; wait < 10; wait++) {
          await sleep(160);
          const promptBusy = Boolean(
            document.querySelector('[data-automation-id="responsiveMonikerPrompt"] [data-automation-id*="loading"], [data-automation-id="loadingSpinner"]')
          );
          if (promptBusy && wait < 8) continue;

          optEls = querySelectorAllDeep(OPT_SEL).filter((o) => {
            if (!isVisible(o)) return false;
            if (o.closest && o.closest('#jobpulse-native-hud')) return false;
            const t = normSkill(o.getAttribute?.('data-automation-label') || o.innerText || o.textContent || '');
            return !isNoiseOption(t);
          });
          if (!optEls.length) continue;

          // Prefer leaf promptOption elements over outer wrapper containers when matching text
          const leafOpts = optEls.filter((o) => o.getAttribute?.('data-automation-id') === 'promptOption');
          const pool = leafOpts.length ? leafOpts : optEls;
          const getOptLabel = (o) => normSkill(o.getAttribute?.('data-automation-label') || o.innerText || o.textContent || '');

          match =
            pool.find((o) => getOptLabel(o) === skLow)
            || pool.find((o) => {
              const t = getOptLabel(o);
              return t.startsWith(`${skLow} `) || t.startsWith(`${skLow} (`) || t === `${skLow} programming`;
            })
            || pool.find((o) => getOptLabel(o).startsWith(skLow))
            || pool.find((o) => getOptLabel(o).includes(skLow));

          if (match) break;

          // If Workday returned a single category folder row (e.g. "Skills >" or "Programming Languages") with no leaf yet, expand it once
          if (wait === 4 && pool.length === 1 && !pool[0].closest?.('[role="option"]')?.querySelector?.('input[type="checkbox"], [data-automation-id="checkboxPanel"]')) {
            fireWorkdayClick(pool[0]);
          }
        }

        if (match) {
          clickWorkdayPromptMatch(match);
          await sleep(220);

          // Verify chip count increased or option checked; if not, fallback to clicking promptOption text / row directly + Space/Enter
          if (countChips() <= chipsBefore && !isWorkdayOptionSelected(match)) {
            fireWorkdayClick(match);
            const row = findWorkdayOptionRow(match);
            if (row && row !== match) {
              fireWorkdayClick(row);
              row.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', code: 'Space', keyCode: 32, which: 32, bubbles: true, composed: true }));
            }
            await sleep(220);
          }

          if (countChips() > chipsBefore || isWorkdayOptionSelected(match)) {
            added++;
          }
        }

        // Close prompt popup cleanly between skills so Workday commits the selected chip and resets searchBox
        (popupInput || inp).dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', keyCode: 27, which: 27, bubbles: true, composed: true }));
        await sleep(160);
      } catch (_) {}
    }

    try {
      inp.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', keyCode: 27, which: 27, bubbles: true, composed: true }));
      if ((inp.value || '').trim()) {
        setNativeValue(inp, '', true);
      }
      inp.blur();
    } catch (_) {}

    if (added > 0) {
      inp.__jpSkillsFilled = true;
    }
    return added;
  }

  function isWorkdaySearchPickerInput(el) {
    if (!el || el.tagName !== 'INPUT') return false;
    if (isWorkdaySkillsInput(el)) return false;
    const autoId = (el.getAttribute('data-automation-id') || '').toLowerCase();
    if (autoId === 'searchbox') return true;
    const ph = (el.getAttribute('placeholder') || '').trim().toLowerCase();
    if (ph === 'search' && closestDeep(el, '[data-automation-id*="multiSelect"], [data-automation-id*="prompt"], [data-automation-id*="education"], [data-automation-id*="workExperience"], [data-automation-id*="formField"]')) {
      return true;
    }
    return false;
  }

  async function selectWorkdayPromptOption(el, answerText) {
    const targetFull = (answerText || '').trim();
    if (!targetFull) return false;
    const norm = (s) => cleanCandidateLabel(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
    const pickerBox = closestDeep(el, '[data-automation-id*="multiSelect"], [data-automation-id^="formField-"]') || el.parentElement?.parentElement;
    if (pickerBox && pickerBox.querySelector('[data-automation-id="selectedItem"], [data-automation-id="pill"]')) {
      return true;
    }

    // Build smart fallback query aliases (e.g. Workday Field of Study may list "Liberal Arts" instead of "Liberal Studies",
    // or "Math" / "Computer Science" for "Mathematics")
    const targetLow = targetFull.toLowerCase();
    const words = targetFull.split(/\s+/).filter(Boolean);
    const queries = [targetFull];
    if (targetLow.includes('liberal studies')) {
      queries.push('Liberal Arts', 'Liberal', 'General Studies');
    } else if (targetLow === 'mathematics' || targetLow.includes('mathematics')) {
      queries.push('Math', 'Applied Mathematics', 'Computer Science');
    } else if (words.length >= 3) {
      queries.push(words.slice(0, 3).join(' '));
      queries.push(words[words.length - 1]);
    } else if (words.length === 2) {
      queries.push(words[0]);
    }

    const OPT_SEL = '[data-automation-id="promptOption"], [data-automation-id="promptLeafNode"], [data-automation-id="menuItem"], [role="option"], [role="menuitem"]';
    const tried = new Set();
    for (const qTerm of queries) {
      const qClean = qTerm.trim();
      if (!qClean || tried.has(qClean.toLowerCase())) continue;
      tried.add(qClean.toLowerCase());
      const normQ = norm(qClean);
      const qWords = qClean.split(/\s+/).filter(Boolean);
      try {
        setNativeValue(el, qClean, true);
        el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, composed: true }));
        el.dispatchEvent(new KeyboardEvent('keyup', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, composed: true }));

        // Poll up to 1400ms for Workday's XHR prompt popup to render (Field of Study & School can take ~800-1100ms!)
        let optEls = [];
        for (let wait = 0; wait < 9; wait++) {
          await sleep(160);
          optEls = querySelectorAllDeep(OPT_SEL).filter((o) => isVisible(o) && cleanCandidateLabel(o.innerText || o.textContent || '').length > 0);
          if (optEls.length > 0) break;
        }
        if (!optEls.length) continue;

        const match =
          optEls.find((o) => norm(o.innerText || o.textContent || '') === normQ) ||
          optEls.find((o) => {
            const t = norm(o.innerText || o.textContent || '');
            return t && (t.startsWith(normQ) || t.includes(normQ) || normQ.includes(t));
          }) ||
          (qWords.length >= 2 ? optEls.find((o) => {
            const t = norm(o.innerText || o.textContent || '');
            return qWords.every((w) => w.length < 3 || t.includes(w.toLowerCase()));
          }) : null);

        if (match) {
          clickWorkdayPromptMatch(match);
          await sleep(260);
          el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, composed: true }));
          try { el.blur(); } catch (_) {}
          await sleep(140);
          return true;
        }
      } catch (_) {}
    }
    try {
      el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, composed: true }));
      el.blur();
    } catch (_) {}
    return false;
  }

  function findWorkdayCardContext(el) {
    // 1. Direct data-automation-id cards (workExperience-1, education-1, etc.)
    const directWork = closestDeep(el, '[data-automation-id^="workExperience-"]');
    if (directWork) {
      const m = (directWork.getAttribute('data-automation-id') || '').match(/workExperience-(\d+)/i);
      return { kind: 'work', idx: m ? m[1] : '1', card: directWork };
    }
    const directEdu = closestDeep(el, '[data-automation-id^="education-"]');
    if (directEdu) {
      const m = (directEdu.getAttribute('data-automation-id') || '').match(/education-(\d+)/i);
      return { kind: 'edu', idx: m ? m[1] : '1', card: directEdu };
    }

    // 2. Walk up ancestors looking for Workday card headings ("Work Experience 1", "Education 2") FIRST,
    //    before falling back to outer section wrappers (workExperienceSection / educationSection)
    let cur = getParentDeep(el);
    for (let d = 0; d < 12 && cur && cur.tagName !== 'BODY'; d++) {
      try {
        const heads = cur.querySelectorAll(':scope > h2, :scope > h3, :scope > h4, :scope > div > h3, :scope > div > h4, :scope > legend');
        for (const h of heads) {
          const txt = (h.innerText || h.textContent || '').trim();
          const wm = txt.match(/^Work\s+Experience\s+(\d+)$/i);
          if (wm) return { kind: 'work', idx: wm[1], card: cur };
          const em = txt.match(/^Education\s+(\d+)$/i);
          if (em) return { kind: 'edu', idx: em[1], card: cur };
        }
      } catch (_) {}
      const aid = (cur.getAttribute?.('data-automation-id') || '').toLowerCase();
      if (aid === 'workexperiencesection') return { kind: 'work', idx: '1', card: cur };
      if (aid === 'educationsection') return { kind: 'edu', idx: '1', card: cur };
      cur = getParentDeep(cur);
    }
    return null;
  }

  function enrichWorkdayContextLabel(el, label, sig) {
    let out = label;
    const ctx = findWorkdayCardContext(el);
    const autoId = (el.getAttribute?.('data-automation-id') || '').toLowerCase();
    const ariaLbl = (el.getAttribute?.('aria-label') || '').toLowerCase();
    const ph = (el.getAttribute?.('placeholder') || '').trim().toLowerCase();
    const formField = closestDeep(el, '[data-automation-id^="formField-"], fieldset, [class*="form-field"]');
    const ffId = (formField?.getAttribute?.('data-automation-id') || '').toLowerCase();
    const ffLabel = cleanCandidateLabel(
      formField?.querySelector?.('label, legend')?.innerText ||
      formField?.querySelector?.('label, legend')?.textContent || ''
    ).toLowerCase();

    const isMonthPart = autoId.includes('datesectionmonth') || ariaLbl === 'month' || ph === 'mm';
    const isYearPart = autoId.includes('datesectionyear') || ariaLbl === 'year' || ph === 'yyyy';
    const isMonthYearCombined = ph === 'mm/yyyy';
    const isEndDate = ffId.includes('end') || ffId.includes('lastyear') || /\b(?:to|end|actual or expected)\b/.test(ffLabel) || /\b(?:to|end|actual or expected)\b/.test(out.toLowerCase());
    const isStartDate = !isEndDate && (ffId.includes('start') || ffId.includes('firstyear') || /\b(?:from|start)\b/.test(ffLabel) || /\b(?:from|start)\b/.test(out.toLowerCase()));

    if (ctx && ctx.kind === 'work') {
      const idx = ctx.idx || '1';
      if (isMonthPart) {
        return isEndDate ? `Work Experience ${idx} End Month` : `Work Experience ${idx} Start Month`;
      }
      if (isYearPart) {
        return isEndDate ? `Work Experience ${idx} End Year` : `Work Experience ${idx} Start Year`;
      }
      if (isMonthYearCombined || (isStartDate && (!out || out.toLowerCase() === 'from')) || (isEndDate && (!out || out.toLowerCase() === 'to'))) {
        return isEndDate ? `Work Experience ${idx} End Date` : `Work Experience ${idx} Start Date`;
      }
      if (!/work experience \d/i.test(out)) {
        out = `${out} (Work Experience ${idx})`;
      }
      return out;
    }

    if (ctx && ctx.kind === 'edu') {
      const idx = ctx.idx || '1';
      if (isStartDate || ffId.includes('firstyear') || ffId.includes('start')) {
        return isMonthPart ? `Start date month (Education ${idx})` : `Start date year (Education ${idx})`;
      }
      if (isEndDate || ffId.includes('lastyear') || ffId.includes('end')) {
        return isMonthPart ? `End date month (Education ${idx})` : `End date year (Education ${idx})`;
      }
      if (idx === '2' && !/education 2/i.test(out)) {
        out = `${out} (Education 2)`;
      }
      return out;
    }

    if (/(?:--1|\[1\]|_1\b)/.test(sig) && /(?:school|degree|discipline|start|end|grad|education)/i.test(`${sig} ${out}`)) {
      return `${out} (Education 2)`;
    }
    return out;
  }

  async function runAutoFill(ctxData) {
    const job = ctxData.job || null;
    const fieldsMeta = [];
    const elById = new Map();
    let seq = 0;
    const scopeRoot = getActiveFormScope();

    // 0. Attach tailored Resume & Cover Letter PDFs FIRST!
    //    On ATS platforms with auto-resume parsers (UKG/UltiPro, Workday, SmartRecruiters), uploading the PDF
    //    triggers a loading scrim & auto-fills/re-renders fields; doing this ONCE and waiting for the scrim
    //    to clear prevents the ATS parser from overwriting Address/Zip fields we fill next!
    syncPerHrefState();
    let filesAttached = await attachFiles(
      job,
      scopeRoot,
      ctxData.profile || null,
      ctxData.default_resume_pdf_url || null,
      ctxData.default_resume_filename || 'Resume.pdf',
      ctxData.references_pdf_url || null,
      ctxData.references_filename || 'References.pdf'
    );
    if (filesAttached > 0) {
      await waitForOverlayToClear(6000, 750);
    }

    // 0.5 Expand Workday's collapsed "Work Experience" & "Education" sections if they have 0 entries yet
    await expandWorkdayExperienceSections(scopeRoot);

    // 1. Collect native & Shadow DOM inputs, textareas, selects (scoped to active apply modal if open!)
    const controls = collectVisibleFormControls(scopeRoot);
    let totalControls = controls.length;

    for (const el of controls) {
      const tag = el.tagName.toLowerCase();
      const inpType = (el.getAttribute('type') || 'text').toLowerCase();
      if (isWorkdaySkillsInput(el)) continue; // Handled by Step 5.5 multi-chip Workday Skills picker
      if ((tag === 'input' || tag === 'textarea') && (el.value || '').trim()) continue;
      if (tag === 'select') {
        const selOpt = el.options[el.selectedIndex];
        const selTxt = (selOpt?.text || '').trim().toLowerCase();
        if (el.value && selTxt && !isPlaceholderOnly(selTxt)) continue;
      }
      const rawLabel = extractLabel(el);
      let label = rawLabel.replace(/\*/g, '').trim();
      const host = getShadowHost(el);
      const sig = `${el.name || ''} ${el.id || ''} ${el.getAttribute('data-automation-id') || ''} ${host?.getAttribute?.('name') || ''} ${host?.getAttribute?.('data-test') || ''}`.toLowerCase();
      if (sig.includes('eeo[race]') || sig.includes('race')) label = 'Race';
      else if (sig.includes('eeo[gender]') || sig.includes('gender')) label = 'Gender';
      else if (sig.includes('eeo[veteran]') || sig.includes('veteran')) label = 'Veteran status';
      else if (sig.includes('eeo[disability]') || sig.includes('disability')) label = 'Disability status';
      else label = enrichWorkdayContextLabel(el, label, sig);

      if (!label || label.length < 2) continue;
      const fid = `f_${seq++}`;
      elById.set(fid, { kind: tag, el, inpType, label });
      const options = tag === 'select'
        ? Array.from(el.options).map((o) => o.text.trim()).filter(Boolean)
        : null;
      const isReq = Boolean(
        el.required ||
        el.getAttribute('aria-required') === 'true' ||
        host?.hasAttribute?.('required') ||
        host?.getAttribute?.('required') === 'true' ||
        rawLabel.includes('*')
      );
      const phLow = (el.getAttribute('placeholder') || '').toLowerCase();
      const looksLikeDateText = tag === 'input' && inpType === 'text' && (phLow.includes('yyyy-mm-dd') || phLow.includes('mm/dd/yyyy'));
      fieldsMeta.push({
        id: fid,
        label,
        options,
        field_type: tag === 'input' ? (inpType === 'number' || inpType === 'date' || inpType === 'url' ? inpType : (looksLikeDateText ? 'date' : 'text')) : tag,
        required: isReq,
        max_length: (el.maxLength && el.maxLength > 0 && el.maxLength < 100000) ? el.maxLength : null,
      });
    }

    // 2. Collect native & Shadow DOM radio groups
    const radioGroups = new Map();
    const allRadios = querySelectorAllDeep('input[type="radio"]', scopeRoot).filter((r) => !(r.closest && r.closest('#jobpulse-native-hud')));
    totalControls += allRadios.length;
    allRadios.forEach((r) => {
      const grpContainer = closestDeep(r, 'fieldset, [role="radiogroup"], spl-radio-group, [class*="radio-group"], [data-test*="radio"]');
      let groupKey = r.name || '';
      if (grpContainer) {
        if (!grpContainer.__jpRadioGroupKey) grpContainer.__jpRadioGroupKey = `rc_${seq++}`;
        // Combine container key + name so Shadow DOM components that reuse generic names stay cleanly separated per question!
        groupKey = `${grpContainer.__jpRadioGroupKey}__${groupKey}`;
      } else if (!groupKey) {
        // React controlled radio groups often omit `name` and wrap each input in its own <label>.
        // Walk up past <label> to the nearest container holding 2..10 radio inputs so Yes/No stay grouped!
        let p = getParentDeep(getShadowHost(r) || r);
        let groupAncestor = p;
        for (let up = 0; up < 5 && p && !['FORM', 'BODY', 'MAIN', 'HTML'].includes(p.tagName); up++) {
          const cnt = querySelectorAllDeep('input[type="radio"]', p).length;
          if (cnt >= 2 && cnt <= 10) {
            groupAncestor = p;
            break;
          }
          if (cnt > 10) break;
          p = getParentDeep(p);
        }
        if (groupAncestor) {
          if (!groupAncestor.__jpRadioGroupKey) groupAncestor.__jpRadioGroupKey = `rp_${seq++}`;
          groupKey = groupAncestor.__jpRadioGroupKey;
        } else {
          groupKey = `rg_${seq++}`;
        }
      }
      if (!radioGroups.has(groupKey)) radioGroups.set(groupKey, []);
      radioGroups.get(groupKey).push(r);
    });
    for (const [gName, radios] of radioGroups.entries()) {
      radios.forEach((r) => { r.__jpSeen = true; });
      if (radios.some((r) => r.checked)) continue;
      const opts = radios.map((r) => getRadioOptionLabel(r));
      const fs = closestDeep(radios[0], 'fieldset, [role="radiogroup"], spl-radio-group')
        || findLowestCommonAncestorDeep(radios);
      const prompt = extractRadioGroupPrompt(fs, radios, opts);
      if (!prompt) continue;
      const fid = `r_${seq++}`;
      elById.set(fid, { kind: 'radio_group', radios, opts, label: prompt });
      fieldsMeta.push({
        id: fid,
        label: prompt,
        options: opts.filter(Boolean),
        field_type: 'radio',
        required: radios.some((r) => r.required || r.getAttribute('aria-required') === 'true'),
      });
    }

    // 2.5 Collect custom button-toggle & Shadow DOM radio groups (SmartRecruiters spl-radio-group, Ashby, Greenhouse, Workable, ZipRecruiter)
    const btnRadioGroups = querySelectorAllDeep('[role="radiogroup"], spl-radio-group', scopeRoot).filter((g) => {
      if (!isControlOrHostVisible(g)) return false;
      if (g.closest && g.closest('#jobpulse-native-hud')) return false;
      if (querySelectorAllDeep('input[type="radio"]', g).length > 0) return false;
      const rawBtns = querySelectorAllDeep('button, [role="radio"], spl-radio', g).filter(isControlOrHostVisible);
      return rawBtns.length >= 2;
    });
    // Also catch orphan [role="radio"] controls that lack a [role="radiogroup"] ancestor
    const orphanRoleRadios = querySelectorAllDeep('[role="radio"]', scopeRoot).filter((el) => {
      if (!isControlOrHostVisible(el)) return false;
      if (el.closest && el.closest('#jobpulse-native-hud')) return false;
      if (closestDeep(el, '[role="radiogroup"], spl-radio-group')) return false;
      if (el.tagName.toLowerCase() === 'input') return false;
      return true;
    });
    const orphanRoleContainers = new Set();
    for (const rr of orphanRoleRadios) {
      let p = getParentDeep(rr);
      for (let up = 0; up < 5 && p && !['FORM', 'BODY', 'MAIN', 'HTML'].includes(p.tagName); up++) {
        const cnt = querySelectorAllDeep('[role="radio"]', p).filter(isControlOrHostVisible).length;
        if (cnt >= 2 && cnt <= 10) {
          orphanRoleContainers.add(p);
          break;
        }
        if (cnt > 10) break;
        p = getParentDeep(p);
      }
    }
    for (const oc of orphanRoleContainers) {
      if (!btnRadioGroups.includes(oc) && querySelectorAllDeep('input[type="radio"]', oc).length === 0) {
        btnRadioGroups.push(oc);
      }
    }
    const handledCustomRadios = new Set();
    for (const grp of btnRadioGroups) {
      grp.__jpSeen = true;
      const rawBtns = querySelectorAllDeep('button, [role="radio"], spl-radio', grp).filter(isControlOrHostVisible);
      // Dedupe <spl-radio> host and its inner shadow [role="radio"] so each option appears once
      const btns = [];
      for (const b of rawBtns) {
        if (b.tagName && b.tagName.toLowerCase() === 'spl-radio') {
          const inner = b.shadowRoot?.querySelector('[role="radio"], button');
          if (inner && rawBtns.includes(inner)) continue;
        }
        if (!handledCustomRadios.has(b)) {
          handledCustomRadios.add(b);
          btns.push(b);
        }
      }
      if (btns.length < 2 || btns.length > 10) continue;
      btns.forEach((b) => { b.__jpSeen = true; });
      if (btns.some((b) => {
        const host = getShadowHost(b);
        return b.getAttribute('aria-checked') === 'true'
          || b.getAttribute('aria-pressed') === 'true'
          || b.dataset?.selected === 'true'
          || host?.getAttribute?.('aria-checked') === 'true'
          || host?.hasAttribute?.('checked');
      })) {
        continue;
      }
      const opts = btns.map((b) => getRadioOptionLabel(b));
      const prompt = extractRadioGroupPrompt(grp, btns, opts);
      if (!prompt) continue;
      const fid = `br_${seq++}`;
      elById.set(fid, { kind: 'button_radio_group', buttons: btns, opts, label: prompt });
      fieldsMeta.push({
        id: fid,
        label: prompt,
        options: opts.filter(Boolean),
        field_type: 'radio',
        required: grp.getAttribute('aria-required') === 'true' || grp.hasAttribute?.('required'),
      });
      totalControls++;
    }

    // 3. Collect native & Shadow DOM checkboxes (skip CAPTCHAs & already-checked)
    const checkboxes = querySelectorAllDeep('input[type="checkbox"]', scopeRoot).filter((cb) => {
      if (cb.checked || cb.disabled) return false;
      const sig = `${cb.id} ${cb.name} ${cb.className}`.toLowerCase();
      if (sig.includes('captcha') || sig.includes('turnstile') || closestDeep(cb, '.g-recaptcha, .h-captcha, .cf-turnstile')) return false;
      return true;
    });
    totalControls += checkboxes.length;
    for (const cb of checkboxes) {
      const host = getShadowHost(cb);
      const label = cleanCandidateLabel(
        (cb.labels && cb.labels[0]?.innerText) ||
        closestDeep(cb, 'label')?.innerText ||
        host?.getAttribute?.('label') ||
        host?.innerText ||
        cb.getAttribute('aria-label') ||
        cb.parentElement?.innerText?.slice(0, 220) || ''
      );
      if (!label || label.length < 3) continue;
      const fid = `c_${seq++}`;
      elById.set(fid, { kind: 'checkbox', el: cb, host, label });
      fieldsMeta.push({
        id: fid,
        label,
        options: ['Yes', 'No'],
        field_type: 'checkbox',
        required: Boolean(cb.required || cb.getAttribute('aria-required') === 'true' || host?.hasAttribute?.('required')),
      });
    }

    // 4. Ask Python backend to answer all fields + scan live page (including Shadow DOM) for Bot Traps
    const pageText = extractDeepText(document, 12000);
    const ansResp = await sendBg({
      type: 'ANSWER_FIELDS',
      payload: {
        job_id: job?.id || null,
        url: window.location.href,
        fields: fieldsMeta,
        page_text: pageText,
      },
    });

    let filledCount = 0;
    const manualFields = [];
    let botTraps = job?.bot_traps || [];

    if (ansResp.ok && ansResp.data) {
      if (Array.isArray(ansResp.data.bot_traps)) {
        botTraps = ansResp.data.bot_traps;
      }
      for (const item of ansResp.data.answers || []) {
        const meta = elById.get(item.id);
        if (!meta) continue;
        let ans = (item.answer || '').trim();

        // Optional blank links (e.g., Twitter/Facebook when not required): skip silently without amber highlight
        if (!ans && item.confidence === 'high') {
          continue;
        }
        if (item.confidence === 'manual_needed' || !ans) {
          manualFields.push(meta.label);
          highlightManual(meta.el || meta.radios?.[0] || meta.buttons?.[0], meta.label);
          continue;
        }

        // Prefer tailored cover letter text for cover-letter / hiring-team textareas
        if (meta.kind === 'textarea' && item.category === 'cover_letter' && job?.cover_letter_text) {
          ans = job.cover_letter_text;
        }

        if (meta.kind === 'input' || meta.kind === 'textarea') {
          let valToSet = ans;
          if (meta.inpType === 'number') {
            valToSet = ans.split('-')[0].replace(/[^0-9.]/g, '');
            if (!valToSet) { manualFields.push(meta.label); highlightManual(meta.el, meta.label); continue; }
          }
          if (meta.inpType === 'date' && !/^\d{4}-\d{2}-\d{2}$/.test(valToSet)) {
            manualFields.push(meta.label); highlightManual(meta.el, meta.label); continue;
          }
          if (meta.kind === 'input' && isWorkdaySearchPickerInput(meta.el)) {
            const picked = await selectWorkdayPromptOption(meta.el, valToSet);
            if (picked) {
              filledCount++;
            } else {
              manualFields.push(meta.label);
              highlightManual(meta.el, meta.label);
            }
          } else {
            const isAuto = meta.kind === 'input' && isAutocompleteInput(meta.el);
            setNativeValue(meta.el, valToSet, isAuto);
            if (isAuto) {
              await trySelectAutocompleteSuggestion(meta.el, valToSet);
            }
            if (item.confidence === 'ai_draft') {
              try {
                meta.el.dataset.jpAiDraft = 'true';
                if (!meta.el.__jpAiDraftListener) {
                  meta.el.__jpAiDraftListener = true;
                  meta.el.addEventListener('input', () => { delete meta.el.dataset.jpAiDraft; }, { once: true });
                }
              } catch (_) {}
              highlightAiDraft(meta.el, meta.label);
            }
            filledCount++;
          }
        } else if (meta.kind === 'select') {
          const opts = Array.from(meta.el.options);
          const ansLow = ans.toLowerCase();
          const match = opts.find((o) => o.text.trim().toLowerCase() === ansLow)
            || opts.find((o) => {
              const t = o.text.trim().toLowerCase();
              return t && (t.includes(ansLow) || ansLow.includes(t));
            });
          if (match) {
            if (meta.el.value !== match.value) {
              const selWin = meta.el.ownerDocument?.defaultView || window;
              const selSetter = Object.getOwnPropertyDescriptor(selWin.HTMLSelectElement.prototype, 'value')?.set;
              try {
                meta.el.focus();
                meta.el.dispatchEvent(new FocusEvent('focusin', { bubbles: true, composed: true }));
              } catch (_) {}
              if (selSetter) {
                selSetter.call(meta.el, match.value);
              } else {
                meta.el.value = match.value;
              }
              meta.el.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
              meta.el.dispatchEvent(new Event('change', { bubbles: true, composed: true }));
              meta.el.dispatchEvent(new FocusEvent('focusout', { bubbles: true, composed: true }));
              try { meta.el.blur(); } catch (_) {}
              // If changing Country triggered a cascading State/Address AJAX overlay (e.g. UKG/UltiPro), let it settle
              if (meta.label.toLowerCase().includes('country')) {
                await waitForOverlayToClear(2200);
              }
            }
            filledCount++;
          } else {
            manualFields.push(meta.label);
            highlightManual(meta.el, meta.label);
          }
        } else if (meta.kind === 'radio_group') {
          const ansLow = ans.toLowerCase();
          let targetIdx = meta.opts.findIndex((o) => o.toLowerCase() === ansLow);
          if (targetIdx < 0) targetIdx = meta.opts.findIndex((o) => o.toLowerCase().includes(ansLow) || ansLow.includes(o.toLowerCase()));
          if (targetIdx >= 0) {
            const targetRadio = meta.radios[targetIdx];
            const clickTarget = targetRadio.closest('label') || targetRadio;
            clickTarget.click();
            if (!targetRadio.checked) {
              targetRadio.click();
            }
            if (!targetRadio.checked) {
              const host = getShadowHost(targetRadio);
              if (host) host.click();
            }
            if (!targetRadio.checked) {
              const rWin = targetRadio.ownerDocument?.defaultView || window;
              const chkSetter = Object.getOwnPropertyDescriptor(rWin.HTMLInputElement.prototype, 'checked')?.set;
              if (chkSetter) chkSetter.call(targetRadio, true);
              else targetRadio.checked = true;
              targetRadio.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
              targetRadio.dispatchEvent(new Event('change', { bubbles: true, composed: true }));
            }
            filledCount++;
          }
        } else if (meta.kind === 'button_radio_group') {
          const ansLow = ans.toLowerCase();
          let targetIdx = meta.opts.findIndex((o) => o.toLowerCase() === ansLow);
          if (targetIdx < 0) targetIdx = meta.opts.findIndex((o) => o.toLowerCase().includes(ansLow) || ansLow.includes(o.toLowerCase()));
          if (targetIdx >= 0) {
            const targetBtn = meta.buttons[targetIdx];
            targetBtn.click();
            const host = getShadowHost(targetBtn);
            if (host && targetBtn.getAttribute('aria-checked') !== 'true' && targetBtn.getAttribute('aria-pressed') !== 'true') {
              host.click();
            }
            filledCount++;
          }
        } else if (meta.kind === 'checkbox') {
          const ansLow = ans.toLowerCase();
          if (['yes', 'true', 'i agree', 'i acknowledge', 'i consent', 'accept', 'agree'].includes(ansLow)) {
            meta.el.click();
            if (!meta.el.checked && meta.host) {
              meta.host.click();
            }
            filledCount++;
          }
        }
      }
    }

    // 5. Handle React-Select & Shadow DOM Custom Comboboxes (spl-select, ukg-select, input.select__input, [role="combobox"])
    //    CRITICAL: Exclude header/nav/language menus and pre-check labels BEFORE clicking open
    //    so we never flash modal/dropdown backdrop overlays ("page filter") on unrecognized controls!
    //    Runs up to 2 passes so conditional dropdowns revealed after an earlier selection
    //    (e.g. Greenhouse "Please identify your race" appearing after "Are you Hispanic/Latino?" = "No")
    //    are filled immediately in the same pass!
    const COMBO_SELECTOR = '.ant-select, input.select__input, .select__control input[role="combobox"], div[role="combobox"], button[role="combobox"], button[aria-haspopup="listbox"], div[aria-haspopup="listbox"], spl-select, spl-dropdown, ukg-select, ukg-dropdown, ukg-combobox';
    const seenContainers = new Set();
    let comboControls = [];

    for (let comboPass = 0; comboPass < 3; comboPass++) {
      const currentCombos = querySelectorAllDeep(COMBO_SELECTOR, scopeRoot).filter((el) => (
        isControlOrHostVisible(el) &&
        !el.disabled &&
        el.getAttribute('aria-disabled') !== 'true' &&
        !el.classList?.contains('ant-select-disabled') &&
        !(el.closest && el.closest('#jobpulse-native-hud')) &&
        !isNonFormChromeControl(el) &&
        !isSiteSearchBarInput(el)
      ));
      comboControls = currentCombos;
      if (comboPass === 0) totalControls += currentCombos.length;

      const pendingCombos = [];
      for (const el of currentCombos.slice(0, 80)) {
        if (el.__jpComboTried) continue;
        const container = closestDeep(el, '.ant-select, .select__control, [data-testid="field"], .application-question, [class*="select-container"], spl-select, spl-dropdown, ukg-select, ukg-dropdown, ukg-combobox') || el;
        if (seenContainers.has(container)) continue;
        seenContainers.add(container);

        const singleValEl = container.querySelector?.('.ant-select-selection-item, .select__single-value, [class*="singleValue"], .select__multi-value');
        const existingTxt = (
          singleValEl?.innerText ||
          (el.tagName === 'INPUT' || el.classList?.contains('ant-select') ? '' : (el.value || el.innerText || ''))
        ).toString().trim().toLowerCase();
        if (existingTxt && !isPlaceholderOnly(existingTxt)) continue;

        if (isWorkdaySkillsInput(el)) continue;
        const rawLabel = extractLabel(el);
        let label = cleanCandidateLabel(rawLabel);
        const sig = `${el.id || ''} ${el.name || ''} ${el.getAttribute('data-test') || ''} ${el.getAttribute('data-automation-id') || ''} ${el.getAttribute('data-automation') || ''}`.toLowerCase();
        if (sig.includes('hispanic')) label = 'Are you Hispanic/Latino?';
        else if (sig === 'race' || sig.includes('eeo[race]')) label = 'Race';
        else if (sig === 'gender' || sig.includes('eeo[gender]')) label = 'Gender';
        else if (sig.includes('veteran')) label = 'Veteran status';
        else if (sig.includes('disability')) label = 'Disability status';
        else label = enrichWorkdayContextLabel(el, label, sig);
        if (!label || label.length < 2 || isNonFormChromeControl(el, label)) continue;

        const antFormItem = closestDeep(el, '.ant-form-item');
        pendingCombos.push({
          id: `pre_cb_${comboPass}_${pendingCombos.length}`,
          el,
          container,
          label,
          required: Boolean(
            rawLabel.includes('*') ||
            el.getAttribute('aria-required') === 'true' ||
            el.hasAttribute?.('required') ||
            antFormItem?.querySelector?.('.ant-form-item-required')
          ),
        });
      }

      if (pendingCombos.length === 0) break;

      // Batch pre-check candidate comboboxes BEFORE clicking any open (zero flicker for unknown/optional widgets!)
      const preAnsMap = new Map();
      const preResp = await sendBg({
        type: 'ANSWER_FIELDS',
        payload: {
          job_id: job?.id || null,
          url: window.location.href,
          fields: pendingCombos.map((c) => ({
            id: c.id,
            label: c.label,
            options: null,
            field_type: 'combobox',
            required: c.required,
          })),
        },
      });
      if (preResp.ok && Array.isArray(preResp.data?.answers)) {
        for (const a of preResp.data.answers) preAnsMap.set(a.id, a);
      }

      let filledThisPass = 0;
      for (const item of pendingCombos) {
        const { el, container, label } = item;
        el.__jpComboTried = true;
        const pre = preAnsMap.get(item.id);
        if (pre) {
          const preText = (pre.answer || '').trim();
          if (!preText && pre.confidence === 'high') {
            // Optional blank dropdown (e.g. Prefix/Suffix): skip silently without opening!
            continue;
          }
          if (pre.confidence === 'manual_needed' && !preText) {
            // Unknown question: flag amber without opening/flashing dropdown overlay!
            manualFields.push(label);
            highlightManual(el, label);
            continue;
          }
        }
        try {
          const isAnt = isAntSelectControl(el);
          const isRS = !isAnt && isReactSelectInput(el);
          const antSelector = isAnt ? (container.querySelector('.ant-select-selector') || container) : null;
          const antInput = isAnt ? container.querySelector('input.ant-select-selection-search-input, input[role="combobox"]') : null;
          const rsToggle = isRS
            ? (container.querySelector('button[aria-label="Toggle flyout"], .select__dropdown-indicator, .select__indicator, button') || container)
            : null;
          const clickTrigger = isAnt
            ? antSelector
            : (isRS ? rsToggle : (el.shadowRoot?.querySelector('button, [role="combobox"], [role="button"], input') || el));

          if (isAnt) {
            try { (antInput || clickTrigger).focus(); } catch (_) {}
            clickTrigger.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true, cancelable: true }));
            clickTrigger.dispatchEvent(new MouseEvent('mouseup', { button: 0, bubbles: true, cancelable: true }));
            clickTrigger.click();
          } else if (isRS) {
            try { el.focus(); } catch (_) {}
            clickTrigger.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true, cancelable: true }));
            clickTrigger.dispatchEvent(new MouseEvent('mouseup', { button: 0, bubbles: true, cancelable: true }));
            clickTrigger.click();
          } else {
            clickTrigger.click();
          }
          await sleep(280);

          const root = el.getRootNode ? el.getRootNode() : document;
          const ctrlId = (antInput || el).getAttribute('aria-controls') || el.getAttribute('aria-owns') || '';
          let menuEl = null;
          if (isAnt) {
            const visibleAntDrops = Array.from(document.querySelectorAll('.ant-select-dropdown:not(.ant-select-dropdown-hidden)')).filter(isVisible);
            menuEl = visibleAntDrops.length ? visibleAntDrops[visibleAntDrops.length - 1] : null;
          }
          if (!menuEl) {
            menuEl = (ctrlId && ((root.getElementById && root.getElementById(ctrlId)) || document.getElementById(ctrlId)))
              || (isRS && (container.parentElement?.querySelector('.select__menu, [role="listbox"]') || document.querySelector('.select__menu')))
              || querySelectorAllDeep('[role="listbox"], .select__menu, ul[data-testid="menuList"], spl-dropdown-list, ukg-list, [class*="k-list-container"]').find((m) => isVisible(m) && !m.classList?.contains('iti__country-list'));
          }

          // Fallback for React-Select if mousedown didn't open menu: press ArrowDown on the input
          if (!menuEl && isRS) {
            el.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', code: 'ArrowDown', keyCode: 40, bubbles: true, composed: true }));
            await sleep(220);
            menuEl = document.querySelector('.select__menu') || querySelectorAllDeep('[role="listbox"]').find((m) => isVisible(m) && !m.classList?.contains('iti__country-list'));
          }

          const normOpt = (s) => cleanCandidateLabel(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
          const findMatchingOpt = (list, targetAns) => {
            const rawLow = (targetAns || '').trim().toLowerCase();
            const normTarget = normOpt(targetAns);
            if (!rawLow) return null;
            return (
              list.find((o) => cleanCandidateLabel(o.innerText || o.textContent || '').toLowerCase() === rawLow) ||
              list.find((o) => normOpt(o.innerText || o.textContent || '') === normTarget) ||
              list.find((o) => {
                const t = normOpt(o.innerText || o.textContent || '');
                return t && (t.includes(normTarget) || normTarget.includes(t));
              }) ||
              null
            );
          };

          const readMenuOptions = () => {
            const curMenu = isAnt
              ? (Array.from(document.querySelectorAll('.ant-select-dropdown:not(.ant-select-dropdown-hidden)')).filter(isVisible).slice(-1)[0] || menuEl)
              : ((ctrlId && ((root.getElementById && root.getElementById(ctrlId)) || document.getElementById(ctrlId)))
                || (isRS && (container.parentElement?.querySelector('.select__menu, [role="listbox"]') || document.querySelector('.select__menu')))
                || menuEl);
            if (isAnt && curMenu) {
              return Array.from(curMenu.querySelectorAll('.ant-select-item-option')).filter(isVisible);
            }
            if (curMenu) {
              return querySelectorAllDeep('.select__option, [data-automation-id="promptOption"], [role="option"], li, div[data-testid="menuListLabel"], spl-dropdown-item, ukg-list-item', curMenu)
                .filter((o) => isVisible(o) && !o.classList?.contains('iti__country'));
            }
            return querySelectorAllDeep('.select__option, [data-automation-id="promptOption"], [role="option"], spl-dropdown-item, ukg-list-item')
              .filter((o) => isVisible(o) && !o.classList?.contains('iti__country'));
          };

          let optEls = readMenuOptions();
          let optTexts = optEls.map((o) => cleanCandidateLabel(o.innerText || o.textContent || '')).filter(Boolean);

          const oneResp = await sendBg({
            type: 'ANSWER_FIELDS',
            payload: {
              job_id: job?.id || null,
              url: window.location.href,
              fields: [{ id: 'cb', label, options: optTexts.length ? optTexts : null, field_type: 'combobox', required: item.required }],
            },
          });
          let ansItem = oneResp.ok ? oneResp.data?.answers?.[0] : null;
          let ans = (ansItem?.answer || '').trim();
          const preAns = (pre?.answer || '').trim();

          // Detect paginated / async type-to-search comboboxes (e.g. Greenhouse School `#school--0`
          // where initial menu only shows A..A schools or "Other" until you type into the search input!)
          let matchOpt = ans && ansItem?.confidence !== 'manual_needed' ? findMatchingOpt(optEls, ans) : null;
          const isFallbackOnlyMatch = Boolean(
            preAns &&
            ans &&
            normOpt(ans) === 'other' &&
            normOpt(preAns) !== 'other'
          );
          const searchInput = isAnt ? antInput : (isRS && el.tagName === 'INPUT' ? el : null);
          if ((!matchOpt || isFallbackOnlyMatch) && searchInput && (preAns || ans)) {
            const targetFull = preAns || ans;
            const words = targetFull.split(/\s+/).filter(Boolean);
            const queriesToTry = [targetFull];
            if (words.length >= 3) {
              queriesToTry.push(words.slice(0, 3).join(' '));
              queriesToTry.push(words[words.length - 1]);
            } else if (words.length === 2) {
              queriesToTry.push(words[0]);
            }
            const triedQueries = new Set();
            for (const qTerm of queriesToTry) {
              const qClean = qTerm.trim();
              if (!qClean || triedQueries.has(qClean.toLowerCase())) continue;
              triedQueries.add(qClean.toLowerCase());
              setNativeValue(searchInput, qClean, true);
              await sleep(650);
              optEls = readMenuOptions();
              optTexts = optEls.map((o) => cleanCandidateLabel(o.innerText || o.textContent || '')).filter(Boolean);
              if (!optTexts.length) continue;

              // Re-query backend with the freshly filtered real options so exact campus/option wins!
              const filteredResp = await sendBg({
                type: 'ANSWER_FIELDS',
                payload: {
                  job_id: job?.id || null,
                  url: window.location.href,
                  fields: [{ id: 'cb', label, options: optTexts, field_type: 'combobox', required: item.required }],
                },
              });
              const fItem = filteredResp.ok ? filteredResp.data?.answers?.[0] : null;
              const fAns = (fItem?.answer || '').trim();
              const candidateOpt = findMatchingOpt(optEls, fAns || targetFull) || findMatchingOpt(optEls, targetFull);
              if (candidateOpt && !(normOpt(candidateOpt.innerText || candidateOpt.textContent) === 'other' && normOpt(targetFull) !== 'other')) {
                ansItem = fItem || ansItem;
                ans = fAns || targetFull;
                matchOpt = candidateOpt;
                break;
              }
            }
          }

          if (!ans || ansItem?.confidence === 'manual_needed') {
            (antInput || el).dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, composed: true }));
            clickTrigger.blur?.();
            (antInput || el).blur?.();
            manualFields.push(label);
            highlightManual(el, label);
            continue;
          }
          if (matchOpt) {
            matchOpt.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true, cancelable: true }));
            matchOpt.click();
            filledCount++;
            filledThisPass++;
            await sleep(220);
            // Close multi-select menus (e.g. Greenhouse Nationality `question_...[]`) cleanly so they never bleed into the next combobox!
            if (isRS) {
              el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, composed: true }));
              try { el.blur(); } catch (_) {}
              await sleep(80);
            }
          } else {
            (antInput || el).dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, composed: true }));
            clickTrigger.blur?.();
            (antInput || el).blur?.();
            manualFields.push(label);
            highlightManual(el, label);
          }
        } catch (_) {}
      }

      if (filledThisPass === 0) break;
      // Give conditional fields (e.g. Greenhouse Race after Hispanic=No) a moment to mount before Pass 2
      await sleep(300);
    }

    // 5.5 Workday "Type to Add Skills" multi-chip picker
    if (querySelectorAllDeep('input', scopeRoot).some((el) => isVisible(el) && isWorkdaySkillsInput(el))) {
      try {
        const skResp = await sendBg({
          type: 'ANSWER_FIELDS',
          payload: {
            job_id: job?.id || null,
            url: window.location.href,
            fields: [{ id: 'wd_skills', label: 'Type to Add Skills', options: null, field_type: 'text', required: false }],
          },
        });
        const skCsv = skResp.ok ? (skResp.data?.answers?.[0]?.answer || '') : '';
        if (skCsv) {
          const addedSkills = await fillWorkdaySkillsPicker(scopeRoot, skCsv);
          filledCount += addedSkills;
        }
      } catch (_) {}
    }

    // 6. Cover letter / Hiring team message textarea fallback if still empty
    if (job?.cover_letter_text) {
      const clTa = querySelectorAllDeep('textarea').find((ta) => {
        if (!isVisible(ta) || (ta.value || '').trim()) return false;
        const sig = `${ta.id} ${ta.name} ${ta.placeholder} ${extractLabel(ta)}`.toLowerCase();
        return sig.includes('cover') || sig.includes('hiring team') || sig.includes('message to');
      });
      if (clTa) {
        setNativeValue(clTa, job.cover_letter_text);
        filledCount++;
      }
    }

    // Post-hydration verification for SSR React boards (e.g. Greenhouse job-boards.greenhouse.io):
    // If Step 0 ran before React hydrated file-input listeners, retry attachFiles once now that fields have settled.
    if (filesAttached === 0) {
      const hasUnattachedGhUpload = querySelectorAllDeep('.file-upload input[type="file"]', scopeRoot).some(
        (inp) => !inp.__jpUploaded
      );
      if (hasUnattachedGhUpload) {
        const retryAttached = await attachFiles(
          job,
          scopeRoot,
          ctxData.profile || null,
          ctxData.default_resume_pdf_url || null,
          ctxData.default_resume_filename || 'Resume.pdf',
          ctxData.references_pdf_url || null,
          ctxData.references_filename || 'References.pdf'
        );
        filesAttached += retryAttached;
      }
    }

    // Add files attached in Step 0 (and post-hydration retry) to total count
    filledCount += filesAttached;

    // Mark all currently mounted controls & groups as seen (both by node reference AND by stable signature)
    // so KnockoutJS / React DOM re-renders on the same page (e.g. UKG/UltiPro Zip/Address/Work Experience)
    // never re-trigger infinite watchTimer loops, while genuine multi-step wizard transitions still fire!
    const markControlSeen = (el) => {
      if (!el) return;
      el.__jpSeen = true;
      const sig = getControlSignature(el);
      if (sig) seenFieldSigsForHref.add(sig);
    };
    controls.forEach(markControlSeen);
    comboControls.forEach(markControlSeen);
    checkboxes.forEach(markControlSeen);
    allRadios.forEach(markControlSeen);
    querySelectorAllDeep('[role="radiogroup"], spl-radio-group, [role="radio"]').forEach(markControlSeen);
    lastAutoFillCompletedAt = Date.now();

    // Clear focus so user can immediately click CAPTCHAs / Submit
    if (document.activeElement && document.activeElement.blur) {
      document.activeElement.blur();
    }

    const applyCta = totalControls === 0 && filesAttached === 0 ? findApplyCta() : null;
    const isLandingPage = Boolean(applyCta && totalControls === 0 && filledCount === 0);

    return {
      filledCount,
      manualFields,
      botTraps,
      totalControls,
      isLandingPage,
      applyCta,
    };
  }

  function isOptionalBlankNoiseLabel(label) {
    const low = (label || '').replace(/\*/g, '').trim().toLowerCase();
    return (
      /^(?:name\s+)?(?:prefix|salutation|suffix|middle(?:\s+(?:name|initial))?|former\s+name|maiden\s+name|previous\s+name|address\s*(?:line\s*)?2|apt|apartment|suite|unit|secondary\s+phone|alternate\s+phone|other\s+phone|phone\s+ext(?:ension)?|twitter|x\s+handle|instagram|facebook|dribbble|behance)\b/.test(low)
    );
  }

  async function runGenerateUnanswered(ctxData) {
    const job = ctxData?.job || null;
    const scopeRoot = getActiveFormScope();
    const fieldsMeta = [];
    const elById = new Map();
    let seq = 0;

    // 1. Collect currently empty (or previously AI-drafted, unedited) visible inputs, textareas, selects
    const controls = collectVisibleFormControls(scopeRoot);
    for (const el of controls) {
      const tag = el.tagName.toLowerCase();
      const inpType = (el.getAttribute('type') || 'text').toLowerCase();
      const isOldAiDraft = el.dataset?.jpAiDraft === 'true';
      if ((tag === 'input' || tag === 'textarea') && (el.value || '').trim() && !isOldAiDraft) continue;
      if (tag === 'select') {
        const selOpt = el.options[el.selectedIndex];
        const selTxt = (selOpt?.text || '').trim().toLowerCase();
        if (el.value && selTxt && !isPlaceholderOnly(selTxt) && !isOldAiDraft) continue;
      }
      const rawLabel = extractLabel(el);
      const label = rawLabel.replace(/\*/g, '').trim();
      if (!label || label.length < 2) continue;
      const host = getShadowHost(el);
      const isReq = Boolean(
        el.required ||
        el.getAttribute('aria-required') === 'true' ||
        host?.hasAttribute?.('required') ||
        rawLabel.includes('*')
      );
      if (!isReq && isOptionalBlankNoiseLabel(label)) continue;

      const fid = `g_${seq++}`;
      elById.set(fid, { kind: tag, el, inpType, label });
      const options = tag === 'select'
        ? Array.from(el.options).map((o) => o.text.trim()).filter(Boolean)
        : null;
      const phLow = (el.getAttribute('placeholder') || '').toLowerCase();
      const looksLikeDateText = tag === 'input' && inpType === 'text' && (phLow.includes('yyyy-mm-dd') || phLow.includes('mm/dd/yyyy'));
      fieldsMeta.push({
        id: fid,
        label,
        options,
        field_type: tag === 'input' ? (inpType === 'number' || inpType === 'date' || inpType === 'url' ? inpType : (looksLikeDateText ? 'date' : 'text')) : tag,
        required: isReq,
        max_length: (el.maxLength && el.maxLength > 0 && el.maxLength < 100000) ? el.maxLength : null,
      });
    }

    // 2. Collect unchecked native radio groups
    const radioGroups = new Map();
    const allRadios = querySelectorAllDeep('input[type="radio"]', scopeRoot).filter((r) => !(r.closest && r.closest('#jobpulse-native-hud')));
    allRadios.forEach((r) => {
      const grpContainer = closestDeep(r, 'fieldset, [role="radiogroup"], spl-radio-group, [class*="radio-group"], [data-test*="radio"]');
      const groupKey = grpContainer ? (grpContainer.__jpRadioGroupKey || (grpContainer.__jpRadioGroupKey = `grc_${seq++}`)) + '__' + (r.name || '') : (r.name || `grg_${seq++}`);
      if (!radioGroups.has(groupKey)) radioGroups.set(groupKey, []);
      radioGroups.get(groupKey).push(r);
    });
    for (const [, radios] of radioGroups.entries()) {
      if (radios.some((r) => r.checked)) continue;
      const opts = radios.map((r) => getRadioOptionLabel(r));
      const fs = closestDeep(radios[0], 'fieldset, [role="radiogroup"], spl-radio-group') || findLowestCommonAncestorDeep(radios);
      const prompt = extractRadioGroupPrompt(fs, radios, opts);
      if (!prompt) continue;
      const fid = `gr_${seq++}`;
      elById.set(fid, { kind: 'radio_group', radios, opts, label: prompt });
      fieldsMeta.push({
        id: fid,
        label: prompt,
        options: opts.filter(Boolean),
        field_type: 'radio',
        required: radios.some((r) => r.required || r.getAttribute('aria-required') === 'true'),
      });
    }

    // 3. Collect unchecked custom button-radio groups
    const btnRadioGroups = querySelectorAllDeep('[role="radiogroup"], spl-radio-group', scopeRoot).filter((g) => (
      isControlOrHostVisible(g) &&
      !(g.closest && g.closest('#jobpulse-native-hud')) &&
      querySelectorAllDeep('input[type="radio"]', g).length === 0
    ));
    for (const grp of btnRadioGroups) {
      const btns = querySelectorAllDeep('button, [role="radio"], spl-radio', grp).filter(isControlOrHostVisible);
      if (btns.length < 2 || btns.length > 10) continue;
      if (btns.some((b) => b.getAttribute('aria-checked') === 'true' || b.getAttribute('aria-pressed') === 'true' || b.dataset?.selected === 'true')) continue;
      const opts = btns.map((b) => getRadioOptionLabel(b));
      const prompt = extractRadioGroupPrompt(grp, btns, opts);
      if (!prompt) continue;
      const fid = `gbr_${seq++}`;
      elById.set(fid, { kind: 'button_radio_group', buttons: btns, opts, label: prompt });
      fieldsMeta.push({
        id: fid,
        label: prompt,
        options: opts.filter(Boolean),
        field_type: 'radio',
        required: grp.getAttribute('aria-required') === 'true' || grp.hasAttribute?.('required'),
      });
    }

    let generatedCount = 0;
    const stillManual = [];

    if (fieldsMeta.length > 0) {
      const pageText = extractDeepText(document, 10000);
      const genResp = await sendBg({
        type: 'GENERATE_ANSWERS',
        payload: {
          job_id: job?.id || null,
          url: window.location.href,
          fields: fieldsMeta,
          page_text: pageText,
        },
      });
      if (genResp.ok && genResp.data && Array.isArray(genResp.data.answers)) {
        for (const item of genResp.data.answers) {
          const meta = elById.get(item.id);
          if (!meta) continue;
          const ans = (item.answer || '').trim();
          if (!ans) {
            stillManual.push(meta.label);
            continue;
          }
          if (meta.kind === 'input' || meta.kind === 'textarea') {
            let valToSet = ans;
            if (meta.inpType === 'number') {
              valToSet = ans.split('-')[0].replace(/[^0-9.]/g, '');
              if (!valToSet) { stillManual.push(meta.label); continue; }
            }
            if (meta.inpType === 'date' && !/^\d{4}-\d{2}-\d{2}$/.test(valToSet)) {
              stillManual.push(meta.label); continue;
            }
            setNativeValue(meta.el, valToSet, false);
            try {
              meta.el.dataset.jpAiDraft = 'true';
              if (!meta.el.__jpAiDraftListener) {
                meta.el.__jpAiDraftListener = true;
                meta.el.addEventListener('input', () => { delete meta.el.dataset.jpAiDraft; }, { once: true });
              }
            } catch (_) {}
            highlightAiDraft(meta.el, meta.label);
            generatedCount++;
          } else if (meta.kind === 'select') {
            const opts = Array.from(meta.el.options);
            const ansLow = ans.toLowerCase();
            const match = opts.find((o) => o.text.trim().toLowerCase() === ansLow)
              || opts.find((o) => {
                const t = o.text.trim().toLowerCase();
                return t && (t.includes(ansLow) || ansLow.includes(t));
              });
            if (match) {
              const selWin = meta.el.ownerDocument?.defaultView || window;
              const selSetter = Object.getOwnPropertyDescriptor(selWin.HTMLSelectElement.prototype, 'value')?.set;
              if (selSetter) selSetter.call(meta.el, match.value);
              else meta.el.value = match.value;
              meta.el.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
              meta.el.dispatchEvent(new Event('change', { bubbles: true, composed: true }));
              highlightAiDraft(meta.el, meta.label);
              generatedCount++;
            } else {
              stillManual.push(meta.label);
            }
          } else if (meta.kind === 'radio_group') {
            const ansLow = ans.toLowerCase();
            let idx = meta.opts.findIndex((o) => o.toLowerCase() === ansLow);
            if (idx < 0) idx = meta.opts.findIndex((o) => o.toLowerCase().includes(ansLow) || ansLow.includes(o.toLowerCase()));
            if (idx >= 0) {
              const target = meta.radios[idx];
              (target.closest('label') || target).click();
              highlightAiDraft(target, meta.label);
              generatedCount++;
            } else {
              stillManual.push(meta.label);
            }
          } else if (meta.kind === 'button_radio_group') {
            const ansLow = ans.toLowerCase();
            let idx = meta.opts.findIndex((o) => o.toLowerCase() === ansLow);
            if (idx < 0) idx = meta.opts.findIndex((o) => o.toLowerCase().includes(ansLow) || ansLow.includes(o.toLowerCase()));
            if (idx >= 0) {
              meta.buttons[idx].click();
              highlightAiDraft(meta.buttons[idx], meta.label);
              generatedCount++;
            } else {
              stillManual.push(meta.label);
            }
          }
        }
      }
    }

    // 4. Also handle any remaining unanswered custom comboboxes (React-Select, Ant Design, UKG, SmartRecruiters)
    const COMBO_SELECTOR = '.ant-select, input.select__input, .select__control input[role="combobox"], div[role="combobox"], button[role="combobox"], button[aria-haspopup="listbox"], spl-select, spl-dropdown, ukg-select, ukg-dropdown, ukg-combobox';
    const seenC = new Set();
    const combos = querySelectorAllDeep(COMBO_SELECTOR, scopeRoot).filter((el) => (
      isControlOrHostVisible(el) &&
      !el.disabled &&
      el.getAttribute('aria-disabled') !== 'true' &&
      !(el.closest && el.closest('#jobpulse-native-hud')) &&
      !isNonFormChromeControl(el) &&
      !isSiteSearchBarInput(el)
    ));
    for (const el of combos.slice(0, 20)) {
      const container = closestDeep(el, '.ant-select, .select__control, [data-testid="field"], .application-question, [class*="select-container"], spl-select, spl-dropdown, ukg-select, ukg-dropdown, ukg-combobox') || el;
      if (seenC.has(container)) continue;
      seenC.add(container);
      const existingVal = getExistingComboboxValue(el, container);
      if (existingVal && !isPlaceholderOnly(existingVal)) continue;
      const label = extractLabel(el).replace(/\*/g, '').trim();
      if (!label || label.length < 3 || isOptionalBlankNoiseLabel(label)) continue;

      try {
        const isAnt = isAntSelectControl(el) || container.classList?.contains('ant-select');
        const antSelector = isAnt ? (container.querySelector('.ant-select-selector') || container) : null;
        const toggleBtn = !isAnt ? container.querySelector('button[aria-label*="Toggle" i], button[aria-label*="flyout" i], button[aria-label*="Open" i]') : null;
        const clickTrigger = antSelector || toggleBtn || el;
        clickTrigger.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true, cancelable: true }));
        clickTrigger.click();
        await sleep(300);
        const optEls = querySelectorAllDeep('[role="option"], [role="listbox"] li, .ant-select-item-option, [class*="select__option"], spl-dropdown-item, ukg-option').filter(isVisible);
        const optTexts = optEls.map((o) => cleanCandidateLabel(o.innerText || o.textContent || '')).filter(Boolean);
        if (!optTexts.length) {
          el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, composed: true }));
          continue;
        }
        const oneResp = await sendBg({
          type: 'GENERATE_ANSWERS',
          payload: {
            job_id: job?.id || null,
            url: window.location.href,
            fields: [{ id: 'gcb', label, options: optTexts, field_type: 'combobox', required: true }],
          },
        });
        const ans = (oneResp.ok ? oneResp.data?.answers?.[0]?.answer : '') || '';
        const ansLow = ans.trim().toLowerCase();
        const matchOpt = ansLow
          ? (optEls.find((o) => cleanCandidateLabel(o.innerText || o.textContent || '').toLowerCase() === ansLow)
            || optEls.find((o) => {
              const t = cleanCandidateLabel(o.innerText || o.textContent || '').toLowerCase();
              return t && (t.includes(ansLow) || ansLow.includes(t));
            }))
          : null;
        if (matchOpt) {
          matchOpt.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true, cancelable: true }));
          matchOpt.click();
          highlightAiDraft(el, label);
          generatedCount++;
          await sleep(200);
        } else {
          el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, composed: true }));
          stillManual.push(label);
        }
      } catch (_) {}
    }

    if (document.activeElement && document.activeElement.blur) {
      document.activeElement.blur();
    }

    return { generatedCount, stillManual };
  }

  function renderHud(ctxData, fillResult) {
    const existing = document.getElementById('jobpulse-native-hud');
    if (existing) existing.remove();

    const job = ctxData.job;
    const queue = ctxData.queue || { is_speed_run: false, index: 0, total: 0 };
    const traps = fillResult.botTraps || job?.bot_traps || [];

    const container = document.createElement('div');
    container.id = 'jobpulse-native-hud';
    container.dataset.dock = 'bottom';
    container.style.cssText = `
      position: fixed;
      bottom: 12px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 9999;
      background: rgba(15, 23, 42, 0.96);
      color: #f8fafc;
      border: 1.5px solid #10b981;
      border-radius: 12px;
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.55);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      padding: 8px 14px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      max-width: 96vw;
      box-sizing: border-box;
      backdrop-filter: blur(8px);
    `;

    // Bot Trap Warning Strip
    if (traps.length > 0) {
      const primary = traps[0];
      const isHoneypot = primary.type === 'ai_honeypot';
      const trapDiv = document.createElement('div');
      trapDiv.id = 'jobpulse-native-trap-banner';
      trapDiv.style.cssText = `
        background: ${isHoneypot ? 'rgba(153, 27, 27, 0.94)' : 'rgba(146, 64, 14, 0.95)'};
        border: 1px solid ${isHoneypot ? '#f87171' : '#fbbf24'};
        border-radius: 8px;
        padding: 7px 12px;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        font-size: 12px;
        color: #fef3c7;
      `;
      const left = document.createElement('div');
      left.style.cssText = 'display: flex; flex-direction: column; gap: 2px; max-width: 700px;';
      left.innerHTML = `
        <div style="font-weight:800;color:#fde68a;">${isHoneypot ? '🚫 AI HONEYPOT TRAP — DO NOT FOLLOW' : `⚠️ BOT TRAP (${traps.length}) — ACTION REQUIRED`}</div>
        <div style="font-weight:600;color:#fff;"></div>
        <div style="font-size:11px;color:#fde68a;font-style:italic;opacity:0.9;"></div>
      `;
      left.children[1].textContent = primary.action_required || '';
      left.children[2].textContent = primary.excerpt ? `"${primary.excerpt.slice(0, 200)}"` : '';
      trapDiv.appendChild(left);

      if (primary.trigger_phrase && !isHoneypot) {
        const copyPhrase = document.createElement('button');
        copyPhrase.type = 'button';
        copyPhrase.style.cssText = 'background:#f59e0b;color:#0f172a;border:none;border-radius:6px;padding:5px 10px;font-size:11px;font-weight:800;cursor:pointer;white-space:nowrap;';
        copyPhrase.textContent = `📋 Copy "${primary.trigger_phrase}"`;
        copyPhrase.onclick = () => {
          navigator.clipboard.writeText(primary.trigger_phrase).catch(() => {});
          copyPhrase.textContent = '✓ Copied!';
          setTimeout(() => { copyPhrase.textContent = `📋 Copy "${primary.trigger_phrase}"`; }, 2000);
        };
        trapDiv.appendChild(copyPhrase);
      }
      container.appendChild(trapDiv);
    }

    const row = document.createElement('div');
    row.style.cssText = 'display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-size:12px;';

    const badge = document.createElement('span');
    badge.style.cssText = 'background:#059669;color:#fff;padding:3px 8px;border-radius:6px;font-weight:700;font-size:11px;white-space:nowrap;';
    badge.textContent = queue.is_speed_run
      ? `⚡ NATIVE SPEED-RUN [${queue.index + 1}/${queue.total}]`
      : '⚡ JOBPULSE NATIVE';
    row.appendChild(badge);

    const status = document.createElement('span');
    status.id = 'jobpulse-native-status';
    status.style.cssText = 'color:#cbd5e1;font-size:11.5px;max-width:390px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;';
    const manualCount = (fillResult.manualFields || []).length;
    if (fillResult.isLandingPage) {
      status.textContent = 'Job description page · Click "Open Apply Form" (or I\'m interested) and JobPulse will auto-fill!';
    } else if (manualCount > 0) {
      status.textContent = `Filled ${fillResult.filledCount} · ${manualCount} box(es) in amber need review · CAPTCHAs work natively`;
    } else {
      status.textContent = `Filled ${fillResult.filledCount} fields · Review, complete any CAPTCHA & Submit`;
    }
    status.title = status.textContent;
    row.appendChild(status);

    const actions = document.createElement('div');
    actions.style.cssText = 'display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-left:auto;';

    const mkBtn = (txt, css, onClick) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = txt;
      b.style.cssText = css + ' cursor:pointer;white-space:nowrap;font-family:inherit;';
      b.onclick = onClick;
      return b;
    };

    if (fillResult.isLandingPage && fillResult.applyCta) {
      const openFormBtn = mkBtn(
        '→ Open Apply Form',
        'background:#3b82f6;color:#fff;border:none;border-radius:7px;padding:6px 12px;font-size:11.5px;font-weight:700;',
        () => {
          const href = fillResult.applyCta.getAttribute('href');
          if (href && !href.startsWith('#') && !href.startsWith('javascript:')) {
            window.location.href = fillResult.applyCta.href;
          } else {
            fillResult.applyCta.click();
          }
        }
      );
      actions.appendChild(openFormBtn);
    }

    if (job?.id) {
      const appliedBtn = mkBtn(
        queue.is_speed_run ? '✓ Mark Applied & Next' : '✓ Mark Applied',
        'background:#10b981;color:#fff;border:none;border-radius:7px;padding:6px 12px;font-size:11.5px;font-weight:700;',
        async () => {
          appliedBtn.disabled = true;
          appliedBtn.textContent = 'Saving...';
          const resp = await sendBg({
            type: 'QUEUE_ACTION',
            payload: { action: 'mark_applied_next', job_id: job.id },
          });
          if (resp.ok && resp.data?.next_url) {
            window.location.href = resp.data.next_url;
          } else {
            appliedBtn.textContent = '✓ Marked Applied!';
            status.textContent = 'Saved as Applied in JobPulse!';
          }
        }
      );
      actions.appendChild(appliedBtn);
    }

    const refillBtn = mkBtn(
      '↻ Re-Fill',
      'background:#1e293b;color:#38bdf8;border:1px solid #0284c7;border-radius:7px;padding:6px 10px;font-size:11.5px;font-weight:600;',
      async () => {
        refillBtn.textContent = 'Filling...';
        uploadedKindsForHref.delete('cover');
        uploadedKindsForHref.delete('references');
        // Unlock resume upload on Re-Fill if the page shows a missing-file error or is on Greenhouse/Workable
        const bodyTxt = (document.body?.innerText || '').toLowerCase();
        if (
          /please complete this mandatory field|this field is required/i.test(bodyTxt)
          || /(workable\.com|greenhouse\.io|avature\.net)/i.test(window.location.hostname)
        ) {
          uploadedKindsForHref.delete('resume');
          querySelectorAllDeep('input[type="file"]').forEach((inp) => {
            if (inp.__jpUploaded) delete inp.__jpUploaded;
          });
        }
        querySelectorAllDeep('*').forEach((node) => {
          if (node.__jpComboTried) delete node.__jpComboTried;
          if (node.__jpDropTried) delete node.__jpDropTried;
          if (node.__jpSkillsFilled) delete node.__jpSkillsFilled;
        });
        const freshCtx = await sendBg({ type: 'GET_ACTIVE_AUTOFILL', url: window.location.href, force: true });
        const useCtx = (freshCtx.ok && freshCtx.data) ? freshCtx.data : ctxData;
        const res = await runAutoFill(useCtx);
        renderHud(useCtx, res);
      }
    );
    actions.appendChild(refillBtn);

    if (!fillResult.isLandingPage && (manualCount > 0 || (fillResult.totalControls || 0) > 0)) {
      const genLabel = manualCount > 0 ? `✨ Generate Answers (${manualCount})` : '✨ Generate Answers';
      const genBtn = mkBtn(
        genLabel,
        'background:linear-gradient(135deg,#7c3aed,#6366f1);color:#fff;border:1px solid #a78bfa;border-radius:7px;padding:6px 11px;font-size:11.5px;font-weight:700;',
        async () => {
          genBtn.disabled = true;
          genBtn.textContent = '✨ Generating...';
          try {
            const genRes = await runGenerateUnanswered(ctxData);
            if (genRes.generatedCount > 0) {
              status.textContent = `✨ Generated ${genRes.generatedCount} draft answer(s) (purple outline) · Review & Submit`;
              genBtn.textContent = `✨ Generated ${genRes.generatedCount}!`;
            } else {
              status.textContent = 'No unanswered screening fields left to generate.';
              genBtn.textContent = '✓ All Answered';
            }
          } catch (_) {
            genBtn.textContent = genLabel;
          } finally {
            genBtn.disabled = false;
          }
        }
      );
      actions.appendChild(genBtn);
    }

    if (job?.cover_letter_text) {
      const clBtn = mkBtn(
        '📋 Cover Letter',
        'background:#1e293b;color:#fbbf24;border:1px solid #d97706;border-radius:7px;padding:6px 9px;font-size:11.5px;font-weight:500;',
        () => {
          navigator.clipboard.writeText(job.cover_letter_text).catch(() => {});
          clBtn.textContent = '✓ Copied!';
          setTimeout(() => { clBtn.textContent = '📋 Cover Letter'; }, 2000);
        }
      );
      actions.appendChild(clBtn);
    }

    if (queue.is_speed_run) {
      const skipBtn = mkBtn(
        '⏭ Skip',
        'background:#334155;color:#e2e8f0;border:1px solid #475569;border-radius:7px;padding:6px 9px;font-size:11.5px;',
        async () => {
          const resp = await sendBg({
            type: 'QUEUE_ACTION',
            payload: { action: 'skip', job_id: job?.id },
          });
          if (resp.ok && resp.data?.next_url) {
            window.location.href = resp.data.next_url;
          } else {
            container.remove();
          }
        }
      );
      actions.appendChild(skipBtn);
    }

    let minimized = false;
    const minBtn = mkBtn(
      '—',
      'background:#1e293b;color:#94a3b8;border:1px solid #334155;border-radius:7px;padding:6px 8px;font-size:11.5px;',
      () => {
        minimized = !minimized;
        const trap = document.getElementById('jobpulse-native-trap-banner');
        if (minimized) {
          badge.style.display = 'none';
          status.style.display = 'none';
          if (trap) trap.style.display = 'none';
          Array.from(actions.children).forEach((c) => { if (c !== minBtn) c.style.display = 'none'; });
          minBtn.textContent = '⚡ JobPulse';
          container.style.left = 'auto';
          container.style.right = '14px';
          container.style.transform = 'none';
        } else {
          badge.style.display = '';
          status.style.display = '';
          if (trap) trap.style.display = 'flex';
          Array.from(actions.children).forEach((c) => { c.style.display = ''; });
          minBtn.textContent = '—';
          container.style.right = 'auto';
          container.style.left = '50%';
          container.style.transform = 'translateX(-50%)';
        }
      }
    );
    actions.appendChild(minBtn);

    const closeBtn = mkBtn(
      '✕',
      'background:transparent;color:#94a3b8;border:1px solid #334155;border-radius:7px;padding:6px 8px;font-size:11.5px;',
      () => container.remove()
    );
    actions.appendChild(closeBtn);

    row.appendChild(actions);
    container.appendChild(row);
    document.body.appendChild(container);
  }

  async function initOnPage(forceRun = false) {
    if (isFilling) return { ok: true, skippedBusy: true };
    isFilling = true;
    try {
      const resp = await sendBg({
        type: 'GET_ACTIVE_AUTOFILL',
        url: window.location.href,
        force: forceRun,
      });
      if (!resp.ok || !resp.data) {
        return { ok: false, error: resp.error || 'Could not reach JobPulse backend on 127.0.0.1:8000' };
      }
      if (!forceRun && !resp.data.matched) {
        return { ok: true, matched: false, filledCount: 0, totalControls: 0 };
      }

      // Wait for async SPA / Angular / Web Component forms (like SmartRecruiters OneClick UI & Workday) to hydrate
      await waitForFormControls(forceRun ? 2000 : 5500);
      lastMatchedCtx = resp.data;
      const fillResult = await runAutoFill(resp.data);

      // Inside a subframe, only render HUD if this frame actually holds form fields.
      // In the top frame, if 0 fields were found AND an embedded ATS iframe (e.g. Databricks Greenhouse embed)
      // exists on the page, let that iframe fill the form & show the HUD without showing a competing 0-field HUD.
      const hasEmbeddedAtsIframe = !IS_IFRAME && Array.from(document.querySelectorAll('iframe[src]')).some((f) =>
        /(greenhouse\.io|lever\.co|ashbyhq\.com|workable\.com|bamboohr\.com|icims\.com|jobvite\.com|smartrecruiters\.com|breezy\.hr|recruitee\.com|dover\.com|pinpointhq\.com|avature\.net)/i.test(f.getAttribute('src') || '')
      );
      if (IS_IFRAME) {
        if (fillResult.totalControls > 0 || fillResult.filledCount > 0) {
          renderHud(resp.data, fillResult);
        }
      } else if (!(hasEmbeddedAtsIframe && fillResult.totalControls === 0 && fillResult.filledCount === 0)) {
        renderHud(resp.data, fillResult);
      }

      return {
        ok: true,
        isIframe: IS_IFRAME,
        hasEmbeddedAtsIframe,
        matched: Boolean(resp.data.matched),
        filledCount: fillResult.filledCount,
        manualCount: (fillResult.manualFields || []).length,
        totalControls: fillResult.totalControls,
        isLandingPage: fillResult.isLandingPage,
        jobTitle: resp.data.job?.title || '',
      };
    } finally {
      isFilling = false;
    }
  }

  function resetRetryableNodeState() {
    querySelectorAllDeep('*').forEach((node) => {
      if (node.__jpComboTried) delete node.__jpComboTried;
      if (node.__jpUploaded) delete node.__jpUploaded;
      if (node.__jpDropTried) delete node.__jpDropTried;
      if (node.__jpSkillsFilled) delete node.__jpSkillsFilled;
    });
    uploadedKindsForHref.delete('resume');
    uploadedKindsForHref.delete('cover');
    uploadedKindsForHref.delete('references');
    uploadedKindsForHref.delete('resume_method_clicked');
    uploadedKindsForHref.delete('resume_paste');
  }

  // Expose direct trigger hook for multi-frame chrome.scripting.executeScript from popup.js
  window.__jobPulseTriggerAutofill = () => {
    resetRetryableNodeState();
    return initOnPage(true);
  };

  function getControlSignature(el) {
    if (!el) return '';
    const tag = (el.tagName || '').toLowerCase();
    const type = (el.getAttribute?.('type') || '').toLowerCase();
    const nameOrId = (el.getAttribute?.('name') || el.id || el.getAttribute?.('data-test') || el.getAttribute?.('data-automation-id') || '').toLowerCase().trim();
    const lbl = extractLabel(el).replace(/\*/g, '').toLowerCase().replace(/\s+/g, ' ').trim().slice(0, 80);
    if (!nameOrId && !lbl) return '';
    return `${tag}|${type}|${nameOrId}|${lbl}`;
  }

  function hasNewlyMountedFormStep() {
    syncPerHrefState();
    if (isPageBusyWithOverlay()) return false;
    if (autoStepFillsForHref >= 3) return false;
    if (Date.now() - lastAutoFillCompletedAt < 1000) return false;
    const scope = getActiveFormScope();
    const isGenuinelyNew = (el) => {
      if (el.__jpSeen) return false;
      const sig = getControlSignature(el);
      if (sig && seenFieldSigsForHref.has(sig)) {
        el.__jpSeen = true;
        return false;
      }
      return true;
    };
    const newInputs = collectVisibleFormControls(scope).filter((el) => isGenuinelyNew(el) && !(el.value || '').trim());
    const newRadios = querySelectorAllDeep('input[type="radio"], [role="radiogroup"], spl-radio-group, ukg-radio-group, [role="radio"]', scope).filter(
      (el) => isControlOrHostVisible(el) && isGenuinelyNew(el) && !(el.closest && el.closest('#jobpulse-native-hud'))
    );
    const newCombos = querySelectorAllDeep('.ant-select, input.select__input, .select__control input[role="combobox"], spl-select, spl-dropdown, ukg-select, ukg-dropdown, div[role="combobox"], button[role="combobox"]', scope).filter(
      (el) => isControlOrHostVisible(el) && isGenuinelyNew(el) && !(el.closest && el.closest('#jobpulse-native-hud')) && !isNonFormChromeControl(el) && !isSiteSearchBarInput(el)
    );
    const newFileInputs = querySelectorAllDeep('input[type="file"]', scope).filter(
      (el) => !el.__jpUploaded && (!el.files || el.files.length === 0) && !uploadedKindsForHref.has('resume') && !(el.closest && el.closest('#jobpulse-native-hud'))
    );
    return (newInputs.length + newRadios.length + newCombos.length + newFileInputs.length) > 0;
  }

  // Allow manual trigger from Extension popup on ANY page (and cross-origin ATS iframes!)
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg.type === 'TRIGGER_AUTOFILL') {
      // If we're the top frame on a company site wrapping an embedded ATS iframe (e.g. Databricks + Greenhouse),
      // let the embedded ATS iframe's content script handle the message and sendResponse back to popup.js!
      if (!IS_IFRAME) {
        const hasEmbeddedAts = Array.from(document.querySelectorAll('iframe[src]')).some((f) =>
          /(greenhouse\.io|lever\.co|ashbyhq\.com|workable\.com|bamboohr\.com|icims\.com|jobvite\.com|smartrecruiters\.com|breezy\.hr|recruitee\.com|dover\.com|pinpointhq\.com|avature\.net)/i.test(f.getAttribute('src') || '')
        );
        const topControls = collectVisibleFormControls();
        if (hasEmbeddedAts && topControls.length === 0) {
          return false;
        }
      }
      resetRetryableNodeState();
      initOnPage(true)
        .then((res) => sendResponse(res))
        .catch((e) => sendResponse({ ok: false, error: String(e) }));
      return true;
    }
  });

  // Watch for BOTH SPA URL transitions AND in-place multi-step wizard transitions
  // (e.g. clicking "Next" in SmartRecruiters OneClick UI to open Step 2 Screening Questions at the same URL!)
  let lastHref = window.location.href;
  const watchTimer = setInterval(async () => {
    if (!isExtensionContextValid()) {
      clearInterval(watchTimer);
      return;
    }
    if (isFilling) return;
    if (window.location.href !== lastHref) {
      lastHref = window.location.href;
      syncPerHrefState();
      initOnPage(false).catch(() => {});
      return;
    }
    if (lastMatchedCtx && document.getElementById('jobpulse-native-hud')) {
      const activeTag = document.activeElement?.tagName?.toLowerCase() || '';
      if (activeTag === 'input' || activeTag === 'textarea') return;
      if (hasNewlyMountedFormStep()) {
        autoStepFillsForHref++;
        isFilling = true;
        try {
          await sleep(500);
          if (!isExtensionContextValid()) {
            clearInterval(watchTimer);
            return;
          }
          const fillResult = await runAutoFill(lastMatchedCtx);
          renderHud(lastMatchedCtx, fillResult);
        } catch (_) {
          // Swallow transient reload/context errors silently
        } finally {
          isFilling = false;
        }
      }
    }
  }, 1300);

  // Auto-run when tab matches a staged JobPulse application
  initOnPage(false).catch(() => {});
})();
