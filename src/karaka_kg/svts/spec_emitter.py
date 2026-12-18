"""Layer 2c: Projects verified G_micro facts and G_macro rules into symphony-svts What/How specs."""

from __future__ import annotations

from typing import Any, Dict, List
import networkx as nx


def emit_svts_specs(g_micro: nx.DiGraph, domain: str = "KarakaDomain") -> Dict[str, Dict[str, Any]]:
    """Projects verified G_micro nodes/edges into symphony-svts compatible what & how dicts."""
    what_nodes: List[Dict[str, Any]] = []
    how_nodes: List[Dict[str, Any]] = [{"id": "Role_Reader", "type": "Role", "role": "READER"}]
    how_edges: List[Dict[str, Any]] = []
    bindings: List[Dict[str, Any]] = []

    for nid, data in g_micro.nodes(data=True):
        label = str(data.get("label", ""))
        if label == "PredicateNode":
            ep_id = f"Ep_{nid}"
            how_nodes.append(
                {
                    "id": ep_id,
                    "type": "ApiEndpointState",
                    "endpoint": f"/karaka/predicate/{nid}",
                    "method": "get",
                    "expect_status": 200,
                }
            )
            how_edges.append({"source": "Role_Reader", "target": ep_id, "relation": "TRANSITIONS_TO"})
            req_id = f"Req_{nid}"
            what_nodes.append({"id": req_id, "type": "Requirement", "source_ref": nid})
            bindings.append(
                {
                    "what_id": req_id,
                    "how_targets": [ep_id],
                    "channel": "api",
                    "inputs": {"predicate_id": nid},
                    "invariant": {"expect_status": 200},
                }
            )

    for src, dst, edata in g_micro.edges(data=True):
        if edata.get("verification_status") != "VERIFIED":
            continue
        rel = str(edata.get("rel_type", "HAS_KARAKA"))
        rule_id = f"Rule_{src}_{rel}_{dst}"
        what_nodes.append({"id": rule_id, "type": "Rule", "sutra_ref": edata.get("sutra_ref", "")})
        bindings.append(
            {
                "what_id": rule_id,
                "how_targets": [f"Ep_{src}"],
                "channel": "api",
                "inputs": {"target_id": dst, "rel_type": rel},
                "invariant": {"expect_status": 200},
            }
        )

    return {
        "how": {"domain": domain, "nodes": how_nodes, "edges": how_edges},
        "what": {"domain": f"{domain}What", "nodes": what_nodes, "edges": [], "bindings": bindings},
    }
