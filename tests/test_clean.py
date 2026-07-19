import pytest
from datetime import date

from app.pipeline.clean import (
    normalize_mrn,
    normalize_gender,
    normalize_date,
    deduplicate,
    _clean_single,
)
from app.models.patient import GenderCode, DocumentType


# --- Edge case 1: conflicting/inconsistent MRN formats ---
def test_normalize_mrn_handles_various_formats():
    assert normalize_mrn("MRN-00123") == "MRN-00123"
    assert normalize_mrn("mrn00123") == "MRN-00123"
    assert normalize_mrn("mrn-123") == "MRN-00123"
    assert normalize_mrn("") == "MRN-UNKNOWN"
    assert normalize_mrn(None) == "MRN-UNKNOWN"


# --- Edge case 2: inconsistent gender codes ---
def test_normalize_gender_maps_variants_to_canonical():
    assert normalize_gender("M")[0] == GenderCode.MALE
    assert normalize_gender("Male")[0] == GenderCode.MALE
    assert normalize_gender("F")[0] == GenderCode.FEMALE
    assert normalize_gender("Female")[0] == GenderCode.FEMALE
    assert normalize_gender(None)[0] == GenderCode.UNKNOWN
    assert normalize_gender("nonbinary")[0] == GenderCode.UNKNOWN


# --- Edge case 3: inconsistent / missing dates ---
def test_normalize_date_handles_multiple_formats_and_missing():
    parsed, changed = normalize_date("1985-03-12")
    assert parsed == date(1985, 3, 12)

    parsed2, changed2 = normalize_date("03/12/1985")
    assert parsed2 == date(1985, 3, 12)

    parsed3, changed3 = normalize_date(None)
    assert parsed3 is None
    assert changed3 is True

    parsed4, changed4 = normalize_date("not-a-date")
    assert parsed4 is None
    assert changed4 is True


# --- Edge case 4: missing required fields (last_name, content) ---
def test_clean_single_handles_missing_last_name_and_content():
    raw = {
        "patient_id": "MRN-00456",
        "first_name": "James",
        "last_name": "",
        "dob": "1979-11-02",
        "gender": "M",
        "document_type": "imaging_note",
        "content": "",
        "record_date": "2025-02-01",
    }
    record = _clean_single(raw, source_format="json")
    assert record.last_name == ""
    assert record.content == ""
    # Both gaps should be logged in the audit trail
    audit_fields = {entry.field for entry in record.audit_log}
    assert "last_name" in audit_fields
    assert "content" in audit_fields


# --- Edge case 5: duplicate records across sources ---
def test_deduplicate_drops_exact_duplicate_and_logs_it():
    raw = {
        "patient_id": "MRN-00123",
        "first_name": "Maria",
        "last_name": "Gonzalez",
        "dob": "1985-03-12",
        "gender": "F",
        "document_type": "lab_result",
        "content": "Same content",
        "record_date": "2025-01-20",
    }
    rec1 = _clean_single(raw, source_format="json")
    rec2 = _clean_single(raw, source_format="csv")

    result = deduplicate([rec1, rec2])
    assert len(result) == 1
    # The dedup event should be logged on the kept record
    dedup_entries = [e for e in result[0].audit_log if e.field == "_dedup"]
    assert len(dedup_entries) == 1


# --- Edge case 6: conflicting patient identifiers for same person ---
def test_normalize_mrn_resolves_conflicting_identifier_casing():
    # Same patient, two different raw MRN representations should resolve identically
    mrn_a = normalize_mrn("MRN-00123")
    mrn_b = normalize_mrn("mrn00123")
    assert mrn_a == mrn_b == "MRN-00123"