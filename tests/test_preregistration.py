from preregistration import detect_preregistration


def test_cambridge_r021_preregistration_positive_control():
    text = (
        "Both the sample size and experimental design were preregistered, and the "
        "preregistration details can be accessed at https://aspredicted.org/r272a.pdf. "
        "All materials used in the study are available on GitHub."
    )
    result = detect_preregistration(text)
    assert result.detected is True
    assert result.platform == "ASPREDICTED"
    assert "https://aspredicted.org/r272a.pdf" in result.links
    assert "sample size and experimental design were preregistered" in result.text


def test_osf_url_alone_is_not_preregistration():
    result = detect_preregistration(
        "Data and code can be found at https://osf.io/7pbuz."
    )
    assert result.detected is False


def test_explicit_osf_registration():
    result = detect_preregistration(
        "The study was preregistered on OSF at https://osf.io/abc12."
    )
    assert result.detected is True
    assert result.platform == "OSF"
    assert result.links == ("https://osf.io/abc12",)


def test_discussion_of_preregistration_is_not_claim():
    result = detect_preregistration(
        "Preregistration can improve transparency and reduce researcher degrees of freedom."
    )
    assert result.detected is False
