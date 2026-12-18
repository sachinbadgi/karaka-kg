"""Layer 1: Content-addressed NodeRegistry with NFC normalization and lexicon lookups."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from typing import Dict, Optional

from karaka_kg.schema.models import CitationSpan, Prayoga, RegisteredNode, Vibhakti


class NodeRegistry:
    """Canonical entity registry ensuring deterministic SHA-256 IDs and O(1) reference lookups."""

    def __init__(self, sutra_catalog: Dict[str, dict], dhatu_catalog: Dict[str, dict]) -> None:
        self._nodes: Dict[str, RegisteredNode] = {}
        self._sutra_index = sutra_catalog
        self._dhatu_index = dhatu_catalog

    @staticmethod
    def compute_node_id(label: str, natural_key: Dict[str, object]) -> str:
        normalized = {
            k: unicodedata.normalize("NFC", v) if isinstance(v, str) else v
            for k, v in sorted(natural_key.items())
        }
        digest = hashlib.sha256(json.dumps(normalized, ensure_ascii=False).encode("utf-8")).hexdigest()[:24]
        return f"{label}:{digest}"

    def register_nominal(
        self,
        span: CitationSpan,
        surface: str,
        lemma: str,
        vibhakti: Vibhakti,
        vacana: str,
        linga: str,
        purusa: str = "PRATHAMA",
    ) -> RegisteredNode:
        nk: Dict[str, object] = {
            "corpus_id": span.corpus_id,
            "line_range": span.line_range,
            "token_span": f"{span.token_start}-{span.token_end}",
            "lemma": unicodedata.normalize("NFC", lemma.strip()),
        }
        node_id = self.compute_node_id("NominalNode", nk)
        if node_id not in self._nodes:
            self._nodes[node_id] = RegisteredNode(
                node_id=node_id,
                label="NominalNode",
                natural_key=nk,
                properties={
                    "surface_form": unicodedata.normalize("NFC", surface),
                    "lemma": nk["lemma"],
                    "vibhakti": vibhakti,
                    "vacana": vacana,
                    "linga": linga,
                    "purusa": purusa,
                    "citation_span": span.__dict__,
                },
            )
        return self._nodes[node_id]

    def register_predicate(
        self,
        span: CitationSpan,
        surface: str,
        lemma: str,
        dhatu_code: str,
        lakara: str,
        prayoga: Prayoga,
        purusa: str,
        vacana: str,
        is_krdanta: bool = False,
        has_nic_causative: bool = False,
    ) -> RegisteredNode:
        if dhatu_code not in self._dhatu_index:
            raise ValueError(f"Unknown Dhatupatha code: {dhatu_code}")
        nk: Dict[str, object] = {
            "corpus_id": span.corpus_id,
            "line_range": span.line_range,
            "token_span": f"{span.token_start}-{span.token_end}",
            "dhatu_id": dhatu_code,
        }
        node_id = self.compute_node_id("PredicateNode", nk)
        if node_id not in self._nodes:
            self._nodes[node_id] = RegisteredNode(
                node_id=node_id,
                label="PredicateNode",
                natural_key=nk,
                properties={
                    "surface_form": unicodedata.normalize("NFC", surface),
                    "lemma": unicodedata.normalize("NFC", lemma),
                    "dhatu_id": dhatu_code,
                    "lakara": lakara,
                    "prayoga": prayoga,
                    "purusa": purusa,
                    "vacana": vacana,
                    "is_krdanta": is_krdanta,
                    "has_nic_causative": has_nic_causative,
                    "citation_span": span.__dict__,
                },
            )
        return self._nodes[node_id]

    def get_node(self, node_id: str) -> Optional[RegisteredNode]:
        return self._nodes.get(node_id)

    def get_sutra(self, sutra_id: str) -> Optional[dict]:
        return self._sutra_index.get(sutra_id)

    def get_dhatu(self, dhatu_code: str) -> Optional[dict]:
        return self._dhatu_index.get(dhatu_code)

    def mark_verified(self, node_id: str) -> None:
        if node_id in self._nodes:
            self._nodes[node_id].status = "VERIFIED"
