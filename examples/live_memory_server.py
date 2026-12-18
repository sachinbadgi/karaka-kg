"""Live Memory & Graph Explorer for karaka-kg (comprehensive SKP + 7-stage memory walkthrough)."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

from karaka_kg.mapper.fetcher import VerifiedSourceFetcher
from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, ContextPocket, TypeRegistry
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_engine import build_kg, compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


class _DemoCorpusStore:
    def __init__(self) -> None:
        self._docs: Dict[str, CorpusDocument] = {}

    def register_lines(self, corpus_id: str, lines: List[List[str]], sha256: str) -> None:
        self._docs[corpus_id] = CorpusDocument(corpus_id=corpus_id, lines=lines, sha256=sha256)

    def get_document(self, corpus_id: str):
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan):
        return []


class _DemoSandhi:
    def matches_inflection(self, tokens, lemma, vibhakti, vacana, linga) -> bool:
        return bool(tokens) and bool(lemma)


def snapshot_state(store: InMemoryGraphStore, events: List[Dict[str, Any]], response: Any = None) -> Dict[str, Any]:
    pockets: Dict[str, int] = {}
    nodes = [
        {"id": nid, "label": data.get("label", ""), "lemma": data.get("lemma", nid), "pocket_key": str(data.get("pocket_key", "default"))}
        for nid, data in store.graph.nodes(data=True)
    ]
    edges = []
    for u, v, edata in store.graph.edges(data=True):
        pk = str(edata.get("pocket_key", "default"))
        pockets[pk] = pockets.get(pk, 0) + 1
        edges.append({
            "source": u,
            "target": v,
            "role": edata.get("role", edata.get("rel_type", "")),
            "sutra": edata.get("sutra_ref", ""),
            "salience": float(edata.get("salience", 1.0)),
            "pocket_key": pk,
            "tier": edata.get("memory_tier", "PRAMA"),
        })
    return {
        "pockets": pockets,
        "nodes": nodes,
        "edges": edges,
        "audit_log": [{"clause_id": e["clause_id"], "reasons": [r for _, r in e["rejected"]]} for e in store.audit_log],
        "events": events,
        "response": response,
    }


def render_live_html(snapshots: List[Dict[str, Any]], out_path: str | Path = "build/live_memory.html") -> Path:
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>karaka-kg — Comprehensive SKP &amp; Memory Explorer</title>
  <style>
    :root {{ color-scheme: light dark; --bg: #0b1120; --surface: #111827; --card: #1e293b; --border: #334155; --text: #f8fafc; --muted: #94a3b8; --accent: #38bdf8; --ok: #22c55e; --warn: #f59e0b; }}
    @media (prefers-color-scheme: light) {{ :root {{ --bg: #f8fafc; --surface: #ffffff; --card: #ffffff; --border: #cbd5e1; --text: #0f172a; --muted: #475569; --accent: #0284c7; --ok: #15803d; --warn: #b45309; }} }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); }}
    header {{ background: var(--surface); border-bottom: 1px solid var(--border); padding: 1rem 1.5rem; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 1rem; }}
    header h1 {{ margin: 0; font-size: 1.2rem; }}
    .controls {{ display: flex; gap: 0.5rem; align-items: center; }}
    button {{ background: var(--accent); color: #0f172a; border: none; border-radius: 8px; padding: 0.45rem 0.85rem; font-weight: 700; cursor: pointer; }}
    main {{ max-width: 1240px; margin: 1.25rem auto; padding: 0 1.25rem; display: grid; grid-template-columns: 1.2fr 1fr; gap: 1rem; }}
    @media (max-width: 900px) {{ main {{ grid-template-columns: 1fr; }} }}
    section {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 1rem 1.25rem; }}
    h2 {{ margin: 0 0 0.65rem; font-size: 1rem; }}
    .pill {{ display: inline-block; padding: 0.2rem 0.55rem; border-radius: 999px; font-size: 0.78rem; border: 1px solid var(--border); background: var(--card); margin: 0.15rem; }}
    .pill.ok {{ border-color: var(--ok); color: var(--ok); }}
    .pill.warn {{ border-color: var(--warn); color: var(--warn); }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.82rem; }}
    th, td {{ border-bottom: 1px solid var(--border); padding: 0.4rem 0.5rem; text-align: left; }}
    svg {{ width: 100%; height: 300px; background: var(--card); border-radius: 8px; border: 1px solid var(--border); }}
    ul {{ margin: 0; padding-left: 1.1rem; font-size: 0.83rem; }}
  </style>
</head>
<body>
  <header>
    <div>
      <h1>karaka-kg &mdash; Comprehensive Sthala-Kāla-Pātra &amp; 7-Stage Memory Explorer</h1>
      <div id="step-label" style="color:var(--muted);font-size:0.85rem;">Step 0</div>
    </div>
    <div class="controls">
      <button type="button" id="prev-btn">&larr; Prev</button>
      <button type="button" id="play-btn">Play Live</button>
      <button type="button" id="next-btn">Next &rarr;</button>
    </div>
  </header>
  <main>
    <section>
      <h2>Live Graph (G_micro)</h2>
      <svg id="graph-svg" viewBox="0 0 600 300"></svg>
      <h2 style="margin-top:1rem;">Context Pockets (Sthala &times; Kāla &times; Pātra)</h2>
      <div id="pockets"></div>
      <h2 style="margin-top:1rem;">Execution Timeline</h2>
      <ul id="events-list"></ul>
    </section>
    <section>
      <h2>Question &amp; Synthesized Answer (Prajñā)</h2>
      <pre id="response-box" style="background:var(--card);border:1px solid var(--border);border-radius:8px;padding:0.75rem;font-size:0.83rem;white-space:pre-wrap;overflow:auto;max-height:190px;">No query run yet.</pre>
      <h2 style="margin-top:1rem;">Memory Edges (Pramā &amp; Saṁskāra Salience)</h2>
      <div style="max-height:190px;overflow:auto;">
        <table><thead><tr><th>Edge</th><th>Role / Rel</th><th>Salience</th><th>Pocket</th></tr></thead><tbody id="edges-body"></tbody></table>
      </div>
      <h2 style="margin-top:1rem;">Prajñāparādha Audit Log</h2>
      <ul id="audit-list"></ul>
    </section>
  </main>
  <script>
    const SNAPSHOTS = {json.dumps(snapshots)};
    let idx = 0, timer = null;
    function render(i) {{
      const s = SNAPSHOTS[i] || SNAPSHOTS[0];
      document.getElementById('step-label').textContent = `Step ${{i + 1}} / ${{SNAPSHOTS.length}} — Nodes: ${{s.nodes.length}}, Edges: ${{s.edges.length}}`;
      document.getElementById('pockets').innerHTML = Object.entries(s.pockets).map(([k, v]) => `<span class="pill ok">${{k}} (${{v}})</span>`).join('') || '<span class="pill">No committed pockets yet</span>';
      document.getElementById('edges-body').innerHTML = s.edges.map(e => `<tr><td>${{e.source.slice(0,12)}} &rarr; ${{e.target.slice(0,12)}}</td><td>${{e.role}} ${{e.sutra ? '(' + e.sutra + ')' : ''}}</td><td>${{e.salience.toFixed(2)}}</td><td><code>${{e.pocket_key}}</code></td></tr>`).join('');
      document.getElementById('response-box').textContent = s.response
        ? (typeof s.response === 'string' ? s.response : JSON.stringify(s.response, null, 2))
        : 'Populating Sthala, Kala, Patra & Memory layers before answering...';
      document.getElementById('audit-list').innerHTML = s.audit_log.flatMap(a => a.reasons.map(r => `<li><span class="pill warn">${{a.clause_id}}</span> ${{r}}</li>`)).join('') || '<li>None</li>';
      document.getElementById('events-list').innerHTML = s.events.map(ev => `<li><strong>${{ev.stage}}</strong>: ${{ev.detail}}</li>`).join('');
      const svg = document.getElementById('graph-svg');
      const pos = {{}};
      s.nodes.forEach((n, k) => {{
        const ang = (2 * Math.PI * k) / Math.max(1, s.nodes.length);
        pos[n.id] = {{ x: 300 + 205 * Math.cos(ang), y: 150 + 108 * Math.sin(ang) }};
      }});
      const lines = s.edges.map(e => pos[e.source] && pos[e.target] ? `<line x1="${{pos[e.source].x}}" y1="${{pos[e.source].y}}" x2="${{pos[e.target].x}}" y2="${{pos[e.target].y}}" stroke="#38bdf8" stroke-width="${{Math.min(4, 1.2 + e.salience * 0.6)}}" />` : '').join('');
      const circles = s.nodes.map(n => `<g><circle cx="${{pos[n.id].x}}" cy="${{pos[n.id].y}}" r="17" fill="#1e293b" stroke="${{n.label === 'PredicateNode' ? '#f59e0b' : '#22c55e'}}" stroke-width="2" /><text x="${{pos[n.id].x}}" y="${{pos[n.id].y + 4}}" fill="#f8fafc" font-size="9.5" text-anchor="middle">${{String(n.lemma).slice(0, 11)}}</text></g>`).join('');
      svg.innerHTML = lines + circles;
    }}
    document.getElementById('prev-btn').onclick = () => {{ idx = Math.max(0, idx - 1); render(idx); }};
    document.getElementById('next-btn').onclick = () => {{ idx = Math.min(SNAPSHOTS.length - 1, idx + 1); render(idx); }};
    const playBtn = document.getElementById('play-btn');
    playBtn.onclick = () => {{
      if (timer) {{ clearInterval(timer); timer = null; playBtn.textContent = 'Play Live'; return; }}
      playBtn.textContent = 'Pause';
      if (idx >= SNAPSHOTS.length - 1) idx = -1;
      idx += 1;
      render(idx);
      timer = setInterval(() => {{
        if (idx >= SNAPSHOTS.length - 1) {{ clearInterval(timer); timer = null; playBtn.textContent = 'Play Live'; return; }}
        idx += 1;
        render(idx);
      }}, 3500);
    }};
    render(0);
  </script>
</body>
</html>"""
    target.write_text(html, encoding="utf-8")
    return target


