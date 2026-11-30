function sendBg(msg) {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(msg, (resp) => {
      if (chrome.runtime.lastError) {
        resolve({ ok: false, error: chrome.runtime.lastError.message });
      } else {
        resolve(resp || { ok: false, error: 'No response' });
      }
    });
  });
}

document.addEventListener('DOMContentLoaded', async () => {
  const statusEl = document.getElementById('status');
  const activeJobEl = document.getElementById('activeJob');
  const fillBtn = document.getElementById('fillBtn');
  const openDashBtn = document.getElementById('openDashBtn');

  openDashBtn.addEventListener('click', () => {
    chrome.tabs.create({ url: 'http://localhost:5173' });
  });

  const health = await sendBg({ type: 'HEALTH' });
  if (health && health.ok) {
    statusEl.textContent = '✓ Connected to JobPulse (127.0.0.1:8000)';
    statusEl.style.borderColor = '#10b981';
    statusEl.style.color = '#6ee7b7';
    fillBtn.disabled = false;

    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const ctxResp = await sendBg({ type: 'GET_ACTIVE_AUTOFILL', url: tab?.url || '', force: true });
    if (ctxResp.ok && ctxResp.data?.job) {
      const j = ctxResp.data.job;
      activeJobEl.style.display = 'block';
      activeJobEl.textContent = `Active Job: ${j.company || 'Company'} — ${j.title || 'Role'}`;
    }
  } else {
    statusEl.textContent = '✕ JobPulse backend offline. Start JobPulse first (start.bat).';
    statusEl.style.borderColor = '#ef4444';
    statusEl.style.color = '#fca5a5';
  }

  fillBtn.addEventListener('click', async () => {
    fillBtn.disabled = true;
    fillBtn.textContent = 'Scanning & filling page...';
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id) {
      fillBtn.textContent = 'No active tab';
      fillBtn.disabled = false;
      return;
    }

    if (tab.url && (tab.url.startsWith('chrome://') || tab.url.startsWith('edge://') || tab.url.startsWith('about:'))) {
      statusEl.textContent = 'Open a job listing tab first (cannot run on browser system pages).';
      statusEl.style.borderColor = '#f59e0b';
      statusEl.style.color = '#fcd34d';
      fillBtn.textContent = 'Auto-Fill Current Tab';
      fillBtn.disabled = false;
      return;
    }

    try {
      // Inject content.js across all frames (so embedded Greenhouse/Lever/Ashby iframes like Databricks work!)
      // content.js immediately exits on CAPTCHA/ad/blank frames and is idempotent if already loaded.
      await chrome.scripting.executeScript({
        target: { tabId: tab.id, allFrames: true },
        files: ['content.js'],
      });
      await new Promise((r) => setTimeout(r, 200));

      const frameResults = await chrome.scripting.executeScript({
        target: { tabId: tab.id, allFrames: true },
        func: () => (typeof window.__jobPulseTriggerAutofill === 'function' ? window.__jobPulseTriggerAutofill() : null),
      });

      const valid = (frameResults || []).map((fr) => fr?.result).filter((r) => r && r.ok);
      let filled = valid.reduce((sum, r) => sum + (r.filledCount || 0), 0);
      let manual = valid.reduce((sum, r) => sum + (r.manualCount || 0), 0);
      let totalControls = valid.reduce((sum, r) => sum + (r.totalControls || 0), 0);

      // If top-frame scripting didn't reach a cross-origin ATS iframe (e.g. Databricks wrapping job-boards.greenhouse.io),
      // trigger the manifest-injected content script inside the ATS iframe directly via tabs.sendMessage!
      if (filled === 0 && (totalControls === 0 || valid.some((r) => r.hasEmbeddedAtsIframe))) {
        const msgRes = await new Promise((resolve) => {
          chrome.tabs.sendMessage(tab.id, { type: 'TRIGGER_AUTOFILL' }, (resp) => {
            if (chrome.runtime.lastError) resolve(null);
            else resolve(resp || null);
          });
        });
        if (msgRes && msgRes.ok) {
          valid.push(msgRes);
          filled += msgRes.filledCount || 0;
          manual += msgRes.manualCount || 0;
          totalControls += msgRes.totalControls || 0;
        }
      }

      if (!valid.length) {
        const errItem = (frameResults || []).map((fr) => fr?.result).find((r) => r && r.error);
        statusEl.textContent = errItem?.error || 'Could not reach page (try refreshing this tab).';
        statusEl.style.borderColor = '#ef4444';
        statusEl.style.color = '#fca5a5';
        fillBtn.disabled = false;
        fillBtn.textContent = 'Auto-Fill Current Tab';
        return;
      }

      const isLandingPage = filled === 0 && totalControls === 0 && valid.some((r) => r.isLandingPage);

      if (isLandingPage) {
        statusEl.textContent = 'Job description page detected (no form inputs yet). Click Apply — JobPulse will auto-fill the form automatically!';
        statusEl.style.borderColor = '#f59e0b';
        statusEl.style.color = '#fde68a';
        fillBtn.textContent = 'Auto-Fill Current Tab';
        fillBtn.disabled = false;
      } else if (filled === 0 && totalControls === 0) {
        statusEl.textContent = 'No visible form inputs found yet. If the form is inside a login/CAPTCHA gate or another step, open the form and click Auto-Fill again.';
        statusEl.style.borderColor = '#f59e0b';
        statusEl.style.color = '#fde68a';
        fillBtn.textContent = 'Retry Auto-Fill';
        fillBtn.disabled = false;
      } else {
        statusEl.textContent = manual > 0
          ? `✓ Filled ${filled} field(s)! ${manual} box(es) in amber need manual review.`
          : `✓ Filled ${filled} field(s)! Check the bottom HUD bar.`;
        statusEl.style.borderColor = '#10b981';
        statusEl.style.color = '#6ee7b7';
        fillBtn.textContent = `✓ Filled ${filled} field(s)`;
        setTimeout(() => window.close(), 1400);
      }
    } catch (err) {
      statusEl.textContent = `Could not inject into tab: ${err?.message || err}`;
      statusEl.style.borderColor = '#ef4444';
      statusEl.style.color = '#fca5a5';
      fillBtn.disabled = false;
      fillBtn.textContent = 'Auto-Fill Current Tab';
    }
  });
});
