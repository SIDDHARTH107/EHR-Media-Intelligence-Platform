from __future__ import annotations
import json
import sqlite3
from pathlib import Path

DB_PATH = Path("data/ehr_platform.db")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS fhir_bundles (
            mrn TEXT PRIMARY KEY,
            bundle_json TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    return conn


def save_bundle(mrn: str, bundle_dict: dict) -> None:
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO fhir_bundles (mrn, bundle_json) VALUES (?, ?)",
        (mrn, json.dumps(bundle_dict)),
    )
    conn.commit()
    conn.close()


def load_bundle(mrn: str) -> dict | None:
    conn = get_connection()
    row = conn.execute("SELECT bundle_json FROM fhir_bundles WHERE mrn = ?", (mrn,)).fetchone()
    conn.close()
    return json.loads(row[0]) if row else None


def load_all_bundles() -> dict[str, dict]:
    conn = get_connection()
    rows = conn.execute("SELECT mrn, bundle_json FROM fhir_bundles").fetchall()
    conn.close()
    return {mrn: json.loads(bundle_json) for mrn, bundle_json in rows}