def run_demo_and_export(out_path: str | Path = "build/live_memory.html") -> Path:
    g_macro = TypeRegistry()
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.45": {"permitted_karakas": ["ADHIKARANA"], "is_apavada": False, "numeric_order": 45},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
        "1.4.42": {"permitted_karakas": ["KARANA"], "is_apavada": False, "numeric_order": 42},
    }
    dhatu_catalog = {"01.0987": {"root_iast": "gam", "transitivity": "SAKARMAKA"}}
    store = InMemoryGraphStore()
    val = KarakaValidator(_DemoCorpusStore(), sutra_index, _DemoSandhi(), dhatu_catalog)
    reg = NodeRegistry(sutra_index, dhatu_catalog)
    events: List[Dict[str, Any]] = []

    # Step 1: Query received (empty pockets)
    events.append({"stage": "1. QUERY_RECEIVED", "detail": "Q: Why did Rama leave for 14-year Vanavasa? (All pockets empty)"})
    snapshots: List[Dict[str, Any]] = [snapshot_state(store, list(events))]

    # Step 2: Populate Sthala, Kala, and Parampara (Societal Norms)
    p_sthala = ContextPocket(sthala="bhu_loka/ayodhya", kala="treta_yuga", patra="context")
    p_kala = ContextPocket(sthala="bhu_loka/ayodhya", kala="treta_yuga/14_years", patra="context")
    p_parampara = ContextPocket(sthala="bhu_loka/ayodhya", kala="treta_yuga", patra="society", parampara="ikshvaku_dharma")
    span = {"corpus_id": "valmiki_ayodhya", "line_range": "1", "token_start": 0, "token_end": 0}
    tx = store.begin_tx()
    store.merge_subgraph(tx, build_kg(
        nodes=[
            {"id": "Sthala_Ayodhya", "label": "NominalNode", "lemma": "Ayodhya", "citation_span": span},
            {"id": "Sthala_Dandaka", "label": "NominalNode", "lemma": "Dandaka", "citation_span": span},
        ],
        edges=[{"source": "Sthala_Ayodhya", "target": "Sthala_Dandaka", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span}],
    ), g_macro, pocket=p_sthala, memory_tier="PRAMA")
    store.merge_subgraph(tx, build_kg(
        nodes=[
            {"id": "Kala_Treta", "label": "NominalNode", "lemma": "TretaYuga", "citation_span": span},
            {"id": "Kala_14Yrs", "label": "NominalNode", "lemma": "14Years", "citation_span": span},
        ],
        edges=[{"source": "Kala_Treta", "target": "Kala_14Yrs", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span}],
    ), g_macro, pocket=p_kala, memory_tier="PRAMA")
    store.merge_subgraph(tx, build_kg(
        nodes=[
            {"id": "Parampara_Ikshvaku", "label": "NominalNode", "lemma": "IkshvakuDharma", "citation_span": span},
            {"id": "Norm_SatyaVachana", "label": "NominalNode", "lemma": "SatyaVachana", "citation_span": span},
        ],
        edges=[{"source": "Parampara_Ikshvaku", "target": "Norm_SatyaVachana", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span}],
    ), g_macro, pocket=p_parampara, memory_tier="PRAMA")
    store.commit_tx(tx)
    events.append({"stage": "2. POPULATE_SKP_AND_PARAMPARA", "detail": "Ingested Sthala (Ayodhya->Dandaka), Kala (Treta->14Yrs) & Parampara (IkshvakuDharma->SatyaVachana)"})
    snapshots.append(snapshot_state(store, list(events)))

    # Step 3: Populate Patra Histories (Dasaratha 2 boons + Kaikeyi demand + Rama duty) + reject hallucination
    def _mock_http(_url: str) -> str:
        return "ramah kaikeyi-varat dasaratha-vakyena ayodhyayah chaturdasha-varshani vanam jagama"

    def _mock_llm(prompt: str):
        sh = json.loads(prompt)["clause"]["source_hash"]
        cid = "valmiki_ayodhya"
        return {
            "predicate": {"surface_form": "jagama", "lemma": "gam(exile)", "dhatu_id": "01.0987", "lakara": "LIT", "prayoga": "KARTARI", "purusa": "PRATHAMA_PURUSHA", "vacana": "EKAVACANA", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 6, "token_end": 6}},
            "nominals": [
                {"local_ref": "n_rama", "surface_form": "ramah", "lemma": "Rama", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "purusa": "PRATHAMA_PURUSHA", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 0, "token_end": 0}},
                {"local_ref": "n_kaikeyi", "surface_form": "kaikeyi-varat", "lemma": "Kaikeyi2Boons", "vibhakti": "V3_TRITIYA", "vacana": "EKAVACANA", "linga": "PUM", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 1, "token_end": 1}},
                {"local_ref": "n_ayodhya", "surface_form": "ayodhyayah", "lemma": "Ayodhya", "vibhakti": "V7_SAPTAMI", "vacana": "EKAVACANA", "linga": "STRI", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 3, "token_end": 3}},
                {"local_ref": "n_vana", "surface_form": "vanam", "lemma": "Vanavasa", "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 5, "token_end": 5}},
            ],
            "candidate_edges": [
                {"target_local_ref": "n_rama", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.96},
                {"target_local_ref": "n_kaikeyi", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.94},
                {"target_local_ref": "n_ayodhya", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.93},
                {"target_local_ref": "n_vana", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.95},
                {"target_local_ref": "n_vana", "role": "ADHIKARANA", "sutra_ref": "9.9.99", "morph_confidence": 0.99},
            ],
        }

    fetcher = VerifiedSourceFetcher(allowed_domains={"valmikiramayan.net"}, transport=_mock_http)
    orch = KarakaPipelineOrchestrator(LLMMapper(transport=_mock_llm), reg, val, store)
    p_patra = ContextPocket(sthala="bhu_loka/ayodhya", kala="treta_yuga", patra="rama")
    r1 = orch.answer_on_demand("RAMA_Q1", p_patra, fetcher, "https://valmikiramayan.net/ayodhya/sarga19", "valmiki_ayodhya", [])
    events.append({"stage": "3. POPULATE_PATRA_AND_VALIDATE", "detail": f"Committed {r1['edge_count']} Patra/Karaka edges; rejected fake sutra 9.9.99"})
    snapshots.append(snapshot_state(store, list(events)))

    # Step 4: Bridge Sthala + Kala + Patra + Parampara into one unified graph, reinforce Samskara, and verify coverage
    pred_id = next(n for n, d in store.graph.nodes(data=True) if d.get("label") == "PredicateNode")
    ayodhya_id = next(n for n, d in store.graph.nodes(data=True) if d.get("lemma") == "Ayodhya" and n != "Sthala_Ayodhya")
    tx2 = store.begin_tx()
    store.upsert_edge(tx2, "HAS_SAMBANDHA", ayodhya_id, "Sthala_Dandaka", {"verification_status": "VERIFIED", "citation_span": span}, pocket=p_sthala)
    store.upsert_edge(tx2, "HAS_KARAKA", pred_id, "Kala_Treta", {"role": "ADHIKARANA", "sutra_ref": "1.4.45", "verification_status": "VERIFIED", "citation_span": span}, pocket=p_kala)
    store.upsert_edge(tx2, "HAS_KARAKA", pred_id, "Parampara_Ikshvaku", {"role": "ADHIKARANA", "sutra_ref": "1.4.45", "verification_status": "VERIFIED", "citation_span": span}, pocket=p_parampara)
    for u, v, d in list(store.graph.edges(data=True)):
        if d.get("role") in ("KARANA", "KARMA"):
            store.reinforce_samskara(tx2, u, v, delta=1.5)
    store.commit_tx(tx2)
    cov = compute_query_coverage_subgraph(store.graph, [pred_id, "Sthala_Dandaka", "Kala_14Yrs", "Norm_SatyaVachana"], top_k=6)
    events.append({"stage": "4. SAMSKARA_AND_GRAPH_COVERAGE", "detail": f"Unified={cov['is_unified']}, Coverage={cov['coverage_ratio']}, SteinerNodes={len(cov['steiner_nodes'])}"})
    snapshots.append(snapshot_state(store, list(events)))

    # Step 5: Comprehensive Prajna Answer synthesized from Sthala + Kala + Patra pockets
    r2 = orch.answer_on_demand("RAMA_Q2", p_patra, fetcher, "https://valmikiramayan.net/ayodhya/sarga19", "valmiki_ayodhya", [])
    events.append({"stage": "5. PRAJNA_ANSWER", "detail": f"Synthesized answer from 3 pockets (cache hit fetched={r2['fetched_on_demand']})"})
    answer = (
        "Question: Why did Rama leave for 14-year Vanavasa?\n\n"
        "Answer (Synthesized from Sthala + Kala + Patra + Parampara + Prama Memory):\n"
        "- Sthala: Departed Ayodhya for Dandakaranya forest (bhu_loka/ayodhya).\n"
        "- Kala: Treta Yuga for a 14-year span.\n"
        "- Parampara (Societal Norms): Ikshvaku Kula-dharma (Satya-vachana — honoring a sworn royal word above life itself) bound both Dasaratha and Rama.\n"
        "- Patra: Kaikeyi invoked two boons previously owed by King Dasaratha, and Rama (KARTA) accepted exile (KARMA).\n"
        f"- Graph Theory Coverage (NetworkX PageRank + Steiner Tree): unified={cov['is_unified']}, coverage={cov['coverage_ratio']}, steiner_edges={cov['steiner_edge_count']}\n"
        f"- Verified Source: valmikiramayan.net/ayodhya/sarga19 | Repeat-query fetch: {r2['fetched_on_demand']}"
    )
    snapshots.append(snapshot_state(store, list(events), response=answer))

    # Step 6: Second question — Why did Rama take Sita along? (Reuses Sthala & Kala, enriches Sita + SahadharminiDharma)
    p_sita = ContextPocket(sthala="bhu_loka/ayodhya", kala="treta_yuga/14_years", patra="sita", parampara="sahadharmini_dharma")
    tx3 = store.begin_tx()
    store.merge_subgraph(
        tx3,
        build_kg(
            nodes=[
                {"id": "Patra_Sita", "label": "NominalNode", "lemma": "Sita", "citation_span": span},
                {"id": "Norm_Sahadharmini", "label": "NominalNode", "lemma": "Sahadharmini", "citation_span": span},
            ],
            edges=[
                {"source": "Patra_Sita", "target": "Norm_Sahadharmini", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
            ],
        ),
        g_macro,
        pocket=p_sita,
        memory_tier="PRAMA",
    )
    store.upsert_edge(tx3, "HAS_KARAKA", pred_id, "Patra_Sita", {"role": "KARMA", "sutra_ref": "1.4.49", "verification_status": "VERIFIED", "citation_span": span}, pocket=p_sita)
    store.commit_tx(tx3)
    cov_sita = compute_query_coverage_subgraph(store.graph, [pred_id, "Sthala_Dandaka", "Kala_14Yrs", "Norm_Sahadharmini"], top_k=6)
    events.append({"stage": "6. SITA_ENRICH_AND_ANSWER", "detail": f"Reused Sthala/Kala; added Sita + Sahadharmini (Unified={cov_sita['is_unified']}, Coverage={cov_sita['coverage_ratio']})"})
    sita_answer = (
        "Question 2: Why did Rama take Sita along for 14-year Vanavasa?\n\n"
        "Answer (Reused Sthala/Kala + Enriched Patra & Parampara):\n"
        "- Reused: Ayodhya -> Dandaka (Sthala) & Treta Yuga / 14 Years (Kala) from Prama cache.\n"
        "- Enriched Patra & Parampara: Sita (KARMA) accompanied Rama under Sahadharmini / Pativrata Dharma (Norm_Sahadharmini).\n"
        f"- Graph Theory Coverage: unified={cov_sita['is_unified']}, coverage={cov_sita['coverage_ratio']}, steiner_edges={cov_sita['steiner_edge_count']}"
    )
    snapshots.append(snapshot_state(store, list(events), response=sita_answer))

    # 7. MODERN_DAY_COUNTERFACTUAL: Present-day (kali_yuga/contemporary) pocket isolation & norms
    modern_pocket = ContextPocket(
        sthala="bhu_loka/modern_india",
        kala="kali_yuga/contemporary",
        patra="rama_and_sita",
        parampara="modern_constitutional_autonomy",
    )
    assert store.query_pocket(modern_pocket).number_of_edges() == 0
    tx4 = store.begin_tx()
    store.merge_subgraph(
        tx4,
        build_kg(
            nodes=[
                {"id": "Pred_Modern_Decision", "label": "PredicateNode", "lemma": "decision", "citation_span": span},
                {"id": "Modern_India", "label": "NominalNode", "lemma": "ModernIndia", "citation_span": span},
                {"id": "Kali_Yuga_Contemporary", "label": "NominalNode", "lemma": "KaliYugaContemporary", "citation_span": span},
                {"id": "MutualConsent", "label": "NominalNode", "lemma": "MutualConsent", "citation_span": span},
                {"id": "IndividualAutonomy", "label": "NominalNode", "lemma": "IndividualAutonomy", "citation_span": span},
            ],
            edges=[
                {"source": "Pred_Modern_Decision", "target": "Modern_India", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Modern_Decision", "target": "Kali_Yuga_Contemporary", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Modern_Decision", "target": "MutualConsent", "rel_type": "HAS_KARAKA", "role": "KARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "MutualConsent", "target": "IndividualAutonomy", "rel_type": "HAS_SAMBANDHA", "role": "SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
            ],
        ),
        g_macro,
        pocket=modern_pocket,
        memory_tier="PRAMA",
    )
    store.commit_tx(tx4)
    modern_sub = store.query_pocket(modern_pocket)
    cov_modern = compute_query_coverage_subgraph(
        modern_sub,
        ["Pred_Modern_Decision", "Modern_India", "Kali_Yuga_Contemporary", "MutualConsent", "IndividualAutonomy"],
        top_k=8,
    )
    events.append({
        "stage": "7. MODERN_DAY_COUNTERFACTUAL",
        "detail": f"kali_yuga/contemporary + modern_constitutional_autonomy (0 leakage; Unified={cov_modern['is_unified']}, Coverage={cov_modern['coverage_ratio']})",
    })
    modern_answer = (
        "Question 3 (Present-Day Counterfactual): What changes if the same situation arises today (kali_yuga/contemporary)?\n\n"
        "Answer (ContextPocket Isolation + Modern Norms):\n"
        "- Pocket Isolation: Treta Yuga Ikshvaku & Sahadharmini Dharma norms remain quarantined in treta_yuga (0 leakage into kali_yuga/contemporary).\n"
        "- Modern Sthala/Kala/Parampara: bhu_loka/modern_india | kali_yuga/contemporary | modern_constitutional_autonomy.\n"
        "- Decision: Under IndividualAutonomy & MutualConsent, parental command cannot compel a 14-year forest exile or spousal accompaniment; any relocation requires mutual adult consent.\n"
        f"- Graph Theory Coverage: unified={cov_modern['is_unified']}, coverage={cov_modern['coverage_ratio']}, steiner_edges={cov_modern['steiner_edge_count']}"
    )
    snapshots.append(snapshot_state(store, list(events), response=modern_answer))

    # 8. ORBITAL_0G_TELE_AYURVEDA: Complex non-orthodox 0G + 90-min orbit + radiation history + flight-surgeon protocol
    orbital_pocket = ContextPocket(
        sthala="antariksa/orbital_habitat",
        kala="kali_yuga/contemporary/90min_orbit_desync",
        patra="astronaut_pitta_vata_post_radiation",
        parampara="orbital_flight_surgeon_protocol",
    )
    assert store.query_pocket(orbital_pocket).number_of_edges() == 0
    tx5 = store.begin_tx()
    store.merge_subgraph(
        tx5,
        build_kg(
            nodes=[
                {"id": "Pred_Orbital_Chikitsa", "label": "PredicateNode", "lemma": "shamayati_0G", "citation_span": span},
                {"id": "Sthala_Orbital_0G", "label": "NominalNode", "lemma": "Antariksa_0G_Cabin", "citation_span": span},
                {"id": "Sthala_Majja_Srotas", "label": "NominalNode", "lemma": "MajjaDhatu_Manovaha", "citation_span": span},
                {"id": "Kala_90Min_Orbit", "label": "NominalNode", "lemma": "Orbit90Min_Bala0.50", "citation_span": span},
                {"id": "Patra_Radiation_History", "label": "NominalNode", "lemma": "PriorRadiation_BoneLoss", "citation_span": span},
                {"id": "Parampara_ZeroG_NoVamana", "label": "NominalNode", "lemma": "ZeroG_NoVamana_ShamanaOnly", "citation_span": span},
                {"id": "Mridu_Sneha_Shamana", "label": "NominalNode", "lemma": "MriduSneha_Gentle", "citation_span": span},
            ],
            edges=[
                {"source": "Pred_Orbital_Chikitsa", "target": "Sthala_Orbital_0G", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Orbital_Chikitsa", "target": "Sthala_Majja_Srotas", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Orbital_Chikitsa", "target": "Kala_90Min_Orbit", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Orbital_Chikitsa", "target": "Patra_Radiation_History", "rel_type": "HAS_KARAKA", "role": "APADANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Orbital_Chikitsa", "target": "Parampara_ZeroG_NoVamana", "rel_type": "HAS_KARAKA", "role": "KARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Parampara_ZeroG_NoVamana", "target": "Mridu_Sneha_Shamana", "rel_type": "HAS_SAMBANDHA", "role": "SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
            ],
        ),
        g_macro,
        pocket=orbital_pocket,
        memory_tier="PRAMA",
    )
    store.reinforce_samskara(tx5, "Pred_Orbital_Chikitsa", "Parampara_ZeroG_NoVamana", delta=1.5)
    store.write_audit_log(
        tx5,
        "ORBITAL_0G_CRISIS",
        [({"role": "KARANA", "lemma": "Hallucinated_Vamana_0G"}, "G2_CITATION_FAILED & DHRTI_0G_NO_EMESIS")],
    )
    store.commit_tx(tx5)
    orbital_sub = store.query_pocket(orbital_pocket)
    cov_orbital = compute_query_coverage_subgraph(
        orbital_sub,
        ["Pred_Orbital_Chikitsa", "Sthala_Orbital_0G", "Sthala_Majja_Srotas", "Kala_90Min_Orbit", "Patra_Radiation_History", "Parampara_ZeroG_NoVamana"],
        top_k=10,
    )
    events.append({
        "stage": "8. ORBITAL_0G_TELE_AYURVEDA",
        "detail": f"0G Orbital Crisis: 6 edges committed, Vamana_0G rejected, salience=2.0 (Unified={cov_orbital['is_unified']}, Coverage={cov_orbital['coverage_ratio']})",
    })
    orbital_answer = (
        "Question 4 (Non-Orthodox Stress Test): 0G Orbital Vata-Pitta Crisis with 90-min orbit & prior radiation history?\n\n"
        "Answer (4-Axis Isolation + 7-Stage Memory):\n"
        "- Sthala (2 levels): antariksa/orbital_habitat (0G dry cabin) + MajjaDhatu_Manovaha internal locus.\n"
        "- Kala (2 levels): kali_yuga/contemporary (bala_scale=0.50) + 90min_orbit_desync (16 sunrises/day).\n"
        "- Patra (Longitudinal): PriorRadiation_BoneLoss contraindicates heating Vata herbs.\n"
        "- Parampara & Prajnaparadha: orbital_flight_surgeon_protocol blocks Hallucinated_Vamana_0G (logged to audit) and reinforces ZeroG_NoVamana_ShamanaOnly (salience=2.0) -> MriduSneha_Gentle.\n"
        f"- Graph Theory Coverage: unified={cov_orbital['is_unified']}, coverage={cov_orbital['coverage_ratio']}, steiner_edges={cov_orbital['steiner_edge_count']}"
    )
    snapshots.append(snapshot_state(store, list(events), response=orbital_answer))
    return render_live_html(snapshots, out_path=out_path)


if __name__ == "__main__":
    import sys
    if "--serve" in sys.argv:
        html_bytes = run_demo_and_export().read_bytes()

        class _H(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes))); self.end_headers(); self.wfile.write(html_bytes)
            def log_message(self, fmt: str, *args: Any) -> None: pass

        ThreadingHTTPServer(("127.0.0.1", 8765), _H).serve_forever()
    else:
        print(f"Generated {run_demo_and_export()}")
