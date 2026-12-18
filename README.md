# karaka-kg

Neuro-symbolic Pāṇinian *Aṣṭādhyāyī* *kāraka* Knowledge Graph Engine with citation-backed extraction and deterministic grammatical validation.

## Architecture Specifications
- [Core Framework Architecture](docs/core-framework-architecture.md) — `NodeRegistry`, `LLMMapper`, Propose → Verify → Commit orchestrator, and transactional graph store.
- [Citation-Backed Kāraka Extraction & Validation](docs/karaka-extraction-and-validation.md) — Formal EBNF *kāraka* grammar, Citation Bridge invariants (I1–I5), and 6-stage deterministic validation gates (G1–G6).
