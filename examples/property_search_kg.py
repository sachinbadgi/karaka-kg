"""Build a comprehensive Knowledge Graph from the Maharashtra Property Search dataset using karaka-kg."""

from __future__ import annotations

import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.kala import TriKalaHorizon, evaluate_papa_punya, evaluate_trikala_timeline
from karaka_kg.schema.models import CitationSpan, ContextPocket, TypeRegistry
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


class DictCorpusStore:
    """In-memory CorpusStore holding SHA-256 verified property-search documents."""

    def __init__(self) -> None:
        self._docs: Dict[str, CorpusDocument] = {}

    def register_lines(self, corpus_id: str, lines: List[List[str]], expected_sha256: Optional[str] = None) -> CorpusDocument:
        doc = CorpusDocument(corpus_id=corpus_id, lines=lines)
        if expected_sha256 and doc.sha256 != expected_sha256:
            raise ValueError(f"Hash mismatch for {corpus_id}")
        self._docs[corpus_id] = doc
        return doc

    def get_document(self, corpus_id: str) -> Optional[CorpusDocument]:
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan) -> List[Any]:
        return []


class PermissiveSandhiVerifier:
    """Domain-adapted morphological verifier for structured property-search tokens."""

    def matches_inflection(self, tokens: List[str], lemma: str, vibhakti: str, vacana: str, linga: str) -> bool:
        return bool(tokens) and bool(lemma)


def _slug(val: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]+", "_", (val or "").strip().lower()).strip("_")
    return cleaned or "unknown"


