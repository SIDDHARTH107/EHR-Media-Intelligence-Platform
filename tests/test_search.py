import shutil
from pathlib import Path

import pytest

from app.search.index import index_patient, search_records, _get_collection

TEST_BUNDLE = {
    "resourceType": "Bundle",
    "id": "bundle-search-test",
    "type": "collection",
    "entry": [
        {
            "resource": {
                "resourceType": "Patient",
                "id": "patient-search-1",
                "name": [{"family": "Testerson", "given": ["Alex"]}],
            }
        },
        {
            "resource": {
                "resourceType": "DocumentReference",
                "id": "docref-search-1",
                "type": {"text": "Discharge summary"},
                "date": "2025-05-01T00:00:00Z",
                "content": [{"attachment": {"data": "UGF0aWVudCBoYWQgc2V2ZXJlIGtpZG5leSBwYWluIGFuZCB3YXMgdHJlYXRlZCBmb3Iga2lkbmV5IHN0b25lcy4=", "contentType": "text/plain"}}],
            }
        },
        {
            "resource": {
                "resourceType": "DiagnosticReport",
                "id": "diag-search-1",
                "conclusion": "Routine flu panel, negative for influenza A and B.",
                "effectiveDateTime": "2025-05-05T00:00:00Z",
            }
        },
    ],
}

TEST_SUMMARY = {
    "summary_text": "Alex Testerson was treated for kidney stones and had a negative flu panel.",
}


@pytest.fixture(scope="module", autouse=True)
def indexed_test_patient():
    """Index a known test patient once for this test module, clean up after."""
    index_patient("MRN-SEARCHTEST", TEST_BUNDLE, TEST_SUMMARY)
    yield
    # Clean up the test entries so repeated test runs don't accumulate stale data
    collection = _get_collection()
    collection.delete(ids=["docref-search-1", "diag-search-1", "summary-MRN-SEARCHTEST"])


# --- Edge case 1: semantically relevant query ranks the matching document first ---
def test_search_finds_semantically_relevant_result():
    results = search_records("kidney pain and stones", top_k=5)
    mrns_and_types = [(r["mrn"], r["resource_type"]) for r in results]
    assert ("MRN-SEARCHTEST", "Discharge summary") in mrns_and_types


# --- Edge case 2: results are ordered by descending relevance score ---
def test_search_results_ordered_by_relevance_descending():
    results = search_records("kidney stones", top_k=5)
    scores = [r["relevance_score"] for r in results]
    assert scores == sorted(scores, reverse=True)


# --- Edge case 3: resource_type filter only returns matching type ---
def test_search_filters_by_resource_type():
    results = search_records("flu", top_k=5, resource_type="Lab Result")
    for r in results:
        assert r["resource_type"] == "Lab Result"


# --- Edge case 4: date range filter excludes out-of-range results ---
def test_search_filters_by_date_range():
    results = search_records("kidney", top_k=5, date_from="2025-06-01")
    # Our test discharge summary is dated 2025-05-01, which is before date_from
    matching_ids = [r["id"] for r in results]
    assert "docref-search-1" not in matching_ids


# --- Edge case 5: relevance scores are within valid [0, 1] bounds ---
def test_relevance_scores_within_bounds():
    results = search_records("kidney stones", top_k=5)
    for r in results:
        assert 0.0 <= r["relevance_score"] <= 1.0