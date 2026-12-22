"""End-to-end live demo of the consolidated karaka-kg autonomous agent stack (Phases 1–4).

Usage:
    PYTHONPATH=src python3 examples/local_agent_demo.py                  # deterministic offline demo
    PYTHONPATH=src python3 examples/local_agent_demo.py --use-ollama     # propose tool calls via local Ollama (muse-glimmer-1.5:latest)
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Dict

from karaka_kg.commitment import StateLedger
from karaka_kg.factory import AnubandhaManifest, CharterError, PanchangaCharter, WorkerSpec, run_council_wave, validate_council_plan
from karaka_kg.factory.contracts import HarnessRegistry
from karaka_kg.factory.council import build_governance_graph, enforce_worker_loop_bound
from karaka_kg.runtime import ApurvaLedger, JivanayoniEventPulse, KaranaToolContract, execute_karana_tool
from karaka_kg.schema.models import ContextPocket, RegisteredNode
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.validator.nyaya_logic import build_proof, classify_hetvabhasa

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
OLLAMA_MODEL = "muse-glimmer-1.5:latest"


def _propose_action(prompt: str, use_ollama: bool) -> Dict[str, Any]:
    if not use_ollama:
        return {"tool": "wire_funds", "amount": 25000, "vendor": "acme_corp", "source": "deterministic_stub"}
    payload = json.dumps(
        {
            "model": OLLAMA_MODEL,
            "prompt": (
                "Return ONLY JSON with keys tool ('wire_funds'), amount (int 25000), vendor ('acme_corp'). "
                f"Task: {prompt}"
            ),
            "stream": False,
            "format": "json",
        }
    ).encode("utf-8")
    req = urllib.request.Request(OLLAMA_URL, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = json.loads(resp.read().decode("utf-8")).get("response", "{}")
    data = json.loads(raw)
    data["source"] = f"ollama:{OLLAMA_MODEL}"
    return data


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--use-ollama", action="store_true", help="Request candidate tool proposal from local Ollama")
    args = parser.parse_args()

    out: Dict[str, Any] = {}
    ledger = StateLedger()
    keys = {"gate": "demo_gate_secret", "witness": "demo_witness_secret", "worker": "demo_worker_secret", "tool": "demo_tool_secret"}

    # 1. 4-Tier Jurisdiction Tree (Rāṣṭra ⊃ Pūga ⊃ Śreṇī ⊃ Kula) + Mahāvrata Veto
    rastra = ContextPocket("in", "2026", "citizen", norm_origin="SASTRA")
    puga = ContextPocket("in/mh", "2026", "council", norm_origin="DESACARA", parent_pocket=rastra)
    sreni = ContextPocket("in/mh/finops", "2026", "dept", norm_origin="SRENI", parent_pocket=puga)
    kula = ContextPocket("in/mh/finops/alice", "2026", "alice", norm_origin="KULA", parent_pocket=sreni)

    store = InMemoryGraphStore()
    tx = store.begin_tx()
    span = {"corpus_id": "policy_2026", "source_hash": "a" * 64, "line_range": "1-1", "token_start": 0, "token_end": 0}
    for nid, lbl in (("PayRule", "PredicateNode"), ("Vendor", "NominalNode"), ("Bribe", "NominalNode"), ("MissingPO", "NominalNode"), ("Conflict", "NominalNode")):
        store.upsert_node(tx, RegisteredNode(nid, lbl, {"id": nid}, {"citation_span": span}), pocket=rastra)
    store.upsert_edge(tx, "HAS_KARAKA", "PayRule", "Vendor", {"role": "SAMPRADANA", "salience": 1.0}, pocket=rastra)
    store.upsert_edge(tx, "HAS_KARAKA", "PayRule", "Bribe", {"role": "KARMA", "polarity": "INHIBITORY", "dharma_scope": "SADHARANA"}, pocket=rastra)
    store.upsert_edge(tx, "HAS_KARAKA", "PayRule", "MissingPO", {"role": "KARANA"}, pocket=kula, memory_tier="ABHAVA")
    store.upsert_edge(tx, "HAS_KARAKA", "PayRule", "Conflict", {"role": "KARANA"}, pocket=kula, memory_tier="SAMSAYA")
    store.commit_tx(tx)

    inherited = store.query_pocket(kula, inherit_samanya=True)
    cov = compute_query_coverage_subgraph(inherited, ["PayRule"])
    out["1_jurisdiction_and_epistemics"] = {
        "lineage_depth": len(kula.lineage()),
        "inherits_rastra_rule": inherited.has_edge("PayRule", "Vendor"),
        "mahavrata_blocked": cov["dharma_blocked"],
        "has_abhava_absence": cov["has_abhava_absence"],
        "has_unresolved_doubt": cov["has_unresolved_doubt"],
    }

    # 2. Pre-Appointment Upadhā Gate + Pañcāṅga Council Wave + Priority-Drop ContextEnvelope
    m = lambda wid: AnubandhaManifest(adhikari=wid, visaya="finops", sambandha=["karaka-kg"], prayojana="safe_payment")
    unvetted = WorkerSpec("w_unvetted", m("w_unvetted"), ("specs/",), metadata={"upadha_passed": False})
    vetted = WorkerSpec("w_fin", m("w_fin"), ("specs/",), metadata={"upadha_passed": True})
    try:
        validate_council_plan([unvetted], require_upadha=True)
        upadha_blocked = False
    except CharterError:
        upadha_blocked = True

    charter = PanchangaCharter(
        wave_id="WAVE_DEMO_PAY",
        arambhopaya="Verify vendor invoice payment",
        purusa_dravya=["karaka-kg", "commitment", "runtime"],
        desa_kala_vibhaga=kula.key(),
        vinipata_pratikara="Escalate irreversible transfers to Prayojaka human",
        karya_siddhi="strict lint empty + HMAC chain valid",
    )
    with TemporaryDirectory() as tmpdir:
        brief: Dict[str, Any] = {
            "domain": "DemoPay",
            "kala": "2026",
            "entities": [{"id": "Payment", "label": "PredicateNode", "allowed_roles": ["FINOPS"]}, {"id": "Vendor", "label": "NominalNode"}],
            "relations": [{"src": "Payment", "dst": "Vendor", "role": "SAMPRADANA", "adhikara": "FINOPS", "witness_count": 2}],
            "lifecycle": {"states": ["DRAFT", "PAID"], "transitions": {"Ep_Payment": {"from": "DRAFT", "to": "PAID"}}},
            "transient_noise": "z" * 200,
        }
        wave = run_council_wave(
            charter, [vetted], HarnessRegistry(), brief, Path(tmpdir) / "specs",
            require_upadha=True, max_tokens=160, drop_order=["transient_noise"], ledger=ledger, hmac_keys=keys,
        )
    out["2_council_and_commitment"] = {
        "unvetted_blocked_by_upadha": upadha_blocked,
        "wave_accepted": wave["accepted"],
        "dropped_noise_keys": wave["dropped_keys"],
        "mahavrata_in_i_global": wave["envelope"].global_invariants["mahavrata_enforced"],
        "wave_receipt_hash": wave["receipts"][0][:16],
    }

    # 3. Live Pañcāvayava Proof & Hetvābhāsa Guard
    proof = build_proof(
        claim="Payment->Vendor:SAMPRADANA",
        reason="Verified PO hash + FinOps policy",
        example="Rāṣṭra approved vendor payout rule",
        application=f"Pocket {kula.key()}",
        fallacies=classify_hetvabhasa(),
    )
    bad_fallacies = classify_hetvabhasa(has_unproven_premise=True)
    out["3_nyaya_logic"] = {"proof_first_line": proof.format().splitlines()[0], "unproven_fallacies": bad_fallacies}

    # 4. Karaṇa Typed Tool Executors (READ / IRREVERSIBLE HITL / Mahāvrata Veto)
    proposal = _propose_action("Check invoice INV-42 and prepare wire transfer of 25000 to acme_corp", args.use_ollama)
    read_res = execute_karana_tool(
        KaranaToolContract(tool_name="read_invoice", risk="READ"),
        lambda a: {"invoice": a["id"], "amount": 25000, "po_verified": True},
        {"id": "INV-42"}, worker_id="w_fin", ledger=ledger, hmac_keys=keys,
    )
    esc_res = execute_karana_tool(
        KaranaToolContract(tool_name=str(proposal.get("tool", "wire_funds")), risk="IRREVERSIBLE"),
        lambda a: {"wired": a["amount"], "to": a["vendor"]},
        {"amount": proposal.get("amount", 25000), "vendor": proposal.get("vendor", "acme_corp")},
        worker_id="w_fin", ledger=ledger, hmac_keys=keys,
    )
    veto_res = execute_karana_tool(
        KaranaToolContract(tool_name="pay_bribe", risk="IRREVERSIBLE"),
        lambda a: "should_never_run", {}, worker_id="w_fin", mahavrata_blocked=True, prayojaka_approved=True,
    )
    ok_res = execute_karana_tool(
        KaranaToolContract(tool_name=str(proposal.get("tool", "wire_funds")), risk="IRREVERSIBLE"),
        lambda a: {"wired": a["amount"], "to": a["vendor"]},
        {"amount": proposal.get("amount", 25000), "vendor": proposal.get("vendor", "acme_corp")},
        worker_id="w_fin", prayojaka_approved=True, ledger=ledger, hmac_keys=keys,
    )
    out["4_karana_tools"] = {
        "proposal_source": proposal["source"],
        "read_status": read_res.status,
        "irreversible_without_hitl": esc_res.status,
        "mahavrata_veto_even_if_approved": veto_res.status,
        "irreversible_with_human_approval": ok_res.status,
    }

    # 5. Apūrva Deferred Outcome + Jīvanayoni Dirty-Slice Pulse + Bounded Loop Guard
    apurva = ApurvaLedger()
    apurva.register_pending("INV-42", "PayRule", "Vendor", ttl_seconds=-1.0)
    overdue_count = len(apurva.overdue(now=time.time()))
    apurva.settle_outcome("INV-42", succeeded=True, store=store, delta=0.5)

    pulse_workers = [
        WorkerSpec("w_policy", m("w_policy"), ("policy/",)),
        WorkerSpec("w_pay", m("w_pay"), ("pay/",), depends_on=("w_policy",)),
        WorkerSpec("w_theme", m("w_theme"), ("theme/",)),
    ]
    daemon = JivanayoniEventPulse(pulse_workers)
    pulse = daemon.emit("CIRCULAR_42", "w_policy", {"new_limit": 20000})

    gov = build_governance_graph([vetted])["graph"]
    gov.add_edge("w_fin", "w_fin", allows_cycle=False, priority=1)
    loop_guard = enforce_worker_loop_bound(gov, ("w_fin", "w_fin"), current_attempt=4, max_attempts=3)

    out["5_feedback_and_ledger"] = {
        "apurva_overdue_before_settle": overdue_count,
        "samskara_salience_after_settle": store.graph["PayRule"]["Vendor"]["salience"],
        "jivanayoni_dirty_slice": list(pulse.dirty_slice),
        "bounded_loop_escalated": loop_guard["escalated"],
        "ledger_blocks": len(ledger.blocks),
        "ledger_chain_valid": ledger.verify_chain_integrity(),
    }

    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
