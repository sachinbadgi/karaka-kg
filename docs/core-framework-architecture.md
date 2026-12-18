# Core Framework Architecture: Pāṇinian Kāraka Knowledge Graph Engine

## 1\. System Overview & Architectural Goals

This technical specification defines the end-to-end architecture for a neuro-symbolic computational linguistics framework that extracts, validates, and persists Pāṇinian *Aṣṭādhyāyī* *kāraka* (semantic role) dependency graphs from Sanskrit and Sanskrit-derived corpora. The architecture separates probabilistic neural/LLM mapping from deterministic grammatical verification and ACID-compliant graph storage so Gemini or any code-generation agent can translate these specifications directly into production Python or TypeScript services.

### Core Subsystems

1. **Node Registry & Canonical Ontology Service**: Manages typed graph entities (*Kriyā* verbal predicates, *Subanta* nominal phrases, *Dhātu* roots, *Sūtra* rule nodes, and *CorpusSpan* provenance anchors), enforcing deterministic content-addressed IDs and cross-clause deduplication.  
2. **LLM Mapper (Neuro-Symbolic Candidate Extractor)**: Prompts a structured-output LLM with morphologically segmented clauses and *Aṣṭādhyāyī* rule context to propose candidate `(Predicate, KarakaRole, Argument)` triples with sūtra justifications and token spans.  
3. **Deterministic Kāraka & Citation Bridge Validator**: Executes a six-stage verification pipeline checking schema integrity, SHA-256 corpus span alignment, *sandhi*\-split inflectional compatibility, *abhihita* agreement, *ekasaṁjñādhikāra* (`1.4.1`) / *apavāda* conflict resolution, and *Dhātupāṭha* valence constraints.  
4. **Transactional Graph Store**: Persists verified nodes, typed *kāraka* edges, provenance bridges, and rejection audit logs in a property-graph or RDF/LPG backend with idempotent upserts and rollback support.

\---

## 2\. Knowledge Graph Schema Specification

### 2.1 Node Types & Canonical Schemas

Every node in the knowledge graph inherits from `BaseGraphNode` and uses a deterministic SHA-256 canonical identifier (`node_id`) computed from its immutable natural key so repeated extractions merge cleanly without duplicate vertices.

| Node Label | Natural Key Fields | Required Properties | Description |
| :---- | :---- | :---- | :---- |
| `PredicateNode` (`Kriya`) | `corpus_id`, `line_range`, `token_span`, `dhatu_id` | `node_id`, `surface_form`, `lemma`, `dhatu_id`, `lakara` (tense/mood), `prayoga` (`KARTARI` / `KARMANI` / `BHAVE`), `pada`, `purusa` (person), `vacana` (number), `linga` (gender, optional), `is_krdanta` (bool), `has_nic_causative` (bool), `citation_span` | Represents a verbal action (*kriyā*) or participial (*kṛdanta*) predicate anchoring a clause frame. |
| `NominalNode` (`Subanta`) | `corpus_id`, `line_range`, `token_span`, `lemma` | `node_id`, `surface_form`, `lemma`, `vibhakti` (`V1_PRATHAMA`..`V7_SAPTAMI`, `SAMBODHANA`), `vacana`, `linga`, `purusa`, `semantic_class` (`ANIM` / `INANIM` / `LOC` / `ABS`), `citation_span` | Represents an inflected nominal phrase (*subanta*) or pronoun participating in a *kāraka* relation. |
| `DhatuNode` | `dhatu_code` (Dhātupāṭha index) | `node_id`, `dhatu_code`, `root_iast`, `root_devanagari`, `gana` (1..10), `transitivity` (`SAKARMAKA` / `AKARMAKA` / `DVIKARMAKA`), `has_motion_semantics` (bool) | Canonical verbal root entry from the Pāṇinian *Dhātupāṭha* governing subcategorization and valence. |
| `SutraNode` | `sutra_id` (e.g., `1.4.54`) | `node_id`, `sutra_id`, `adhyaya`, `pada`, `sutra_num`, `text_iast`, `rule_type` (`SAMJNA` / `VIBHAKTI` / `PARIBHASA` / `ADHIKARA`), `is_apavada` (bool), `permitted_karakas` (`list[KarakaRole]`), `numeric_order` (int) | Authoritative rule node from the *Aṣṭādhyāyī* (`1.1.1`–`8.4.68`) licensing a semantic role or case assignment. |
| `CorpusSpanNode` | `corpus_id`, `source_hash`, `line_range`, `token_start`, `token_end` | `node_id`, `corpus_id`, `source_hash`, `edition_name`, `line_range`, `token_start`, `token_end`, `raw_text`, `sandhi_split_tokens` | Immutable textual witness anchor linking graph assertions to exact character/token offsets in a verified source edition. |

