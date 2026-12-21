"""ArchUnit-style DAG isolation and LOC budget tests for karaka-kg."""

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

LAYER_BUDGETS = {
    "schema": 300,
    "validator": 450,
    "store": 250,
    "svts": 350,
    "mapper": 250,
    "eog": 350,
    "orchestrator": 250,
}


def _count_loc(directory: Path) -> int:
    return sum(
        1
        for py_file in directory.rglob("*.py")
        for line in py_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    )


def test_layer1_schema_isolation():
    """Layer 1 (schema) must not import upper layers, pytest, or LLM/HTTP libs."""
    (
        archrule("layer1_schema_isolation")
        .match("karaka_kg.schema", "karaka_kg.schema.*")
        .should_not_import(
            "karaka_kg.validator",
            "karaka_kg.validator.*",
            "karaka_kg.store",
            "karaka_kg.store.*",
            "karaka_kg.svts",
            "karaka_kg.svts.*",
            "karaka_kg.mapper",
            "karaka_kg.mapper.*",
            "karaka_kg.eog",
            "karaka_kg.eog.*",
            "karaka_kg.orchestrator",
            "karaka_kg.orchestrator.*",
            "pytest",
            "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer2_validator_purity_and_isolation():
    """Layer 2a (validator) must remain 100% deterministic with zero LLM, network, store, svts, or mapper imports."""
    (
        archrule("layer2_validator_isolation")
        .match("karaka_kg.validator", "karaka_kg.validator.*")
        .should_not_import(
            "karaka_kg.store",
            "karaka_kg.store.*",
            "karaka_kg.svts",
            "karaka_kg.svts.*",
            "karaka_kg.mapper",
            "karaka_kg.mapper.*",
            "karaka_kg.eog",
            "karaka_kg.eog.*",
            "karaka_kg.orchestrator",
            "karaka_kg.orchestrator.*",
            "pytest",
            "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer2_store_isolation():
    """Layer 2b (store) must not import svts, mapper, eog, orchestrator, or LLM libraries."""
    (
        archrule("layer2_store_isolation")
        .match("karaka_kg.store", "karaka_kg.store.*")
        .should_not_import(
            "karaka_kg.svts",
            "karaka_kg.svts.*",
            "karaka_kg.mapper",
            "karaka_kg.mapper.*",
            "karaka_kg.eog",
            "karaka_kg.eog.*",
            "karaka_kg.orchestrator",
            "karaka_kg.orchestrator.*",
            "pytest",
            "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer2_svts_purity_and_isolation():
    """Layer 2c (svts) must remain deterministic (zero LLM/HTTP libs) and never import mapper, eog, or orchestrator."""
    (
        archrule("layer2_svts_isolation")
        .match("karaka_kg.svts", "karaka_kg.svts.*")
        .should_not_import(
            "karaka_kg.mapper",
            "karaka_kg.mapper.*",
            "karaka_kg.eog",
            "karaka_kg.eog.*",
            "karaka_kg.orchestrator",
            "karaka_kg.orchestrator.*",
            "pytest",
            "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer3_mapper_cannot_bypass_validator_to_store():
    """Layer 3a (mapper) must never import store, svts, eog, or orchestrator directly."""
    (
        archrule("layer3_mapper_no_store")
        .match("karaka_kg.mapper", "karaka_kg.mapper.*")
        .should_not_import(
            "karaka_kg.store",
            "karaka_kg.store.*",
            "karaka_kg.svts",
            "karaka_kg.svts.*",
            "karaka_kg.eog",
            "karaka_kg.eog.*",
            "karaka_kg.orchestrator",
            "karaka_kg.orchestrator.*",
        )
        .check("karaka_kg")
    )


def test_layer3_eog_cannot_bypass_orchestrator_to_store():
    """Layer 3a (eog) must never import store directly (promoted insights commit via orchestrator)."""
    (
        archrule("layer3_eog_no_store")
        .match("karaka_kg.eog", "karaka_kg.eog.*")
        .should_not_import(
            "karaka_kg.store",
            "karaka_kg.store.*",
            "karaka_kg.orchestrator",
            "karaka_kg.orchestrator.*",
        )
        .check("karaka_kg")
    )


def test_lean_glue_code_budget():
    """Enforce strict LOC caps per layer and across src/karaka_kg/."""
    src_dir = Path(karaka_kg.__file__).parent
    for layer, cap in LAYER_BUDGETS.items():
        layer_dir = src_dir / layer
        assert layer_dir.exists(), f"Missing expected layer directory: {layer_dir}"
        loc = _count_loc(layer_dir)
        assert loc < cap, f"{layer} LOC budget exceeded! Expected < {cap}, found {loc}."

    total_loc = _count_loc(src_dir)
    assert total_loc < 2000, f"Total karaka_kg LOC budget exceeded! Expected < 2000, found {total_loc}."


def test_partitioned_memory_contracts():
    """Enforce 2-axis ContextPocket + MemoryTier separation in schema/ and store/."""
    from karaka_kg.schema.models import ContextPocket, MemoryTier

    assert set(MemoryTier.__args__) == {"PRAMA", "SMRTI", "SAMSKARA", "SAMSAYA", "VIKALPA", "PRAJNAPARADHA"}  # type: ignore[attr-defined]
    pocket = ContextPocket(sthala="bhu_loka/anupa", kala="kali_yuga/varsha", patra="rogi_001")
    assert pocket.key() == "bhu_loka/anupa|kali_yuga/varsha|rogi_001"
    (
        archrule("store_no_validator_dependency")
        .match("karaka_kg.store", "karaka_kg.store.*")
        .should_not_import("karaka_kg.validator", "karaka_kg.validator.*")
        .check("karaka_kg")
    )


def test_on_demand_ingestion_isolation():
    """Deterministic layers (schema, validator, store, svts) must never perform network/on-demand fetching."""
    (
        archrule("deterministic_no_network_fetch")
        .match("karaka_kg.schema*", "karaka_kg.validator*", "karaka_kg.store*", "karaka_kg.svts*")
        .should_not_import("urllib", "urllib.*", "http", "http.*", *BANNED_LLM_LIBS)
        .check("karaka_kg")
    )
