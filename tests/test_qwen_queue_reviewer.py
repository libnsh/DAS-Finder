from assessment.models import AssessmentQueueRecord
from llm.queue_reviewer import eligible_indices, qwen_queue_summary


def record(status, text, *, used=False, error=None, recommendation=None, confidence=None):
    return AssessmentQueueRecord(
        corpus_id="test",
        openalex_id="WTEST",
        doi="10.0000/test",
        das_status=status,
        das_text=text,
        llm_used=used,
        llm_error=error,
        llm_recommended_status=recommendation,
        llm_confidence=confidence,
        final_decision_method=(
            "deterministic_plus_llm_review" if used and not error else "deterministic"
        ),
    )


def test_eligible_routing_and_resume():
    queue = [
        record("POSSIBLE_STATEMENT", "Candidate text"),
        record("UNDETERMINED", "Candidate text"),
        record("UNDETERMINED", None),
        record("FULL_STATEMENT_FOUND", "Full statement"),
        record(
            "POSSIBLE_STATEMENT",
            "Reviewed",
            used=True,
            recommendation="FULL_STATEMENT_FOUND",
            confidence="HIGH",
        ),
        record("POSSIBLE_STATEMENT", "Errored", used=True, error="timeout"),
    ]
    assert eligible_indices(queue) == [0, 1]
    assert eligible_indices(queue, retry_errors=True) == [0, 1, 5]
    assert eligible_indices(queue, force_all=True) == [0, 1, 4, 5]


def test_summary():
    queue = [
        record("POSSIBLE_STATEMENT", "Candidate text"),
        record(
            "POSSIBLE_STATEMENT",
            "Reviewed",
            used=True,
            recommendation="FULL_STATEMENT_FOUND",
            confidence="HIGH",
        ),
        record("POSSIBLE_STATEMENT", "Errored", used=True, error="timeout"),
        record("NO_STATEMENT_FOUND", None),
    ]
    summary = qwen_queue_summary(queue)
    assert summary == {
        "total": 4,
        "eligible": 3,
        "successful": 1,
        "errors": 1,
        "unreviewed_eligible": 1,
    }
