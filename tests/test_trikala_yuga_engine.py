"""Tests for scriptural Tri-Kāla (Yoga Sūtra 3.13-3.16, Caraka 11.25) & Chatur-Yuga engine."""

from __future__ import annotations

from karaka_kg.schema.kala import TriKalaHorizon, YUGA_PROFILES, evaluate_trikala_timeline
from karaka_kg.schema.models import ContextPocket, TypeRegistry
from karaka_kg.store.graph_engine import build_kg, compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore


def test_yuga_cycle_dharma_step_down_and_authorities() -> None:
    assert [YUGA_PROFILES[y]["dharma_padas"] for y in ("SATYA_YUGA", "TRETA_YUGA", "DVAPARA_YUGA", "KALI_YUGA")] == [4, 3, 2, 1]
    assert [YUGA_PROFILES[y]["friction_multiplier"] for y in ("SATYA_YUGA", "TRETA_YUGA", "DVAPARA_YUGA", "KALI_YUGA")] == [1.0, 1.3333, 2.0, 4.0]
    assert YUGA_PROFILES["TRETA_YUGA"]["smrti_authority"] == "GAUTAMA"
    assert YUGA_PROFILES["KALI_YUGA"]["smrti_authority"] == "PARASARA"
    assert YUGA_PROFILES["KALI_YUGA"]["dominant_vikara"] == "INSTITUTIONAL_ASATYA"
    assert YUGA_PROFILES["KALI_YUGA"]["min_witness_depth"] == 2

    h = TriKalaHorizon("KALI_YUGA", "past", "present", "future")
    assert h.prior_yugas() == ["SATYA_YUGA", "TRETA_YUGA", "DVAPARA_YUGA"]
    assert h.next_yuga() == "SATYA_YUGA"


def test_trikala_bhuta_vartamana_bhavisya_propagates_future_badha() -> None:
    store = InMemoryGraphStore()
    g_macro = TypeRegistry()
    span = {"corpus_id": "mahabharata_trikala", "line_range": "1", "token_start": 0, "token_end": 0}
    horizon = TriKalaHorizon(
        yuga="DVAPARA_YUGA",
        bhuta_epoch="dvapara_yuga/udyoga_parva",
        vartamana_epoch="dvapara_yuga/kurukshetra_day1",
        bhavisya_epoch="dvapara_yuga/post_war_consequence",
    )

    tx = store.begin_tx()
    # Corroborate twice to satisfy DVAPARA_YUGA min_witness_depth=2
    for _ in range(2):
        # BHUTA (Past): Diplomacy exhausted
        p_past = ContextPocket(sthala="bhu_loka/kurukshetra", kala=horizon.bhuta_epoch, patra="arjuna", adhikara="udyoga_diplomacy")
        store.merge_subgraph(tx, build_kg(
            nodes=[
                {"id": "Pred_Past", "label": "PredicateNode", "lemma": "yatate", "citation_span": span},
                {"id": "Prior_Peace_Missions_Exhausted", "label": "NominalNode", "lemma": "PeaceExhausted", "citation_span": span},
            ],
            edges=[{"source": "Pred_Past", "target": "Prior_Peace_Missions_Exhausted", "rel_type": "HAS_KARAKA", "role": "APADANA", "salience": 1.0, "dharma_scope": "SADHARANA", "purusartha": "DHARMA", "citation_span": span}],
        ), g_macro, pocket=p_past, memory_tier="PRAMA")

        # VARTAMANA (Present): Fight_Dharma_Yuddha vs Refuse_War_Retreat_To_Forest
        p_now = ContextPocket(sthala="bhu_loka/kurukshetra", kala=horizon.vartamana_epoch, patra="arjuna", adhikara="kshatriya_present")
        store.merge_subgraph(tx, build_kg(
            nodes=[
                {"id": "Pred_Now", "label": "PredicateNode", "lemma": "yudhyate", "citation_span": span},
                {"id": "Fight_Dharma_Yuddha", "label": "NominalNode", "lemma": "DharmaYuddha", "citation_span": span},
                {"id": "Refuse_War_Retreat_To_Forest", "label": "NominalNode", "lemma": "Retreat", "citation_span": span},
            ],
            edges=[
                {"source": "Pred_Now", "target": "Fight_Dharma_Yuddha", "rel_type": "HAS_KARAKA", "role": "KARMA", "salience": 1.0, "dharma_scope": "SVADHARMA", "purusartha": "DHARMA", "citation_span": span},
                {"source": "Pred_Now", "target": "Refuse_War_Retreat_To_Forest", "rel_type": "HAS_KARAKA", "role": "KARMA", "salience": 1.0, "dharma_scope": "SVADHARMA", "purusartha": "KAMA", "citation_span": span},
            ],
        ), g_macro, pocket=p_now, memory_tier="PRAMA")

        # BHAVISYA (Future consequence): Retreat causes Adharma victory -> Bādha veto propagates backward
        p_fut = ContextPocket(sthala="bhu_loka/kurukshetra", kala=horizon.bhavisya_epoch, patra="arjuna", adhikara="lokasamgraha_foresight")
        store.merge_subgraph(tx, build_kg(
            nodes=[
                {"id": "Pred_Fut", "label": "PredicateNode", "lemma": "bhavisyati", "citation_span": span},
                {"id": "Uphold_Lokasamgraha", "label": "NominalNode", "lemma": "Lokasamgraha", "citation_span": span},
                {"id": "Refuse_War_Retreat_To_Forest", "label": "NominalNode", "lemma": "Retreat", "citation_span": span},
            ],
            edges=[
                {"source": "Pred_Fut", "target": "Uphold_Lokasamgraha", "rel_type": "HAS_KARAKA", "role": "SAMPRADANA", "salience": 1.0, "dharma_scope": "APADDHARMA", "purusartha": "DHARMA", "citation_span": span},
                {"source": "Pred_Fut", "target": "Refuse_War_Retreat_To_Forest", "rel_type": "HAS_KARAKA", "role": "KARMA", "polarity": "INHIBITORY", "salience": 1.0, "dharma_scope": "APADDHARMA", "purusartha": "DHARMA", "citation_span": span},
            ],
        ), g_macro, pocket=p_fut, memory_tier="PRAMA")
    store.commit_tx(tx)

    report = evaluate_trikala_timeline(store, "arjuna", "bhu_loka/kurukshetra", horizon, compute_query_coverage_subgraph)
    assert report["yuga"] == "DVAPARA_YUGA"
    assert report["yuga_profile"]["dharma_padas"] == 2
    assert report["meets_yuga_depth"] is True
    assert "Refuse_War_Retreat_To_Forest" in report["inhibited_nodes"]
    assert report["prajnaparadha_friction"]["Refuse_War_Retreat_To_Forest"] > 0.0
    rec_names = [name for name, _ in report["recommended_actions"]]
    assert "Fight_Dharma_Yuddha" in rec_names
    assert "Refuse_War_Retreat_To_Forest" not in rec_names


