"""Live Memory & Graph Explorer for karaka-kg (static replay + optional HTTP live server)."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

from karaka_kg.mapper.fetcher import VerifiedSourceFetcher
from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, ContextPocket
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_store import InMemoryGraphStore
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


def snapshot_state(store: InMemoryGraphStore, events: List[Dict[str, Any]]) -> Dict[str, Any]:
    pockets: Dict[str, int] = {}
    nodes = []
    for nid, data in store.graph.nodes(data=True):
        pk = str(data.get("pocket_key", "default"))
        nodes.append({"id": nid, "label": data.get("label", ""), "lemma": data.get("lemma", nid), "pocket_key": pk})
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
        "audit_log": [
            {"clause_id": e["clause_id"], "reasons": [r for _, r in e["rejected"]]}
            for e in store.audit_log
        ],
        "events": events,
    }


def render_live_html(snapshots: List[Dict[str, Any]], out_path: str | Path = "build/live_memory.html") -> Path:
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>karaka-kg — Real-Time Memory &amp; Graph Explorer</title>
  <style>
    :root {{ color-scheme: light dark; --bg: #0b1120; --surface: #111827; --card: #1e293b; --border: #334155; --text: #f8fafc; --muted: #94a3b8; --accent: #38bdf8; --ok: #22c55e; --warn: #f59e0b; }}
    @media (prefers-color-scheme: light) {{ :root {{ --bg: #f8fafc; --surface: #ffffff; --card: #ffffff; --border: #cbd5e1; --text: #0f172a; --muted: #475569; --accent: #0284c7; --ok: #15803d; --warn: #b45309; }} }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); }}
    header {{ background: var(--surface); border-bottom: 1px solid var(--border); padding: 1rem 1.5rem; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 1rem; }}
    header h1 {{ margin: 0; font-size: 1.2rem; }}
    .controls {{ display: flex; gap: 0.5rem; align-items: center; }}
    button {{ background: var(--accent); color: #0f172a; border: none; border-radius: 8px; padding: 0.45rem 0.85rem; font-weight: 700; cursor: pointer; }}
    main {{ max-width: 1200px; margin: 1.25rem auto; padding: 0 1.25rem; display: grid; grid-template-columns: 1.2fr 1fr; gap: 1rem; }}
    @media (max-width: 900px) {{ main {{ grid-template-columns: 1fr; }} }}
    section {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 1rem 1.25rem; }}
    h2 {{ margin: 0 0 0.75rem; font-size: 1rem; }}
    .pill {{ display: inline-block; padding: 0.2rem 0.55rem; border-radius: 999px; font-size: 0.78rem; border: 1px solid var(--border); background: var(--card); margin: 0.15rem; }}
    .pill.ok {{ border-color: var(--ok); color: var(--ok); }}
    .pill.warn {{ border-color: var(--warn); color: var(--warn); }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; }}
    th, td {{ border-bottom: 1px solid var(--border); padding: 0.45rem 0.55rem; text-align: left; }}
    svg {{ width: 100%; height: 280px; background: var(--card); border-radius: 8px; border: 1px solid var(--border); }}
    ul {{ margin: 0; padding-left: 1.1rem; font-size: 0.85rem; }}
  </style>
</head>
<body>
  <header>
    <div>
      <h1>karaka-kg &mdash; Real-Time Memory &amp; Context Pocket Explorer</h1>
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
      <svg id="graph-svg" viewBox="0 0 600 280"></svg>
      <h2 style="margin-top:1rem;">Context Pockets (Sthala &times; Kāla &times; Pātra)</h2>
      <div id="pockets"></div>
    </section>
    <section>
      <h2>Memory Edges (Pramā &amp; Saṁskāra Salience)</h2>
      <table><thead><tr><th>Edge</th><th>Role / Sūtra</th><th>Salience</th><th>Pocket</th></tr></thead><tbody id="edges-body"></tbody></table>
      <h2 style="margin-top:1rem;">Question &amp; Grounded Answer (Prajñā)</h2>
      <pre id="response-box" style="background:var(--card);border:1px solid var(--border);border-radius:8px;padding:0.75rem;font-size:0.84rem;white-space:pre-wrap;overflow:auto;max-height:170px;">No query run yet.</pre>
      <h2 style="margin-top:1rem;">Prajñāparādha Audit Log</h2>
      <ul id="audit-list"></ul>
      <h2 style="margin-top:1rem;">Execution Timeline</h2>
      <ul id="events-list"></ul>
    </section>
  </main>
  <script>
    const SNAPSHOTS = {json.dumps(snapshots)};
    let idx = 0, timer = null;
    function render(i) {{
      const s = SNAPSHOTS[i] || SNAPSHOTS[0];
      document.getElementById('step-label').textContent = `Step ${{i + 1}} / ${{SNAPSHOTS.length}} — Nodes: ${{s.nodes.length}}, Edges: ${{s.edges.length}}`;
      document.getElementById('pockets').innerHTML = Object.entries(s.pockets).map(([k, v]) => `<span class="pill ok">${{k}} (${{v}})</span>`).join('') || '<span class="pill">No committed pockets yet</span>';
      document.getElementById('edges-body').innerHTML = s.edges.map(e => `<tr><td>${{e.source.slice(0,12)}} &rarr; ${{e.target.slice(0,12)}}</td><td>${{e.role}} (${{e.sutra}})</td><td>${{e.salience.toFixed(2)}}</td><td><code>${{e.pocket_key}}</code></td></tr>`).join('');
      document.getElementById('response-box').textContent = s.response
        ? (typeof s.response === 'string' ? s.response : JSON.stringify(s.response, null, 2))
        : 'No query run yet.';
      document.getElementById('audit-list').innerHTML = s.audit_log.flatMap(a => a.reasons.map(r => `<li><span class="pill warn">${{a.clause_id}}</span> ${{r}}</li>`)).join('') || '<li>None</li>';
      document.getElementById('events-list').innerHTML = s.events.map(ev => `<li><strong>${{ev.stage}}</strong>: ${{ev.detail}}</li>`).join('');
      const svg = document.getElementById('graph-svg');
      const pos = {{}};
      s.nodes.forEach((n, k) => {{
        const ang = (2 * Math.PI * k) / Math.max(1, s.nodes.length);
        pos[n.id] = {{ x: 300 + 180 * Math.cos(ang), y: 140 + 95 * Math.sin(ang) }};
      }});
      const lines = s.edges.map(e => pos[e.source] && pos[e.target] ? `<line x1="${{pos[e.source].x}}" y1="${{pos[e.source].y}}" x2="${{pos[e.target].x}}" y2="${{pos[e.target].y}}" stroke="#38bdf8" stroke-width="1.8" />` : '').join('');
      const circles = s.nodes.map(n => `<g><circle cx="${{pos[n.id].x}}" cy="${{pos[n.id].y}}" r="18" fill="#1e293b" stroke="${{n.label === 'PredicateNode' ? '#f59e0b' : '#22c55e'}}" stroke-width="2" /><text x="${{pos[n.id].x}}" y="${{pos[n.id].y + 4}}" fill="#f8fafc" font-size="10" text-anchor="middle">${{String(n.lemma).slice(0, 10)}}</text></g>`).join('');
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
    snapshots: List[Dict[str, Any]] = [snapshot_state(store, list(events))]

    def _mock_http(_url: str) -> str:
        return "ramah kaikeyi-varat dasaratha-vakyena ayodhyayah chaturdasha-varshani vanam jagama"

    def _mock_llm(prompt: str):
        p = json.loads(prompt)["clause"]
        sh = p["source_hash"]
        cid = "valmiki_ayodhya"
        return {
            "predicate": {"surface_form": "jagama", "lemma": "gam (exile)", "dhatu_id": "01.0987", "lakara": "LIT", "prayoga": "KARTARI", "purusa": "PRATHAMA_PURUSHA", "vacana": "EKAVACANA", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 6, "token_end": 6}},
            "nominals": [
                {"local_ref": "n_rama", "surface_form": "ramah", "lemma": "Rama", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "purusa": "PRATHAMA_PURUSHA", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 0, "token_end": 0}},
                {"local_ref": "n_kaikeyi", "surface_form": "kaikeyi-varat", "lemma": "Kaikeyi-boon", "vibhakti": "V3_TRITIYA", "vacana": "EKAVACANA", "linga": "PUM", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 1, "token_end": 1}},
                {"local_ref": "n_ayodhya", "surface_form": "ayodhyayah", "lemma": "Ayodhya", "vibhakti": "V7_SAPTAMI", "vacana": "EKAVACANA", "linga": "STRI", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 3, "token_end": 3}},
                {"local_ref": "n_vana", "surface_form": "vanam", "lemma": "Vanavasa14y", "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 5, "token_end": 5}},
            ],
            "candidate_edges": [
                {"target_local_ref": "n_rama", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.96},
                {"target_local_ref": "n_kaikeyi", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.94},
                {"target_local_ref": "n_ayodhya", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.93},
                {"target_local_ref": "n_vana", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.95},
                {"target_local_ref": "n_vana", "role": "ADHIKARANA", "sutra_ref": "9.9.99", "morph_confidence": 0.99},  # hallucinated sutra -> rejected
            ],
        }

    fetcher = VerifiedSourceFetcher(allowed_domains={"valmikiramayan.net", "carakasamhitaonline.com"}, transport=_mock_http)
    orch = KarakaPipelineOrchestrator(LLMMapper(transport=_mock_llm), reg, val, store)
    p_treta = ContextPocket(sthala="bhu_loka/ayodhya", kala="treta_yuga", patra="rama")

    events.append({"stage": "QUERY_RECEIVED", "detail": "Q: Why did Rama leave for 14-year Vanavasa? (Pocket empty -> fetch)"})
    r1 = orch.answer_on_demand("RAMA_Q1", p_treta, fetcher, "https://valmikiramayan.net/ayodhya/sarga19", "valmiki_ayodhya", [])
    events.append({"stage": "FETCH_VALIDATE_COMMIT", "detail": f"fetched={r1['fetched_on_demand']}, committed={r1['edge_count']} verified edges, rejected 1 fake sutra (9.9.99)"})
    s1 = snapshot_state(store, list(events))
    s1["response"] = (
        "Question: Why did Rama leave for 14-year Vanavasa?\n"
        "Answer (Prama): Rama (KARTA) departed for 14-year Vanavasa (KARMA) from Ayodhya (ADHIKARANA) "
        "because of Kaikeyi's invoked boons & King Dasaratha's binding promise (KARANA).\n"
        "Source: valmikiramayan.net/ayodhya/sarga19 (SHA-256 verified) | Pocket: bhu_loka/ayodhya|treta_yuga|rama"
    )
    snapshots.append(s1)

    r2 = orch.answer_on_demand("RAMA_Q2", p_treta, fetcher, "https://valmikiramayan.net/ayodhya/sarga19", "valmiki_ayodhya", [])
    events.append({"stage": "POCKET_CACHE_HIT", "detail": f"Repeat query served from Prama memory (fetched={r2['fetched_on_demand']}, edges={r2['edge_count']})"})
    s2 = snapshot_state(store, list(events))
    s2["response"] = (
        "Question (Repeat): Why did Rama leave for 14-year Vanavasa?\n"
        "Answer (From Prama Cache — zero re-fetch): Rama left for 14-year Vanavasa to uphold "
        "King Dasaratha's promise to Kaikeyi.\n"
        f"SVTS Tasks synthesized: {len(r2['svts_tasks'])} | Fetched externally: {r2['fetched_on_demand']}"
    )
    snapshots.append(s2)

    return render_live_html(snapshots, out_path=out_path)


def serve(port: int = 8765) -> None:
    html_path = run_demo_and_export()
    html_bytes = html_path.read_bytes()

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)

        def log_message(self, fmt: str, *args: Any) -> None:
            pass

    ThreadingHTTPServer(("127.0.0.1", port), _Handler).serve_forever()


if __name__ == "__main__":
    import sys
    if "--serve" in sys.argv:
        serve(8765)
    else:
        path = run_demo_and_export()
        print(f"Generated {path}")
