import json
from unittest.mock import MagicMock, patch

from app.ai.summarize import generate_summary_for_bundle, _extract_text_from_bundle, _get_patient_name
from app.ai.cache import compute_record_hash, get_cached_summary


SAMPLE_BUNDLE = {
    "resourceType": "Bundle",
    "id": "bundle-test-1",
    "type": "collection",
    "entry": [
        {
            "resource": {
                "resourceType": "Patient",
                "id": "patient-1",
                "name": [{"family": "Gonzalez", "given": ["Maria"]}],
                "gender": "female",
            }
        },
        {
            "resource": {
                "resourceType": "DiagnosticReport",
                "id": "diag-1",
                "conclusion": "WBC 11.2 (high), Hgb 13.1, Platelets 250.",
                "effectiveDateTime": "2025-01-20T00:00:00Z",
            }
        },
    ],
}


def _fake_groq_response(payload: dict) -> MagicMock:
    mock_message = MagicMock()
    mock_message.content = json.dumps(payload)
    mock_choice = MagicMock()
    mock_choice.message = mock_message
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    return mock_response


# --- Edge case 1: text extraction pulls readable content from bundle ---
def test_extract_text_from_bundle_includes_lab_conclusion():
    text = _extract_text_from_bundle(SAMPLE_BUNDLE)
    assert "WBC 11.2" in text


# --- Edge case 2: patient name extraction works ---
def test_get_patient_name_from_bundle():
    name = _get_patient_name(SAMPLE_BUNDLE)
    assert name == "Maria Gonzalez"


# --- Edge case 3: empty bundle (no documents) skips API call entirely ---
def test_generate_summary_empty_bundle_skips_api_call():
    empty_bundle = {
        "resourceType": "Bundle",
        "entry": [{"resource": {"resourceType": "Patient", "id": "p1",
                                  "name": [{"family": "Doe", "given": ["John"]}]}}],
    }
    with patch("app.ai.summarize._get_client") as mock_get_client:
        summary = generate_summary_for_bundle("MRN-EMPTY-TEST", empty_bundle)
        mock_get_client.assert_not_called()
        assert summary["chief_concern"] == "No clinical documents available."
        assert "disclaimer" in summary


# --- Edge case 4: successful generation includes disclaimer and gets cached ---
@patch("app.ai.summarize._get_client")
def test_generate_summary_success_adds_disclaimer_and_caches(mock_get_client):
    fake_payload = {
        "chief_concern": "Elevated white blood cell count.",
        "key_diagnoses": ["Leukocytosis"],
        "recent_media_records": ["Lab result 2025-01-20"],
        "flagged_anomalies": ["WBC 11.2 (high)"],
        "summary_text": "Patient shows elevated WBC suggestive of possible infection.",
    }
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = _fake_groq_response(fake_payload)
    mock_get_client.return_value = mock_client

    summary = generate_summary_for_bundle("MRN-CACHE-TEST", SAMPLE_BUNDLE)

    assert summary["chief_concern"] == "Elevated white blood cell count."
    assert "disclaimer" in summary
    assert "AI-generated" in summary["disclaimer"]

    # Second call with same bundle should hit cache, not call the API again
    mock_client.chat.completions.create.reset_mock()
    summary2 = generate_summary_for_bundle("MRN-CACHE-TEST", SAMPLE_BUNDLE)
    mock_client.chat.completions.create.assert_not_called()
    assert summary2["chief_concern"] == summary["chief_concern"]


# --- Edge case 5: cache key differs for different bundle content ---
def test_cache_key_differs_for_different_bundle_content():
    hash1 = compute_record_hash(SAMPLE_BUNDLE)
    modified_bundle = json.loads(json.dumps(SAMPLE_BUNDLE))
    modified_bundle["entry"][1]["resource"]["conclusion"] = "Different content"
    hash2 = compute_record_hash(modified_bundle)
    assert hash1 != hash2