from __future__ import annotations
from collections import defaultdict

from app.models.patient import CleanedRecord
from app.fhir.mapper import build_bundle_for_patient
from app.fhir.store import save_bundle


def group_by_mrn(records: list[CleanedRecord]) -> dict[str, list[CleanedRecord]]:
    grouped: dict[str, list[CleanedRecord]] = defaultdict(list)
    for rec in records:
        grouped[rec.mrn].append(rec)
    return dict(grouped)


def run_fhir_pipeline(records: list[CleanedRecord]) -> dict:
    """
    Builds + validates a FHIR Bundle per patient, saves valid bundles to SQLite.
    Returns a validation report: {mrn: {"valid": bool, "errors": [...]}}
    """
    grouped = group_by_mrn(records)
    report: dict[str, dict] = {}

    for mrn, patient_records in grouped.items():
        bundle_dict, errors = build_bundle_for_patient(mrn, patient_records)
        report[mrn] = {
            "valid": len(errors) == 0,
            "errors": errors,
            "resource_count": len(bundle_dict.get("entry", [])),
        }
        # Save regardless, but flag invalid ones clearly in the report
        save_bundle(mrn, bundle_dict)

    return report


def print_validation_report(report: dict) -> None:
    print("\n=== FHIR Bundle Validation Report ===")
    for mrn, result in report.items():
        status = "✅ VALID" if result["valid"] else "❌ INVALID"
        print(f"{mrn}: {status} ({result['resource_count']} resources)")
        for err in result["errors"]:
            print(f"    - {err}")
    total = len(report)
    valid = sum(1 for r in report.values() if r["valid"])
    print(f"\n{valid}/{total} patient bundles passed FHIR R4 validation.\n")