### 2.2 Edge Types & Relational Constraints

| Edge Type | Source \-\> Target | Required Properties | Cardinality & Invariants |
| :---- | :---- | :---- | :---- |
| `HAS_KARAKA` | `PredicateNode` \-\> `NominalNode` | `edge_id`, `role` (`KARTA` / `KARMA` / `KARANA` / `SAMPRADANA` / `APADANA` / `ADHIKARANA`), `sutra_ref`, `verification_status` (`VERIFIED` / `PROVISIONAL`), `morph_confidence` (float), `final_confidence` (float), `abhihita` (bool), `validated_at` (ISO-8601) | **1-to-1 per target token** within a single predicate frame (*ekasaṁjñādhikāra* `1.4.1`). At most one `abhihita = true` edge per finite predicate. |
| `HAS_SAMBANDHA` | `NominalNode` \-\> `NominalNode` | `edge_id`, `relation_subtype` (`SHESHA_SASTHI` / `VISESHANA`), `sutra_ref` (`2.3.50`), `final_confidence` | Non-*kāraka* genitive or adjectival modifier link excluded from *kāraka* valence checks. |
| `DERIVED_FROM_DHATU` | `PredicateNode` \-\> `DhatuNode` | `edge_id`, `pratyaya_chain` (`list[str]`) | **N-to-1**: Every `PredicateNode` must resolve to exactly one canonical `DhatuNode`. |
| `LICENSED_BY_SUTRA` | `HAS_KARAKA` (reified) / `PredicateNode` \-\> `SutraNode` | `edge_id`, `rule_precedence` (`UTSARGA` / `APAVADA` / `PARA`) | **N-to-1**: Grounds every *kāraka* edge in an active *Aṣṭādhyāyī* rule node. |
| `ATTESTED_IN` | `PredicateNode` / `NominalNode` \-\> `CorpusSpanNode` | `edge_id`, `witness_status` (`PRIMARY` / `VARIANT`), `alignment_score` (float) | **N-to-1**: Mandatory provenance edge; nodes without `ATTESTED_IN` fail commit. |

\---

## 3\. Node Registry Architecture

The **Node Registry** acts as the canonical identity, schema-enforcement, and lookup layer sitting between the LLM Mapper, the Validator, and the Graph Store. It prevents entity fragmentation across multi-sentence documents and guarantees deterministic `node_id` generation.

### 3.1 Canonical ID Generation & Normalization

* **Deterministic Hashing**: `node_id = f"{label}:{sha256(canonical_json(natural_key_fields))[:24]}"`  
* **Unicode & Transliteration Normalization**: All Sanskrit strings are normalized to NFC Unicode and indexed in both **IAST** (primary canonical key) and **SLP1** (morphological analyzer interchange format) prior to hashing.  
* **Reference Lexicon Caching**: On startup, the Node Registry preloads immutable read-only lookup tables for all \~3,983 *Aṣṭādhyāyī* sūtras (`SutraNode`) and \~2,000 *Dhātupāṭha* roots (`DhatuNode`) into an in-memory dictionary index for O(1) validation lookups.

### 3.2 Node Registry Reference Implementation (Python)

`from dataclasses import dataclass`  
`from typing import Literal, Optional, Dict`  
`import hashlib, json, unicodedata`

`KarakaRole = Literal['KARTA', 'KARMA', 'KARANA', 'SAMPRADANA', 'APADANA', 'ADHIKARANA']`  
`Prayoga = Literal['KARTARI', 'KARMANI', 'BHAVE']`  
`Vibhakti = Literal[`  
    `'V1_PRATHAMA', 'V2_DVITIYA', 'V3_TRITIYA', 'V4_CATURTHI',`  
    `'V5_PANCAMI', 'V6_SASTHI', 'V7_SAPTAMI', 'SAMBODHANA'`  
