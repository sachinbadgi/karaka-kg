# AGENTS.md — `karaka-kg` Contributor & Agent Guide

## Core Invariant
**Mandatory First Step:** Before making any code or design change, inspect [docs/architecture.html](docs/architecture.html) to review the Dual-Graph (`G_macro`/`G_micro`) DAG, ArchUnit rules, and LOC budgets—and keep [docs/architecture.html](docs/architecture.html) updated whenever layers, rules, or budgets change.

**Strict Propose → Verify → Commit → SVTS → EoG separation.**
- `src/karaka_kg/mapper/` (LLM candidate extraction) and `src/karaka_kg/eog/` (RL rollout loop) **must never** write directly to `store/` or bypass `validator/` and `orchestrator/`.
- `src/karaka_kg/validator/` (Gates G1–G6 & Citation Bridge invariants I1–I5), `src/karaka_kg/store/`, and `src/karaka_kg/svts/` (`G_macro`/`G_micro` & `SVTSGenerator`) **must remain 100% deterministic** with zero LLM or network imports (enforced by `tests/test_architecture.py` and `.github/workflows/ci.yml`).
- Prefer standard open-source libraries (`pydantic`, `networkx`, `hashlib`, `unicodedata`) over custom reimplementations.

## Repository Map (Dual-Graph + 3-Layer DAG)
- `src/karaka_kg/schema/` — **Layer 1:** Canonical node/edge models (`PredicateNode`, `NominalNode`, `DhatuNode`, `SutraNode`, `CorpusSpanNode`, `CitationSpan`), `ContextPocket` (`Sthala × Kāla × Pātra × Adhikāra × Paramparā`), `DharmaScope`/`Purusartha` axioms, `TypeRegistry`, `NodeRegistry` (SHA-256 content-addressed IDs, NFC/IAST/SLP1 normalization), and `kala.py` (Tri-Kāla *Bhūta–Vartamāna–Bhaviṣya*, Chatur-Yuga *Manusmṛti* 1.81–86 zero-hardcode profiles, *Pāpa–Puṇya* qualifiers, `predicted_behavioral_choice`, `actual_decision`, and `governance_gap`).
- `src/karaka_kg/validator/` — **Layer 2a (Pure Deterministic):** Citation Bridge invariants (I1–I5), 6-stage *Aṣṭādhyāyī* kāraka validation gates (G1–G6), and *Dhṛti* `existing_prama` contradiction guard.
- `src/karaka_kg/store/` — **Layer 2b (Transactional Graph Store):** `G_micro` instance store with SQLite persistence, *Sāmānya–Viśeṣa* `inherit_samanya` fallback, `query_patra_adhikaras` multi-hat reconciliation, *Saṁskāra* salience/decay, `Pramāṇa-bāhulya` `witness_count`, *Bādha* inhibitory vetoes, *Yukti* `norm_scores`, and NetworkX PageRank + Steiner Tree coverage (`compute_query_coverage_subgraph`).
- `src/karaka_kg/svts/` — **Layer 2c (Pure Deterministic SVTS):** `MacroGraphOracle` (`G_macro`), `MicroGraphReader` (`G_micro`), `SVTSTask`, and `SVTSGenerator` ($k$-hop task synthesis).
- `src/karaka_kg/mapper/` — **Layer 3a (Probabilistic Proposer):** `LLMMapper` structured-output candidate extraction (with `avoid_errors` rejection feedback) and `VerifiedSourceFetcher` (allowlisted SHA-256 domain fetcher; isolated from `store/`, `svts/`, `eog/`).
- `src/karaka_kg/eog/` — **Layer 3a (EoG Self-Evolution):** `EoGRewardCalculator` (`R_acc`, `R_path`, `R_cite`, `R_eff`) and RL rollout loop.
- `src/karaka_kg/orchestrator/` — **Layer 3b:** `KarakaPipelineOrchestrator` state-machine loop (`process_clause` & `answer_on_demand` with closed-loop `min_witness_depth` corroboration deepening).
- `docs/` — [master-eog-svts-dual-graph.md](docs/master-eog-svts-dual-graph.md), [core-framework-architecture.md](docs/core-framework-architecture.md), [karaka-extraction-and-validation.md](docs/karaka-extraction-and-validation.md), and [architecture.html](docs/architecture.html).
- `tests/test_architecture.py` — ArchUnit (`pytest-archon`) DAG isolation and LOC budget gates.

## LOC Budgets (Enforced by `test_lean_glue_code_budget`)
- `schema/`: `< 300` non-comment LOC
- `validator/`: `< 450` non-comment LOC
- `store/`: `< 250` non-comment LOC
- `svts/`: `< 350` non-comment LOC
- `mapper/`: `< 250` non-comment LOC
- `eog/`: `< 350` non-comment LOC
- `orchestrator/`: `< 250` non-comment LOC
- Total `src/karaka_kg/`: `< 2000` non-comment LOC

## Verification
```bash
PYTHONPATH=src .venv/bin/pytest tests/test_architecture.py -q
PYTHONPATH=src .venv/bin/pytest -q  # 35 passed (9 ArchUnit/LOC + 26 core/Tri-Kāla/Yuga/E2E)
```
