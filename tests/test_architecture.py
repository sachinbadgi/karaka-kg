"""ArchUnit-style DAG isolation and LOC budget tests for unified karaka-kg core."""

from pathlib import Path
from pytest_archon import archrule

import karaka_kg

BANNED_LLM_LIBS = (
    "openai",
    "openai.*",
    "anthropic",
    "anthropic.*",
    "google.genai",
    "google.genai.*",
    "litellm",
    "litellm.*",
    "httpx",
    "httpx.*",
    "requests",
    "requests.*",
)

BANNED_NET_LIBS = (*BANNED_LLM_LIBS, "urllib", "urllib.*", "http", "http.*")
FORBIDDEN_FACTORY_REIMPLS = (
    "def build_kg",
    "def validate_dag",
    "def verify_dominator_guards",
    "def diagnose_failure",
    "def compute_query_coverage_subgraph",
)

LAYER_BUDGETS = {
    "schema": 440,
    "validator": 450,
    "store": 270,
    "svts_core": 850,
    "svts": 350,
    "commitment": 260,
    "mapper": 250,
    "eog": 350,
    "factory": 380,
    "orchestrator": 300,
    "runtime": 380,
}

FACTORY_MODULE_CAPS = {"charter.py": 80, "context_gate.py": 80, "contracts.py": 90, "witness.py": 70, "council.py": 200}


def _count_loc(directory: Path) -> int:
    return sum(
        1
        for py_file in directory.rglob("*.py")
        for line in py_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    )


