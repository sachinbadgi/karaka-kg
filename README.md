# karaka-kg

Neuro-symbolic Pāṇinian *Aṣṭādhyāyī* *kāraka* Knowledge Graph & Decision Engine with citation-backed extraction, deterministic grammatical validation, context-pocketed memory, and scripturally grounded *Tri-Kāla* / *Chatur-Yuga* reasoning.

## Key Capabilities
- **Dual-Graph Truth Filter (`G_macro` ↔ `G_micro`):** LLM proposers (`mapper/`) suggest candidate *Smṛti* triples; deterministic Gates G1–G6 and Citation Bridge invariants I1–I5 (`validator/`) reject hallucinations into `PRAJNAPARADHA` audit logs before committing verified *Pramā* to `InMemoryGraphStore` (`store/`).
- **5-Axis Context Pockets (`ContextPocket`):** Partitions knowledge by `Sthala` (place/locus) × `Kāla` (time/epoch) × `Pātra` (person/history) × `Adhikāra` (role-hat) × `Paramparā` (norms), with *Sāmānya–Viśeṣa* inheritance (`inherit_samanya=True`) and multi-hat reconciliation (`query_patra_adhikaras`).
- **Scriptural Math & Closed-Loop Deepening:** Enforces *Bādha* inhibitory red-line vetoes, *Yukti* quantitative `norm_scores`, *Pramāṇa-bāhulya* `witness_count` depth checks, and automatic second-source corroboration in `KarakaPipelineOrchestrator.answer_on_demand`.
- **Tri-Kāla & Chatur-Yuga Engine (`src/karaka_kg/schema/kala.py`):** Zero-hardcode *Manusmṛti* 1.81–86 (`4 → 3 → 2 → 1` *Dharma pāda*s) scaling *Yuga* friction (`4 / padas`), *Pāpa–Puṇya* *Mānasa* vs. *Kāyika* qualifiers (`evaluate_papa_punya`), `predicted_behavioral_choice`, `governance_gap`, and unbiased `actual_decision` synthesis across *Bhūta–Vartamāna–Bhaviṣya*.
- **Live Memory Explorer (`examples/live_memory_server.py`):** Interactive 8-step playback dashboard (`--serve` on `http://127.0.0.1:8765/`).

## Quickstart
```bash
PYTHONPATH=src .venv/bin/pytest -q
PYTHONPATH=src .venv/bin/python examples/live_memory_server.py --serve
```

## Architecture Specifications
- [Interactive Architecture Diagram](docs/architecture.html) — Plain-English overview, 4-layer DAG, scriptural math, Tri-Kāla/Yuga tables, ArchUnit rules, and LOC budgets.
- [Master Architecture: EoG, SVTS & Dual-Graph Integration](docs/master-eog-svts-dual-graph.md) — `G_macro`/`G_micro` dual-graph engine, `SVTSGenerator`, `EoGRewardCalculator`, and state-machine harness.
- [Core Framework Architecture](docs/core-framework-architecture.md) — `NodeRegistry`, `LLMMapper`, Propose → Verify → Commit orchestrator, and transactional graph store.
- [Citation-Backed Kāraka Extraction & Validation](docs/karaka-extraction-and-validation.md) — Formal EBNF *kāraka* grammar, Citation Bridge invariants (I1–I5), and 6-stage deterministic validation gates (G1–G6).