def test_papa_punya_yuga_qualifiers_manasa_vs_kayika() -> None:
    from karaka_kg.schema.kala import evaluate_papa_punya

    # Satya Yuga: even mānasa pāpa binds fully (1.0)
    satya_mp = evaluate_papa_punya("SATYA_YUGA", "PAPA", "MANASA", magnitude=2.0)
    assert satya_mp["binds"] is True and satya_mp["net_karma"] == -2.0
    assert satya_mp["perception_weight"] == 1.0 and satya_mp["perceived_karma"] == -2.0

    # Kali Yuga: mānasa pāpa does not bind (0.0), kāyika pāpa binds (-2.0) but perceived weight drops to 0.25 (-0.5)
    kali_mp = evaluate_papa_punya("KALI_YUGA", "PAPA", "MANASA", magnitude=2.0)
    kali_kp = evaluate_papa_punya("KALI_YUGA", "PAPA", "KAYIKA", magnitude=2.0)
    kali_mg = evaluate_papa_punya("KALI_YUGA", "PUNYA", "MANASA", magnitude=2.0)
    assert kali_mp["binds"] is False and kali_mp["net_karma"] == 0.0
    assert kali_kp["binds"] is True and kali_kp["net_karma"] == -2.0
    assert kali_kp["perception_weight"] == 0.25 and kali_kp["perceived_karma"] == -0.5
    assert kali_mg["binds"] is True and kali_mg["net_karma"] == 2.0


