"""Layer 1: Canonical Kāraka Knowledge Graph models and TypeRegistry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional, Set, Tuple

KarakaRole = Literal["KARTA", "KARMA", "KARANA", "SAMPRADANA", "APADANA", "ADHIKARANA"]
Prayoga = Literal["KARTARI", "KARMANI", "BHAVE"]
MemoryTier = Literal["PRAMA", "SMRTI", "SAMSKARA", "SAMSAYA", "ABHAVA", "VIKALPA", "VIPARYAYA", "PRAJNAPARADHA"]
PramanaType = Literal["PRATYAKSA", "APTA_VAKYA", "ANUMANA", "LOKA_PRAVADA"]  # LOKA_PRAVADA = fallible hearsay (pramāṇābhāsa), not classical pramāṇa
DharmaScope = Literal["SADHARANA", "SVADHARMA", "APADDHARMA"]
Purusartha = Literal["DHARMA", "ARTHA", "KAMA", "MOKSA"]
DHARMA_SCOPE_WEIGHT: Dict[str, float] = {"SADHARANA": 2.0, "APADDHARMA": 1.5, "SVADHARMA": 1.0}
PURUSARTHA_WEIGHT: Dict[str, float] = {"MOKSA": 2.0, "DHARMA": 1.5, "ARTHA": 1.0, "KAMA": 0.75}  # Mokṣa is parama-puruṣārtha; DHARMA acts as constraint gate
PRAMANA_WEIGHT: Dict[str, float] = {"PRATYAKSA": 1.5, "APTA_VAKYA": 1.0, "ANUMANA": 0.75, "LOKA_PRAVADA": 0.5}
Vibhakti = Literal["V1_PRATHAMA", "V2_DVITIYA", "V3_TRITIYA", "V4_CATURTHI", "V5_PANCAMI", "V6_SASTHI", "V7_SAPTAMI", "SAMBODHANA"]


@dataclass(frozen=True)
class ContextPocket:
    """Multi-axis Sthala x Kala x Patra (x Adhikara x Parampara) scope key for partitioned storage and retrieval."""

    sthala: str = "bhu_loka/sadharana"
    kala: str = "kali_yuga/contemporary"
    patra: str = "default"
    parampara: str = "default"
    adhikara: str = "default"
    norm_origin: str = "SASTRA"
    parent_pocket: Optional["ContextPocket"] = None

    def lineage(self, max_depth: int = 8) -> List["ContextPocket"]:
        """Returns [self, parent, ...] up the jurisdiction ladder (Kula → Śreṇī → Pūga → Rāṣṭra)."""
        chain: List[ContextPocket] = []
        seen: Set[str] = set()
        cur: Optional[ContextPocket] = self
        while cur is not None and len(chain) < max_depth and cur.key() not in seen:
            seen.add(cur.key())
            chain.append(cur)
            cur = cur.parent_pocket
        return chain

    def appeal_path(self) -> List[str]:
        """Upward appellate route (Yājñ. 2.30): Kula → Śreṇī → Pūga → Rāṣṭra pocket keys."""
        return [p.key() for p in self.lineage()]

    def key(self) -> str:
        base = f"{self.sthala}|{self.kala}|{self.patra}"
        if self.adhikara != "default":
            base = f"{base}@{self.adhikara}"
        if self.norm_origin != "SASTRA":
            base = f"{base}#{self.norm_origin}"
        return f"{base}|{self.parampara}" if self.parampara != "default" else base


@dataclass(frozen=True)
class CitationSpan:
    """Immutable textual witness anchor linking graph assertions to exact corpus offsets."""

    corpus_id: str
    source_hash: str
    line_range: str
    token_start: int
    token_end: int

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "CitationSpan":
        return cls(
            corpus_id=str(data["corpus_id"]),
            source_hash=str(data["source_hash"]),
            line_range=str(data["line_range"]),
            token_start=int(data.get("token_start", data.get("start_idx", 0))),  # type: ignore[arg-type]
            token_end=int(data.get("token_end", data.get("end_idx", data.get("token_start", data.get("start_idx", 0))))),  # type: ignore[arg-type]
        )


@dataclass
class RegisteredNode:
    """Canonical node entry tracked by NodeRegistry prior to validator verification."""

    node_id: str
    label: str
    natural_key: Dict[str, object]
    properties: Dict[str, object]
    status: Literal["STAGED", "VERIFIED", "REJECTED"] = "STAGED"


@dataclass
class TypeRegistry:
    """Macro-level ontology registry for G_macro allowed node labels and edge triples."""

    node_labels: Set[str] = field(
        default_factory=lambda: {"PredicateNode", "NominalNode", "DhatuNode", "SutraNode", "CorpusSpanNode"}
    )
    allowed_edges: Set[Tuple[str, str, str]] = field(
        default_factory=lambda: {
            ("PredicateNode", "HAS_KARAKA", "NominalNode"),
            ("NominalNode", "HAS_SAMBANDHA", "NominalNode"),
            ("PredicateNode", "DERIVED_FROM_DHATU", "DhatuNode"),
            ("PredicateNode", "LICENSED_BY_SUTRA", "SutraNode"),
            ("PredicateNode", "ATTESTED_IN", "CorpusSpanNode"),
            ("NominalNode", "ATTESTED_IN", "CorpusSpanNode"),
        }
    )

    def is_valid_edge_type(self, src_label: str, rel_type: str, dst_label: str) -> bool:
        return (src_label, rel_type, dst_label) in self.allowed_edges

    def allowed_outgoing_relations(self, src_label: str) -> list[str]:
        return sorted({rel for s, rel, _ in self.allowed_edges if s == src_label})
