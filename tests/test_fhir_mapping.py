import pytest
from datetime import date

from app.models.patient import CleanedRecord, GenderCode, DocumentType
from app.fhir.mapper import build_patient_resource, build_document_reference, build_bundle_for_patient


def make_record(**overrides) -> CleanedRecord:
    defaults = dict(
        mrn="MRN-00123",
        first_name="Maria",
        last_name="Gonzalez",
        dob=date(1985, 3, 12),
        gender=GenderCode.FEMALE,
        document_type=DocumentType.DISCHARGE_SUMMARY,
        content="Patient stable, discharged.",
        record_date=date(2025, 1, 15),
        source_format="json",
        audit_log=[],
    )
    defaults.update(overrides)
    return CleanedRecord(**defaults)


# --- Edge case 1: valid patient resource passes FHIR validation ---
def test_build_patient_resource_valid():
    patient_dict, errors = build_patient_resource(
        "MRN-00123", "Maria", "Gonzalez", date(1985, 3, 12), GenderCode.FEMALE
    )
    assert errors == []
    assert patient_dict["resourceType"] == "Patient"
    assert patient_dict["gender"] == "female"
    assert patient_dict["identifier"][0]["value"] == "MRN-00123"


# --- Edge case 2: missing DOB doesn't break validation ---
def test_build_patient_resource_missing_dob():
    patient_dict, errors = build_patient_resource(
        "MRN-00789", "Wei", "Chen", None, GenderCode.MALE
    )
    assert errors == []
    assert "birthDate" not in patient_dict


# --- Edge case 3: DocumentReference correctly references its Patient ---
def test_document_reference_links_to_patient():
    record = make_record()
    doc_dict, errors = build_document_reference(record, patient_fhir_id="some-patient-id")
    assert errors == []
    assert doc_dict["subject"]["reference"] == "Patient/some-patient-id"


# --- Edge case 4: full bundle for a patient with multiple record types is valid ---
def test_build_bundle_mixed_record_types():
    records = [
        make_record(document_type=DocumentType.DISCHARGE_SUMMARY),
        make_record(document_type=DocumentType.LAB_RESULT, content="WBC 11.2 high"),
        make_record(document_type=DocumentType.IMAGING_NOTE, content="Mild cardiomegaly"),
    ]
    bundle_dict, errors = build_bundle_for_patient("MRN-00123", records)
    assert errors == []
    assert bundle_dict["resourceType"] == "Bundle"
    # 1 patient + 3 documents/reports = 4 entries
    assert len(bundle_dict["entry"]) == 4


# --- Edge case 5: same patient across two runs gets deterministic (stable) resource ids ---
def test_bundle_ids_are_deterministic_across_runs():
    records = [make_record()]
    bundle1, _ = build_bundle_for_patient("MRN-00123", records)
    bundle2, _ = build_bundle_for_patient("MRN-00123", records)
    assert bundle1["id"] == bundle2["id"]
    assert bundle1["entry"][0]["resource"]["id"] == bundle2["entry"][0]["resource"]["id"]