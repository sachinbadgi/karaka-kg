# AGENTS.md — `karaka-kg` Contributor & Agent Guide

## Core Invariant
**Mandatory First Step:** Before making any code or design change, inspect [docs/architecture.html](docs/architecture.html) to review the Dual-Graph (`G_macro`/`G_micro`) DAG, ArchUnit rules, and LOC budgets—and keep [docs/architecture.html](docs/architecture.html) updated whenever layers, rules, or budgets change.

**Strict Propose → Verify → Commit → SVTS → EoG separation.**
- `src/karaka_kg/mapper/` (LLM candidate extraction) and `src/karaka_kg/eog/` (RL rollout loop) **must never** write directly to `store/` or bypass `validator/` and `orchestrator/`.
- `src/karaka_kg/validator/` (Gates G1–G6 & Citation Bridge invariants I1–I5), `src/karaka_kg/store/`, and `src/karaka_kg/svts/` (`G_macro`/`G_micro` & `SVTSGenerator`) **must remain 100% deterministic** with zero LLM or network imports (enforced by `tests/test_architecture.py` and `.github/workflows/ci.yml`).
- Prefer standard open-source libraries (`pydantic`, `networkx`, `hashlib`, `unicodedata`) over custom reimplementations.

## Repository Map (Dual-Graph + 3-Layer DAG)
- `src/karaka_kg/schema/` — **Layer 1:** Canonical node/edge models (`PredicateNode`, `NominalNode`, `DhatuNode`, `SutraNode`, `CorpusSpanNode`, `CitationSpan`), `contracts.py` (DRY `NodeBehavior`/`EdgeBehavior` protocols, `BaseNodeContract`, `BaseEdgeContract`, `BadhaEdgeContract`, `MahavrataEdgeContract`, `AdhikaraNodeContract` — zero global registry), `ContextPocket`, `DharmaScope`/`Purusartha`, `TypeRegistry`, `NodeRegistry`, and `kala.py`.
- `src/karaka_kg/validator/` — **Layer 2a (Pure Deterministic):** Citation Bridge invariants (I1–I5), 6-stage *Aṣṭādhyāyī* kāraka validation gates (G1–G6), and *Dhṛti* `existing_prama` contradiction guard.
- `src/karaka_kg/store/` — **Layer 2b (Transactional Graph Store):** `G_micro` instance store with SQLite persistence, *Sāmānya–Viśeṣa* `inherit_samanya` fallback, `query_patra_adhikaras` multi-hat reconciliation, *Saṁskāra* salience/decay, `Pramāṇa-bāhulya` `witness_count`, *Bādha* inhibitory vetoes, *Yukti* `norm_scores`, and NetworkX PageRank + Steiner Tree coverage (`compute_query_coverage_subgraph`).
- `src/karaka_kg/svts_core/` — **Layer 2c₀ (Vendored Pure SVTS Core):** `graph.py`, `schema.py`, `solver.py`, `dual_graph.py`, and pure `spec_lint.py` (zero Playwright, `tree-sitter`, `pytest`, or `symphony_svts` deps).
- `src/karaka_kg/svts/` — **Layer 2c (Pure Deterministic SVTS Bridge):** `MacroGraphOracle` (`G_macro`), `MicroGraphReader` (`G_micro`), `SVTSTask`, `SVTSGenerator`, `spec_emitter.py`, and `bridge_runner.py`.
- `src/karaka_kg/commitment/` — **Layer 2d (Pure Deterministic `G_runtime`):** `ContextEnvelope` (priority-drop budget protecting `I_global`), `StateLedger` (SHA-256 hash chain with explicit per-worker HMAC keys), `sever_execution_cycles` / `evaluate_bounded_loop` (strictly `allows_cycle=False`), and `check_connectivity` / `validate_flow_conservation` (zero `scipy`/`numpy`).
- `src/karaka_kg/mapper/` — **Layer 3a (Probabilistic Proposer):** `LLMMapper` structured-output candidate extraction (with `avoid_errors` rejection feedback) and `VerifiedSourceFetcher` (allowlisted SHA-256 domain fetcher; isolated from `store/`, `svts_core/`, `svts/`, `eog/`, `factory/`).
- `src/karaka_kg/eog/` — **Layer 3a (EoG Self-Evolution):** `EoGRewardCalculator` (`R_acc`, `R_path`, `R_cite`, `R_eff`) and RL rollout loop.
- `src/karaka_kg/factory/` — **Layer 3b₀ (Zero-LLM Governance Traffic Cop):** `charter.py` (`PanchangaCharter`, `AnubandhaManifest`, `WorkerSpec`, `paths_overlap`, `path_in_scope`), `contracts.py` (`HarnessRegistry`, `run_dynamic_pipeline`), `context_gate.py` (*mantra-gupti* Steiner slice + *rāja-nivedana* `Escalation`), `witness.py` (raw-disk `spec_lint` auditor), and `council.py` (`MAX_WORKERS = 4`, dominators, `compute_dirty_slice`, `run_council_wave`).
- `src/karaka_kg/orchestrator/` — **Layer 3b:** `KarakaPipelineOrchestrator` state-machine loop (`process_clause` with live `Hetvābhāsa`/`Pañcāvayava` proofs, `answer_on_demand` with closed-loop `min_witness_depth` deepening, and `ABHAVA`-typed `detect_anupalabdhi_samsaya`).
- `src/karaka_kg/runtime/` — **Layer 4 (Pure Local Agent Shell):** `KaranaToolContract` (`READ`/`DRAFT`/`IRREVERSIBLE` + `Rāja-Nivedana` HITL gate + HMAC receipts), `plugins.py` (4 starter `Karaṇa` plugins: `read_file`, `search_files`, `run_pytest`, `invoke_graph_harness`), `runner.py` (`AgentRunner` outer loop with SQLite persistence), `ApurvaLedger` (deferred outcome → `Saṁskāra` feedback), and `JivanayoniEventPulse` (dirty-slice SHA-256 event queue; zero forced `watchfiles`/LLM/HTTP deps).
- `docs/` — [master-eog-svts-dual-graph.md](docs/master-eog-svts-dual-graph.md), [core-framework-architecture.md](docs/core-framework-architecture.md), [karaka-extraction-and-validation.md](docs/karaka-extraction-and-validation.md), and [architecture.html](docs/architecture.html).
- `tests/test_architecture.py` — ArchUnit (`pytest-archon`) DAG isolation and LOC budget gates.

## LOC Budgets (Enforced by `test_lean_glue_code_budget`)
- `schema/`: `< 440` non-comment LOC (includes `contracts.py` DRY `NodeBehavior`/`EdgeBehavior` base contracts & `parent_pocket` lineage)
- `validator/`: `< 450` non-comment LOC
- `store/`: `< 270` non-comment LOC
- `svts_core/`: `< 850` non-comment LOC
- `svts/`: `< 350` non-comment LOC
- `commitment/`: `< 260` non-comment LOC
- `mapper/`: `< 250` non-comment LOC
- `eog/`: `< 350` non-comment LOC
- `factory/`: `< 380` non-comment LOC (`charter < 80`, `context_gate < 80`, `contracts < 90`, `witness < 70`, `council < 200`)
- `orchestrator/`: `< 300` non-comment LOC
- `runtime/`: `< 380` non-comment LOC
- Total `src/karaka_kg/`: `< 3600` non-comment LOC

## Verification
```bash
PYTHONPATH=src pytest tests/test_architecture.py -q  # in CI with pytest-archon
PYTHONPATH=src pytest -q --ignore=tests/test_architecture.py  # 153 passed
```
