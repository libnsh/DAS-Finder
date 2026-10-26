"""Queue persistence regression for Cambridge preregistration evidence."""
from pathlib import Path

from assessment.models import AssessmentQueueRecord
from corpus.assessment_queue import load_queue, save_queue


def test_cambridge_preregistration_queue_roundtrip(tmp_path: Path):
    path = tmp_path / "cambridge_preregistration_queue.csv"

    record = AssessmentQueueRecord(
        corpus_id="bespoke:lubs_2025:7",
        openalex_id="W4406251971",
        doi="10.1017/jdm.2024.40",
        title=(
            "Surprisingly robust violations of stochastic dominance despite "
            "splitting training: A quasi-adversarial collaboration"
        ),
        preregistration_detected=True,
        preregistration_text=(
            "Both the sample size and experimental design were preregistered, "
            "and the preregistration details can be accessed at "
            "https://aspredicted.org/r272a.pdf."
        ),
        preregistration_links="https://aspredicted.org/r272a.pdf",
        preregistration_platform="ASPREDICTED",
        preregistration_method="explicit_preregistration_proposition_1",
    )

    save_queue([record], path)
    loaded = load_queue(path)

    assert len(loaded) == 1
    restored = loaded[0]
    assert restored.doi == "10.1017/jdm.2024.40"
    assert restored.preregistration_detected is True
    assert restored.preregistration_platform == "ASPREDICTED"
    assert restored.preregistration_links == "https://aspredicted.org/r272a.pdf"
    assert "were preregistered" in restored.preregistration_text
    assert restored.preregistration_method == "explicit_preregistration_proposition_1"


def test_legacy_queue_without_preregistration_columns_loads_as_unknown(tmp_path: Path):
    """Old queues must remain loadable and mean 'not evaluated', not False."""
    path = tmp_path / "legacy_queue.csv"

    # Build a current queue, then deliberately remove preregistration columns to
    # simulate a CSV written before this feature existed.
    record = AssessmentQueueRecord(
        corpus_id="legacy:test",
        openalex_id="WLEGACY",
        doi="10.0000/legacy",
    )
    save_queue([record], path)

    import csv

    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
        fieldnames = [
            field
            for field in rows[0].keys()
            if not field.startswith("preregistration_")
        ]

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow({field: rows[0][field] for field in fieldnames})

    restored = load_queue(path)[0]
    assert restored.preregistration_detected is None
    assert restored.preregistration_text is None
    assert restored.preregistration_links is None
    assert restored.preregistration_platform is None
    assert restored.preregistration_method is None
