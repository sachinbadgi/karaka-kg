"""Layer 2a: Citation Bridge formal invariants I1-I5."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, Tuple

from karaka_kg.schema.models import CitationSpan


@dataclass
class CorpusDocument:
    """In-memory verified source edition with deterministic SHA-256 digest."""

    corpus_id: str
    lines: List[List[str]]
    sha256: str = ""

    def __post_init__(self) -> None:
        if not self.sha256:
            raw = "\n".join(" ".join(toks) for toks in self.lines)
            self.sha256 = hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def slice_tokens(self, line_range: str, token_start: int, token_end: int) -> List[str]:
        parts = str(line_range).split("-")
        try:
            l1 = int(parts[0])
            l2 = int(parts[1]) if len(parts) > 1 else l1
        except ValueError:
            return []
        if l1 < 1 or l2 > len(self.lines) or l1 > l2:
            return []
        tokens = [tok for idx in range(l1 - 1, l2) for tok in self.lines[idx]]
        if token_start < 0 or token_end < token_start or token_end >= len(tokens):
            return []
        return tokens[token_start : token_end + 1]


class WitnessVariant(Protocol):
    def supports_reading(self, lemma: str, vibhakti: str) -> bool: ...
    def alters_vibhakti(self, vibhakti: str) -> bool: ...


class CorpusStoreProtocol(Protocol):
    def get_document(self, corpus_id: str) -> Optional[CorpusDocument]: ...
    def get_variants(self, span: CitationSpan) -> List[WitnessVariant]: ...


class SandhiVerifierProtocol(Protocol):
    def matches_inflection(self, tokens: List[str], lemma: str, vibhakti: str, vacana: str, linga: str) -> bool: ...


def verify_citation_bridge(
    edge: Dict[str, Any],
    corpus_store: CorpusStoreProtocol,
    sutra_index: Dict[str, Dict[str, Any]],
    sandhi_verifier: SandhiVerifierProtocol,
) -> Tuple[bool, str, List[str]]:
    """Validates Citation Bridge invariants I1-I5 for a candidate kāraka edge."""
    diagnostics: List[str] = []
    np_span: Optional[CitationSpan] = edge.get("citation_span")
    pred_span: Optional[CitationSpan] = edge.get("predicate_span")
    sutra_ref: str = str(edge.get("sutra_ref") or "")
    source_hash: str = str(edge.get("source_hash") or "")

    # I1: Provenance completeness and corpus SHA-256 verification
    if not np_span or not pred_span or not sutra_ref or not source_hash:
        return False, "REJECTED", ["I1_FAILED: Null citation span, sutra_ref, or source_hash."]
    if np_span.corpus_id != pred_span.corpus_id:
        return False, "REJECTED", ["I1_FAILED: Predicate and argument spans reference different corpora."]

    doc = corpus_store.get_document(np_span.corpus_id)
    if doc is None or doc.sha256 != source_hash or (np_span.source_hash and np_span.source_hash != doc.sha256):
        return False, "REJECTED", ["I1_FAILED: Unknown corpus_id or SHA-256 hash mismatch."]

    # I2: Bounded contiguous span grounding
    pred_tokens = doc.slice_tokens(pred_span.line_range, pred_span.token_start, pred_span.token_end)
    np_tokens = doc.slice_tokens(np_span.line_range, np_span.token_start, np_span.token_end)
    if not pred_tokens or not np_tokens:
        return False, "REJECTED", ["I2_FAILED: Out-of-bounds or empty token slice."]

    # I3: Morphological sandhi-split equivalence
    np = edge["target_np"]
    if not sandhi_verifier.matches_inflection(np_tokens, np["lemma"], np["vibhakti"], np["vacana"], np["linga"]):
        return False, "REJECTED", [f"I3_FAILED: NP slice {np_tokens!r} does not derive ({np['lemma']}, {np['vibhakti']})."]

    # I4: Canonical sutra authority & role compatibility
    sutra = sutra_index.get(sutra_ref)
    if sutra is None:
        return False, "REJECTED", [f"I4_FAILED: Unknown Astadhyayi sutra '{sutra_ref}'."]
    if edge["role"] not in sutra.get("permitted_karakas", []):
        return False, "REJECTED", [f"I4_FAILED: Sutra {sutra_ref} does not permit karaka role {edge['role']}."]

    # I5: Cross-witness apparatus consistency
    variants = corpus_store.get_variants(np_span)
    if variants:
        if not any(v.supports_reading(np["lemma"], np["vibhakti"]) for v in variants):
            return False, "REJECTED", ["I5_FAILED: No primary witness supports extracted lemma/vibhakti."]
        if any(v.alters_vibhakti(np["vibhakti"]) for v in variants):
            diagnostics.append("I5_WARN: Variant witness alters vibhakti; downgrading edge to PROVISIONAL.")
            return True, "PROVISIONAL", diagnostics

    return True, "VERIFIED", diagnostics
