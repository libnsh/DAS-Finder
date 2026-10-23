from statement_classifier import classify


def test_r017_collapsed_pdf_request_access():
    text = (
        "The data that support the findings of this study are "
        "availablefromthecorrespondingauthoruponreasonable request."
    )
    result = classify(text)
    assert result["available_on_request"] is True
    assert result["other_access"] is False
    assert result["openly_available"] is False
    assert result["not_publicly_available"] is False


def test_r018_clean_made_available_on_request():
    result = classify("Data will be made available on request.")
    assert result["available_on_request"] is True
    assert result["other_access"] is False
    assert result["openly_available"] is False
    assert result["not_publicly_available"] is False


def test_information_request_is_not_data_request_access():
    result = classify(
        "Further information can be obtained from the corresponding author "
        "upon reasonable request."
    )
    assert result["available_on_request"] is False


def test_existing_corresponding_author_data_wording_still_matches():
    result = classify(
        "The data are available from the corresponding author upon reasonable request."
    )
    assert result["available_on_request"] is True
    assert result["other_access"] is False
