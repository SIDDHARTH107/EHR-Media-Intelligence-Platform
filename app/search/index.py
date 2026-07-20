from __future__ import annotations
from pathlib import Path
from typing import Any

import chromadb
from sentence_transformers import SentenceTransformer

CHROMA_PATH = Path("data/chroma_store")
COLLECTION_NAME = "ehr_records"

_model: SentenceTransformer | None = None
_chroma_client: chromadb.PersistentClient | None = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def _get_chroma_client() -> chromadb.PersistentClient:
    global _chroma_client
    if _chroma_client is None:
        CHROMA_PATH.mkdir(parents=True, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=str(CHROMA_PATH))
    return _chroma_client


def _get_collection():
    client = _get_chroma_client()
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

def _extract_searchable_chunks(mrn: str, bundle_dict: dict, summary: dict) -> list[dict[str, Any]]:
    """
    Builds one searchable 'chunk' per FHIR resource (DocumentReference/DiagnosticReport),
    plus one chunk for the AI summary itself. Each chunk carries metadata for filtering.
    """
    import base64

    chunks: list[dict[str, Any]] = []
    patient_name = "Unknown"

    for entry in bundle_dict.get("entry", []):
        resource = entry.get("resource", {})
        rtype = resource.get("resourceType")

        if rtype == "Patient":
            name = resource.get("name", [{}])[0]
            patient_name = f"{' '.join(name.get('given', []))} {name.get('family', '')}".strip()

        elif rtype == "DocumentReference":
            doc_type = resource.get("type", {}).get("text", "Document")
            date = resource.get("date", "")
            attachment = resource.get("content", [{}])[0].get("attachment", {})
            data_b64 = attachment.get("data", "")
            text = base64.b64decode(data_b64).decode("utf-8") if data_b64 else ""
            chunks.append({
                "id": f"{resource['id']}",
                "text": text,
                "resource_type": doc_type,
                "date": date[:10] if date else "",
                "mrn": mrn,
            })

        elif rtype == "DiagnosticReport":
            date = resource.get("effectiveDateTime", "")
            chunks.append({
                "id": f"{resource['id']}",
                "text": resource.get("conclusion", ""),
                "resource_type": "Lab Result",
                "date": date[:10] if date else "",
                "mrn": mrn,
            })

    # Add the AI summary as its own searchable chunk
    if summary and summary.get("summary_text"):
        chunks.append({
            "id": f"summary-{mrn}",
            "text": summary["summary_text"],
            "resource_type": "AI Summary",
            "date": "",
            "mrn": mrn,
        })

    for chunk in chunks:
        chunk["patient_name"] = patient_name

    return chunks


def index_patient(mrn: str, bundle_dict: dict, summary: dict) -> int:
    """Embeds and upserts all searchable chunks for one patient. Returns number of chunks indexed."""
    chunks = _extract_searchable_chunks(mrn, bundle_dict, summary)
    chunks = [c for c in chunks if c["text"].strip()]
    if not chunks:
        return 0

    model = _get_model()
    collection = _get_collection()

    texts = [c["text"] for c in chunks]
    embeddings = model.encode(texts).tolist()

    collection.upsert(
        ids=[c["id"] for c in chunks],
        embeddings=embeddings,
        documents=texts,
        metadatas=[{
            "mrn": c["mrn"],
            "patient_name": c["patient_name"],
            "resource_type": c["resource_type"],
            "date": c["date"],
        } for c in chunks],
    )
    return len(chunks)


def search_records(query: str, top_k: int = 5, resource_type: str | None = None,
                    date_from: str | None = None, date_to: str | None = None) -> list[dict]:
    """Searches indexed chunks by semantic similarity, with optional metadata filters."""
    model = _get_model()
    collection = _get_collection()

    query_embedding = model.encode([query]).tolist()

    where_clause: dict[str, Any] = {}
    if resource_type:
        where_clause["resource_type"] = resource_type

    results = collection.query(
        query_embeddings=query_embedding,
        n_results=top_k * 3 if (date_from or date_to) else top_k,  # overfetch if we'll post-filter by date
        where=where_clause if where_clause else None,
    )

    output = []
    ids = results.get("ids", [[]])[0]
    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    for id_, doc, meta, dist in zip(ids, documents, metadatas, distances):
        record_date = meta.get("date", "")
        if date_from and record_date and record_date < date_from:
            continue
        if date_to and record_date and record_date > date_to:
            continue
        output.append({
            "id": id_,
            "mrn": meta.get("mrn"),
            "patient_name": meta.get("patient_name"),
            "resource_type": meta.get("resource_type"),
            "date": record_date,
            "snippet": doc[:200],
            "relevance_score": round(max(0.0, min(1.0, 1 - dist)), 4),  # cosine distance -> similarity score, clamped to [0,1]
        })
        if len(output) >= top_k:
            break

    return output