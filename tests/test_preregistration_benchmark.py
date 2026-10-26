"""20-case high-precision benchmark for preregistration.py."""
from __future__ import annotations

import pytest

from preregistration import detect_preregistration


CASES = [
    # A. Explicit preregistration positives
    pytest.param(
        "The sample size and experimental design were preregistered, and the "
        "preregistration details can be accessed at https://aspredicted.org/r272a.pdf. "
        "All materials used in the study are available on GitHub.",
        True, "ASPREDICTED", "https://aspredicted.org/r272a.pdf",
        id="01-cambridge-aspredicted-positive",
    ),
    pytest.param(
        "The study was preregistered on OSF at https://osf.io/abc12.",
        True, "OSF", "https://osf.io/abc12",
        id="02-osf-explicit-positive",
    ),
    pytest.param(
        "We preregistered our hypotheses and analysis plan before data collection.",
        True, None, None,
        id="03-we-preregistered-positive",
    ),
    pytest.param(
        "The preregistration is available on AsPredicted.",
        True, "ASPREDICTED", None,
        id="04-prereg-available-positive",
    ),

    # B. Wording variation positives
    pytest.param(
        "Our hypotheses were pre-registered before recruitment began.",
        True, None, None,
        id="05-pre-registered-hypotheses-positive",
    ),
    pytest.param(
        "The preregistration protocol can be accessed at https://osf.io/pqr45.",
        True, "OSF", "https://osf.io/pqr45",
        id="06-prereg-protocol-positive",
    ),
    pytest.param(
        "This experiment was registered on AsPredicted prior to data collection.",
        True, "ASPREDICTED", None,
        id="07-registered-aspredicted-positive",
    ),
    pytest.param(
        "The study design and planned analyses have been preregistered.",
        True, None, None,
        id="08-have-been-preregistered-positive",
    ),

    # C. Repository-link false-positive traps
    pytest.param(
        "Data and code are available on OSF at https://osf.io/7pbuz.",
        False, None, None,
        id="09-osf-data-link-negative",
    ),
    pytest.param(
        "Materials are available from the Open Science Framework at https://osf.io/materials.",
        False, None, None,
        id="10-osf-materials-negative",
    ),
    pytest.param(
        "Analysis scripts are archived on GitHub at https://github.com/example/project.",
        False, None, None,
        id="11-github-code-negative",
    ),
    pytest.param(
        "The replication package is available from Zenodo at https://doi.org/10.5281/zenodo.1234567.",
        False, None, None,
        id="12-zenodo-replication-negative",
    ),

    # D. Conceptual-discussion false positives
    pytest.param(
        "Preregistration can improve research transparency.",
        False, None, None,
        id="13-conceptual-transparency-negative",
    ),
    pytest.param(
        "Previous research has examined whether preregistration reduces publication bias.",
        False, None, None,
        id="14-prior-research-negative",
    ),
    pytest.param(
        "Researchers have increasingly adopted preregistration in psychology.",
        False, None, None,
        id="15-field-trend-negative",
    ),
    pytest.param(
        "Participants were asked whether they were familiar with preregistration.",
        False, None, None,
        id="16-participant-question-negative",
    ),

    # E. Registration ambiguity / article-attribution boundaries
    # We provisionally treat explicit prospective study registry claims as a
    # broader registration positive. If DAS Finder later separates trial
    # registration from preregistration, these two fixtures should move to the
    # registration detector instead of being silently relabelled.
    pytest.param(
        "The trial was registered with ClinicalTrials.gov under NCT01234567.",
        True, "CLINICALTRIALS_GOV", None,
        id="17-clinicaltrials-registration-positive",
    ),
    pytest.param(
        "The study was registered prospectively with ISRCTN under ISRCTN12345678.",
        True, "ISRCTN", None,
        id="18-isrctn-registration-positive",
    ),
    pytest.param(
        "Smith et al. preregistered their earlier experiment on OSF.",
        False, None, None,
        id="19-third-party-preregistration-negative",
    ),
    pytest.param(
        "We followed the preregistered protocol described by Smith et al. (2023).",
        False, None, None,
        id="20-prior-protocol-negative",
    ),
]


@pytest.mark.parametrize(
    "text, expected_detected, expected_platform, expected_link",
    CASES,
)
def test_preregistration_benchmark(
    text,
    expected_detected,
    expected_platform,
    expected_link,
):
    result = detect_preregistration(text)

    assert result.detected is expected_detected

    if not expected_detected:
        # A negative must not leak repository/platform evidence as though the
        # current article had made a preregistration claim.
        assert result.text is None
        assert result.links == ()
        assert result.platform is None
        assert result.method is None
        return

    assert result.text
    assert result.method
    assert result.platform == expected_platform
    if expected_link is not None:
        assert expected_link in result.links


@pytest.mark.parametrize(
    "text",
    [case.values[0] for case in CASES[8:16]],
)
def test_high_precision_false_positive_guard(text):
    """Groups C+D are the key acceptance criterion: zero false positives."""
    assert detect_preregistration(text).detected is False
