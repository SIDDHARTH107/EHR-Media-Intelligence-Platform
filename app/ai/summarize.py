from __future__ import annotations
import base64
import json
import os

from dotenv import load_dotenv
from groq import Groq

from app.ai.cache import compute_record_hash, get_cached_summary, save_summary_to_cache

load_dotenv()

_client: Groq | None = None


def _get_client() -> Groq:
    global _client
    if _client is None:
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY not set in .env")
        _client = Groq(api_key=api_key)
    return _client


def _extract_text_from_bundle(bundle_dict: dict) -> str:
    """Pulls readable text out of a FHIR bundle's DocumentReference/DiagnosticReport entries."""
    lines = []
    for entry in bundle_dict.get("entry", []):
        resource = entry.get("resource", {})
        rtype = resource.get("resourceType")
        date = resource.get("date") or resource.get("effectiveDateTime", "")
        if rtype == "DocumentReference":
            doc_type = resource.get("type", {}).get("text", "Document")
            attachment = resource.get("content", [{}])[0].get("attachment", {})
            data_b64 = attachment.get("data", "")
            text = base64.b64decode(data_b64).decode("utf-8") if data_b64 else ""
            lines.append(f"[{doc_type} - {date}]: {text}")
        elif rtype == "DiagnosticReport":
            conclusion = resource.get("conclusion", "")
            lines.append(f"[Lab Result - {date}]: {conclusion}")
    return "\n".join(lines)


def _get_patient_name(bundle_dict: dict) -> str:
    for entry in bundle_dict.get("entry", []):
        resource = entry.get("resource", {})
        if resource.get("resourceType") == "Patient":
            name = resource.get("name", [{}])[0]
            given = " ".join(name.get("given", []))
            family = name.get("family", "")
            return f"{given} {family}".strip()
    return "Unknown Patient"


SYSTEM_PROMPT = """You are a clinical documentation assistant. Given a patient's raw \
document history, produce a concise structured summary. Respond ONLY with valid JSON \
(no markdown, no preamble) matching exactly this schema:

{
  "chief_concern": "string, 1 sentence",
  "key_diagnoses": ["string", ...],
  "recent_media_records": ["string describing imaging/lab record with date", ...],
  "flagged_anomalies": ["string describing any abnormal/flagged finding", ...],
  "summary_text": "string, under 200 words, clinically accurate, plain language"
}

If there is no data for a field, use an empty list or empty string. Never invent clinical \
facts not present in the source text."""


def generate_summary_for_bundle(mrn: str, bundle_dict: dict) -> dict:
    """
    Returns a summary dict with keys: chief_concern, key_diagnoses,
    recent_media_records, flagged_anomalies, summary_text, disclaimer.
    Uses SQLite cache keyed by (mrn, hash of bundle contents) to avoid redundant API calls.
    """
    record_hash = compute_record_hash(bundle_dict)
    cached = get_cached_summary(mrn, record_hash)
    if cached is not None:
        return cached

    patient_name = _get_patient_name(bundle_dict)
    document_text = _extract_text_from_bundle(bundle_dict)

    if not document_text.strip():
        summary = {
            "chief_concern": "No clinical documents available.",
            "key_diagnoses": [],
            "recent_media_records": [],
            "flagged_anomalies": [],
            "summary_text": f"No document history available for {patient_name}.",
            "disclaimer": "AI-generated summary. Not a clinical decision. Verify against source records.",
        }
        save_summary_to_cache(mrn, record_hash, summary)
        return summary

    user_prompt = f"Patient: {patient_name}\n\nDocument history:\n{document_text}"

    client = _get_client()
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,
        max_tokens=500,
        response_format={"type": "json_object"},
    )

    raw = response.choices[0].message.content
    parsed = json.loads(raw)
    parsed["disclaimer"] = "AI-generated summary. Not a clinical decision. Verify against source records."

    save_summary_to_cache(mrn, record_hash, parsed)
    return parsed