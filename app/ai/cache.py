from __future__ import annotations
import hashlib
import json
import sqlite3
from pathlib import Path

DB_PATH = Path("data/ehr_platform.db")


def _get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS summary_cache (
            cache_key TEXT PRIMARY KEY,
            mrn TEXT NOT NULL,
            summary_json TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    return conn


def compute_record_hash(bundle_dict: dict) -> str:
    """Stable hash of a patient's FHIR bundle contents, so cache invalidates only when data actually changes."""
    canonical = json.dumps(bundle_dict, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def make_cache_key(mrn: str, record_hash: str) -> str:
    return f"{mrn}:{record_hash}"


def get_cached_summary(mrn: str, record_hash: str) -> dict | None:
    conn = _get_connection()
    key = make_cache_key(mrn, record_hash)
    row = conn.execute(
        "SELECT summary_json FROM summary_cache WHERE cache_key = ?", (key,)
    ).fetchone()
    conn.close()
    return json.loads(row[0]) if row else None


def save_summary_to_cache(mrn: str, record_hash: str, summary_dict: dict) -> None:
    conn = _get_connection()
    key = make_cache_key(mrn, record_hash)
    conn.execute(
        "INSERT OR REPLACE INTO summary_cache (cache_key, mrn, summary_json) VALUES (?, ?, ?)",
        (key, mrn, json.dumps(summary_dict)),
    )
    conn.commit()
    conn.close()