`]`

`@dataclass(frozen=True)`  
`class CitationSpan:`  
    `corpus_id: str`  
    `source_hash: str`  
    `line_range: str`  
    `token_start: int`  
    `token_end: int`

`@dataclass`  
`class RegisteredNode:`  
    `node_id: str`  
    `label: str`  
    `natural_key: Dict[str, object]`  
    `properties: Dict[str, object]`  
    `status: Literal['STAGED', 'VERIFIED', 'REJECTED'] = 'STAGED'`

`class NodeRegistry:`  
    `'''Canonical entity registry ensuring deterministic IDs and O(1) reference lookups.'''`  
    `def __init__(self, sutra_catalog: Dict[str, dict], dhatu_catalog: Dict[str, dict]):`  
        `self._nodes: Dict[str, RegisteredNode] = {}`  
        `self._sutra_index = sutra_catalog`  
        `self._dhatu_index = dhatu_catalog`

    `@staticmethod`  
    `def compute_node_id(label: str, natural_key: Dict[str, object]) -> str:`  
        `normalized = {`  
            `k: unicodedata.normalize('NFC', v) if isinstance(v, str) else v`  
            `for k, v in sorted(natural_key.items())`  
        `}`  
        `digest = hashlib.sha256(json.dumps(normalized, ensure_ascii=False).encode('utf-8')).hexdigest()[:24]`  
        `return f'{label}:{digest}'`

    `def register_nominal(self, span: CitationSpan, surface: str, lemma: str,`  
                         `vibhakti: Vibhakti, vacana: str, linga: str, purusa: str = 'PRATHAMA') -> RegisteredNode:`  
        `nk = {`  
            `'corpus_id': span.corpus_id,`  
            `'line_range': span.line_range,`  
            `'token_span': f'{span.token_start}-{span.token_end}',`  
            `'lemma': unicodedata.normalize('NFC', lemma.strip())`  
        `}`  
        `node_id = self.compute_node_id('NominalNode', nk)`  
        `if node_id not in self._nodes:`  
            `self._nodes[node_id] = RegisteredNode(`  
                `node_id=node_id,`  
                `label='NominalNode',`  
                `natural_key=nk,`  
                `properties={`  
                    `'surface_form': unicodedata.normalize('NFC', surface),`  
                    `'lemma': nk['lemma'],`  
                    `'vibhakti': vibhakti,`  
                    `'vacana': vacana,`  
                    `'linga': linga,`  
                    `'purusa': purusa,`  
                    `'citation_span': span.__dict__`  
                `}`  
            `)`  
        `return self._nodes[node_id]`

    `def register_predicate(self, span: CitationSpan, surface: str, lemma: str,`  
                           `dhatu_code: str, lakara: str, prayoga: Prayoga,`  
                           `purusa: str, vacana: str, is_krdanta: bool = False,`  
                           `has_nic_causative: bool = False) -> RegisteredNode:`  
        `if dhatu_code not in self._dhatu_index:`  
            `raise ValueError(f'Unknown Dhatupatha code: {dhatu_code}')`  
        `nk = {`  
            `'corpus_id': span.corpus_id,`  
            `'line_range': span.line_range,`  
            `'token_span': f'{span.token_start}-{span.token_end}',`  
            `'dhatu_id': dhatu_code`  
        `}`  
        `node_id = self.compute_node_id('PredicateNode', nk)`  
        `if node_id not in self._nodes:`  
            `self._nodes[node_id] = RegisteredNode(`  
                `node_id=node_id,`  
                `label='PredicateNode',`  
                `natural_key=nk,`  
                `properties={`  
                    `'surface_form': unicodedata.normalize('NFC', surface),`  
                    `'lemma': unicodedata.normalize('NFC', lemma),`  
                    `'dhatu_id': dhatu_code,`  
                    `'lakara': lakara,`  
                    `'prayoga': prayoga,`  
                    `'purusa': purusa,`  
                    `'vacana': vacana,`  
                    `'is_krdanta': is_krdanta,`  
                    `'has_nic_causative': has_nic_causative,`  
                    `'citation_span': span.__dict__`  
                `}`  
            `)`  
        `return self._nodes[node_id]`

    `def get_node(self, node_id: str) -> Optional[RegisteredNode]:`  
        `return self._nodes.get(node_id)`

    `def get_sutra(self, sutra_id: str) -> Optional[dict]:`  
        `return self._sutra_index.get(sutra_id)`

    `def get_dhatu(self, dhatu_code: str) -> Optional[dict]:`  
        `return self._dhatu_index.get(dhatu_code)`

    `def mark_verified(self, node_id: str) -> None:`  
        `if node_id in self._nodes:`  
            `self._nodes[node_id].status = 'VERIFIED'`  
