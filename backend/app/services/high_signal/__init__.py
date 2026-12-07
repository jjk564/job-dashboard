"""Isolated High-Signal Traction Engine services."""
from .tier_freshness import (
    classify_target_tier,
    evaluate_freshness,
    compute_high_signal_score,
)
from .swe_framer import (
    STARTER_BUILDS,
    rank_projects_for_job,
    generate_swe_framed_resume,
    generate_proof_cover_letter,
    generate_outreach_draft,
)
from .copilot import (
    get_or_create_high_signal_config,
    get_pacing_status,
    build_target_from_raw,
    run_quality_first_copilot,
    compute_signal_analytics,
)

__all__ = [
    "classify_target_tier",
    "evaluate_freshness",
    "compute_high_signal_score",
    "STARTER_BUILDS",
    "rank_projects_for_job",
    "generate_swe_framed_resume",
    "generate_proof_cover_letter",
    "generate_outreach_draft",
    "get_or_create_high_signal_config",
    "get_pacing_status",
    "build_target_from_raw",
    "run_quality_first_copilot",
    "compute_signal_analytics",
]
