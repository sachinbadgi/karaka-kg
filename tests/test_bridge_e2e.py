"""Bridge v2 tests verifying emit_svts_specs() output and symphony-svts strict lint parity."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any, Dict

import networkx as nx
import yaml

from karaka_kg.schema.models import ContextPocket
from karaka_kg.store.graph_engine import build_kg
from karaka_kg.svts.spec_emitter import emit_svts_specs

SPEC_EMITTER_PATH = Path(__file__).resolve().parents[1] / "src" / "karaka_kg" / "svts" / "spec_emitter.py"
BANNED_IMPORTS = {"openai", "anthropic", "litellm", "httpx", "requests", "urllib", "http", "google"}


def _write_specs(tmp_path: Path, specs: Dict[str, Dict[str, Any]]) -> Path:
    out_dir = tmp_path / "specs"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in specs.items():
        (out_dir / f"{name}.yaml").write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return out_dir


def _build_rich_bian_fibo_graph() -> nx.DiGraph:
    span = {"corpus_id": "bian_fibo", "source_hash": "0" * 64, "line_range": "1", "token_start": 0, "token_end": 1}
    p_orig = ContextPocket("us/ny/bank", "epoch_1_origination", "underwriting", adhikara="APPROVER").key()
    p_app = ContextPocket("us/ny/bank", "epoch_1_origination", "underwriting", adhikara="APPLICANT").key()
    p_uw = ContextPocket("us/ny/bank", "epoch_2_underwriting", "underwriting", adhikara="RISK_OFFICER", norm_origin="DESACARA").key()
    return build_kg(
        nodes=[
            {"id": "CorporateLoan", "label": "PredicateNode", "pocket_key": p_orig, "allowed_roles": ["APPROVER"]},
            {"id": "DisburseLoan", "label": "PredicateNode", "pocket_key": p_uw},
            {"id": "LoanApprover", "label": "NominalNode", "pocket_key": p_orig},
            {"id": "LoanApplicant", "label": "NominalNode", "pocket_key": p_app},
            {"id": "UnverifiedCollateral", "label": "NominalNode", "pocket_key": p_uw},
            {"id": "UnclearLien", "label": "NominalNode", "pocket_key": p_uw},
        ],
        edges=[
            {
                "source": "CorporateLoan",
                "target": "LoanApprover",
                "rel_type": "HAS_KARAKA",
                "sutra_ref": "P.1.4.54",
                "verification_status": "VERIFIED",
                "pocket_key": p_orig,
                "citation_span": span,
            },
            {
                "source": "DisburseLoan",
                "target": "LoanApplicant",
                "rel_type": "HAS_KARAKA",
                "sutra_ref": "P.1.4.32",
                "verification_status": "VERIFIED",
                "allowed_roles": ["RISK_OFFICER"],
                "pocket_key": p_app,
                "citation_span": span,
            },
            {
                "source": "UnverifiedCollateral",
                "target": "CorporateLoan",
                "rel_type": "BADHA_VETO",
                "polarity": "INHIBITORY",
                "sutra_ref": "BADHA_COLLATERAL_01",
                "verification_status": "VERIFIED",
                "pocket_key": p_uw,
                "citation_span": span,
            },
            {
                "source": "CorporateLoan",
                "target": "UnclearLien",
                "rel_type": "HAS_KARAKA",
                "memory_tier": "SAMSAYA",
                "pocket_key": p_uw,
                "citation_span": span,
            },
        ],
    )


def test_simple_verified_graph_backwards_compat_and_when(tmp_path: Path) -> None:
    span = {"corpus_id": "gita", "line_range": "1.1", "token_start": 0, "token_end": 1}
    g = build_kg(
        nodes=[
            {"id": "P1", "label": "PredicateNode"},
            {"id": "N1", "label": "NominalNode"},
            {"id": "N2", "label": "NominalNode"},
        ],
        edges=[
            {"source": "P1", "target": "N1", "rel_type": "HAS_KARAKA", "verification_status": "VERIFIED", "citation_span": span},
            {"source": "N1", "target": "N2", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
        ],
    )
    specs = emit_svts_specs(g, domain="GitaSimple")
    assert set(specs.keys()) == {"how", "what", "when"}
    assert any(n["id"] == "Ep_P1" and n["type"] == "ApiEndpointState" for n in specs["how"]["nodes"])
    assert any(n["id"] == "Req_P1" and n["type"] == "Requirement" for n in specs["what"]["nodes"])
    assert any(n["id"] == "Role_Reader" and n["type"] == "Role" for n in specs["how"]["nodes"])
    assert not any(n["id"] == "Role_ANONYMOUS" for n in specs["how"]["nodes"])
    assert specs["how"]["lifecycle"] == {"states": ["STAGED", "VERIFIED"], "transitions": {}}
    assert specs["when"] == {"domain": "GitaSimpleWhen", "epochs": [], "nodes": [], "edges": []}
    assert len(specs["what"]["bindings"]) == 3
    ep_ids = {n["id"] for n in specs["how"]["nodes"] if n["type"] == "ApiEndpointState"}
    assert all(t in ep_ids for b in specs["what"]["bindings"] for t in b["how_targets"])
    _write_specs(tmp_path, specs)


def test_rich_bian_fibo_bridge_v2_semantics_and_lifecycle() -> None:
    g = _build_rich_bian_fibo_graph()
    lifecycle = {
        "states": ["APPLIED", "UNDERWRITTEN", "APPROVED"],
        "transitions": {
            "Ep_CorporateLoan": {"from": "APPLIED", "to": "UNDERWRITTEN"},
            "Ep_DisburseLoan": {"from": "UNDERWRITTEN", "to": "APPROVED"},
        },
    }
    specs = emit_svts_specs(g, domain="BIANFiboBridge", lifecycle=lifecycle)
    assert specs == emit_svts_specs(g, domain="BIANFiboBridge", lifecycle=lifecycle)

    how_nodes = {n["id"]: n for n in specs["how"]["nodes"]}
    assert {"Role_Reader", "Role_ANONYMOUS", "Role_APPROVER", "Role_APPLICANT", "Role_RISK_OFFICER"} <= set(how_nodes)
    assert how_nodes["Role_RISK_OFFICER"]["role"] == "RISK_OFFICER"
    assert how_nodes["Ep_CorporateLoan"]["allowed_roles"] == ["APPROVER"]
    assert how_nodes["Ep_DisburseLoan"]["allowed_roles"] == ["RISK_OFFICER"]

    blocked_403 = {(e["source"], e["target"]) for e in specs["how"]["edges"] if e["relation"] == "BLOCKED_BY" and e["invariant"]["expect_status"] == 403}
    assert blocked_403 == {("Role_ANONYMOUS", "Ep_CorporateLoan"), ("Role_ANONYMOUS", "Ep_DisburseLoan")}

    what_nodes = {n["id"]: n for n in specs["what"]["nodes"]}
    badha = what_nodes["Rule_UnverifiedCollateral_BADHA_VETO_CorporateLoan"]
    assert badha["type"] == "Rule" and badha["polarity"] == "INHIBITORY"
    assert badha["field"] == "rel_type" and badha["op"] == "ne" and badha["on_fail"] == {"expect_status": 422}
    assert {"source": badha["id"], "target": "Req_CorporateLoan", "relation": "CONTRASTS_WITH"} in specs["what"]["edges"]

    samsaya = what_nodes["Req_CorporateLoan_HAS_KARAKA_UnclearLien"]
    assert samsaya["type"] == "Requirement" and samsaya["status"] == "SAMSAYA_DOUBT"

    expected_409 = {
        ("UNDERWRITTEN", "Ep_CorporateLoan"),
        ("APPROVED", "Ep_CorporateLoan"),
        ("APPLIED", "Ep_DisburseLoan"),
        ("APPROVED", "Ep_DisburseLoan"),
    }
    emitted_409 = {
        (n["state_precondition"], n["action_target"])
        for n in specs["what"]["nodes"]
        if n.get("expect_status") == 409
    }
    assert expected_409 == emitted_409

    assert specs["when"]["domain"] == "BIANFiboBridgeWhen"
    assert specs["when"]["epochs"] == ["epoch_1_origination", "epoch_2_underwriting"]
    assert [n["id"] for n in specs["when"]["nodes"]] == ["Epoch_epoch_1_origination", "Epoch_epoch_2_underwriting"]


def test_list_transitions_and_role_dedup_safe() -> None:
    g = build_kg(
        nodes=[
            {"id": "P1", "label": "PredicateNode", "pocket_key": "s|k1|p@READER", "allowed_roles": ["READER"]},
            {"id": "N1", "label": "NominalNode", "pocket_key": "s|k1|p@anonymous"},
        ],
        edges=[],
    )
    lc = {"states": ["A", "B"], "transitions": {"A": ["B"]}}
    specs = emit_svts_specs(g, domain="EdgeCase", lifecycle=lc)
    role_ids = [n["id"] for n in specs["how"]["nodes"] if n["type"] == "Role"]
    assert len(role_ids) == len(set(role_ids))
    assert specs["how"]["lifecycle"] == lc


def test_spec_emitter_purity_and_loc_budget() -> None:
    src = SPEC_EMITTER_PATH.read_text(encoding="utf-8")
    loc = sum(1 for line in src.splitlines() if line.strip() and not line.strip().startswith("#"))
    assert loc <= 125, f"spec_emitter.py LOC {loc} exceeds 125"
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in BANNED_IMPORTS
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in BANNED_IMPORTS
