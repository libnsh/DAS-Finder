"""Confirmed registration false-negative regressions: DOI 10.1111/dme.15506."""
from preregistration import (
    RegistrationReasonCode,
    RegistrationStatus,
    RegistrationTiming,
    RegistrationType,
    detect_protocol_registration,
)


def test_dme_15506_registration_before_recruitment():
    text = (
        "The trial was approved by the Ethics Committee of Capital Region "
        "(H-23035125) and registered at ClinicalTrials.gov (NCT06152588) "
        "before initiating the recruitment."
    )

    result = detect_protocol_registration(text)

    assert result.status == RegistrationStatus.REGISTERED
    assert result.registration_found is True
    assert result.registration_type == RegistrationType.CLINICAL_TRIAL
    assert result.registration_timing == RegistrationTiming.PROSPECTIVE
    assert result.preregistration_explicit is False
    assert result.registry == "ClinicalTrials.gov"
    assert result.registration_identifier == "NCT06152588"
    assert result.reason_code == RegistrationReasonCode.PROSPECTIVE_REGISTRATION_PROPOSITION


def test_dme_15506_fragmented_pdf_registration_before_recruitment():
    """Regression for the actual Wiley PDF extraction representation."""
    text = (
        "The trial was approved by the Ethics Committee of Capital Region "
        "(H- 23035125) and registered at Clini calTr ials. gov "
        "(NCT06152588) before initiating the re - cruitment. "
        "The trial will be conducted following the Declaration of Helsinki."
    )

    result = detect_protocol_registration(text)

    assert result.status == RegistrationStatus.REGISTERED
    assert result.registration_found is True
    assert result.registration_type == RegistrationType.CLINICAL_TRIAL
    assert result.registration_timing == RegistrationTiming.PROSPECTIVE
    assert result.preregistration_explicit is False
    assert result.registry == "ClinicalTrials.gov"
    assert result.registration_identifier == "NCT06152588"
    assert result.reason_code == RegistrationReasonCode.PROSPECTIVE_REGISTRATION_PROPOSITION
