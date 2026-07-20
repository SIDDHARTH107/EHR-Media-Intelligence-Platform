from __future__ import annotations
from datetime import date as date_type

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.fhir.store import load_all_bundles
from app.ai.summarize import generate_summary_for_bundle
from app.search.index import search_records

app = FastAPI(title="EHR Media Intelligence Platform")

# Allow the frontend (served separately) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class SearchRequest(BaseModel):
    query: str
    resource_type: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    top_k: int = 5


class SearchResult(BaseModel):
    id: str
    mrn: str
    patient_name: str
    resource_type: str
    date: str
    snippet: str
    relevance_score: float


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/search", response_model=list[SearchResult])
def search(req: SearchRequest):
    results = search_records(
        query=req.query,
        top_k=req.top_k,
        resource_type=req.resource_type,
        date_from=req.date_from,
        date_to=req.date_to,
    )
    return results


@app.get("/patients/{mrn}/summary")
def get_patient_summary(mrn: str):
    """Returns the full AI summary + linked FHIR resources for one patient (used by the frontend detail modal)."""
    bundles = load_all_bundles()
    bundle = bundles.get(mrn)
    if not bundle:
        return {"error": "Patient not found"}
    summary = generate_summary_for_bundle(mrn, bundle)

    linked_resources = []
    for entry in bundle.get("entry", []):
        resource = entry.get("resource", {})
        rtype = resource.get("resourceType")
        if rtype in ("DocumentReference", "DiagnosticReport"):
            linked_resources.append({
                "id": resource.get("id"),
                "resource_type": rtype,
                "date": resource.get("date") or resource.get("effectiveDateTime", ""),
            })

    return {"mrn": mrn, "summary": summary, "linked_resources": linked_resources}