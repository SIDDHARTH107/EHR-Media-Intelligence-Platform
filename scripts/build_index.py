"""Run this once (or whenever data changes) to build/refresh the semantic search index."""
from app.pipeline.clean import ingest_all
from app.fhir.pipeline import run_fhir_pipeline
from app.fhir.store import load_all_bundles
from app.ai.summarize import generate_summary_for_bundle
from app.search.index import index_patient

records = ingest_all("data/sample_ehr_export.json", "data/sample_lab_notes.csv")
run_fhir_pipeline(records)  # ensures bundles are (re)saved to SQLite

bundles = load_all_bundles()
total_chunks = 0
for mrn, bundle in bundles.items():
    summary = generate_summary_for_bundle(mrn, bundle)
    count = index_patient(mrn, bundle, summary)
    print(f"{mrn}: indexed {count} chunks")
    total_chunks += count

print(f"\nDone. Indexed {total_chunks} total chunks across {len(bundles)} patients.")