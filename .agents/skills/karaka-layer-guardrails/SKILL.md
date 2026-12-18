---
name: karaka-layer-guardrails
description: Use when modifying any layer of karaka-kg (schema, validator, store, svts, mapper, eog, orchestrator) to enforce Dual-Graph DAG isolation, ArchUnit rules, and LOC budgets.
---

# karaka-kg Layer Change Guardrails

0. **Check `docs/architecture.html` First (MANDATORY):**
   - Always inspect `docs/architecture.html` before any code or design change, and update it alongside `tests/test_architecture.py` whenever layer boundaries or LOC budgets change.

1. **Respect the Dual-Graph DAG:**
   - `schema/` imports only stdlib and `pydantic`.
   - `validator/` imports only `schema/` and stdlib (zero LLM, HTTP, `store/`, `svts/`, `mapper/`, `eog/`, or `orchestrator/` imports).
   - `store/` imports only `schema/`, `networkx`, and stdlib (zero LLM, `svts/`, `mapper/`, `eog/`, or `orchestrator/` imports).
   - `svts/` imports only `schema/`, `validator/`, `store/`, `networkx`, and stdlib (zero LLM, HTTP, `mapper/`, `eog/`, or `orchestrator/` imports).
   - `mapper/` imports only `schema/` and LLM/HTTP clients (never `store/`).
   - `eog/` may import `schema/`, `svts/`, `validator/`, and `mapper/` (never `store/` directly — insights commit via `orchestrator/`).
   - `orchestrator/` wires the full `Propose → Verify → Commit → SVTS → EoG` state machine.

2. **Enforce Provenance & Determinism:**
   - Every `PredicateNode` and `NominalNode` must carry a `CitationSpan` and SHA-256 content-addressed `node_id`.
   - Never persist nodes or `HAS_KARAKA` edges without passing Gates G1–G6 and `ATTESTED_IN` provenance checks.

3. **Verify Before Finishing:**
   - Run `.venv/bin/pytest tests/test_architecture.py -q` after every structural edit to confirm `pytest-archon` rules and LOC budgets pass.
