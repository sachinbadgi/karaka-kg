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
    "mapper": 250,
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
    """Layer 1 (schema) must not import validator, store, mapper, orchestrator, or test/LLM libs."""
    (
        archrule("layer1_schema_isolation")
        .match("karaka_kg.schema", "karaka_kg.schema.*")
        .should_not_import(
            "karaka_kg.validator",
            "karaka_kg.validator.*",
            "karaka_kg.store",
            "karaka_kg.store.*",
            "karaka_kg.mapper",
            "karaka_kg.mapper.*",
            "karaka_kg.orchestrator",
            "karaka_kg.orchestrator.*",
            "pytest",
            "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer2_validator_purity_and_isolation():
    """Layer 2 (validator) must remain 100% deterministic with zero LLM, network, store, or mapper imports."""
    (
        archrule("layer2_validator_isolation")
        .match("karaka_kg.validator", "karaka_kg.validator.*")
        .should_not_import(
            "karaka_kg.store",
            "karaka_kg.store.*",
            "karaka_kg.mapper",
            "karaka_kg.mapper.*",
            "karaka_kg.orchestrator",
            "karaka_kg.orchestrator.*",
            "pytest",
            "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer2_store_isolation():
    """Layer 2b (store) must not import mapper, orchestrator, or LLM libraries."""
    (
        archrule("layer2_store_isolation")
        .match("karaka_kg.store", "karaka_kg.store.*")
        .should_not_import(
            "karaka_kg.mapper",
            "karaka_kg.mapper.*",
            "karaka_kg.orchestrator",
            "karaka_kg.orchestrator.*",
            "pytest",
            "pytest.*",
            *BANNED_LLM_LIBS,
        )
        .check("karaka_kg")
    )


def test_layer3_mapper_cannot_bypass_validator_to_store():
    """Layer 3a (mapper) must never import store directly (Propose -> Verify -> Commit invariant)."""
    (
        archrule("layer3_mapper_no_store")
        .match("karaka_kg.mapper", "karaka_kg.mapper.*")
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
    assert total_loc < 1400, f"Total karaka_kg LOC budget exceeded! Expected < 1400, found {total_loc}."
