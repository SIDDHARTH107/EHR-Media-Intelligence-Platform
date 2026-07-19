from app.pipeline.clean import ingest_all
from app.fhir.pipeline import run_fhir_pipeline, print_validation_report
from app.fhir.store import load_all_bundles
from app.ai.summarize import generate_summary_for_bundle

records = ingest_all("data/sample_ehr_export.json", "data/sample_lab_notes.csv")
print(f"Ingested and cleaned {len(records)} records.\n")

report = run_fhir_pipeline(records)
print_validation_report(report)

print("=== AI Summaries ===\n")
bundles = load_all_bundles()
for mrn, bundle in bundles.items():
    summary = generate_summary_for_bundle(mrn, bundle)
    print(f"--- {mrn} ---")
    print(f"Chief concern: {summary['chief_concern']}")
    print(f"Diagnoses: {summary['key_diagnoses']}")
    print(f"Recent media: {summary['recent_media_records']}")
    print(f"Anomalies: {summary['flagged_anomalies']}")
    print(f"Summary: {summary['summary_text']}")
    print(f"Disclaimer: {summary['disclaimer']}")
    print()