"""End-to-end tests for deterministic Problem Brief -> G_micro -> Audit -> Spec Bridge runner."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict

import pytest
import yaml

from karaka_kg.svts.bridge_runner import _ingest_brief, run_vision_to_specs

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _bian_fibo_lending_brief(include_badha: bool = True) -> Dict[str, Any]:
    entities = [
        {"id": "CorporateLoan", "label": "PredicateNode", "properties": {"fibo_class": "fibo-loan-ln-ln:Loan", "bian_domain": "CorporateLoan"}},
        {"id": "CollateralCheck", "label": "PredicateNode", "properties": {"bian_domain": "CollateralAssetAdministration"}},
        {"id": "LoanApprover", "label": "NominalNode", "properties": {"adhikara": "APPROVER"}},
        {"id": "LoanApplicant", "label": "NominalNode", "properties": {"adhikara": "APPLICANT"}},
    ]
    relations = [
        {
            "src": "CorporateLoan",
            "dst": "LoanApprover",
            "rel_type": "HAS_KARAKA",
            "role": "KARTA",
            "sutra_ref": "P.1.4.54",
            "adhikara": "APPROVER",
            "kala": "epoch_1_origination",
            "allowed_roles": ["LoanApprover"],
            "witness_count": 2,
        },
        {
            "src": "CorporateLoan",
            "dst": "LoanApplicant",
            "rel_type": "HAS_KARAKA",
            "role": "SAMPRADANA",
            "sutra_ref": "P.1.4.32",
            "adhikara": "APPLICANT",
            "kala": "epoch_1_origination",
            "allowed_roles": ["LoanApplicant"],
            "witness_count": 2,
        },
        {
            "src": "CollateralCheck",
            "dst": "CorporateLoan",
            "rel_type": "HAS_KARAKA",
            "role": "KARANA",
            "sutra_ref": "P.1.4.42",
            "adhikara": "APPROVER",
            "kala": "epoch_2_underwriting",
            "witness_count": 2,
        },
    ]
    if include_badha:
        entities.append({"id": "UnverifiedCollateral", "label": "NominalNode", "properties": {"status": "UNVERIFIED"}})
        relations.append(
            {
                "src": "UnverifiedCollateral",
                "dst": "CorporateLoan",
                "rel_type": "BADHA_VETO",
                "polarity": "INHIBITORY",
                "sutra_ref": "BADHA_COLLATERAL_01",
                "adhikara": "APPROVER",
                "kala": "epoch_2_underwriting",
                "pramana_type": "PRATYAKSA",
                "witness_count": 2,
            }
        )
    return {
        "domain": "BIAN_CommercialLending",
        "sthala": "us/ny/commercial_bank",
        "kala": "epoch_1_origination",
        "patra": "bank_underwriting",
        "min_witness_depth": 2,
        "entities": entities,
        "relations": relations,
        "lifecycle": {
            "states": ["APPLIED", "COLLATERAL_CHECK", "APPROVED", "REJECTED"],
            "transitions": {"APPLIED": ["COLLATERAL_CHECK"], "COLLATERAL_CHECK": ["APPROVED", "REJECTED"]},
        },
    }


def test_bian_fibo_lending_brief_emits_what_how_when_and_flags_badha(tmp_path: Path) -> None:
    brief = _bian_fibo_lending_brief(include_badha=True)
    summary = run_vision_to_specs(brief, tmp_path / "specs")

    assert summary["domain"] == "BIAN_CommercialLending"
    assert summary["node_count"] == 5
    assert summary["edge_count"] == 4
    assert set(summary["files"].keys()) == {"what", "how", "when"}

    for name, fpath in summary["files"].items():
        p = Path(fpath)
        assert p.exists() and p.name == f"{name}.yaml"
        loaded = yaml.safe_load(p.read_text(encoding="utf-8"))
        assert isinstance(loaded, dict)
        assert summary["spec_counts"][name] >= 1

    how_spec = yaml.safe_load(Path(summary["files"]["how"]).read_text(encoding="utf-8"))
    assert how_spec["lifecycle"]["states"] == ["APPLIED", "COLLATERAL_CHECK", "APPROVED", "REJECTED"]

    cov = summary["coverage"]
    assert len(cov["badha_vetoes"]) == 1
    assert cov["badha_vetoes"][0][0] == "UnverifiedCollateral"
    assert cov["badha_vetoes"][0][1] == "CorporateLoan"
    assert cov["is_complete"] is False
    assert "CorporateLoan" in cov["inhibited_nodes"]
    assert summary["pratipaksa_failed"] == ["CorporateLoan"]


def test_clean_lending_brief_is_complete_and_passes_pratipaksa(tmp_path: Path) -> None:
    brief = _bian_fibo_lending_brief(include_badha=False)
    summary = run_vision_to_specs(brief, tmp_path / "clean_specs")

    cov = summary["coverage"]
    assert cov["badha_vetoes"] == []
    assert cov["is_unified"] is True
    assert cov["coverage_ratio"] == 1.0
    assert cov["meets_depth"] is True
    assert cov["is_complete"] is True
    assert summary["pratipaksa_failed"] == []


def test_all_nodes_carry_deterministic_sha256_citation_span() -> None:
    brief = _bian_fibo_lending_brief(include_badha=True)
    g1 = _ingest_brief(brief).get_graph()
    g2 = _ingest_brief(brief).get_graph()

    assert set(g1.nodes()) == {e["id"] for e in brief["entities"]}
    for nid, data in g1.nodes(data=True):
        assert data["label"] in ("PredicateNode", "NominalNode")
        span1 = data.get("citation_span")
        span2 = g2.nodes[nid].get("citation_span")
        assert isinstance(span1, dict)
        assert span1["corpus_id"] == "brief:BIAN_CommercialLending"
        assert SHA256_RE.match(span1["source_hash"])
        assert span1 == span2

    for src, dst, edata in g1.edges(data=True):
        assert src in g1 and dst in g1
        espan = edata.get("citation_span")
        assert isinstance(espan, dict) and SHA256_RE.match(espan["source_hash"])


def test_dangling_relation_endpoint_rejected(tmp_path: Path) -> None:
    bad_brief = {
        "domain": "BadDomain",
        "entities": [{"id": "Loan", "label": "PredicateNode"}],
        "relations": [{"src": "Loan", "dst": "GhostEntity"}],
    }
    with pytest.raises(ValueError, match="missing endpoint"):
        run_vision_to_specs(bad_brief, tmp_path / "bad")
