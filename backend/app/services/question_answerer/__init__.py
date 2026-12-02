"""
Intelligent Application Question Answering & Document Export Engine for JobPulse Autopilot.

Re-exports all public and internal helper symbols so existing imports
(`from app.services.question_answerer import ...`) continue working unchanged.
"""
from .packet_exporter import (
    BASE_DIR,
    PACKETS_DIR,
    _clean_markdown_to_plain,
    export_application_files,
    render_text_to_minimal_pdf,
)
from .profile_helpers import (
    QuestionContext,
    _ROLE_TITLE_WORDS,
    _US_ABBR_TO_FULL,
    _US_STATE_FULL_TO_ABBR,
    _extract_current_company,
    _match_option,
    _parse_profile_location_parts,
)
from .engine import answer_single_question
from .tailored_qa import (
    _NEVER_FABRICATE_PATTERNS,
    _STOPWORDS,
    _UNHELD_CREDENTIAL_PATTERNS,
    _extract_resume_evidence,
    _tokenize_meaningful,
    extract_custom_questions_from_description,
    generate_answers_for_unanswered_fields,
    generate_comprehensive_qa_bundle,
    generate_tailored_answer_for_question,
)
