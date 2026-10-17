"""Smoke test for the optional local Qwen DAS reviewer."""
import os

from llm.qwen_client import (
    configured_model,
    installed_models,
    qwen_available,
    review_das_candidate,
)


def main() -> None:
    model = configured_model()

    print("Ollama available:", qwen_available())
    print("Configured model:", model or "NONE")
    print("Installed models:", installed_models())

    if not model:
        raise SystemExit(
            "Set QWEN_MODEL to the exact model name shown by ollama list."
        )

    passage = (
        "Data availability. The data and analysis code supporting "
        "this study are available at https://osf.io/example."
    )

    review = review_das_candidate(
        doi="10.0000/qwen-smoke-test",
        candidate_heading="Data availability",
        candidate_text=passage,
        deterministic_status="POSSIBLE_STATEMENT",
    )

    print("Structured review:")
    print(review.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
