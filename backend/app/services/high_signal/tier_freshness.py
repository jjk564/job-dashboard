"""
Target Tier Classifier & Posting Freshness Scoring Engine for High-Signal Mode.

Shifts focus from spraying broad/stale listings to targeting:
  - tier_1_swe:    Core Software Engineering, Backend, Data/Pipeline, Automation, API roles.
  - tier_2_hybrid: Hybrid Technical / Solutions / Systems / Hardware-Software / Technical Support
                   Engineering roles where Python, SQL, APIs, and troubleshooting background shine.
  - tier_3_broad:  Generic, senior-executive, or poorly aligned listings.
"""
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple


TIER_1_SWE_RE = re.compile(
    r"\b(?:"
    r"software\s+engineer|software\s+developer|swe|sde|"
    r"backend\s+engineer|back[\s-]?end\s+(?:engineer|developer)|"
    r"full[\s-]?stack\s+(?:engineer|developer)|"
    r"python\s+(?:engineer|developer)|"
    r"api\s+(?:engineer|developer)|"
    r"data\s+engineer|analytics\s+engineer|pipeline\s+engineer|"
    r"data\s+analyst|business\s+intelligence(?:\s+analyst)?|bi\s+analyst|reporting\s+analyst|analytics\s+analyst|"
    r"automation\s+engineer|test\s+automation\s+engineer|qa\s+automation\s+engineer|sdet|"
    r"platform\s+engineer|application\s+developer|systems\s+software\s+engineer"
    r")\b",
    re.IGNORECASE,
)

TIER_2_HYBRID_RE = re.compile(
    r"\b(?:"
    r"solutions?\s+engineer|implementation\s+engineer|integration\s+engineer|"
    r"technical\s+support\s+engineer|support\s+engineer|customer\s+engineer|"
    r"forward\s+deployed\s+engineer|field\s+(?:systems?\s+)?engineer|"
    r"systems?\s+engineer|devops\s+engineer|site\s+reliability\s+engineer|sre|"
    r"hardware[\s/-]+software|embedded\s+test|manufacturing\s+test\s+engineer|"
    r"it\s+automation|internal\s+tools\s+engineer|developer\s+support\s+engineer|"
    r"technical\s+solutions|cloud\s+support\s+engineer|operations\s+engineer|"
    r"it(?:\s+operations|\s+support)?\s+analyst|operations\s+analyst|systems?\s+analyst|"
    r"technical\s+operations\s+analyst|service\s*desk(?:\s+analyst)?|noc\s+analyst|"
    r"tier\s*(?:ii|2)\s+(?:it|support|operations|technical|service\s*desk|help\s*desk)"
    r")\b",
    re.IGNORECASE,
)

EXCLUDED_SENIORITY_RE = re.compile(
    r"\b(?:principal|staff|distinguished|fellow|director|vp|vice\s+president|chief|head\s+of|c[teio]o)\b",
    re.IGNORECASE,
)

REPOST_SIGNAL_RE = re.compile(
    r"\b(?:reposted|re-posted|evergreen\s+requisition|continuous\s+pipeline|talent\s+pool|future\s+openings?)\b",
    re.IGNORECASE,
)

RELATIVE_AGE_RE = re.compile(
    r"\b(\d+)\s*(hour|hr|day|week|wk|month|mo)s?\s+ago\b",
    re.IGNORECASE,
)


def classify_target_tier(title: str, description: str = "") -> str:
    """Classifies a role into tier_1_swe, tier_2_hybrid, or tier_3_broad."""
    t = (title or "").strip()
    if not t:
        return "tier_3_broad"

    # Penalize executive/staff+ titles that don't fit entry/mid SWE targeting
    if EXCLUDED_SENIORITY_RE.search(t):
        return "tier_3_broad"

    if TIER_1_SWE_RE.search(t):
        return "tier_1_swe"

    if TIER_2_HYBRID_RE.search(t):
        return "tier_2_hybrid"

    # Secondary check: hybrid technical title with strong Python/SQL/API signals in description
    desc = description or ""
    if re.search(r"\b(?:engineer|developer|technical|automation|systems?)\b", t, re.IGNORECASE):
        tech_hits = sum(
            1
            for kw in (r"\bpython\b", r"\bsql\b", r"\bapi\b", r"\brest\b", r"\bgit\b", r"\bautomation\b")
            if re.search(kw, desc, re.IGNORECASE)
        )
        if tech_hits >= 3:
            return "tier_2_hybrid"

    return "tier_3_broad"