\---

## 4\. Interaction Flow: LLM Mapper, Validator & Graph Store

The framework orchestrates extraction and persistence through a strict **Propose \-\> Verify \-\> Commit** control loop. The LLM Mapper never writes directly to the Graph Store; every candidate subgraph passes through the Node Registry and Deterministic Validator first.

### 4.1 Step-by-Step Control & Data Flow

1. **Clause Segmentation & Morphological Pre-Analysis (Ingestion Layer)**  
* Input text is verified against its canonical corpus edition (`corpus_id`, `source_hash`), sandhi-split into discrete token spans, and annotated with morphological tags (`lemma`, `vibhakti`, `vacana`, `linga`, `lakara`, `prayoga`).  
1. **Candidate Graph Proposal (`LLMMapper.map_clause`)**  
* The Orchestrator builds a structured prompt containing: (a) segmented clause tokens with exact offsets, (b) candidate *Aṣṭādhyāyī* sūtra definitions retrieved for the clause's *vibhakti* and *dhātu* profile, and (c) a strict JSON Schema response contract.  
* The LLM Mapper emits a `CandidateClauseGraph` containing proposed `PredicateNode` descriptors, `NominalNode` descriptors, candidate `HAS_KARAKA` edges (with `role`, `sutra_ref`, `morph_confidence`, and `rationale`), and `citation_span` pointers.  
* **Bounded Schema Repair Loop (max 2 retries)**: If the LLM output violates JSON Schema or cites out-of-bounds token offsets, the Orchestrator returns a structured schema-error feedback payload to `LLMMapper.repair_clause()` before invoking the grammatical validator.  
1. **Entity Staging (`NodeRegistry`)**  
* The Orchestrator registers all candidate predicates, nominals, and corpus spans in `NodeRegistry` in `STAGED` state, deduplicating shared entities across clauses and binding canonical `node_id`s.  
1. **Deterministic Grammatical & Provenance Verification (`KarakaValidator.validate_clause_graph`)**  
* **Gate 1 (Schema & Reference Integrity)**: Confirms all `node_id`s exist in `NodeRegistry` and `sutra_ref` / `dhatu_id` exist in canonical indexes.  
* **Gate 2 (Citation Bridge Verification)**: Validates `source_hash`, slices raw corpus tokens at `citation_span`, checks sandhi-split inflectional derivation, and flags manuscript apparatus variants as `PROVISIONAL`.  
* **Gate 3 (Abhihita Agreement)**: Verifies person/number/gender agreement between the predicate and its `V1_PRATHAMA` argument (`KARTA` in *kartari*, `KARMA` in *karmaṇi*). Rejection code: `STAGE_3_AGREEMENT_MISMATCH`.  
* **Gate 4 (Ekasaṁjñādhikāra & Apavāda Resolution)**: Resolves multi-role collisions on the same token using *apavāda* exception precedence over *utsarga* rules, followed by *para* (`1.4.2`) rule ordering. Rejection code: `STAGE_4_PREEMPTED_BY_<SUTRA>`.  
* **Gate 5 (Dhātupāṭha Valence Check)**: Rejects `KARMA` assignments on *akarmaka* (intransitive) roots lacking causative *\-ṇic-* or motion-goal licensing (`2.3.12`). Rejection code: `STAGE_5_AKARMAKA_KARMA_VIOLATION`.  
* **Gate 6 (Confidence Calibration)**: Computes `final_confidence = round(morph_confidence * witness_weight * rule_weight, 4)` (`witness_weight` \= `1.0` for `VERIFIED`, `0.70` for `PROVISIONAL`; `rule_weight` \= `1.0` for *apavāda*, `0.90` for *utsarga*). Returns a `ValidationReport` partitioning edges into `committed_edges` and `rejected_edges`.  
1. **Atomic Graph Persistence (`GraphStore.commit_validated_subgraph`)**  
* The Graph Store opens an ACID transaction, promotes participating nodes in `NodeRegistry` to `VERIFIED`, executes idempotent `MERGE` / `UPSERT` operations for `CorpusSpanNode`, `DhatuNode`, `SutraNode`, `PredicateNode`, and `NominalNode`, writes `ATTESTED_IN`, `DERIVED_FROM_DHATU`, `LICENSED_BY_SUTRA`, and `HAS_KARAKA` edges, and appends `rejected_edges` to an immutable `ValidationAuditLog` store.

