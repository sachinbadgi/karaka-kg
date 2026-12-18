# AGENTS.md — `karaka-kg` Contributor & Agent Guide

## Core Invariant
**Mandatory First Step:** Before making any code or design change, inspect [docs/architecture.html](docs/architecture.html) to review the 4-layer DAG, ArchUnit rules, and LOC budgets—and keep [docs/architecture.html](docs/architecture.html) updated whenever layers, rules, or budgets change.

**Strict Propose → Verify → Commit separation.**
- `src/karaka_kg/mapper/` (LLM/neural candidate extraction) **must never** write directly to `store/` or bypass `validator/`.
- `src/karaka_kg/validator/` (Gates G1–G6 & Citation Bridge invariants I1–I5) and `src/karaka_kg/store/` **must remain 100% deterministic** with zero LLM or network imports (enforced by `tests/test_architecture.py` and `.github/workflows/ci.yml`).
- Prefer standard open-source libraries (`pydantic`, `networkx`, `hashlib`, `unicodedata`) over custom reimplementations.

## Repository Map (4-Layer DAG)
- `src/karaka_kg/schema/` — **Layer 1:** Canonical node/edge models (`PredicateNode`, `NominalNode`, `DhatuNode`, `SutraNode`, `CorpusSpanNode`, `CitationSpan`) and `NodeRegistry` (SHA-256 content-addressed IDs, NFC/IAST/SLP1 normalization).
- `src/karaka_kg/validator/` — **Layer 2 (Pure Deterministic):** Citation Bridge invariants (I1–I5) and 6-stage *Aṣṭādhyāyī* kāraka validation gates (G1–G6: *abhihita*, *ekasaṁjñādhikāra* `1.4.1`, *apavāda*, *Dhātupāṭha* valence).
- `src/karaka_kg/store/` — **Layer 2b (Transactional Graph Store):** Idempotent upserts, `ATTESTED_IN` provenance enforcement, rollback, and rejection audit logs.
- `src/karaka_kg/mapper/` — **Layer 3a (Probabilistic Proposer):** `LLMMapper` structured-output candidate extraction (isolated from `store/` and `validator/`).
- `src/karaka_kg/orchestrator/` — **Layer 3b:** `Propose → Verify → Commit` pipeline wiring `mapper/`, `validator/`, and `store/`.
- `docs/` — Formal architecture specifications ([core-framework-architecture.md](docs/core-framework-architecture.md), [karaka-extraction-and-validation.md](docs/karaka-extraction-and-validation.md)).
- `tests/test_architecture.py` — ArchUnit (`pytest-archon`) DAG isolation and LOC budget gates.

## LOC Budgets (Enforced by `test_lean_glue_code_budget`)
- `schema/`: `< 300` non-comment LOC
- `validator/`: `< 450` non-comment LOC
- `store/`: `< 250` non-comment LOC
- `mapper/`: `< 250` non-comment LOC
- `orchestrator/`: `< 250` non-comment LOC
- Total `src/karaka_kg/`: `< 1400` non-comment LOC

## Verification
```bash
.venv/bin/pytest tests/test_architecture.py -q
.venv/bin/pytest -q
```