def _count_file_loc(path: Path) -> int:
    return sum(1 for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#"))


def test_layer1_schema_isolation():
    """Layer 1 (schema) must not import upper layers, pytest, or LLM/HTTP libs."""
    (
        archrule("layer1_schema_isolation")
        .match("karaka_kg.schema", "karaka_kg.schema.*")
        .should_not_import(
            "karaka_kg.validator", "karaka_kg.validator.*",
            "karaka_kg.store", "karaka_kg.store.*",
            "karaka_kg.svts_core", "karaka_kg.svts_core.*",
            "karaka_kg.svts", "karaka_kg.svts.*",
            "karaka_kg.mapper", "karaka_kg.mapper.*",
            "karaka_kg.eog", "karaka_kg.eog.*",
            "karaka_kg.factory", "karaka_kg.factory.*",
            "karaka_kg.orchestrator", "karaka_kg.orchestrator.*",
            "pytest", "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer2_validator_purity_and_isolation():
    """Layer 2a (validator) must remain 100% deterministic with zero LLM/network or upper-layer imports."""
    (
        archrule("layer2_validator_isolation")
        .match("karaka_kg.validator", "karaka_kg.validator.*")
        .should_not_import(
            "karaka_kg.store", "karaka_kg.store.*",
            "karaka_kg.svts_core", "karaka_kg.svts_core.*",
            "karaka_kg.svts", "karaka_kg.svts.*",
            "karaka_kg.mapper", "karaka_kg.mapper.*",
            "karaka_kg.eog", "karaka_kg.eog.*",
            "karaka_kg.factory", "karaka_kg.factory.*",
            "karaka_kg.orchestrator", "karaka_kg.orchestrator.*",
            "pytest", "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer2_store_isolation():
    """Layer 2b (store) may reuse pure svts_core.graph primitives, never svts, mapper, eog, factory, orchestrator, or LLM libs."""
    (
        archrule("layer2_store_isolation")
        .match("karaka_kg.store", "karaka_kg.store.*")
        .should_not_import(
            "karaka_kg.svts_core.dual_graph", "karaka_kg.svts_core.schema", "karaka_kg.svts_core.solver", "karaka_kg.svts_core.spec_lint",
            "karaka_kg.svts", "karaka_kg.svts.*",
            "karaka_kg.mapper", "karaka_kg.mapper.*",
            "karaka_kg.eog", "karaka_kg.eog.*",
            "karaka_kg.factory", "karaka_kg.factory.*",
            "karaka_kg.orchestrator", "karaka_kg.orchestrator.*",
            "pytest", "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer2_svts_core_purity_and_isolation():
    """Layer 2c₀ (svts_core) must stay pure deterministic with zero Playwright, tree-sitter, pytest, or LLM libs."""
    (
        archrule("layer2_svts_core_isolation")
        .match("karaka_kg.svts_core", "karaka_kg.svts_core.*")
        .should_not_import(
            "karaka_kg.store", "karaka_kg.store.*",
            "karaka_kg.svts", "karaka_kg.svts.*",
            "karaka_kg.mapper", "karaka_kg.mapper.*",
            "karaka_kg.eog", "karaka_kg.eog.*",
            "karaka_kg.factory", "karaka_kg.factory.*",
            "karaka_kg.orchestrator", "karaka_kg.orchestrator.*",
            "symphony_svts", "symphony_svts.*",
            "playwright", "playwright.*",
            "tree_sitter", "tree_sitter.*",
            "pytest", "pytest.*",
            "pytest_archon", "pytest_archon.*",
            *BANNED_NET_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer2_svts_purity_and_isolation():
    """Layer 2c (svts) must remain deterministic and never import mapper, eog, factory, or orchestrator."""
    (
        archrule("layer2_svts_isolation")
        .match("karaka_kg.svts", "karaka_kg.svts.*")
        .should_not_import(
            "karaka_kg.mapper", "karaka_kg.mapper.*",
            "karaka_kg.eog", "karaka_kg.eog.*",
            "karaka_kg.factory", "karaka_kg.factory.*",
            "karaka_kg.orchestrator", "karaka_kg.orchestrator.*",
            "pytest", "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer3_mapper_cannot_bypass_validator_to_store():
    """Layer 3a (mapper) must never import store, svts_core, svts, eog, factory, or orchestrator directly."""
    (
        archrule("layer3_mapper_no_store")
        .match("karaka_kg.mapper", "karaka_kg.mapper.*")
        .should_not_import(
            "karaka_kg.store", "karaka_kg.store.*",
            "karaka_kg.svts_core", "karaka_kg.svts_core.*",
            "karaka_kg.svts", "karaka_kg.svts.*",
            "karaka_kg.eog", "karaka_kg.eog.*",
            "karaka_kg.factory", "karaka_kg.factory.*",
            "karaka_kg.orchestrator", "karaka_kg.orchestrator.*",
        )
        .check("karaka_kg")
    )


def test_layer3_eog_cannot_bypass_orchestrator_to_store():
    """Layer 3a (eog) must never import store, factory, or orchestrator directly."""
    (
        archrule("layer3_eog_no_store")
        .match("karaka_kg.eog", "karaka_kg.eog.*")
        .should_not_import(
            "karaka_kg.store", "karaka_kg.store.*",
            "karaka_kg.factory", "karaka_kg.factory.*",
            "karaka_kg.orchestrator", "karaka_kg.orchestrator.*",
        )
        .check("karaka_kg")
    )


def test_layer3_factory_isolation_and_purity():
    """Layer 3b₀ (factory) stays zero-LLM, zero-symphony_svts, with isolated charter/context_gate/witness."""
    (
        archrule("factory_charter_pure")
        .match("karaka_kg.factory.charter")
        .should_not_import(
            "karaka_kg.factory.context_gate", "karaka_kg.factory.witness", "karaka_kg.factory.council",
            "karaka_kg.schema", "karaka_kg.validator", "karaka_kg.store",
            "karaka_kg.svts_core", "karaka_kg.svts", "karaka_kg.mapper", "karaka_kg.eog", "karaka_kg.orchestrator",
            "symphony_svts", "symphony_svts.*", *BANNED_NET_LIBS,
        )
        .check("karaka_kg")
    )
    (
        archrule("factory_context_gate_isolated")
        .match("karaka_kg.factory.context_gate")
        .should_not_import(
            "karaka_kg.factory.witness", "karaka_kg.factory.council",
            "karaka_kg.mapper", "karaka_kg.mapper.*",
            "symphony_svts", "symphony_svts.*", *BANNED_NET_LIBS,
        )
        .check("karaka_kg")
    )
    (
        archrule("factory_witness_isolated")
        .match("karaka_kg.factory.witness")
        .should_not_import(
            "karaka_kg.factory.context_gate", "karaka_kg.factory.council",
            "karaka_kg.mapper", "karaka_kg.mapper.*",
            "symphony_svts", "symphony_svts.*", *BANNED_NET_LIBS,
        )
        .check("karaka_kg")
    )
    (
        archrule("factory_zero_llm_http")
        .match("karaka_kg.factory", "karaka_kg.factory.*")
        .should_not_import("symphony_svts", "symphony_svts.*", "karaka_kg.mapper", "karaka_kg.mapper.*", *BANNED_NET_LIBS)
        .check("karaka_kg")
    )
    factory_dir = Path(karaka_kg.__file__).parent / "factory"
    for py in factory_dir.glob("*.py"):
        text = py.read_text(encoding="utf-8")
        for sig in FORBIDDEN_FACTORY_REIMPLS:
            assert sig not in text, f"{py.name} must reuse svts_core/store instead of defining '{sig}'!"


def test_layer2_commitment_purity_and_isolation():
    """Layer 2d (commitment) stays pure deterministic with zero LLM/HTTP/scipy/numpy or upper-layer imports."""
    (
        archrule("layer2_commitment_isolation")
        .match("karaka_kg.commitment", "karaka_kg.commitment.*")
        .should_not_import(
            "karaka_kg.mapper", "karaka_kg.mapper.*",
            "karaka_kg.eog", "karaka_kg.eog.*",
            "karaka_kg.factory", "karaka_kg.factory.*",
            "karaka_kg.orchestrator", "karaka_kg.orchestrator.*",
            "scipy", "scipy.*", "numpy", "numpy.*", "pytest", "pytest.*",
            *BANNED_NET_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer4_runtime_purity_and_isolation():
    """Layer 4 (runtime) local agent shell stays zero-LLM/HTTP/Playwright/tree-sitter/symphony_svts."""
    (
        archrule("layer4_runtime_isolation")
        .match("karaka_kg.runtime", "karaka_kg.runtime.*")
        .should_not_import(
            "karaka_kg.mapper", "karaka_kg.mapper.*",
            "karaka_kg.eog", "karaka_kg.eog.*",
            "symphony_svts", "symphony_svts.*",
            "playwright", "playwright.*",
            "tree_sitter", "tree_sitter.*",
            "pytest", "pytest.*",
            *BANNED_NET_LIBS,
        )
        .check("karaka_kg")
    )


def test_lean_glue_code_budget():
    """Enforce strict LOC caps per layer and across unified src/karaka_kg/ core."""
    src_dir = Path(karaka_kg.__file__).parent
    for layer, cap in LAYER_BUDGETS.items():
        layer_dir = src_dir / layer
        assert layer_dir.exists(), f"Missing expected layer directory: {layer_dir}"
        loc = _count_loc(layer_dir)
        assert loc < cap, f"{layer} LOC budget exceeded! Expected < {cap}, found {loc}."

    factory_dir = src_dir / "factory"
    for name, cap in FACTORY_MODULE_CAPS.items():
        p = factory_dir / name
        assert p.exists(), f"Missing factory module: {p}"
        n = _count_file_loc(p)
        assert n < cap, f"factory/{name} LOC budget exceeded! Expected < {cap}, found {n}."

    total_loc = _count_loc(src_dir)
    assert total_loc < 3600, f"Total karaka_kg LOC budget exceeded! Expected < 3600, found {total_loc}."


def test_partitioned_memory_contracts():
    """Enforce 2-axis ContextPocket + MemoryTier separation in schema/ and store/."""
    from karaka_kg.schema.models import ContextPocket, MemoryTier

    assert set(MemoryTier.__args__) == {"PRAMA", "SMRTI", "SAMSKARA", "SAMSAYA", "ABHAVA", "VIKALPA", "VIPARYAYA", "PRAJNAPARADHA"}  # type: ignore[attr-defined]
    pocket = ContextPocket(sthala="bhu_loka/anupa", kala="kali_yuga/varsha", patra="rogi_001")
    assert pocket.key() == "bhu_loka/anupa|kali_yuga/varsha|rogi_001"
    (
        archrule("store_no_validator_dependency")
        .match("karaka_kg.store", "karaka_kg.store.*")
        .should_not_import("karaka_kg.validator", "karaka_kg.validator.*")
        .check("karaka_kg")
    )


def test_on_demand_ingestion_isolation():
    """Deterministic layers must never perform network/on-demand fetching."""
    (
        archrule("deterministic_no_network_fetch")
        .match("karaka_kg.schema*", "karaka_kg.validator*", "karaka_kg.store*", "karaka_kg.svts_core*", "karaka_kg.svts*", "karaka_kg.commitment*", "karaka_kg.factory*", "karaka_kg.runtime*")
        .should_not_import(*BANNED_NET_LIBS)
        .check("karaka_kg")
    )
