from app.pipeline.clean import ingest_all
from app.fhir.pipeline import run_fhir_pipeline, print_validation_report

records = ingest_all("data/sample_ehr_export.json", "data/sample_lab_notes.csv")
print(f"Ingested and cleaned {len(records)} records.\n")

report = run_fhir_pipeline(records)
print_validation_report(report)