# EHR Media Intelligence Platform

An AI-powered pipeline that ingests messy EHR data, normalizes it to HL7 FHIR R4,
generates AI clinical summaries, and exposes a semantic search interface so
clinicians can find relevant patient records in seconds.

Built for the Onye 2026 AI Full-Stack Internship code assessment.

## Architecture

```
Raw JSON/CSV → Clean & Normalize → FHIR R4 Bundles → AI Summaries → Vector Index → Search API → Frontend UI
   (Task 1)         (Task 1)           (Task 2)          (Task 3)       (Task 4)      (Task 4)      (Task 5)
```

| Layer | Tech |
|---|---|
| Data cleaning | Python, Pydantic v2 |
| FHIR mapping | fhir.resources (HL7 FHIR R4) |
| Storage | SQLite |
| AI summarization | Groq API (llama-3.3-70b-versatile) |
| Embeddings | sentence-transformers (all-MiniLM-L6-v2) |
| Vector search | ChromaDB |
| Backend API | FastAPI |
| Frontend | Vanilla JS + Tailwind CSS |
| Tests | pytest |

## Setup

### 1. Clone and create a virtual environment

```bash
git clone <your-repo-url>
cd ehr-media-intelligence
python -m venv venv
venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure your API key

Create a `.env` file in the project root:

```
GROQ_API_KEY=your_groq_api_key_here
```

Get a free key at console.groq.com.

### 4. Run the pipeline once (clean → FHIR → summarize → index)

```bash
python -m scripts.build_index
```

This ingests the sample data in `data/`, builds FHIR bundles, generates AI
summaries (cached in SQLite), and builds the semantic search index. Re-running
this is safe — it reuses cached summaries and only regenerates when patient
data actually changes.

### 5. Start the backend API

```bash
uvicorn app.main:app --reload --port 8000
```

Interactive API docs available at http://127.0.0.1:8000/docs

### 6. Open the frontend

Open `frontend/index.html` directly in your browser (or serve it with the
VS Code "Live Server" extension). It calls the backend at
http://127.0.0.1:8000 — make sure the backend from step 5 is running first.

### 7. Run tests

```bash
pytest tests/ -v
```

AI summarization tests are mocked (no real API calls made during test runs);
FHIR and search tests validate real logic locally.

## Project Structure

```
app/
├── models/       # Pydantic schemas (CleanedRecord, GenderCode, etc.)
├── pipeline/     # Task 1: ingestion & cleaning
├── fhir/         # Task 2: FHIR R4 mapping, bundling, SQLite storage
├── ai/           # Task 3: Groq summarization + caching
├── search/       # Task 4: embeddings + ChromaDB semantic search
└── main.py       # FastAPI app (/search, /patients/{mrn}/summary)
data/             # Sample input files + SQLite DB + Chroma vector store
frontend/         # Task 5: search UI (vanilla JS + Tailwind)
scripts/          # One-shot pipeline runner
tests/            # pytest suite covering all tasks
```

## Design Decisions

- Deterministic FHIR resource IDs: resource IDs are derived via uuid5(seed)
  rather than random UUIDs, so re-running the pipeline on unchanged data
  produces identical bundles — safe for repeated runs.
- Conservative deduplication: records are only merged when MRN, document
  type, date, and content all match exactly. This avoids silently discarding
  documents that happen to share a patient and date but differ in content.
- Summary caching: AI summaries are cached in SQLite keyed by
  mrn + sha256(bundle content). Reruns on unchanged patient data never
  re-call the Groq API; new/edited records automatically invalidate the cache.
- Cosine similarity for search ranking: ChromaDB's collection is explicitly
  configured for cosine distance (rather than default L2), giving relevance
  scores that map cleanly to a 0–1 range for the UI.
- AI Summary as its own searchable chunk: alongside raw document text, each
  patient's AI-generated summary is embedded and indexed separately — this
  lets a clinician's query match the interpreted clinical picture, not just
  literal document wording.

## What I'd Improve With More Time

- Add authentication/authorization before this ever touched real patient data.
- Batch embedding generation instead of one-at-a-time, for larger datasets.
- Add a proper migration/versioning system for the SQLite schema.
- Expand the FHIR resource types mapped (e.g. Observation, Encounter) for
  richer clinical context beyond the three required types.
- Add pagination for the search endpoint.

## Note on Data

All patient data in `data/` is synthetic and generated for this assessment.
No real patient data is included.