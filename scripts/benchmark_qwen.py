"""Small synthetic benchmark for the optional Qwen DAS reviewer."""

from dataclasses import dataclass

from llm.qwen_client import review_das_candidate


@dataclass
class BenchmarkCase:
    name: str
    deterministic_status: str
    heading: str
    text: str
    expected_is_das: bool
    allowed_statuses: set[str]


CASES = [
    BenchmarkCase(
        name="clear_positive",
        deterministic_status="POSSIBLE_STATEMENT",
        heading="Data availability",
        text=(
            "Data availability. The data and analysis code supporting "
            "this study are available at https://osf.io/example."
        ),
        expected_is_das=True,
        allowed_statuses={"FULL_STATEMENT_FOUND"},
    ),

    BenchmarkCase(
        name="clear_negative",
        deterministic_status="POSSIBLE_STATEMENT",
        heading="Discussion",
        text=(
            "Open data sharing can improve transparency and reproducibility. "
            "Previous studies have recommended depositing research data "
            "in public repositories."
        ),
        expected_is_das=False,
        allowed_statuses={
            "NO_STATEMENT_FOUND",
            "UNDETERMINED",
        },
    ),

    BenchmarkCase(
        name="ambiguous",
        deterministic_status="POSSIBLE_STATEMENT",
        heading="Research data",
        text=(
            "Relevant data may be available from the authors, subject "
            "to appropriate restrictions."
        ),
        expected_is_das=True,
        allowed_statuses={"POSSIBLE_STATEMENT"},
    ),
]


def main():
    passed = 0

    for case in CASES:
        print()
        print("=" * 70)
        print(case.name)
        print("=" * 70)

        review = review_das_candidate(
            doi=f"10.0000/{case.name}",
            candidate_heading=case.heading,
            candidate_text=case.text,
            deterministic_status=case.deterministic_status,
        )

        print(review.model_dump_json(indent=2))

        errors = []

        if review.is_das != case.expected_is_das:
            errors.append(
                f"is_das={review.is_das}; "
                f"expected {case.expected_is_das}"
            )

        if review.recommended_status not in case.allowed_statuses:
            errors.append(
                f"status={review.recommended_status}; "
                f"allowed={sorted(case.allowed_statuses)}"
            )

        if review.is_das and not review.evidence_text:
            errors.append("positive decision returned no evidence")

        if (
            review.evidence_text
            and review.evidence_text not in case.text
        ):
            errors.append("evidence_text is not grounded in passage")

        if errors:
            print("RESULT: FAIL")
            for error in errors:
                print(" -", error)
        else:
            print("RESULT: PASS")
            passed += 1

    print()
    print("=" * 70)
    print(f"BENCHMARK: {passed}/{len(CASES)} passed")
    print("=" * 70)

    if passed != len(CASES):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