### 4.2 Sequence Diagram (Protocol Flow)

`Orchestrator          LLMMapper            NodeRegistry         KarakaValidator         GraphStore`  
     `|                    |                     |                      |                    |`  
     `|-- map_clause() --->|                     |                      |                    |`  
     `|<-- CandidateGraph -|                     |                      |                    |`  
     `|                    |                     |                      |                    |`  
     `|-- stage_entities(CandidateGraph) ------->|                      |                    |`  
     `|<-- StagedSubgraph (canonical node_ids) --|                      |                    |`  
     `|                                          |                      |                    |`  
     `|-- validate(StagedSubgraph) ------------------------------------>|                    |`  
     `|                                          |<-- get_sutra/dhatu --|                    |`  
     `|                                          |--- reference data -->|                    |`  
     `|<-- ValidationReport (committed, rejected) ----------------------|                    |`  
     `|                                                                                      |`  
     `|-- commit_transaction(committed_nodes, committed_edges, audit_log) ------------------>|`  
     `|                                          |<-- mark_verified() -----------------------|`    
     `|<-- CommitReceipt (tx_id, upserted_counts) -------------------------------------------|`  
\---

## 5\. Production Orchestrator & Graph Store Blueprint (Python)

The following complete Python blueprint specifies the exact interfaces, error handling, and transaction boundaries linking `LLMMapper`, `NodeRegistry`, `KarakaValidator`, and `GraphStore` so Gemini can translate this directly into working code.  
`from typing import Protocol, List, Tuple, Any, Dict`  
`from datetime import datetime, timezone`

`class LLMMapperProtocol(Protocol):`  
    `def map_clause(self, clause_payload: Dict[str, Any], candidate_sutras: List[dict]) -> Dict[str, Any]:`  
        `'''Returns structured CandidateClauseGraph matching strict JSON schema.'''`  
        `...`

`class GraphStoreProtocol(Protocol):`  
    `def upsert_node(self, tx: Any, node: RegisteredNode) -> None: ...`  
    `def upsert_edge(self, tx: Any, edge_type: str, src_id: str, dst_id: str, props: Dict[str, Any]) -> None: ...`  
    `def write_audit_log(self, tx: Any, clause_id: str, rejected: List[Tuple[dict, str]]) -> None: ...`  
    `def begin_tx(self) -> Any: ...`  
    `def commit_tx(self, tx: Any) -> str: ...`  
    `def rollback_tx(self, tx: Any) -> None: ...`

