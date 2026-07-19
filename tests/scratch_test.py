from app.pipeline.clean import ingest_all
import json

records = ingest_all("data/sample_ehr_export.json", "data/sample_lab_notes.csv")
for r in records:
    print(r.model_dump_json(indent=2))
print(f"\nTotal records after ingestion + dedup: {len(records)}")