def test_behavioral_prediction_vs_normative_across_yugas() -> None:
    store = InMemoryGraphStore()
    g_macro = TypeRegistry()
    span = {"corpus_id": "yuga_shift", "line_range": "1", "token_start": 0, "token_end": 0}
    tx = store.begin_tx()
    for yuga, patra, depth in (("SATYA_YUGA", "satya_actor", 1), ("KALI_YUGA", "kali_actor", 2)):
        for _ in range(depth):
            p1 = ContextPocket(sthala="bhu_loka/city", kala=f"{yuga}/now", patra=patra, adhikara="dharma")
            store.merge_subgraph(tx, build_kg(
                nodes=[{"id": f"P_{yuga}", "label": "PredicateNode", "citation_span": span}, {"id": "Dharma_Choice", "label": "NominalNode", "citation_span": span}],
                edges=[{"source": f"P_{yuga}", "target": "Dharma_Choice", "rel_type": "HAS_KARAKA", "role": "KARMA", "salience": 1.0, "dharma_scope": "SADHARANA", "purusartha": "DHARMA", "citation_span": span}],
            ), g_macro, pocket=p1, memory_tier="PRAMA")
            p2 = ContextPocket(sthala="bhu_loka/city", kala=f"{yuga}/future", patra=patra, adhikara="ego")
            store.merge_subgraph(tx, build_kg(
                nodes=[{"id": f"PF_{yuga}", "label": "PredicateNode", "citation_span": span}, {"id": "Ego_Shortcut", "label": "NominalNode", "citation_span": span}],
                edges=[{"source": f"PF_{yuga}", "target": "Ego_Shortcut", "rel_type": "HAS_KARAKA", "role": "KARMA", "polarity": "INHIBITORY", "salience": 1.0, "dharma_scope": "SADHARANA", "purusartha": "DHARMA", "citation_span": span}],
            ), g_macro, pocket=p2, memory_tier="PRAMA")
    store.commit_tx(tx)

    r_satya = evaluate_trikala_timeline(store, "satya_actor", "bhu_loka/city", TriKalaHorizon("SATYA_YUGA", "SATYA_YUGA/past", "SATYA_YUGA/now", "SATYA_YUGA/future"), compute_query_coverage_subgraph)
    r_kali = evaluate_trikala_timeline(store, "kali_actor", "bhu_loka/city", TriKalaHorizon("KALI_YUGA", "KALI_YUGA/past", "KALI_YUGA/now", "KALI_YUGA/future"), compute_query_coverage_subgraph)
    assert r_satya["predicted_behavioral_choice"] == "Dharma_Choice" and r_satya["governance_gap"] is False
    assert r_satya["actual_decision"] == "Dharma_Choice"
    assert r_kali["predicted_behavioral_choice"] == "Ego_Shortcut" and r_kali["governance_gap"] is True
    assert r_kali["actual_decision"] == "Dharma_Choice"  # 2-witness guardrails hold -> Dharma prevails

    # Uncorroborated (1-witness) Kali Yuga pocket: shallow guardrails fail -> actual_decision flips to Ego_Shortcut
    tx2 = store.begin_tx()
    store.merge_subgraph(tx2, build_kg(
        nodes=[{"id": "P_SH", "label": "PredicateNode", "citation_span": span}, {"id": "Dharma_Choice", "label": "NominalNode", "citation_span": span}],
        edges=[{"source": "P_SH", "target": "Dharma_Choice", "rel_type": "HAS_KARAKA", "role": "KARMA", "salience": 1.0, "dharma_scope": "SADHARANA", "purusartha": "DHARMA", "citation_span": span}],
    ), g_macro, pocket=ContextPocket(sthala="bhu_loka/city", kala="KALI_SH/now", patra="kali_shallow", adhikara="dharma"), memory_tier="PRAMA")
    store.merge_subgraph(tx2, build_kg(
        nodes=[{"id": "PF_SH", "label": "PredicateNode", "citation_span": span}, {"id": "Ego_Shortcut", "label": "NominalNode", "citation_span": span}],
        edges=[{"source": "PF_SH", "target": "Ego_Shortcut", "rel_type": "HAS_KARAKA", "role": "KARMA", "polarity": "INHIBITORY", "salience": 1.0, "dharma_scope": "SADHARANA", "purusartha": "DHARMA", "citation_span": span}],
    ), g_macro, pocket=ContextPocket(sthala="bhu_loka/city", kala="KALI_SH/future", patra="kali_shallow", adhikara="ego"), memory_tier="PRAMA")
    store.commit_tx(tx2)
    r_shallow = evaluate_trikala_timeline(store, "kali_shallow", "bhu_loka/city", TriKalaHorizon("KALI_YUGA", "KALI_SH/past", "KALI_SH/now", "KALI_SH/future"), compute_query_coverage_subgraph)
    assert r_shallow["meets_yuga_depth"] is False
    assert r_shallow["actual_decision"] == "Ego_Shortcut"
