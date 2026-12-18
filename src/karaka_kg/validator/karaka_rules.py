"""Layer 2a: Deterministic 6-gate Pāṇinian kāraka validator (G1-G6)."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from karaka_kg.validator.citation_bridge import CorpusStoreProtocol, SandhiVerifierProtocol, verify_citation_bridge


class KarakaValidator:
    """Executes deterministic validation gates G1 -> G6 over a candidate clause graph."""

    def __init__(
        self,
        corpus_store: CorpusStoreProtocol,
        sutra_index: Dict[str, Dict[str, Any]],
        sandhi_verifier: SandhiVerifierProtocol,
        dhatupatha: Dict[str, Dict[str, Any]],
        min_confidence: float = 0.50,
    ) -> None:
        self.corpus_store = corpus_store
        self.sutra_index = sutra_index
        self.sandhi_verifier = sandhi_verifier
        self.dhatupatha = dhatupatha
        self.min_confidence = min_confidence

    def validate_clause_graph(
        self,
        clause_id: str,
        predicate: Dict[str, Any],
        candidate_edges: List[Dict[str, Any]],
        existing_prama: Dict[Tuple[str, str], str] | None = None,
    ) -> Dict[str, Any]:
        rejected: List[Tuple[Dict[str, Any], str]] = []
        audit_log: List[str] = []
        g2_passed: List[Dict[str, Any]] = []

        # G1 (Schema & Voice-Role Compatibility) & G2 (Citation Bridge I1-I5)
        req_keys = ("predicate_id", "role", "target_np", "sutra_ref", "citation_span", "predicate_span", "source_hash", "morph_confidence")
        for edge in candidate_edges:
            if any(edge.get(k) is None for k in req_keys):
                rejected.append((edge, "G1_SCHEMA_ERROR"))
                continue
            if predicate.get("prayoga") == "BHAVE" and (edge["role"] == "KARMA" or edge["target_np"].get("vibhakti") == "V1_PRATHAMA"):
                rejected.append((edge, "G1_BHAVE_VOICE_VIOLATION"))
                continue
            ok, status, diags = verify_citation_bridge(edge, self.corpus_store, self.sutra_index, self.sandhi_verifier)
            audit_log.extend(diags)
            if not ok:
                rejected.append((edge, f"G2_CITATION_FAILED: {'; '.join(diags)}"))
                continue
            g2_passed.append({**edge, "verification_status": status})

        # G3: Abhihita Morphological Agreement & Uniqueness (2.3.1 / 2.3.46)
        g3_passed: List[Dict[str, Any]] = []
        abhihita_role = "KARTA" if predicate.get("prayoga") == "KARTARI" else ("KARMA" if predicate.get("prayoga") == "KARMANI" else None)
        seen_abhihita = False
        for edge in g2_passed:
            np = edge["target_np"]
            if np.get("vibhakti") == "V1_PRATHAMA" and edge["role"] == abhihita_role:
                agree = np.get("vacana") == predicate.get("vacana") and np.get("purusa", "PRATHAMA") == predicate.get("purusa")
                if predicate.get("is_krdanta") and predicate.get("linga"):
                    agree = agree and np.get("linga") == predicate.get("linga")
                if not agree or seen_abhihita:
                    rejected.append((edge, "STAGE_3_AGREEMENT_MISMATCH"))
                    continue
                seen_abhihita = True
            g3_passed.append(edge)

        # G4: Ekasaṁjñādhikāra (1.4.1) & Apavāda / Para (1.4.2) precedence per token_id
        by_token: Dict[str, List[Dict[str, Any]]] = {}
        for edge in g3_passed:
            tid = str(edge["target_np"].get("token_id") or edge.get("target_node_id") or id(edge))
            by_token.setdefault(tid, []).append(edge)

        g4_passed: List[Dict[str, Any]] = []
        for edges in by_token.values():
            ranked = sorted(
                edges,
                key=lambda e: (
                    1 if self.sutra_index.get(e["sutra_ref"], {}).get("is_apavada") else 0,
                    int(self.sutra_index.get(e["sutra_ref"], {}).get("numeric_order", 0)),
                    float(e.get("morph_confidence", 0.0)),
                ),
                reverse=True,
            )
            winner = ranked[0]
            g4_passed.append(winner)
            for loser in ranked[1:]:
                rejected.append((loser, f"STAGE_4_PREEMPTED_BY_{winner['sutra_ref']}"))

        # G5: Dhātupāṭha Valence & Clause Role Cardinality
        dhatu = self.dhatupatha.get(str(predicate.get("dhatu_id", "")), {})
        transitivity = dhatu.get("transitivity", "SAKARMAKA")
        max_karma = 2 if (transitivity == "DVIKARMAKA" or predicate.get("has_nic_causative")) else (1 if transitivity == "SAKARMAKA" else 0)
        karma_count = 0
        seen_unique: set[str] = set()
        g5_passed: List[Dict[str, Any]] = []
        for edge in g4_passed:
            role = edge["role"]
            if role == "KARMA":
                allows_exc = self.sutra_index.get(edge["sutra_ref"], {}).get("allows_intransitive_karma", False) or predicate.get("has_nic_causative")
                limit = max(max_karma, 1 if allows_exc else 0)
                if karma_count >= limit:
                    rejected.append((edge, "STAGE_5_AKARMAKA_KARMA_VIOLATION" if limit == 0 else "STAGE_5_KARMA_CARDINALITY"))
                    continue
                karma_count += 1
            elif role in ("KARTA", "KARANA", "SAMPRADANA", "APADANA"):
                if role in seen_unique:
                    rejected.append((edge, f"STAGE_5_DUPLICATE_{role}"))
                    continue
                seen_unique.add(role)
            g5_passed.append(edge)

        # G6: Calibrated Confidence Scoring & Dhṛti Cross-Clause Contradiction Guard
        committed: List[Dict[str, Any]] = []
        prama_map = existing_prama or {}
        for edge in g5_passed:
            prior_role = prama_map.get((str(edge["predicate_id"]), str(edge.get("target_node_id", ""))))
            if prior_role is not None and prior_role != edge["role"]:
                rejected.append((edge, f"DHRTI_CONTRADICTION_{prior_role}"))
                continue
            w_witness = 1.0 if edge["verification_status"] == "VERIFIED" else 0.70
            w_rule = 1.0 if self.sutra_index.get(edge["sutra_ref"], {}).get("is_apavada") else 0.90
            final_conf = round(float(edge["morph_confidence"]) * w_witness * w_rule, 4)
            if final_conf < self.min_confidence:
                rejected.append((edge, f"G6_LOW_CONFIDENCE_{final_conf}"))
                continue
            committed.append({**edge, "final_confidence": final_conf})

        return {"clause_id": clause_id, "committed_edges": committed, "rejected_edges": rejected, "audit_log": audit_log}