`class KarakaPipelineOrchestrator:`  
    `'''Coordinates clause ingestion, LLM mapping, NodeRegistry staging, validation, and GraphStore persistence.'''`  
    `def __init__(self, mapper: LLMMapperProtocol, registry: NodeRegistry,`  
                 `validator: Any, graph_store: GraphStoreProtocol):`  
        `self.mapper = mapper`  
        `self.registry = registry`  
        `self.validator = validator`  
        `self.graph_store = graph_store`

    `def process_clause(self, clause_payload: Dict[str, Any], candidate_sutras: List[dict]) -> Dict[str, Any]:`  
        `# Step 1: Propose candidate roles via LLM Mapper`  
        `raw_proposal = self.mapper.map_clause(clause_payload, candidate_sutras)`

        `# Step 2: Register & deduplicate nodes in NodeRegistry`  
        `pred_spec = raw_proposal['predicate']`  
        `pred_span = CitationSpan(**pred_spec['citation_span'])`  
        `pred_node = self.registry.register_predicate(`  
            `span=pred_span,`  
            `surface=pred_spec['surface_form'],`  
            `lemma=pred_spec['lemma'],`  
            `dhatu_code=pred_spec['dhatu_id'],`  
            `lakara=pred_spec['lakara'],`  
            `prayoga=pred_spec['prayoga'],`  
            `purusa=pred_spec['purusa'],`  
            `vacana=pred_spec['vacana'],`  
            `is_krdanta=pred_spec.get('is_krdanta', False),`  
            `has_nic_causative=pred_spec.get('has_nic_causative', False),`  
        `)`

        `np_nodes: Dict[str, RegisteredNode] = {}`  
        `for np_spec in raw_proposal['nominals']:`  
            `np_span = CitationSpan(**np_spec['citation_span'])`  
            `np_node = self.registry.register_nominal(`  
                `span=np_span,`  
                `surface=np_spec['surface_form'],`  
                `lemma=np_spec['lemma'],`  
                `vibhakti=np_spec['vibhakti'],`  
                `vacana=np_spec['vacana'],`  
                `linga=np_spec['linga'],`  
                `purusa=np_spec.get('purusa', 'PRATHAMA'),`  
            `)`  
            `np_nodes[np_spec['local_ref']] = np_node`

        `# Step 3: Bind candidate edges to canonical node_ids and run deterministic validator`  
        `staged_edges = []`  
        `for edge in raw_proposal['candidate_edges']:`  
            `target_node = np_nodes[edge['target_local_ref']]`  
            `staged_edges.append({`  
                `'predicate_node_id': pred_node.node_id,`  
                `'target_node_id': target_node.node_id,`  
                `'role': edge['role'],`  
                `'sutra_ref': edge['sutra_ref'],`  
                `'morph_confidence': edge['morph_confidence'],`  
                `'citation_span': target_node.properties['citation_span'],`  
            `})`

        `report = self.validator.validate_clause_graph(`  
            `clause_id=clause_payload['clause_id'],`  
            `predicate_node=pred_node,`  
            `nominal_nodes=list(np_nodes.values()),`  
            `candidate_edges=staged_edges,`  
        `)`

        `# Step 4: Transactional commit to GraphStore`  
        `tx = self.graph_store.begin_tx()`  
        `try:`  
            `committed_nodes = {pred_node.node_id: pred_node}`  
            `for edge in report['committed_edges']:`  
                `target_id = edge['target_node_id']`  
                `target_reg = self.registry.get_node(target_id)`  
                `if target_reg is not None:`  
                    `committed_nodes[target_id] = target_reg`

            `for node_id, node in committed_nodes.items():`  
                `self.registry.mark_verified(node_id)`  
                `self.graph_store.upsert_node(tx, node)`

            `now_iso = datetime.now(timezone.utc).isoformat()`  
            `for edge in report['committed_edges']:`  
                `edge_id = f"HAS_KARAKA:{edge['predicate_node_id']}->{edge['target_node_id']}:{edge['role']}"`  
                `self.graph_store.upsert_edge(`  
                    `tx=tx,`  
                    `edge_type='HAS_KARAKA',`  
                    `src_id=edge['predicate_node_id'],`  
                    `dst_id=edge['target_node_id'],`  
                    `props={`  
                        `'edge_id': edge_id,`  
                        `'role': edge['role'],`  
                        `'sutra_ref': edge['sutra_ref'],`  
                        `'verification_status': edge['verification_status'],`  
                        `'morph_confidence': edge['morph_confidence'],`  
                        `'final_confidence': edge['final_confidence'],`  
                        `'validated_at': now_iso,`  
                    `},`  
                `)`

            `if report['rejected_edges']:`  
                `self.graph_store.write_audit_log(tx, clause_payload['clause_id'], report['rejected_edges'])`

            `tx_id = self.graph_store.commit_tx(tx)`  
            `return {`  
                `'tx_id': tx_id,`  
                `'committed_edge_count': len(report['committed_edges']),`  
                `'rejected_edge_count': len(report['rejected_edges']),`  
            `}`  
        `except Exception:`  
            `self.graph_store.rollback_tx(tx)`  
            `raise`