def _parse_posted_at(raw_val: Any) -> Optional[datetime]:
    """Parses ISO dates, unix timestamps, or relative age strings into naive UTC datetime."""
    if raw_val is None:
        return None
    now = datetime.utcnow()

    if isinstance(raw_val, datetime):
        if raw_val.tzinfo is not None:
            return raw_val.astimezone(timezone.utc).replace(tzinfo=None)
        return raw_val

    if isinstance(raw_val, (int, float)):
        try:
            ts = float(raw_val)
            if ts > 1e12:  # milliseconds
                ts /= 1000.0
            if ts > 1e8:
                return datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
        except Exception:
            return None

    if isinstance(raw_val, str):
        text = raw_val.strip()
        if not text:
            return None
        if text.lower() in ("today", "just now", "just posted", "new"):
            return now
        if text.lower() == "yesterday":
            return now - timedelta(days=1)

        rel = RELATIVE_AGE_RE.search(text)
        if rel:
            qty = int(rel.group(1))
            unit = rel.group(2).lower()
            if unit.startswith("h"):
                return now - timedelta(hours=qty)
            if unit.startswith("d"):
                return now - timedelta(days=qty)
            if unit.startswith("w"):
                return now - timedelta(days=qty * 7)
            if unit.startswith("m"):
                return now - timedelta(days=qty * 30)

        # ISO-8601 / common date formats
        iso_candidate = text.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(iso_candidate)
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt
        except Exception:
            pass

        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%b %d, %Y", "%B %d, %Y"):
            try:
                return datetime.strptime(text[:20], fmt)
            except Exception:
                continue

    return None


def evaluate_freshness(job_dict: Dict[str, Any]) -> Tuple[Optional[datetime], Optional[int], bool, int]:
    """
    Evaluates listing freshness and repost risk.
    Returns: (posted_at_utc, age_days, is_repost_suspect, freshness_score)
    """
    now = datetime.utcnow()
    raw_date = (
        job_dict.get("posted_at")
        or job_dict.get("date_posted")
        or job_dict.get("published_at")
        or job_dict.get("created_at")
        or job_dict.get("date")
    )
    posted_at = _parse_posted_at(raw_date)
    age_days: Optional[int] = None
    if posted_at is not None:
        delta = now - posted_at
        age_days = max(0, int(delta.total_seconds() // 86400))

    combined_text = f"{job_dict.get('title', '')} {job_dict.get('description', '')} {raw_date or ''}"
    is_repost = bool(REPOST_SIGNAL_RE.search(combined_text))
    if age_days is not None and age_days > 21:
        is_repost = True

    if age_days is None:
        score = 60
    elif age_days <= 2:
        score = 100
    elif age_days <= 5:
        score = 90
    elif age_days <= 7:
        score = 80
    elif age_days <= 14:
        score = 55
    else:
        score = 25

    if is_repost:
        score = max(10, score - 25)

    return posted_at, age_days, is_repost, score


def compute_high_signal_score(
    fit_score: int,
    target_tier: str,
    freshness_score: int,
    is_repost_suspect: bool,
    matched_project_count: int = 0,
) -> int:
    """
    Composite High-Signal Score (0-100):
      - 45% Skill/ATS Fit Score
      - 25% Target Tier Alignment (Tier 1 = 100, Tier 2 = 90, Tier 3 = 35)
      - 20% Freshness Score
      - 10% Airtight Build Proof Alignment (0 projects = 40, 1 = 80, 2+ = 100)
      - Repost penalty (-15)
    """
    tier_points = {
        "tier_1_swe": 100,
        "tier_2_hybrid": 90,
        "tier_3_broad": 35,
    }.get(target_tier, 40)

    project_points = 100 if matched_project_count >= 2 else (80 if matched_project_count == 1 else 40)

    raw = (
        (max(0, min(100, fit_score)) * 0.45)
        + (tier_points * 0.25)
        + (max(0, min(100, freshness_score)) * 0.20)
        + (project_points * 0.10)
    )
    if is_repost_suspect:
        raw -= 15.0

    return max(0, min(100, int(round(raw))))
