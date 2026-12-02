import asyncio
import logging
import random
import re
import time
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse
from bs4 import BeautifulSoup
from ..job_extractor import get_stealth_headers

logger = logging.getLogger(__name__)

# Use realistic browser header profile instead of bot-identifying User-Agent
HEADERS = get_stealth_headers()

# Per-domain rate-limiter state, polite backoff cooldowns & ETag delta cache
_DOMAIN_LOCKS: Dict[str, asyncio.Lock] = {}
_DOMAIN_LAST_HIT: Dict[str, float] = {}
_BOARD_ETAG_CACHE: Dict[str, Dict[str, Any]] = {}
_LINKEDIN_DELTA_CACHE: Dict[str, Dict[str, Any]] = {}
_BOARD_COOLDOWN_UNTIL: Dict[str, float] = {}
_BOARD_RESULT_CACHE: Dict[str, Dict[str, Any]] = {}
_BOARD_CACHE_TTL = 300.0


def _is_board_cooling_down(board: str) -> bool:
    return time.monotonic() < _BOARD_COOLDOWN_UNTIL.get(board, 0.0)


def _trigger_board_cooldown(board: str, seconds: float = 120.0) -> None:
    _BOARD_COOLDOWN_UNTIL[board] = time.monotonic() + seconds
    logger.warning(f"Polite backoff triggered for {board} ({int(seconds)}s cooldown to avoid anti-bot limits).")


def _unwrap_direct_job_url(direct_url: Optional[str], fallback_url: str) -> str:
    """
    Prefer JobSpy's `job_url_direct` (employer ATS link) over aggregator wrapper URLs
    when clean, unwrapping common redirect wrappers (e.g. Recruitics `rx_url=`).
    """
    raw = str(direct_url or "").strip()
    if not raw or raw.lower() in ("nan", "none", "null") or not raw.startswith(("http://", "https://")):
        return fallback_url
    try:
        parsed = urlparse(raw)
        qs = parse_qs(parsed.query)
        for param in ("rx_url", "redirect_url", "dest", "target"):
            if param in qs and qs[param]:
                cand = unquote(qs[param][0]).strip()
                if cand.startswith(("http://", "https://")):
                    raw = cand
                    break
        # Strip noisy tracking query params from direct employer URLs while keeping ATS params like gh_jid
        p2 = urlparse(raw)
        if p2.scheme in ("http", "https") and p2.netloc:
            return raw
    except Exception:
        pass
    return fallback_url


async def _domain_jitter_wait(domain: str, min_delay: float = 0.25, max_delay: float = 0.85) -> None:
    """
    Spaces outbound requests to the same domain with randomized Poisson-like jitter
    so traffic never exhibits mechanical fixed-interval cadence.
    """
    lock = _DOMAIN_LOCKS.setdefault(domain, asyncio.Lock())
    async with lock:
        now = time.monotonic()
        last = _DOMAIN_LAST_HIT.get(domain, 0.0)
        target_gap = random.uniform(min_delay, max_delay)
        wait_for = (last + target_gap) - now
        if wait_for > 0:
            await asyncio.sleep(wait_for)
        _DOMAIN_LAST_HIT[domain] = time.monotonic()


def clean_html(raw_html: str) -> str:
    """Helper to convert HTML strings to clean readable text, resolving mojibake and stripping third-party bot watermarks."""
    if not raw_html:
        return ""

    # Attempt to heal double-encoded UTF-8 mojibake (e.g. 'Â ' for non-breaking space, 'â\x80\x94' for em-dash, 'ð' for emoji)
    if any(k in raw_html for k in ("Â", "â\x80", "â\x81", "ð")):
        try:
            raw_html = raw_html.encode("latin1", errors="ignore").decode("utf-8", errors="ignore")
        except Exception:
            pass

    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator=" ")

    # Strip RemoteOK synthetic tracking watermarks & canary sentences
    canary_patterns = [
        r"Please mention the word \*\*[^*]+\*\* and tag [a-zA-Z0-9+/=]+ when applying to show you read the job post completely[^\n\r.]*(\.|\b)?",
        r"\(#[a-zA-Z0-9+/=]+\)\.?",
        r"This is a beta feature to avoid spam applicants\.[^.]*\.?",
        r"Companies can search these words to find applicants that read this and see they['\’]?re human\.[^.]*\.?",
    ]
    for cp in canary_patterns:
        text = re.sub(cp, "", text, flags=re.IGNORECASE)

    # Clean non-breaking spaces and artifact Â characters
    text = text.replace("\xa0", " ").replace("Â ", " ").replace("Â", "")
    return " ".join(text.split())
