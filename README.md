# SUTRAM 2026 – AI-Powered Forensic Intelligence Platform

Reference implementation of the five-phase roadmap: mobile artefact analysis and deleted-activity
recovery → timeline reconstruction → AI evidence prioritization → behavioural profiling and leads →
LLM/RAG summaries and a reporting dashboard.

> **Status:** working prototype. The core pipeline runs end to end on synthetic data and is covered by
> automated tests. Components that need heavy third-party tools (ALEAPP/iLEAPP, Plaso, Hugging Face models,
> PyTorch, Neo4j, an LLM API) are integrated as optional adapters and are **not exercised by the test suite**.
> It is decision-support software: every recovered or scored item must be verified by a qualified examiner.

## Quick start

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python ../scripts/make_sample_case.py ../data/sample_case      # synthetic Android-style evidence
python ../scripts/run_pipeline.py ../data/sample_case --html report.html
pytest                                                          # 10 tests
uvicorn app.main:app --reload --port 8000                       # API on :8000
```

Dashboard (second terminal): `cd frontend && npm install && npm run dev` → http://localhost:5173, then upload the
`.db` files from `data/sample_case`. Or `docker compose up --build` for everything on http://localhost:8000.

## Phase → code map

| Phase | What it does | Code |
|---|---|---|
| 1 Mobile artefacts & deleted recovery | Parses SMS, calls, browser history, WhatsApp, location tables; carves deleted rows from freeblocks, unallocated space, freelist pages and WAL history | `phase1_artefacts/sqlite_recovery.py`, `artefacts.py`; `leapp_runner.py` (ALEAPP / iLEAPP); `xsqlite_adapter.py` |
| 2 Timeline | UTC normalization, de-duplication, activity sessions, Timesketch CSV; Plaso wrappers | `phase2_timeline/timeline.py`, `plaso_runner.py` |
| 3 Prioritization & multilingual | Relevance score 0–100 (IsolationForest + heuristics; RandomForest/SVM when labels exist), noise filter, script detection, multilingual keyword list, regex entities, XLM-RoBERTa NER, Whisper speech-to-text, PyTorch autoencoder | `phase3_prioritization/` |
| 4 Profiling & leads | Routine/contacts/places profile, NetworkX entity graph, centrality + communities, rule-based leads, Neo4j Cypher export | `phase4_profiling/` |
| 5 Summary & dashboard | TF-IDF retrieval + LLM (Anthropic API) with evidence-ID citations, offline template fallback, HTML report, FastAPI + React dashboard | `phase5_reporting/`, `app/main.py`, `frontend/` |

## API

`POST /api/cases` → `POST /api/cases/{id}/files` (multipart) → `POST /api/cases/{id}/run`, then `GET` on
`timeline`, `leads`, `graph`, `graph.cypher`, `profile`, `summary`, `timesketch.csv`, `report`.

## Optional integrations

* **ALEAPP / iLEAPP** – clone the repos, set `ALEAPP_PATH` / `ILEAPP_PATH`, call `leapp_runner.run_leapp(...)`.
  Write its output under `data/leapp/` and the dashboard server exposes it at `/leapp/` (use this for the LAVA viewer).
* **Plaso / Timesketch** – install Plaso, use `plaso_runner`; upload `/timesketch.csv` to Timesketch.
* **Transformers / PyTorch** – `pip install -r backend/requirements-optional.txt`; models download on first use
  (`NER_MODEL`, `ASR_MODEL` env vars). Whisper also needs `ffmpeg`.
* **LLM summaries** – `export ANTHROPIC_API_KEY=...` (model via `LLM_MODEL`). Without a key the template summary is used.
  Only retrieved evidence is sent to the model: review your data-handling rules before enabling this on real cases.
* **Neo4j** – `docker compose --profile graph up neo4j`, then run the `graph.cypher` output, or call `push_to_neo4j`.

## Known limitations

* Carving is heuristic and schema-guided (tables with an `INTEGER PRIMARY KEY` first column, which covers the common
  Android tables). Rows with overflow pages, secure-delete/vacuumed databases and encrypted databases (e.g. SQLCipher)
  are not recovered. Treat results as candidates; cross-check with `xsqlite` or a commercial tool.
* Table mappers cover common Android schemas only; add new apps in `phase1_artefacts/artefacts.py` (`MAPPERS`).
* The scoring model is unsupervised by default; scores are not calibrated probabilities. Train with investigator labels
  via `Prioritizer.fit` before relying on rankings.
* Lead rules are transparent heuristics, not an accusation engine. Case data is held in memory and in `data/`; add
  authentication, audit logging and chain-of-custody hashing before any real deployment.
