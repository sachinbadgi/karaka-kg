"""Layer 2c: Projects verified G_micro facts and G_macro rules into symphony-svts What/How/When specs."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set
import networkx as nx


def _extract_pocket_meta(pocket_key: str, kalas: Set[str], adhikaras: Set[str]) -> None:
    parts = pocket_key.split("|") if pocket_key else []
    if len(parts) >= 2 and parts[1]:
        kalas.add(parts[1])
    if len(parts) >= 3 and "@" in parts[2]:
        hat = parts[2].split("@", 1)[1].split("#", 1)[0].strip()
        if hat and hat != "default":
            adhikaras.add(hat)


def emit_svts_specs(
    g_micro: nx.DiGraph,
    domain: str = "KarakaDomain",
    lifecycle: Optional[Dict[str, Any]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Projects verified G_micro nodes/edges into strict symphony-svts what, how & when dicts."""
    what_nodes: List[Dict[str, Any]] = []
    what_edges: List[Dict[str, Any]] = []
    how_nodes: List[Dict[str, Any]] = [{"id": "Role_Reader", "type": "Role", "role": "READER"}]
    how_edges: List[Dict[str, Any]] = []
    bindings: List[Dict[str, Any]] = []
    kalas: Set[str] = set()
    adhikaras: Set[str] = set()
    pred_ids: List[str] = [n for n, d in g_micro.nodes(data=True) if str(d.get("label", "")) == "PredicateNode"]
    pred_set: Set[str] = set(pred_ids)
    first_pred: Optional[str] = pred_ids[0] if pred_ids else None
    has_restricted = False

    def _target_ep(src: str, dst: str) -> str:
        if src in pred_set:
            return f"Ep_{src}"
        if dst in pred_set:
            return f"Ep_{dst}"
        return f"Ep_{first_pred}" if first_pred is not None else f"Ep_{src}"

    for nid, data in g_micro.nodes(data=True):
        _extract_pocket_meta(str(data.get("pocket_key", "")), kalas, adhikaras)
        if str(data.get("label", "")) != "PredicateNode":
            continue
        ep_id, req_id = f"Ep_{nid}", f"Req_{nid}"
        roles: List[str] = list(dict.fromkeys(data.get("allowed_roles") or []))
        for _, _, odata in g_micro.out_edges(nid, data=True):
            for role in odata.get("allowed_roles") or []:
                if role not in roles:
                    roles.append(role)
        ep_node: Dict[str, Any] = {
            "id": ep_id,
            "type": "ApiEndpointState",
            "endpoint": f"/karaka/predicate/{nid}",
            "method": "get",
            "expect_status": 200,
        }
        if roles:
            ep_node["allowed_roles"] = roles
            has_restricted = True
            how_edges.append({"source": "Role_ANONYMOUS", "target": ep_id, "relation": "BLOCKED_BY", "invariant": {"expect_status": 403}})
        how_nodes.append(ep_node)
        how_edges.append({"source": "Role_Reader", "target": ep_id, "relation": "TRANSITIONS_TO"})
        what_nodes.append({"id": req_id, "type": "Requirement", "source_ref": nid})
        bindings.append({"what_id": req_id, "how_targets": [ep_id], "channel": "api", "inputs": {"predicate_id": nid}, "invariant": {"expect_status": 200}})

    seen_roles = {n["id"] for n in how_nodes}
    if has_restricted and "Role_ANONYMOUS" not in seen_roles:
        how_nodes.append({"id": "Role_ANONYMOUS", "type": "Role", "role": "ANONYMOUS"})
        seen_roles.add("Role_ANONYMOUS")

    for src, dst, edata in g_micro.edges(data=True):
        _extract_pocket_meta(str(edata.get("pocket_key", "")), kalas, adhikaras)
        rel = str(edata.get("rel_type", "HAS_KARAKA"))
        status = edata.get("verification_status")
        if edata.get("memory_tier") == "SAMSAYA" or status == "SAMSAYA":
            req_id = f"Req_{src}_{rel}_{dst}"
            what_nodes.append({"id": req_id, "type": "Requirement", "status": "SAMSAYA_DOUBT", "source_ref": src, "target_ref": dst})
            bindings.append({"what_id": req_id, "how_targets": [_target_ep(src, dst)], "channel": "api", "inputs": {"target_id": dst, "rel_type": rel}, "invariant": {"expect_status": 200}})
            continue
        if status != "VERIFIED":
            continue
        is_badha = edata.get("polarity") == "INHIBITORY" or rel == "BADHA_VETO"
        rule_id = f"Rule_{src}_{rel}_{dst}"
        rule_node: Dict[str, Any] = {
            "id": rule_id,
            "type": "Rule",
            "sutra_ref": edata.get("sutra_ref", ""),
            "field": "rel_type",
            "op": "ne" if is_badha else "eq",
            "value": rel,
            "on_fail": {"expect_status": 422},
        }
        if is_badha:
            rule_node["polarity"] = "INHIBITORY"
            if dst in pred_set or src in pred_set:
                target_req = f"Req_{dst}" if dst in pred_set else f"Req_{src}"
                what_edges.append({"source": rule_id, "target": target_req, "relation": "CONTRASTS_WITH"})
        what_nodes.append(rule_node)
        bindings.append({"what_id": rule_id, "how_targets": [_target_ep(src, dst)], "channel": "api", "inputs": {"target_id": dst, "rel_type": rel}, "invariant": {"expect_status": 200}})

    for hat in sorted(adhikaras):
        rid = f"Role_{hat}"
        if rid not in seen_roles and hat.upper() not in {"READER", "ANONYMOUS"}:
            how_nodes.append({"id": rid, "type": "Role", "role": hat.upper()})
            seen_roles.add(rid)

    lc = lifecycle or {"states": ["STAGED", "VERIFIED"], "transitions": {}}
    for act, spec_t in (lc.get("transitions") or {}).items():
        if not isinstance(spec_t, dict):
            continue
        for st in lc.get("states", []):
            if st != spec_t.get("from"):
                what_nodes.append({"id": f"{act}_{st}_Blocked", "type": "Rule", "field": "state", "op": "ne", "value": st, "state_precondition": st, "action_target": act, "expect_status": 409, "on_fail": {"expect_status": 409}})

    epochs = sorted(kalas)
    when_nodes = [{"id": f"Epoch_{ep}", "type": "Epoch", "kala": ep} for ep in epochs]
    return {
        "how": {"domain": domain, "nodes": how_nodes, "edges": how_edges, "lifecycle": lc},
        "what": {"domain": f"{domain}What", "nodes": what_nodes, "edges": what_edges, "bindings": bindings},
        "when": {"domain": f"{domain}When", "epochs": epochs, "nodes": when_nodes, "edges": []},
    }
