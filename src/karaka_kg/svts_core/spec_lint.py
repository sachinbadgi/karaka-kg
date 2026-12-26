"""Layer 2c₀: Pure YAML spec conflict & matrix completeness linter (zero pytest/tree-sitter/Playwright)."""

from pathlib import Path
from typing import Any, Dict, List

from karaka_kg.svts_core.dual_graph import API_TYPES, SVTSTypeRegistry, load_plugins
from karaka_kg.svts_core.schema import DomainSpec, _CONFLICT_KEYS, read_yaml


def _check_matrices(seen: Dict[str, Dict[str, Any]], edges: List[Any], bindings: List[Any], lifecycles: List[Dict[str, Any]], strict_completeness: bool = False) -> List[str]:
    errs: List[str] = []
    anon_ids = [nid for nid, n in seen.items() if n.get("type") == "Role" and str(n.get("role", "")).upper() == "ANONYMOUS"]
    blocked = {(e.get("source"), e.get("target")) for _, e in edges if e.get("relation") == "BLOCKED_BY"}
    restricted = [nid for nid, n in seen.items() if n.get("type") in API_TYPES and n.get("allowed_roles")]
    if strict_completeness and restricted and not anon_ids:
        errs.append("Auth matrix gap: allowed_roles used without ANONYMOUS Role")
    if anon_ids:
        for nid in restricted:
            if not any((aid, nid) in blocked for aid in anon_ids):
                errs.append(f"Auth matrix gap: anonymous role missing BLOCKED_BY -> '{nid}'")
    tagged_409 = {(n.get("state_precondition"), n.get("action_target") or nid) for nid, n in seen.items() if n.get("expect_status") == 409 and n.get("state_precondition")}
    tagged_409 |= {((e.get("invariant") or {}).get("state_precondition") or e.get("state_precondition"), e.get("target")) for _, e in edges if (e.get("invariant") or {}).get("expect_status") == 409}
    tagged_409 |= {((b.invariant or {}).get("state_precondition"), t) for _, b in bindings if (b.invariant or {}).get("expect_status") == 409 for t in b.how_targets}
    any_409 = {t for _, b in bindings if (b.invariant or {}).get("expect_status") == 409 for t in b.how_targets} | {e.get("target") for _, e in edges if (e.get("invariant") or {}).get("expect_status") == 409}
    if strict_completeness and not lifecycles:
        errs.append("Lifecycle matrix gap: missing lifecycle declaration")
    for lc in lifecycles:
        states, trans = lc.get("states", []), lc.get("transitions", {})
        for act, spec_t in trans.items():
            invalid = [st for st in states if st != spec_t.get("from")]
            for st in invalid:
                has_pair = (st, act) in tagged_409 or f"{act}_{st}_Blocked" in seen or (len(invalid) == 1 and (act in any_409 or f"{act}Premature" in seen))
                if not has_pair:
                    errs.append(f"Lifecycle matrix gap: invalid ({st}, {act}) missing 409 Rule/BLOCKED_BY")
    if strict_completeness:
        re_ids = {e.get(k) for _, e in edges if e.get("relation") in ("CONTRASTS_WITH", "BLOCKED_BY") for k in ("source", "target")}
        fail_bs = {b.what_id for _, b in bindings if int((b.invariant or {}).get("expect_status", 200)) >= 400 or (b.invariant or {}).get("expect_alert")}
        errs.extend(f"Rule completeness gap: '{nid}' lacks field+op/conditions or 4xx binding" for nid, n in seen.items() if n.get("type") == "Rule" and not any(n.get(k) for k in ("constraint", "constraints", "conditions", "field")) and nid not in re_ids and nid not in fail_bs)
        errs.extend(f"Dual-path Rule gap: '{nid}' uses legacy constraint or redundant manual 4xx binding" for nid, n in seen.items() if n.get("type") == "Rule" and (((n.get("constraint") or n.get("constraints")) and not (n.get("field") and n.get("op"))) or (n.get("field") and n.get("op") and nid in fail_bs)))
    return errs


