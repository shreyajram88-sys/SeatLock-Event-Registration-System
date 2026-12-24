# Phase 6: Hybrid Event Search Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Find events by meaning as well as by words, and measure whether that is actually better.

**Architecture:** PostgreSQL holds one embedding per event (`pgvector`). A local model embeds events in Celery and queries in the request. Full-text and vector rankings are merged with Reciprocal Rank Fusion. An evaluation command scores each method on labelled queries.

**Tech Stack:** pgvector (PostgreSQL extension and pgvector 0.5.1), fastembed 0.10.0 with `BAAI/bge-small-en-v1.5` (384 dimensions). No paid API.

**Spec:** `docs/superpowers/specs/2026-12-24-seatlock-design.md`

## Global Constraints

- Django 5.2 LTS, PostgreSQL 17, Python 3.13. Tests never need Redis, a network or a model download.
- No paid service. Every number is reproducible from files in the repo.
- Existing `GET /api/events?search=` keeps working unchanged.
- No Claude co-author or footer lines. Do not push or merge without the user's go-ahead.
- Branch `phase-6-search`, from `small-fixes` (or from `main` once that is merged).

## Review Focus

1. Model missing or failing: search still answers, using words only.
2. An edited event must not keep its old embedding; a new one is findable by words before it is embedded.
3. Cancelled or past events never appear.
4. A query of punctuation, one letter or 1,000 characters returns a sensible result or 400, never 500.
5. The evaluation must not be tuned on the queries it reports.

## Decisions made in this plan

- **fastembed instead of `sentence-transformers`** (the spec names the latter). It runs the same kind of model without PyTorch, so the download and memory are far smaller. PyTorch's default Linux package also pulls GPU libraries.
- **New endpoint** `GET /api/events/search?q=&mode=hybrid|keyword|semantic`, `q` up to 200 characters, top 20, 30 requests a minute per address.
- **Exact vector search**, no approximate index: at thousands of events it is fast enough. Add one only if measured otherwise.
- **The data is made up** (about 100 events, 50 queries) and the README says so.
- **Free hosting may not fit the model.** It is measured in Task 4. If it does not fit, the live demo uses word search only and the README says so.

---

### Task 1: Embeddings

**Files:** Create app `search/` (`models.py`, `embedder.py`, `tasks.py`, command `embed_events`), `tests/test_embeddings.py`. Modify `docker-compose.yml` and CI to use `pgvector/pgvector:pg17`, `Dockerfile` (download the model at build time), requirements, `events/`.

**Produces:** `embed_documents(texts: list[str]) -> list[list[float]]`, `embed_query(text: str) -> list[float]`; `EventEmbedding(event, vector, model, content_hash)`; `embed_stale_events(limit=100) -> int`.

- [ ] Back up the local database before changing its image; check it still starts.
- [ ] Tests first, with a fake embedder: creating or editing title, description or location queues embedding after commit; unchanged text is not embedded again; a broker failure does not fail the request; the sweep picks up missed events.
- [ ] Implement. Text is title, location, description. Migration starts with `VectorExtension()`.
- [ ] Checks pass. Commit `feat: store an embedding for each event`.

### Task 2: Search endpoint

**Files:** `search/services.py`, `search/views.py`, `search/serializers.py`, `tests/test_search.py`, `config/throttles.py`.

**Produces:** `search_events(query: str, mode: str, limit: int = 20) -> list[Event]`.

- [ ] Tests first: keyword ranks a title match above a description match; semantic orders by cosine distance; hybrid merges with `1 / (60 + rank)` from the top 50 of each; only upcoming active events; model failure falls back to keyword with a logged warning; bad `q` or `mode` is 400; the 31st request is 429.
- [ ] Implement with Django full-text search and `CosineDistance`.
- [ ] Checks, schema validation pass. Commit `feat: add hybrid event search`.

### Task 3: Evaluation

**Files:** `evaluation/events.json`, `evaluation/queries.json`, command `evaluate_search`, `tests/test_metrics.py`, `docs/search-evaluation.md`.

**Produces:** `recall_at_k(found, relevant, k)`, `ndcg_at_k(found, relevant, k)`.

- [ ] Tests first for both metrics on hand-worked examples.
- [ ] Write about 100 events and 50 queries, including ones that share no words with the right answer and ones where exact words matter. Fix them **before** running any search.
- [ ] **The user checks the labels** (which events are right for each query) and changes any they disagree with.
- [ ] Report Recall@5 and nDCG@10 for the current substring search, keyword, semantic and hybrid. Keep the settings above; if any is tuned, split the queries and report only the unseen half.
- [ ] Publish the table as measured, including where hybrid loses. Commit `feat: measure search quality`.

### Task 4: Fit and docs

**Files:** README, `docs/performance.md`, `docs/deployment.md`, `scripts/start-free.sh`.

- [ ] Measure memory of the free-tier start script with the model, in a 512 MB container; measure search latency locally.
- [ ] If it does not fit, add `SEMANTIC_SEARCH=0` for that deployment, with a test that search then uses words only.
- [ ] Update docs. Commit `docs: record search fit and results`.
