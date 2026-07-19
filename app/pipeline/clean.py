from __future__ import annotations
import csv
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from dateutil import parser as date_parser

from app.models.patient import AuditEntry, CleanedRecord, DocumentType, GenderCode

GENDER_MAP = {
    "m": GenderCode.MALE,
    "male": GenderCode.MALE,
    "f": GenderCode.FEMALE,
    "female": GenderCode.FEMALE,
    "o": GenderCode.OTHER,
    "other": GenderCode.OTHER,
}

DOC_TYPE_MAP = {
    "discharge_summary": DocumentType.DISCHARGE_SUMMARY,
    "lab_result": DocumentType.LAB_RESULT,
    "imaging_note": DocumentType.IMAGING_NOTE,
}


def normalize_mrn(raw: str) -> str:
    """Normalize any MRN variant (mrn00123, MRN-00123, mrn-123) to 'MRN-00123'."""
    digits = re.sub(r"[^0-9]", "", raw or "")
    if not digits:
        return "MRN-UNKNOWN"
    return f"MRN-{digits.zfill(5)}"


def normalize_gender(raw: Any) -> tuple[GenderCode, bool]:
    """Returns (canonical_code, was_changed)."""
    if raw is None:
        return GenderCode.UNKNOWN, True
    key = str(raw).strip().lower()
    code = GENDER_MAP.get(key, GenderCode.UNKNOWN)
    changed = code.value != str(raw)
    return code, changed


def normalize_date(raw: Any) -> tuple[date | None, bool]:
    """Parses many date formats into a date object. Returns (date, was_changed)."""
    if raw is None or raw == "":
        return None, True
    if isinstance(raw, date):
        return raw, False
    try:
        parsed = date_parser.parse(str(raw), dayfirst=False).date()
        changed = parsed.isoformat() != str(raw)
        return parsed, changed
    except (ValueError, TypeError):
        return None, True


def normalize_document_type(raw: Any) -> DocumentType:
    key = str(raw).strip().lower() if raw else ""
    return DOC_TYPE_MAP.get(key, DocumentType.UNKNOWN)


def _clean_single(raw: dict, source_format: str) -> CleanedRecord:
    audit: list[AuditEntry] = []

    raw_mrn = raw.get("patient_id") or raw.get("mrn") or ""
    mrn = normalize_mrn(raw_mrn)
    if mrn != raw_mrn:
        audit.append(AuditEntry(
            field="mrn", original_value=str(raw_mrn), cleaned_value=mrn,
            reason="Normalized MRN casing/format to canonical MRN-XXXXX",
        ))

    first_name = (raw.get("first_name") or raw.get("name", "").split(" ")[0] if raw.get("name") else raw.get("first_name")) or ""
    last_name = raw.get("last_name")
    if last_name is None and raw.get("name"):
        parts = raw["name"].split(" ", 1)
        last_name = parts[1] if len(parts) > 1 else ""
    last_name = last_name or ""
    if not last_name:
        audit.append(AuditEntry(
            field="last_name", original_value=None, cleaned_value="",
            reason="Missing last name; defaulted to empty string, flagged for manual review",
        ))

    dob_raw = raw.get("dob")
    dob, dob_changed = normalize_date(dob_raw)
    if dob_changed:
        audit.append(AuditEntry(
            field="dob", original_value=str(dob_raw), cleaned_value=dob.isoformat() if dob else None,
            reason="Normalized date format or filled missing DOB as null",
        ))

    gender_raw = raw.get("gender")
    gender, gender_changed = normalize_gender(gender_raw)
    if gender_changed:
        audit.append(AuditEntry(
            field="gender", original_value=str(gender_raw), cleaned_value=gender.value,
            reason="Mapped gender code to canonical FHIR AdministrativeGender value",
        ))

    doc_type_raw = raw.get("document_type") or raw.get("note_type")
    document_type = normalize_document_type(doc_type_raw)

    record_date_raw = raw.get("record_date") or raw.get("date")
    record_date, record_date_changed = normalize_date(record_date_raw)
    if record_date_changed:
        audit.append(AuditEntry(
            field="record_date", original_value=str(record_date_raw),
            cleaned_value=record_date.isoformat() if record_date else None,
            reason="Normalized record date format",
        ))

    content = raw.get("content") or raw.get("note_text") or ""
    if not content:
        audit.append(AuditEntry(
            field="content", original_value=None, cleaned_value="",
            reason="Missing document content/note text",
        ))

    return CleanedRecord(
        mrn=mrn,
        first_name=first_name,
        last_name=last_name,
        dob=dob,
        gender=gender,
        document_type=document_type,
        content=content,
        record_date=record_date,
        source_format=source_format,
        audit_log=audit,
    )


def load_json_records(path: str | Path) -> list[CleanedRecord]:
    with open(path, "r", encoding="utf-8") as f:
        raw_records = json.load(f)
    return [_clean_single(r, source_format="json") for r in raw_records]


def load_csv_records(path: str | Path) -> list[CleanedRecord]:
    records = []
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            row = {k: (v if v != "" else None) for k, v in row.items()}
            records.append(_clean_single(row, source_format="csv"))
    return records


def deduplicate(records: list[CleanedRecord]) -> list[CleanedRecord]:
    """
    Dedupe on (mrn, document_type, record_date, content) — same document
    ingested twice from different sources shouldn't be double-counted.
    Keeps the first occurrence, logs the duplicate on the kept record.
    """
    seen: dict[tuple, CleanedRecord] = {}
    for rec in records:
        key = (rec.mrn, rec.document_type, rec.record_date, rec.content.strip())
        if key in seen:
            seen[key].audit_log.append(AuditEntry(
                field="_dedup", original_value=rec.source_format,
                cleaned_value=None,
                reason=f"Duplicate record from {rec.source_format} source dropped",
            ))
        else:
            seen[key] = rec
    return list(seen.values())


def ingest_all(json_path: str | Path, csv_path: str | Path) -> list[CleanedRecord]:
    records = load_json_records(json_path) + load_csv_records(csv_path)
    return deduplicate(records)