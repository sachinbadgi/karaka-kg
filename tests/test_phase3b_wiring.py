"""Phase 3b integration tests: council + commitment/Upadhā wiring and live Nyāya proofs in orchestrator."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from karaka_kg.commitment import StateLedger
from karaka_kg.factory import AnubandhaManifest, CharterError, PanchangaCharter, WorkerSpec, run_council_wave, validate_council_plan
from karaka_kg.factory.contracts import HarnessRegistry
from karaka_kg.factory.council import build_governance_graph, enforce_worker_loop_bound
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, ContextPocket
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


def _charter() -> PanchangaCharter:
    return PanchangaCharter(
        wave_id="WAVE_3B",
        arambhopaya="Commitment-wired wave",
        purusa_dravya=["karaka-kg", "commitment"],
        desa_kala_vibhaga="in/mh|2026-Q4|agent",
        vinipata_pratikara="Escalate on veto or loop breach",
        karya_siddhi="strict lint empty and HMAC ledger verified",
    )


def _worker(wid: str = "w1", path: str = "specs/", meta: Dict[str, Any] | None = None) -> WorkerSpec:
    return WorkerSpec(
        wid,
        AnubandhaManifest(adhikari=wid, visaya="core", sambandha=["karaka-kg"], prayojana="verify"),
        (path,),
        metadata=meta or {},
    )


def test_upadha_pre_appointment_gate_in_council_plan() -> None:
    with pytest.raises(CharterError, match="UPADHA_REQUIRED"):
        validate_council_plan([_worker()], require_upadha=True)
    with pytest.raises(CharterError, match="UPADHA_REQUIRED"):
        validate_council_plan([_worker(meta={"upadha_passed": False})])
    dag = validate_council_plan([_worker(meta={"upadha_passed": True})], require_upadha=True)
    assert "w1" in dag


def test_council_wave_wires_envelope_hmac_ledger_and_bounded_loop(tmp_path: Path) -> None:
    reg = HarnessRegistry()
    spec_dir = tmp_path / "specs"
    brief: Dict[str, Any] = {
        "domain": "Wave3BLoan",
        "kala": "2026-Q4",
        "entities": [{"id": "Loan", "label": "PredicateNode", "allowed_roles": ["APPROVER"]}, {"id": "Coll", "label": "NominalNode"}],
        "relations": [{"src": "Loan", "dst": "Coll", "role": "KARMA", "adhikara": "APPROVER", "witness_count": 2}],
        "lifecycle": {"states": ["DRAFT", "APPROVED"], "transitions": {"Ep_Loan": {"from": "DRAFT", "to": "APPROVED"}}},
        "noise": "x" * 200,
    }
    ledger = StateLedger()
    worker = _worker(meta={"upadha_passed": True})
    with pytest.raises(CharterError, match="hmac_keys"):
        run_council_wave(_charter(), [worker], reg, brief, spec_dir, require_upadha=True, hmac_keys={"gate": "g"})
    res = run_council_wave(
        _charter(),
        [worker],
        reg,
        brief,
        spec_dir,
        require_upadha=True,
        max_tokens=160,
        drop_order=["noise"],
        ledger=ledger,
        hmac_keys={"gate": "secret_gate_key", "witness": "secret_witness_key"},
    )
    assert res["accepted"] is True
    assert res["dropped_keys"] == ["noise"]
    assert res["envelope"].global_invariants["mahavrata_enforced"] is True
    assert len(res["receipts"]) == 1 and ledger.verify_chain_integrity()
    assert ledger.verify_signatures(ledger.blocks[0], source_key="secret_gate_key", target_key="secret_witness_key")

    gov = build_governance_graph([worker])["graph"]
    gov.add_edge("w1", "w1", allows_cycle=False, priority=1)
    loop_res = enforce_worker_loop_bound(gov, ("w1", "w1"), current_attempt=4, max_attempts=3)
    assert loop_res["escalated"] and loop_res["anti_patterns"][0]["polarity"] == "INHIBITORY"


def test_orchestrator_emits_pancavayava_proof_and_hetvabhasa_codes() -> None:
    class _CorpusStore:
        def __init__(self, doc: CorpusDocument) -> None:
            self.doc = doc

        def get_document(self, corpus_id: str) -> Optional[CorpusDocument]:
            return self.doc if corpus_id == self.doc.corpus_id else None

        def get_variants(self, span: CitationSpan) -> List[Any]:
            return []

    class _SandhiOK:
        def matches_inflection(self, tokens: List[str], lemma: str, vibhakti: str, vacana: str, linga: str) -> bool:
            return True

    class _FixedMapper:
        def __init__(self, payload: Dict[str, Any]) -> None:
            self.payload = payload

        def map_clause(self, clause_payload: Dict[str, Any], candidate_sutras: List[Dict[str, Any]]) -> Dict[str, Any]:
            return self.payload

    doc = CorpusDocument(corpus_id="c1", lines=[["rama", "gacchati"]])
    src_hash = doc.sha256
    sutra_index = {"1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 1}}
    dhatupatha = {"DH_GAM": {"transitivity": "SAKARMAKA"}}
    good_payload = {
        "predicate": {
            "surface_form": "gacchati", "lemma": "gam", "dhatu_id": "DH_GAM", "lakara": "LAT",
            "prayoga": "KARTARI", "purusa": "PRATHAMA", "vacana": "EKAVACANA",
            "citation_span": {"corpus_id": "c1", "source_hash": src_hash, "line_range": "1-1", "token_start": 1, "token_end": 1},
        },
        "nominals": [{
            "local_ref": "n1", "surface_form": "rama", "lemma": "rama", "vibhakti": "V1_PRATHAMA",
            "vacana": "EKAVACANA", "linga": "PUM",
            "citation_span": {"corpus_id": "c1", "source_hash": src_hash, "line_range": "1-1", "token_start": 0, "token_end": 0},
        }],
        "candidate_edges": [{"target_local_ref": "n1", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.99}],
    }
    validator = KarakaValidator(_CorpusStore(doc), sutra_index, _SandhiOK(), dhatupatha)
    orch = KarakaPipelineOrchestrator(_FixedMapper(good_payload), NodeRegistry(sutra_index, dhatupatha), validator, InMemoryGraphStore())
    out = orch.process_clause({"clause_id": "cl1", "tokens": ["rama", "gacchati"], "source_hash": src_hash}, [], pocket=ContextPocket())
    assert out["committed_edge_count"] == 1
    assert out["hetvabhasa_codes"] == []
    assert out["pancavayava_proof"] is not None and "Pratijñā:" in out["pancavayava_proof"].format()

    bad_payload = {**good_payload, "nominals": [{**good_payload["nominals"][0], "citation_span": {"corpus_id": "c1", "source_hash": "b" * 64, "line_range": "1-1", "token_start": 0, "token_end": 0}}]}
    orch_bad = KarakaPipelineOrchestrator(_FixedMapper(bad_payload), NodeRegistry(sutra_index, dhatupatha), validator, InMemoryGraphStore())
    out_bad = orch_bad.process_clause({"clause_id": "cl2", "tokens": ["rama", "gacchati"], "source_hash": src_hash}, [], pocket=ContextPocket())
    assert "SADHYASAMA" in out_bad["hetvabhasa_codes"]
    assert out_bad["pancavayava_proof"] is None