def lint_spec_directory(directory: str, pattern: str = "**/*.yaml", strict_completeness: bool = False) -> List[str]:
    """Detects conflicting node definitions and matrix completeness gaps across modular story YAML files."""
    seen, sources, edges, bindings, lifecycles, errors, when_ids = {}, {}, [], [], [], [], set()
    treg, loaded_plugins = SVTSTypeRegistry(), set()
    load_plugins((), type_reg=treg, trusted_prefixes=("karaka_kg.", "symphony_svts."))
    paths = sorted(Path(directory).glob(pattern))
    if strict_completeness and not paths:
        errors.append(f"Empty spec directory: no YAML files found in {directory}")
    for path in paths:
        raw = read_yaml(path)
        spec = DomainSpec(domain=raw.get("domain", path.stem), **{k: v for k, v in raw.items() if k != "domain"})
        new_p = [p for p in spec.plugins if p not in loaded_plugins]
        if new_p:
            try:
                load_plugins(new_p, type_reg=treg, trusted_prefixes=("karaka_kg.", "symphony_svts."))
            except ModuleNotFoundError as exc:
                missing = exc.name or ""
                if not missing.startswith("symphony_svts"):
                    raise
            loaded_plugins.update(new_p)
        layer = str(raw.get("layer") or "").lower()
        is_how = layer == "how" or (not layer and path.stem.startswith("how"))
        is_what = layer == "what" or (not layer and path.stem.startswith("what"))
        is_when = layer == "when" or (not layer and path.stem.startswith("when"))
        if strict_completeness:
            if is_what and (not spec.nodes or not spec.bindings):
                errors.append(f"{path}: Empty what spec: requires non-empty nodes and bindings")
            elif is_how and not spec.nodes:
                errors.append(f"{path}: Empty how spec: requires non-empty nodes")
            elif is_when and not (raw.get("epochs") or spec.nodes or spec.temporal_baselines):
                errors.append(f"{path}: Empty when spec: requires non-empty epochs or nodes")
        edges.extend((path, e) for e in spec.edges)
        bindings.extend((path, b) for b in spec.bindings)
        if raw.get("lifecycle"):
            lifecycles.append(raw["lifecycle"])
        if spec.temporal_baselines:
            when_ids.update(spec.temporal_baselines.keys())
        for n in spec.nodes:
            if n.get("type") in {"Epoch", "Baseline", "Cutover", "EffectiveWindow"}:
                when_ids.add(n["id"])
            nid = n["id"]
            if nid not in seen:
                seen[nid] = dict(n)
                sources[nid] = path
            elif not (set(n.keys()) <= {"id", "properties"}):
                for k in _CONFLICT_KEYS:
                    if k in seen[nid] and k in n and seen[nid][k] != n[k]:
                        errors.append(f"{path}: Node '{nid}' conflicts on '{k}' ({seen[nid][k]!r} in {sources[nid]} vs {n[k]!r})")
                seen[nid] = {**seen[nid], **n}
            ntype = n.get("type")
            if is_how and ntype in treg.what_types:
                errors.append(f"{path}: What node '{nid}' ({ntype}) in how spec")
            elif is_what and ntype in treg.how_types:
                errors.append(f"{path}: How node '{nid}' ({ntype}) in what spec")
            if is_how and any(k in n for k in ("assert_payload", "expect_text", "expect_alert")):
                errors.append(f"{path}: How node '{nid}' embeds What assertion key")
            errors.extend(err for hook in treg.lint_hooks if (err := hook(n, path)))
    errors.extend(f"{p}: Dangling edge {e.get('source')} -> {e.get('target')}" for p, e in edges if e.get("source") not in seen or e.get("target") not in seen)
    errors.extend(f"{p}: Dangling binding {b.what_id} -> {b.how_targets}" for p, b in bindings if b.what_id not in seen or any(t not in seen for t in b.how_targets))
    errors.extend(f"{sources[nid]}: Unknown when_id '{n['when_id']}' on '{nid}'" for nid, n in seen.items() if n.get("when_id") and n["when_id"] not in when_ids)
    errors.extend(f"{p}: Unknown when_id '{b.when_id}' on binding '{b.what_id}'" for p, b in bindings if b.when_id and b.when_id not in when_ids)
    errors.extend(_check_matrices(seen, edges, bindings, lifecycles, strict_completeness=strict_completeness))
    return errors
