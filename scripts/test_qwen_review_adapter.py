"""Smoke tests for controlled Qwen review routing and audit behavior."""
from assessment.models import AssessmentQueueRecord
from llm.review_adapter import apply_qwen_review, route_for_qwen


def make_record(status: str, text: str | None) -> AssessmentQueueRecord:
    return AssessmentQueueRecord(
        corpus_id="test",
        openalex_id="WTEST",
        doi="10.0000/adapter-test",
        das_status=status,
        das_heading="Data availability",
        das_text=text,
    )


def main() -> None:
    conclusive = make_record("FULL_STATEMENT_FOUND", "Data are available.")
    assert not route_for_qwen(conclusive).eligible

    empty = make_record("UNDETERMINED", None)
    assert not route_for_qwen(empty).eligible

    eligible = make_record(
        "POSSIBLE_STATEMENT",
        "Data availability. The supporting data are available at "
        "https://osf.io/example.",
    )
    assert route_for_qwen(eligible).eligible

    original_status = eligible.das_status
    original_text = eligible.das_text
    reviewed = apply_qwen_review(eligible)

    assert reviewed.pre_llm_das_status == original_status
    assert reviewed.pre_llm_das_text == original_text
    assert reviewed.das_status == original_status
    assert reviewed.das_text == original_text
    assert reviewed.llm_used is True
    assert reviewed.llm_error is None
    assert reviewed.llm_recommended_status
    assert reviewed.llm_evidence
    assert reviewed.final_decision_method == "deterministic_plus_llm_review"

    print("Controlled Qwen adapter smoke test: PASS")
    print("Python status preserved:", reviewed.das_status)
    print("Qwen recommendation:", reviewed.llm_recommended_status)
    print("Qwen confidence:", reviewed.llm_confidence)


if __name__ == "__main__":
    main()
