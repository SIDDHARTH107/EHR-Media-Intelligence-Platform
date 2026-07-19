from __future__ import annotations
from datetime import date
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class GenderCode(str, Enum):
    """Canonical gender codes (FHIR AdministrativeGender)."""
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"
    UNKNOWN = "unknown"


class DocumentType(str, Enum):
    DISCHARGE_SUMMARY = "discharge_summary"
    LAB_RESULT = "lab_result"
    IMAGING_NOTE = "imaging_note"
    UNKNOWN = "unknown"


class AuditEntry(BaseModel):
    """One line item describing a single change made during cleaning."""
    field: str
    original_value: Optional[str] = None
    cleaned_value: Optional[str] = None
    reason: str


class CleanedRecord(BaseModel):
    """Canonical, validated intermediate representation of one patient record."""
    mrn: str = Field(..., description="Canonical, normalized MRN e.g. MRN-00123")
    first_name: str
    last_name: str
    dob: Optional[date] = None
    gender: GenderCode = GenderCode.UNKNOWN
    document_type: DocumentType = DocumentType.UNKNOWN
    content: str = ""
    record_date: Optional[date] = None
    source_format: str = Field(..., description="'json' or 'csv'")
    audit_log: list[AuditEntry] = Field(default_factory=list)

    @field_validator("first_name", "last_name")
    @classmethod
    def strip_names(cls, v: str) -> str:
        return v.strip() if v else v