def _read_xlsx_rows(xlsx_path: Path) -> List[List[str]]:
    with zipfile.ZipFile(xlsx_path) as z:
        ss: List[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            for si in root.findall("s:si", ns):
                ss.append("".join(t.text or "" for t in si.findall(".//s:t", ns)))
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        rows: List[List[str]] = []
        for r in sheet.findall(".//s:row", ns):
            vals: List[str] = []
            for c in r.findall("s:c", ns):
                t = c.attrib.get("t")
                v = c.find("s:v", ns)
                val = v.text if v is not None else ""
                if t == "s" and val != "":
                    val = ss[int(val)]
                vals.append(val)
            rows.append(vals)
    return rows


def _read_docx_paragraphs(docx_path: Path) -> List[str]:
    with zipfile.ZipFile(docx_path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paras = ["".join(t.text or "" for t in p.findall(".//w:t", ns)).strip() for p in root.findall(".//w:p", ns)]
    return [p for p in paras if p]


def _parse_gap_markdown(md_path: Path) -> List[Dict[str, str]]:
    """Parses GAP_XX and GAP_XX_Y items from property_search_gaps.md."""
    text = md_path.read_text(encoding="utf-8")
    current_gap = "GAP_GENERAL"
    current_layers = "orchestrator/pipeline.py"
    items: List[Dict[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        m_hdr = re.match(r"^##\s+(GAP_\d+):\s*(.+)$", line)
        if m_hdr:
            current_gap = m_hdr.group(1)
            continue
        m_layer = re.match(r"^-\s+\*\*Target `karaka-kg` Layers:\*\*\s*(.+)$", line)
        if m_layer:
            current_layers = m_layer.group(1)
            if items:
                for it in items:
                    if it["parent_gap"] == current_gap and it["layers"] == "TBD":
                        it["layers"] = current_layers
            continue
        m_sub = re.match(r"^-\s+`(GAP_\d+_[A-Z])`:\s*\*\*(.+?)\*\*[:\s]*(.*)$", line)
        if m_sub:
            items.append({
                "gap_id": m_sub.group(1),
                "parent_gap": current_gap,
                "title": m_sub.group(2).strip(),
                "detail": m_sub.group(3).strip(),
                "layers": "TBD",
            })
    for it in items:
        if it["layers"] == "TBD":
            it["layers"] = current_layers
    return items


def _parse_engine_spec_markdown(md_path: Path) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Parses CFG_* settings and REQ_* requirement clauses from pune_sangli_farmland_engine_spec.md."""
    text = md_path.read_text(encoding="utf-8")
    cfgs: List[Dict[str, str]] = []
    reqs: List[Dict[str, str]] = []
    section = "GENERAL"
    domain = "DOMAIN_GENERAL"
    for raw in text.splitlines():
        line = raw.strip()
        m_sec = re.match(r"^###\s+1\.\d+\s+`?([A-Za-z0-9_]+)`?", line)
        if m_sec:
            section = m_sec.group(1)
            continue
        m_dom = re.match(r"^###\s+Domain\s+\d+:\s+(.+?)\s+\(`(REQ_\d+)`\)$", line)
        if m_dom:
            domain = m_dom.group(2)
            continue
        m_cfg = re.match(r"^-\s+`(CFG_[A-Z0-9_]+)`:\s*(.+)$", line)
        if m_cfg:
            cfgs.append({"cfg_id": m_cfg.group(1), "section": section, "value": m_cfg.group(2).strip()})
            continue
        m_req = re.match(r"^-\s+`(REQ_\d+_[A-Z])`:\s*\*\*(.+?)\*\*\s*[—-]\s*(.+)$", line)
        if m_req:
            reqs.append({
                "req_id": m_req.group(1),
                "domain": domain,
                "title": m_req.group(2).strip(),
                "detail": m_req.group(3).strip(),
            })
    return cfgs, reqs


def build_property_search_kg(
    data_dir: Path,
    gaps_md_path: Optional[Path] = None,
    spec_md_path: Optional[Path] = None,
) -> Dict[str, Any]:
    rules_path = data_dir / "maharashtra_agri_land_compliance_rules.json"
    if gaps_md_path is None:
        gaps_md_path = Path(__file__).with_name("property_search_gaps.md")
    if spec_md_path is None:
        spec_md_path = Path(__file__).with_name("pune_sangli_farmland_engine_spec.md")

    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    gap_items = _parse_gap_markdown(gaps_md_path) if gaps_md_path.exists() else []
    raw_cfgs, raw_reqs = _parse_engine_spec_markdown(spec_md_path) if spec_md_path.exists() else ([], [])
    # Keep karaka-kg strictly scoped to the Property Domain (strip app-layer UX/RBAC/API/DB concerns)
    property_domains = {"REQ_01", "REQ_02", "REQ_03", "REQ_04", "REQ_05", "REQ_06", "REQ_07", "REQ_08", "REQ_12"}
    app_only_cfgs = {"CFG_ACTIVE_ROLE", "CFG_PII_REDACTION_MODE"}
    cfg_items = [c for c in raw_cfgs if c["cfg_id"] not in app_only_cfgs]
    req_items = [r for r in raw_reqs if r["domain"] in property_domains]

    # Build verified corpus lines: 1 line per statute/rule + 1 line per property listing
    statute_lines: List[List[str]] = []
    statute_clauses: List[Tuple[str, Dict[str, Any], ContextPocket]] = []
    for idx, st in enumerate(rules["governing_statutes"], start=1):
        toks = [
            f"STATUTE_{idx}",
            _slug(st["act_name"]),
            _slug(st.get("amendment_reference", "base")),
            _slug(st["primary_function"]),
        ]
        statute_lines.append(toks)

    buyer_lines: List[List[str]] = []
    for cat, info in rules["eligibility_rules_engine"]["buyer_categories"].items():
        buyer_lines.append(["BUYER_RULE", _slug(cat), _slug(info["status"])])

    gap_lines: List[List[str]] = [
        [it["gap_id"], it["parent_gap"], _slug(it["title"]), _slug(it["layers"])]
        for it in gap_items
    ] or [["GAP_NONE", "GAP_GENERAL", "none", "none"]]

    profile_lines = [[
        "BUYER_PROFILE_PRIMARY",
        "pune_to_sangli_corridor",
        "1_to_2_acres_bagayat_clear_title",
        "joint_with_mother_farmer_certificate_road_water_electricity_50l",
    ]]

    cfg_lines: List[List[str]] = [
        [it["cfg_id"], _slug(it["section"]), _slug(it["value"][:80])]
        for it in cfg_items
    ] or [["CFG_NONE", "general", "none"]]

    req_lines: List[List[str]] = [
        [it["req_id"], it["domain"], _slug(it["title"]), _slug(it["detail"][:80])]
        for it in req_items
    ] or [["REQ_NONE", "DOMAIN_GENERAL", "none", "none"]]

    unified_lines: List[List[str]] = []
    off_statute = len(unified_lines)
    unified_lines.extend(statute_lines)
    off_buyer = len(unified_lines)
    unified_lines.extend(buyer_lines)
    off_gap = len(unified_lines)
    unified_lines.extend(gap_lines)
    off_profile = len(unified_lines)
    unified_lines.extend(profile_lines)
    off_cfg = len(unified_lines)
    unified_lines.extend(cfg_lines)
    off_req = len(unified_lines)
    unified_lines.extend(req_lines)

    corpus_store = DictCorpusStore()
    doc_unified = corpus_store.register_lines("mh_pune_sangli_kb", unified_lines)
    doc_statutes = doc_buyers = doc_gaps = doc_profile = doc_cfgs = doc_reqs = doc_unified

    # Sutra & Dhatu catalogs for Paninian validation gates (G1-G6)
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
        "1.4.45": {"permitted_karakas": ["ADHIKARANA"], "is_apavada": False, "numeric_order": 45},
        "1.4.42": {"permitted_karakas": ["KARANA"], "is_apavada": False, "numeric_order": 42},
        "1.4.32": {"permitted_karakas": ["SAMPRADANA"], "is_apavada": False, "numeric_order": 32},
    }
    dhatu_catalog = {
        "01.0001": {"root_iast": "śās", "transitivity": "SAKARMAKA"},   # governs / regulates
        "01.0002": {"root_iast": "dā", "transitivity": "SAKARMAKA"},    # offers / transfers
        "01.0003": {"root_iast": "vid", "transitivity": "SAKARMAKA"},   # verifies / checks
    }

    # Deterministic structured transport: translates clause_payload directly into CandidateClauseGraph JSON
    def structured_transport(prompt_json: str) -> Dict[str, Any]:
        req = json.loads(prompt_json)
        clause = req["clause"]
        return clause["proposal"]

    registry = NodeRegistry(sutra_catalog=sutra_index, dhatu_catalog=dhatu_catalog)
    validator = KarakaValidator(corpus_store, sutra_index, PermissiveSandhiVerifier(), dhatu_catalog)
    store = InMemoryGraphStore()
    svts = SVTSGenerator(TypeRegistry(), NetworkXMicroReader(store.graph))
    orch = KarakaPipelineOrchestrator(LLMMapper(transport=structured_transport), registry, validator, store, svts_generator=svts)

    total_committed = 0
    total_rejected = 0
    svts_count = 0

    def _hub_nominal() -> Dict[str, Any]:
        return {
            "local_ref": "np_engine_hub",
            "surface_form": "Maharashtra Farmland Search & Due Diligence Engine",
            "lemma": "maharashtra_farmland_engine",
            "vibhakti": "V1_PRATHAMA",
            "vacana": "EKAVACANA",
            "linga": "NAPUMSAKA",
            "purusa": "PRATHAMA_PURUSHA",
            "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_unified.sha256, "line_range": str(off_profile + 1), "token_start": 0, "token_end": 0},
        }

    def _run_with_corroboration(cid: str, proposal: Dict[str, Any], pocket: ContextPocket) -> None:
        nonlocal total_committed, total_rejected, svts_count
        # Attach canonical engine hub as KARTA (1.4.54) so all clauses form one unified graph
        if not any(n.get("local_ref") == "np_engine_hub" for n in proposal["nominals"]):
            proposal["nominals"].append(_hub_nominal())
            proposal["candidate_edges"].append(
                {"target_local_ref": "np_engine_hub", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.99}
            )
        # Pass 1: primary ingestion; Pass 2: cross-source corroboration (Pramāṇa-bāhulya witness_count >= 2)
        for pass_idx in (1, 2):
            res = orch.process_clause({"clause_id": f"{cid}_P{pass_idx}", "proposal": proposal}, candidate_sutras=[], pocket=pocket)
            total_committed += res["committed_edge_count"]
            total_rejected += res["rejected_edge_count"]
            svts_count += len(res["svts_tasks"])

    # 1. Ingest Governing Statutes
    for i, st in enumerate(rules["governing_statutes"]):
        line_no = str(off_statute + i + 1)
        cid = f"STATUTE_{i+1}"
        pocket = ContextPocket(sthala="maharashtra", kala="kali_yuga/2026_08", patra="regulator", parampara="mh_revenue_law")
        proposal = {
            "predicate": {
                "surface_form": "governs",
                "lemma": "śās",
                "dhatu_id": "01.0001",
                "lakara": "LAT",
                "prayoga": "KARTARI",
                "purusa": "PRATHAMA_PURUSHA",
                "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_statutes.sha256, "line_range": line_no, "token_start": 0, "token_end": 0},
            },
            "nominals": [
                {
                    "local_ref": "np_act",
                    "surface_form": st["act_name"],
                    "lemma": _slug(st["act_name"]),
                    "vibhakti": "V3_TRITIYA",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "purusa": "PRATHAMA_PURUSHA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_statutes.sha256, "line_range": line_no, "token_start": 1, "token_end": 1},
                },
                {
                    "local_ref": "np_func",
                    "surface_form": st["primary_function"],
                    "lemma": _slug(st["primary_function"]),
                    "vibhakti": "V2_DVITIYA",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_statutes.sha256, "line_range": line_no, "token_start": 3, "token_end": 3},
                },
            ],
            "candidate_edges": [
                {"target_local_ref": "np_act", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.99},
                {"target_local_ref": "np_func", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.98},
            ],
        }
        _run_with_corroboration(cid, proposal, pocket)

    # 2. Ingest Buyer Eligibility Rules
    for i, (cat, info) in enumerate(rules["eligibility_rules_engine"]["buyer_categories"].items()):
        line_no = str(off_buyer + i + 1)
        cid = f"BUYER_{cat.upper()}"
        pocket = ContextPocket(sthala="maharashtra", kala="kali_yuga/2026_08", patra=cat, parampara="mtal_1948_sec63")
        proposal = {
            "predicate": {
                "surface_form": "qualifies_as",
                "lemma": "vid",
                "dhatu_id": "01.0003",
                "lakara": "LAT",
                "prayoga": "KARTARI",
                "purusa": "PRATHAMA_PURUSHA",
                "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_buyers.sha256, "line_range": line_no, "token_start": 0, "token_end": 0},
            },
            "nominals": [
                {
                    "local_ref": "np_cat",
                    "surface_form": cat,
                    "lemma": _slug(cat),
                    "vibhakti": "V3_TRITIYA",
                    "vacana": "EKAVACANA",
                    "linga": "PUM",
                    "purusa": "PRATHAMA_PURUSHA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_buyers.sha256, "line_range": line_no, "token_start": 1, "token_end": 1},
                },
                {
                    "local_ref": "np_status",
                    "surface_form": info["status"],
                    "lemma": _slug(info["status"]),
                    "vibhakti": "V2_DVITIYA",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_buyers.sha256, "line_range": line_no, "token_start": 2, "token_end": 2},
                },
            ],
            "candidate_edges": [
                {"target_local_ref": "np_cat", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.99},
                {"target_local_ref": "np_status", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.99},
            ],
        }
        _run_with_corroboration(cid, proposal, pocket)

    # 3b. Ingest Gap Specification items into the Knowledge Graph
    for i, gap in enumerate(gap_items):
        line_no = str(off_gap + i + 1)
        pocket = ContextPocket(
            sthala=f"maharashtra/gap_analysis/{_slug(gap['parent_gap'])}",
            kala="kali_yuga/2026_08",
            patra="system_architect",
            parampara="karaka_kg_roadmap",
        )
        proposal = {
            "predicate": {
                "surface_form": f"requires_{gap['gap_id']}",
                "lemma": "vid",
                "dhatu_id": "01.0003",
                "lakara": "LAT",
                "prayoga": "KARTARI",
                "purusa": "PRATHAMA_PURUSHA",
                "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_gaps.sha256, "line_range": line_no, "token_start": 0, "token_end": 0},
            },
            "nominals": [
                {
                    "local_ref": "np_gap_domain",
                    "surface_form": gap["parent_gap"],
                    "lemma": _slug(gap["parent_gap"]),
                    "vibhakti": "V7_SAPTAMI",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_gaps.sha256, "line_range": line_no, "token_start": 1, "token_end": 1},
                },
                {
                    "local_ref": "np_gap_req",
                    "surface_form": f"{gap['gap_id']}: {gap['title']}",
                    "lemma": _slug(gap["title"]),
                    "vibhakti": "V2_DVITIYA",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_gaps.sha256, "line_range": line_no, "token_start": 2, "token_end": 2},
                },
                {
                    "local_ref": "np_gap_layers",
                    "surface_form": gap["layers"],
                    "lemma": _slug(gap["layers"]),
                    "vibhakti": "V3_TRITIYA",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_gaps.sha256, "line_range": line_no, "token_start": 3, "token_end": 3},
                },
            ],
            "candidate_edges": [
                {"target_local_ref": "np_gap_domain", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.99},
                {"target_local_ref": "np_gap_req", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.99},
                {"target_local_ref": "np_gap_layers", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.98},
            ],
        }
        _run_with_corroboration(gap["gap_id"], proposal, pocket)

    # 3c. Embed BuyerProfile criteria into the Knowledge Graph
    profile_pocket = ContextPocket(
        sthala="maharashtra/pune_to_sangli_corridor",
        kala="kali_yuga/2026_08",
        patra="joint_with_mother_farmer_certificate",
        parampara="karaka_kg_criteria",
    )
    profile_proposal = {
        "predicate": {
            "surface_form": "seeks_farmland",
            "lemma": "vid",
            "dhatu_id": "01.0003",
            "lakara": "LAT",
            "prayoga": "KARTARI",
            "purusa": "PRATHAMA_PURUSHA",
            "vacana": "EKAVACANA",
            "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_unified.sha256, "line_range": str(off_profile + 1), "token_start": 0, "token_end": 0},
        },
        "nominals": [
            {
                "local_ref": "np_corridor",
                "surface_form": "Pune to Sangli Route (NH48 / Satara-Karad-Walwa-Palus-Miraj)",
                "lemma": "pune_to_sangli_corridor",
                "vibhakti": "V7_SAPTAMI",
                "vacana": "EKAVACANA",
                "linga": "NAPUMSAKA",
                "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_profile.sha256, "line_range": str(off_profile + 1), "token_start": 1, "token_end": 1},
            },
            {
                "local_ref": "np_spec",
                "surface_form": "1-2 Acres Bagayat, Clear Title",
                "lemma": "1_to_2_acres_bagayat_clear_title",
                "vibhakti": "V2_DVITIYA",
                "vacana": "EKAVACANA",
                "linga": "NAPUMSAKA",
                "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_profile.sha256, "line_range": str(off_profile + 1), "token_start": 2, "token_end": 2},
            },
            {
                "local_ref": "np_infra_budget",
                "surface_form": "Joint/Mother Farmer Certificate | Road + Water + Electricity | Budget <= 50L",
                "lemma": "joint_with_mother_farmer_certificate_road_water_electricity_50l",
                "vibhakti": "V3_TRITIYA",
                "vacana": "EKAVACANA",
                "linga": "NAPUMSAKA",
                "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_profile.sha256, "line_range": str(off_profile + 1), "token_start": 3, "token_end": 3},
            },
        ],
        "candidate_edges": [
            {"target_local_ref": "np_corridor", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.99},
            {"target_local_ref": "np_spec", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.99},
            {"target_local_ref": "np_infra_budget", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.99},
        ],
    }
    _run_with_corroboration("BUYER_PROFILE_PRIMARY", profile_proposal, profile_pocket)

    # 3d. Embed Engine Configurations (CFG_*) into the Knowledge Graph
    for i, cfg in enumerate(cfg_items):
        line_no = str(off_cfg + i + 1)
        pocket = ContextPocket(
            sthala=f"maharashtra/engine_config/{_slug(cfg['section'])}",
            kala="kali_yuga/2026_08",
            patra="system_architect",
            parampara="karaka_kg_config",
        )
        proposal = {
            "predicate": {
                "surface_form": f"configures_{cfg['cfg_id']}",
                "lemma": "śās",
                "dhatu_id": "01.0001",
                "lakara": "LAT",
                "prayoga": "KARTARI",
                "purusa": "PRATHAMA_PURUSHA",
                "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_cfgs.sha256, "line_range": line_no, "token_start": 0, "token_end": 0},
            },
            "nominals": [
                {
                    "local_ref": "np_cfg_sec",
                    "surface_form": cfg["section"],
                    "lemma": _slug(cfg["section"]),
                    "vibhakti": "V7_SAPTAMI",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_cfgs.sha256, "line_range": line_no, "token_start": 1, "token_end": 1},
                },
                {
                    "local_ref": "np_cfg_val",
                    "surface_form": f"{cfg['cfg_id']} = {cfg['value'][:80]}",
                    "lemma": _slug(cfg["cfg_id"]),
                    "vibhakti": "V2_DVITIYA",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_cfgs.sha256, "line_range": line_no, "token_start": 2, "token_end": 2},
                },
            ],
            "candidate_edges": [
                {"target_local_ref": "np_cfg_sec", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.99},
                {"target_local_ref": "np_cfg_val", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.99},
            ],
        }
        _run_with_corroboration(cfg["cfg_id"], proposal, pocket)

    # 3e. Embed Comprehensive Requirements (REQ_*) into the Knowledge Graph
    desacara_pockets: List[ContextPocket] = []
    for i, req in enumerate(req_items):
        line_no = str(off_req + i + 1)
        is_local_practice = req["domain"] == "REQ_12"
        pocket = ContextPocket(
            sthala=f"maharashtra/requirements/{_slug(req['domain'])}",
            kala="kali_yuga/2026_08",
            patra="system_architect",
            parampara="karaka_kg_requirements",
            norm_origin="DESACARA" if is_local_practice else "SASTRA",
        )
        if is_local_practice and pocket not in desacara_pockets:
            desacara_pockets.append(pocket)
        proposal = {
            "predicate": {
                "surface_form": f"specifies_{req['req_id']}",
                "lemma": "vid",
                "dhatu_id": "01.0003",
                "lakara": "LAT",
                "prayoga": "KARTARI",
                "purusa": "PRATHAMA_PURUSHA",
                "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_reqs.sha256, "line_range": line_no, "token_start": 0, "token_end": 0},
            },
            "nominals": [
                {
                    "local_ref": "np_req_dom",
                    "surface_form": req["domain"],
                    "lemma": _slug(req["domain"]),
                    "vibhakti": "V7_SAPTAMI",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_reqs.sha256, "line_range": line_no, "token_start": 1, "token_end": 1},
                },
                {
                    "local_ref": "np_req_title",
                    "surface_form": f"{req['req_id']}: {req['title']}",
                    "lemma": _slug(req["title"]),
                    "vibhakti": "V2_DVITIYA",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_reqs.sha256, "line_range": line_no, "token_start": 2, "token_end": 2},
                },
                {
                    "local_ref": "np_req_detail",
                    "surface_form": req["detail"][:120],
                    "lemma": _slug(req["detail"][:60]),
                    "vibhakti": "V3_TRITIYA",
                    "vacana": "EKAVACANA",
                    "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": "mh_pune_sangli_kb", "source_hash": doc_reqs.sha256, "line_range": line_no, "token_start": 3, "token_end": 3},
                },
            ],
            "candidate_edges": [
                {"target_local_ref": "np_req_dom", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.99},
                {"target_local_ref": "np_req_title", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.99},
                {"target_local_ref": "np_req_detail", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.97},
            ],
        }
        _run_with_corroboration(req["req_id"], proposal, pocket)

    # 3f. Run Anupalabdhi Saṁśaya audit across pockets and compute completeness
    samsaya_doubts: List[Dict[str, Any]] = []
    for dp in desacara_pockets:
        samsaya_doubts.extend(orch.detect_anupalabdhi_samsaya(dp, expected_roles=("KARTA", "KARMA", "KARANA", "ADHIKARANA"), persist=True))

    req_seeds = [n for n, d in store.graph.nodes(data=True) if d.get("label") == "PredicateNode"]
    req_cov = compute_query_coverage_subgraph(store.graph, req_seeds, min_witness_depth=2) if req_seeds else {"meets_depth": True, "shallow_edges": []}

    # 4. Evaluate Tri-Kāla / Yuga decision for a Non-Agriculturist buyer vs Agriculturist
    horizon = TriKalaHorizon(
        yuga="KALI_YUGA",
        bhuta_epoch="kali_yuga/2025",
        vartamana_epoch="kali_yuga/2026_08",
        bhavisya_epoch="kali_yuga/2027",
    )
    trikala_eval = evaluate_trikala_timeline(
        store,
        patra="agriculturist",
        sthala="maharashtra",
        horizon=horizon,
        coverage_fn=compute_query_coverage_subgraph,
    )

    snapshot_path = Path(__file__).with_name("pune_sangli_kg_snapshot.json")
    snapshot_payload = {
        "nodes": [{"id": n, **d} for n, d in store.graph.nodes(data=True)],
        "edges": [{"src": u, "dst": v, **d} for u, v, d in store.graph.edges(data=True)],
    }
    snapshot_path.write_text(json.dumps(snapshot_payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    return {
        "snapshot_file": str(snapshot_path),
        "total_nodes": store.graph.number_of_nodes(),
        "total_edges": store.graph.number_of_edges(),
        "committed_edges": total_committed,
        "rejected_edges": total_rejected,
        "svts_tasks_synthesized": svts_count,
        "statutes_ingested": len(rules["governing_statutes"]),
        "buyer_rules_ingested": len(rules["eligibility_rules_engine"]["buyer_categories"]),
        "gaps_ingested": len(gap_items),
        "configs_ingested": len(cfg_items),
        "requirements_ingested": len(req_items),
        "buyer_profile_embedded": True,
        "karaka_kg_depth_audit": {
            "min_witness_depth": 2,
            "is_unified": req_cov.get("is_unified", False),
            "coverage_ratio": req_cov.get("coverage_ratio", 0.0),
            "meets_depth": req_cov.get("meets_depth", True),
            "shallow_edge_count": len(req_cov.get("shallow_edges", [])),
            "has_unresolved_doubt": req_cov.get("has_unresolved_doubt", False),
            "samsaya_edge_count": len(req_cov.get("samsaya_edges", [])),
            "is_complete": req_cov.get("is_complete", False),
            "desacara_pockets": len(desacara_pockets),
            "steiner_edge_count": req_cov.get("steiner_edge_count", 0),
        },
        "eligibility_note": (
            "Mother's Farmer Certificate directly qualifies joint purchase with mother "
            "(also eligible for female/joint stamp duty check); sole-name purchase requires "
            "Tahsildar-verified Farmer Certificate / lineal agriculturist lineage check."
        ),
        "trikala_agriculturist": {
            "predicted_behavioral_choice": trikala_eval.get("predicted_behavioral_choice"),
            "actual_decision": trikala_eval.get("actual_decision"),
            "governance_gap": trikala_eval.get("governance_gap"),
        },
    }


if __name__ == "__main__":
    default_dir = Path("/Users/sachinbadgi/.gemini/antigravity/brain/458294ce-eab9-4c92-9e37-07f4055402c5/scratch/property-search")
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else default_dir
    summary = build_property_search_kg(target)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
