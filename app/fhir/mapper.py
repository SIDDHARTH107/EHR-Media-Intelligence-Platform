from __future__ import annotations
import uuid
from typing import Any

from fhir.resources.patient import Patient
from fhir.resources.documentreference import DocumentReference
from fhir.resources.diagnosticreport import DiagnosticReport
from fhir.resources.bundle import Bundle

from app.models.patient import CleanedRecord, DocumentType, GenderCode

GENDER_TO_FHIR = {
    GenderCode.MALE: "male",
    GenderCode.FEMALE: "female",
    GenderCode.OTHER: "other",
    GenderCode.UNKNOWN: "unknown",
}


def _stable_uuid(seed: str) -> str:
    """Deterministic UUID from a seed string, so re-runs produce the same resource ids."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, seed))


def build_patient_resource(mrn: str, first_name: str, last_name: str,
                            dob, gender: GenderCode) -> tuple[dict, list[str]]:
    """Returns (fhir_patient_dict, validation_errors)."""
    patient_id = _stable_uuid(f"patient-{mrn}")
    patient_dict: dict[str, Any] = {
        "resourceType": "Patient",
        "id": patient_id,
        "identifier": [{"system": "urn:onye:mrn", "value": mrn}],
        "name": [{"family": last_name or "Unknown", "given": [first_name or "Unknown"]}],
        "gender": GENDER_TO_FHIR.get(gender, "unknown"),
    }
    if dob:
        patient_dict["birthDate"] = dob.isoformat()

    errors: list[str] = []
    try:
        Patient(**patient_dict)
    except Exception as e:
        errors.append(f"Patient({mrn}): {e}")

    return patient_dict, errors


def build_document_reference(record: CleanedRecord, patient_fhir_id: str) -> tuple[dict, list[str]]:
    doc_id = _stable_uuid(f"docref-{record.mrn}-{record.document_type}-{record.record_date}-{record.content[:20]}")

    type_display = {
        DocumentType.DISCHARGE_SUMMARY: "Discharge summary",
        DocumentType.IMAGING_NOTE: "Imaging narrative",
        DocumentType.UNKNOWN: "Unknown document type",
    }.get(record.document_type, "Unknown document type")

    doc_dict: dict[str, Any] = {
        "resourceType": "DocumentReference",
        "id": doc_id,
        "status": "current",
        "type": {"text": type_display},
        "subject": {"reference": f"Patient/{patient_fhir_id}"},
        "content": [
            {"attachment": {"contentType": "text/plain", "data": None, "title": type_display}}
        ],
    }
    # fhir.resources requires base64 data OR url on Attachment; store text via 'data' as base64
    import base64
    text = record.content or "No content provided."
    doc_dict["content"][0]["attachment"]["data"] = base64.b64encode(text.encode("utf-8")).decode("ascii")

    if record.record_date:
        doc_dict["date"] = f"{record.record_date.isoformat()}T00:00:00Z"

    errors: list[str] = []
    try:
        DocumentReference(**doc_dict)
    except Exception as e:
        errors.append(f"DocumentReference({record.mrn}): {e}")

    return doc_dict, errors


def build_diagnostic_report(record: CleanedRecord, patient_fhir_id: str) -> tuple[dict, list[str]]:
    report_id = _stable_uuid(f"diag-{record.mrn}-{record.record_date}-{record.content[:20]}")

    report_dict: dict[str, Any] = {
        "resourceType": "DiagnosticReport",
        "id": report_id,
        "status": "final",
        "code": {"text": "Lab result panel"},
        "subject": {"reference": f"Patient/{patient_fhir_id}"},
        "conclusion": record.content or "No conclusion provided.",
    }
    if record.record_date:
        report_dict["effectiveDateTime"] = f"{record.record_date.isoformat()}T00:00:00Z"

    errors: list[str] = []
    try:
        DiagnosticReport(**report_dict)
    except Exception as e:
        errors.append(f"DiagnosticReport({record.mrn}): {e}")

    return report_dict, errors


def build_bundle_for_patient(mrn: str, records: list[CleanedRecord]) -> tuple[dict, list[str]]:
    """Builds one FHIR Bundle containing the Patient + all their DocumentReference/DiagnosticReport resources."""
    all_errors: list[str] = []
    first = records[0]

    patient_dict, errs = build_patient_resource(mrn, first.first_name, first.last_name, first.dob, first.gender)
    all_errors.extend(errs)
    patient_fhir_id = patient_dict["id"]

    entries = [{"fullUrl": f"urn:uuid:{patient_fhir_id}", "resource": patient_dict}]

    for rec in records:
        if rec.document_type == DocumentType.LAB_RESULT:
            resource_dict, errs = build_diagnostic_report(rec, patient_fhir_id)
        else:
            resource_dict, errs = build_document_reference(rec, patient_fhir_id)
        all_errors.extend(errs)
        entries.append({"fullUrl": f"urn:uuid:{resource_dict['id']}", "resource": resource_dict})

    bundle_dict = {
        "resourceType": "Bundle",
        "id": _stable_uuid(f"bundle-{mrn}"),
        "type": "collection",
        "entry": entries,
    }

    try:
        Bundle(**bundle_dict)
    except Exception as e:
        all_errors.append(f"Bundle({mrn}): {e}")

    return bundle_dict, all_errors