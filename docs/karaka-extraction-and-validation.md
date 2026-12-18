# Knowledge Graph Architecture: Citation-Backed Kāraka Extraction and Validation

## Overview

This document outlines the architecture for a computational linguistics knowledge graph leveraging Pāṇinian *Aṣṭādhyāyī* *kāraka* (semantic role) dependency relations, enhanced with rigorous citation-backed extraction and automated validation.  
\---

## 1\. Core Architecture & Schema

The knowledge graph models linguistic entities and their semantic dependencies (kārakas) derived from classical Sanskrit grammatical theory, mapped to modern ontological standards.

### 1.1 Kāraka Mapping Table

| Kāraka Role | Semantic Definition | Pāṇinian Sūtra Reference | Modern NLP Equivalent |
| :---- | :---- | :---- | :---- |
| **Kartā** | Independent doer / agent | *svatantraḥ kartā* (1.4.54) | Agent / Subject |
| **Karma** | Action target / object | *karturīpsitatamaṁ karma* (1.4.49) | Patient / Direct Object |
| **Karaṇa** | Instrumental means | *sādhakatamaṁ karaṇam* (1.4.42) | Instrument / Means |
| **Sampradāna** | Recipient / beneficiary | *karmaṇā yamabhipraiti sa sampradānam* (1.4.32) | Beneficiary / Indirect Object |
| **Apādāna** | Fixed point of departure | *dhruvam apāye ’pādānam* (1.4.24) | Source / Ablative |
| **Adhikaraṇa** | Locus / substrate | *ādhāro ’dhikaraṇam* (1.4.45) | Locative / Location |

\---

## 2\. Citation-Backed Extraction Pipeline

1. **Corpus Ingestion & Tokenization**: Raw Sanskrit or multi-lingual texts are segmented, lemmatized, and tagged using morphological analyzers tuned to Pāṇinian rules.  
2. **Dependency Induction**: Syntactic relations are mapped to semantic *kāraka* roles using neural relation extraction constrained by the *Aṣṭādhyāyī*.  
3. **Provenance & Citation Linkage**: Every extracted node and edge retains precise bibliographic citations (e.g., primary sūtra references, manuscript identifiers, or corpus line numbers) to guarantee verifiability.

\---

## 3\. Validation & Consistency Checks

* **Constraint Enforcement**: Automatically rejects invalid role assignments (e.g., violations of *sampradāna* or *apādāna* scope) via rule-based constraint engines.  
* **Confidence Scoring**: Computes confidence intervals for extracted semantic triples based on source text consensus and rule adherence.

\---

## 4\. Formal Specifications & Implementation Pseudocode

To enable deterministic verification and direct code generation, this section defines the complete, self-contained formal kāraka extraction grammar (all terminal and non-terminal productions), formal mathematical citation invariants, and the 6-stage Pāṇinian validator pipeline.

### 4.1 Complete Kāraka Extraction Grammar (EBNF) & Sūtra Resolution

The extraction grammar maps morphologically analyzed tokens—annotated with *dhātu* (verbal root), *lakāra* (tense/mood), *prayoga* (voice), *pada* (verbal diathesis), *prātipadika* (nominal stem), *vibhakti* (case), *vacana* (number), and *liṅga* (gender)—into typed dependency frames anchored at a verbal predicate (*kriyā*). Every non-terminal is explicitly defined below so the grammar is self-contained.

#### Complete EBNF Production Rules

`Clause           ::= Predicate Argument* Adjunct*`  
`Predicate        ::= PredicateID VerbalRoot Lakara Prayoga Pada PredicateClass CitationSpan`  
`Argument         ::= KarakaRole NominalPhrase SutraRef CitationSpan`  
`Adjunct          ::= AdjunctType NominalPhrase CitationSpan`  
`NominalPhrase    ::= TokenID Lemma Vibhakti Number Gender Person? Modifier*`  
`Modifier         ::= TokenID Lemma Vibhakti Number Gender`

`KarakaRole       ::= "KARTA" | "KARMA" | "KARANA" | "SAMPRADANA" | "APADANA" | "ADHIKARANA"`  
`AdjunctType      ::= "SAMBANDHA" | "SAMBODHANA" | "KRIYAVISESHANA" | "HETU" | "UPAPADA"`  
`Prayoga          ::= "KARTARI" | "KARMANI" | "BHAVE"`  
`Pada             ::= "PARASMAIPADA" | "ATMANEPADA" | "UBHAYAPADA"`  
`PredicateClass   ::= "TINANTA" | "KRDANTA" | "SANADI_NIC"`  
`Lakara           ::= "LAT" | "LIT" | "LUT" | "LRT" | "LET" | "LOT"`  
                   `| "LAN" | "LIN_VIDHI" | "LIN_ASHIR" | "LUN" | "LRN"`  
`Vibhakti         ::= "V1_PRATHAMA" | "V2_DVITIYA" | "V3_TRITIYA" | "V4_CATURTHI"`  
                   `| "V5_PANCAMI" | "V6_SASTHI" | "V7_SAPTAMI" | "SAMBODHANA"`  
`Number           ::= "EKAVACANA" | "DVIVACANA" | "BAHUVACANA"`  
`Gender           ::= "PUM" | "STRI" | "NAPUMSAKA" | "AVYA"`  
`Person           ::= "PRATHAMA_PURUSHA" | "MADHYAMA_PURUSHA" | "UTTAMA_PURUSHA"`

`SutraRef         ::= Adhyaya "." PadaNum "." SutraNum`  
`Adhyaya          ::= "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8"`  
`PadaNum          ::= "1" | "2" | "3" | "4"`  
`SutraNum         ::= Digit+`  
`CitationSpan     ::= CorpusID ":" LineRange ":" TokenOffsetStart "-" TokenOffsetEnd`  
`CorpusID         ::= [A-Za-z0-9_.-]+`  
`LineRange        ::= PositiveInt ("-" PositiveInt)?`  
`TokenOffsetStart ::= NonNegInt`  
`TokenOffsetEnd   ::= NonNegInt   (* Constraint: TokenOffsetStart <= TokenOffsetEnd *)`  
`PredicateID      ::= [A-Za-z0-9_:-]+`  
`TokenID          ::= [A-Za-z0-9_:-]+`  
`VerbalRoot       ::= [A-Za-z0-9_~^'-]+`  
`Lemma            ::= [A-Za-z0-9_~^'-]+`  
`Digit            ::= [0-9]`  
`NonNegInt        ::= "0" | [1-9] Digit*`  
`PositiveInt      ::= [1-9] Digit*`

#### Sūtra-Driven Vibhakti-to-Kāraka Resolution Rules

Note on Pāṇinian voice (*prayoga*) and *abhihita* (morphological expression, *Aṣṭādhyāyī* `2.3.1` *anabhihite*):

* In **Kartari Prayoga** (active voice, `3.4.69` *laḥ karmaṇi ca bhāve cākarmakebhyaḥ*), the verbal suffix expresses **Kartā** (*abhihita kartā*), which therefore takes `V1_PRATHAMA` (`2.3.46` *prātipadikārthaliṅgaparimāṇavacanamātre prathamā*); *anabhihita* **Karma** takes `V2_DVITIYA` (`2.3.2` *karmaṇi dvitīyā*).  
* In **Karmaṇi Prayoga** (passive voice), the verbal suffix expresses **Karma** (*abhihita karma*), so **Karma** takes `V1_PRATHAMA` (`2.3.46`) and *anabhihita* **Kartā** takes `V3_TRITIYA` (`2.3.18` *kartṛkaraṇayos tṛtīyā*).  
* In **Bhāve Prayoga** (impersonal voice, restricted to *akarmaka* intransitive roots), neither *kartā* nor *karma* is *abhihita* by the verb (which defaults to `PRATHAMA_PURUSHA`, `EKAVACANA`), so **Kartā** takes `V3_TRITIYA` (`2.3.18`) and no `KARMA` is licensed.  
* In **Causal (*ṇic*, `1.4.52` *gatibuddhipratyavasānārthaśabdakarmākarmakāṇām aṇi kartā sa ṇau*)** constructions, the *prayojaka* (causer) becomes the primary **Kartā**, while the *prayojya* (causee) of motion, cognition, consumption, sound-object, or intransitive roots is assigned **Karma** (`V2_DVITIYA`).

`def extract_karaka_candidates(clause_tokens, predicate):`  
    `"""`  
    `Maps morphologically tagged tokens in a clause to candidate karaka edges`  
    `according to Astadhyayi rules (1.4.23-1.4.55 & 2.3.1-2.3.73).`  
    `Note: Sambodhana (vocative, 2.3.47) and non-krdanta Sasthi (2.3.50) are non-karaka`  
    `and emit Adjuncts rather than KarakaRole edges.`  
    `"""`  
    `candidates = []`  
    `voice = predicate.prayoga  # 'KARTARI' | 'KARMANI' | 'BHAVE'`

    `for np in clause_tokens.nominal_phrases:`  
        `v = np.vibhakti`  
        `roles = []  # list of (KarakaRole, SutraRef)`

        `# Rule 1: Prathama (2.3.46) -> Abhihita karaka (except in Bhave prayoga)`  
        `if v == "V1_PRATHAMA":`  
            `if voice == "KARTARI":`  
                `roles.append(("KARTA", "1.4.54"))`  
            `elif voice == "KARMANI":`  
                `roles.append(("KARMA", "1.4.49"))`  
            `# In BHAVE prayoga, V1_PRATHAMA does not license a karaka role`

        `# Rule 2: Dvitiya (2.3.2) -> Anabhihita Karma, or secondary karma in dvikarmaka (1.4.51),`  
        `# or causee karma in nic causative (1.4.52), or motion destination (2.3.12)`  
        `elif v == "V2_DVITIYA":`  
            `if voice == "KARTARI" or predicate.is_dvikarmaka or predicate.is_causative_nic:`  
                `roles.append(("KARMA", "2.3.2"))`  
            `if predicate.is_dvikarmaka:`  
                `roles.append(("KARMA", "1.4.51"))  # akathitam ca`  
            `if predicate.is_causative_nic:`  
                `roles.append(("KARMA", "1.4.52"))  # prayojya causee karma`  
            `if predicate.has_motion_semantics:`  
                `roles.append(("KARMA", "2.3.12"))  # gatyarthakarmani dvitiyacaturthyau`

        `# Rule 3: Tritiya (2.3.18) -> Anabhihita Karta (Karmani/Bhave) or Karana (1.4.42)`  
        `elif v == "V3_TRITIYA":`  
            `if voice in ("KARMANI", "BHAVE"):`  
                `roles.append(("KARTA", "2.3.18"))`  
            `roles.append(("KARANA", "1.4.42"))`

        `# Rule 4: Caturthi (2.3.13) -> Sampradana (1.4.32) or motion goal (2.3.12)`  
        `elif v == "V4_CATURTHI":`  
            `roles.append(("SAMPRADANA", "1.4.32"))`  
            `if predicate.has_motion_semantics:`  
                `roles.append(("KARMA", "2.3.12"))`

        `# Rule 5: Pancami (2.3.28) -> Apadana (1.4.24)`  
        `elif v == "V5_PANCAMI":`  
            `roles.append(("APADANA", "1.4.24"))`

        `# Rule 6: Saptami (2.3.36) -> Adhikarana (1.4.45)`  
        `elif v == "V7_SAPTAMI":`  
            `roles.append(("ADHIKARANA", "1.4.45"))`

        `# Rule 7: Sasthi (2.3.50) -> Non-karaka sambandha unless governed by krdanta (2.3.65)`  
        `elif v == "V6_SASTHI" and predicate.predicate_class == "KRDANTA":`  
            `roles.extend([("KARTA", "2.3.65"), ("KARMA", "2.3.65")])`

        `# Rule 8: Sambodhana (2.3.47) -> Non-karaka vocative (no KarakaRole candidate emitted)`  
        `elif v == "SAMBODHANA":`  
            `continue`

        `for role, sutra in roles:`  
            `candidates.append({`  
                `"predicate_id": predicate.id,`  
                `"role": role,`  
                `"target_np": np,`  
                `"sutra_ref": sutra,`  
                `"citation_span": np.citation_span,`  
                `"predicate_span": predicate.citation_span,`  
                `"source_hash": predicate.source_hash,`  
                `"morph_confidence": min(predicate.morph_confidence, np.morph_confidence),`  
            `})`

    `return candidates`

\---

### 4.2 Citation Bridge Verification Rules & Formal Invariants

Every extracted node and kāraka edge *e \= (p, r, n, s, σ\_p, σ\_n, h)*—where *p* is the predicate, *r ∈ KarakaRole*, *n* is the target nominal phrase, *s* is the canonical *Aṣṭādhyāyī* `SutraRef`, *σ\_p* and *σ\_n* are `CitationSpan` intervals, and *h* is the SHA-256 corpus digest—must satisfy five formal mathematical invariants before insertion into the knowledge graph.

#### Formal Mathematical Invariants

1. **Invariant I1 (Provenance Completeness & Cryptographic Integrity)**:

   For every edge *e ∈ E*: *σ\_p ≠ ∅ ∧ σ\_n ≠ ∅ ∧ s ≠ ∅ ∧ σ\_p.corpus\_id \= σ\_n.corpus\_id ∧ h \= SHA256(Doc(σ\_n.corpus\_id))*.

1. **Invariant I2 (Bounded Contiguous Span Grounding)**:

   For any span *σ \= (c, \[l\_1, l\_2\], \[t\_1, t\_2\])* in document *D \= Doc(c)*:  
   *1 ≤ l\_1 ≤ l\_2 ≤ \|D.lines\| ∧ 0 ≤ t\_1 ≤ t\_2 \< \|D.tokens(l\_1..l\_2)\|* and *Slice(D, σ) ≠ ∅*.

1. **Invariant I3 (Morphological Sandhi-Split Equivalence)**:

   Let *w \= Slice(D, σ\_n)* be the surface token slice. There must exist a valid Pāṇinian sandhi-split derivation *δ* such that:  
   *(lemma(n), vibhakti(n), vacana(n), liṅga(n)) ∈ MorphAnalyze(SandhiSplit(w))*  
   and analogously *(root(p), lakāra(p), prayoga(p), pada(p)) ∈ MorphAnalyze(SandhiSplit(Slice(D, σ\_p)))*.

1. **Invariant I4 (Canonical Sūtra Authority & Domain Closure)**:

   *s ∈ S\_Aṣṭādhyāyī ∧ r ∈ PermittedKarakas(s)*, where *S\_Aṣṭādhyāyī* is the closed 3,983-sūtra canonical index (`1.1.1`–`8.4.68`), and *PermittedKarakas(s)* restricts *s* to valid *kāraka* assignment sūtras (`1.4.24`–`1.4.55`, including *apavāda* exceptions such as `1.4.37` *krudhadruherṣyāsūyārthānāṁ yaṁ prati kopaḥ*) or *vibhakti* licensing sūtras (`2.3.1`–`2.3.73`).

1. **Invariant I5 (Cross-Witness Apparatus Consistency)**:

   Let *V(σ\_n)* be the critical apparatus variants at *σ\_n*:

* If *∀v ∈ V(σ\_n): vibhakti(v) \= vibhakti(n)*, then *status(e) \= VERIFIED* (*w\_witness \= 1.0*).  
* If *∃v ∈ V(σ\_n): vibhakti(v) ≠ vibhakti(n)* while at least one primary witness supports *(lemma(n), vibhakti(n))*, then *status(e) \= PROVISIONAL* (*w\_witness \= 0.70*).  
* If zero primary witnesses support *(lemma(n), vibhakti(n))*, then *status(e) \= REJECTED*.

#### Citation Bridge Pseudocode

`def verify_citation_bridge(edge, corpus_store, sutra_index, sandhi_verifier):`  
    `"""`  
    `Validates invariants I1-I5 for a candidate karaka edge.`  
    `Returns (is_valid: bool, status: str, diagnostics: list[str]).`  
    `"""`  
    `diagnostics = []`

    `# I1: Provenance completeness and corpus SHA-256 verification`  
    `if not edge.citation_span or not edge.predicate_span or not edge.sutra_ref or not edge.source_hash:`  
        `return False, "REJECTED", ["I1_FAILED: Null citation span, sutra_ref, or source_hash."]`  
    `if edge.citation_span.corpus_id != edge.predicate_span.corpus_id:`  
        `return False, "REJECTED", ["I1_FAILED: Predicate and argument spans reference different corpora."]`

    `doc = corpus_store.get_document(edge.citation_span.corpus_id)`  
    `if doc is None or doc.sha256 != edge.source_hash:`  
        `return False, "REJECTED", ["I1_FAILED: Unknown corpus_id or SHA-256 hash mismatch."]`

    `# I2: Bounded contiguous span grounding for both predicate and target NP`  
    `pred_tokens = doc.slice_tokens(`  
        `edge.predicate_span.line_range,`  
        `edge.predicate_span.token_start,`  
        `edge.predicate_span.token_end,`  
    `)`  
    `np_tokens = doc.slice_tokens(`  
        `edge.citation_span.line_range,`  
        `edge.citation_span.token_start,`  
        `edge.citation_span.token_end,`  
    `)`  
    `if not pred_tokens or not np_tokens:`  
        `return False, "REJECTED", ["I2_FAILED: Out-of-bounds or empty token slice."]`

    `# I3: Morphological sandhi-split equivalence`  
    `if not sandhi_verifier.matches_inflection(`  
        `np_tokens,`  
        `edge.target_np.lemma,`  
        `edge.target_np.vibhakti,`  
        `edge.target_np.number,`  
        `edge.target_np.gender,`  
    `):`  
        `return False, "REJECTED", [`  
            `f"I3_FAILED: NP slice '{np_tokens}' does not derive "`  
            `f"({edge.target_np.lemma}, {edge.target_np.vibhakti}, {edge.target_np.number}, {edge.target_np.gender})."`  
        `]`

    `# I4: Canonical sutra authority and role compatibility`  
    `sutra_entry = sutra_index.lookup(edge.sutra_ref)`  
    `if sutra_entry is None:`  
        `return False, "REJECTED", [f"I4_FAILED: Unknown Astadhyayi sutra '{edge.sutra_ref}'."]`  
    `if edge.role not in sutra_entry.permitted_karakas:`  
        `return False, "REJECTED", [`  
            `f"I4_FAILED: Sutra {edge.sutra_ref} does not permit karaka role {edge.role}."`  
        `]`

    `# I5: Critical apparatus / cross-witness consistency check`  
    `variants = corpus_store.get_variants(edge.citation_span)`  
    `if not any(v.supports_reading(edge.target_np.lemma, edge.target_np.vibhakti) for v in variants):`  
        `return False, "REJECTED", ["I5_FAILED: No primary witness supports extracted lemma/vibhakti."]`  
    `if any(v.alters_vibhakti(edge.target_np.vibhakti) for v in variants):`  
        `diagnostics.append("I5_WARN: Variant witness alters vibhakti; downgrading edge to PROVISIONAL.")`  
        `return True, "PROVISIONAL", diagnostics`

    `return True, "VERIFIED", diagnostics`

\---

### 4.3 Step-by-Step Deterministic Validation Gates

The validator processes candidate clause graphs through **six sequential, deterministic validation gates** (*G1 → G6*), enforcing Pāṇinian meta-rules (*paribhāṣā*, including *ekasaṁjñādhikāra* `1.4.1`, *vipratiṣedhe paraṁ kāryam* `1.4.2`, and *apavāda* specificity precedence) and *Dhātupāṭha* subcategorization constraints before committing triples.

#### Formal Gate Specifications (G1–G6)

* **Gate G1 — Structural, Schema & Voice-Role Compatibility Gate**:  
  * Verifies non-null required attributes (`predicate_id`, `role`, `target_np`, `sutra_ref`, `citation_span`, `predicate_span`, `source_hash`, `morph_confidence`).  
  * Enforces global voice-role invariants: in `BHAVE` *prayoga*, rejects `KARMA` (`3.4.69` restricts *bhāve* to *akarmaka* roots) and rejects `V1_PRATHAMA` kāraka bindings.  
* **Gate G2 — Citation Bridge Gate**:  
  * Evaluates invariants *I1–I5* via `verify_citation_bridge()`. Drops any edge returning `REJECTED` and records `VERIFIED` or `PROVISIONAL` witness status.  
* **Gate G3 — Abhihita Morphological Agreement & Uniqueness Gate (`2.3.1` / `2.3.46`)**:  
  * For `TINANTA` (finite verbal) predicates: requires at most one `V1_PRATHAMA` *abhihita* kāraka argument (`KARTA` in `KARTARI`, `KARMA` in `KARMANI`), and verifies strict agreement in *puruṣa* (person) and *vacana* (number) between predicate and *abhihita* NP (allowing conjoined *dvandva* or *ca*\-coordinated NPs to sum *vacana* and resolve *puruṣa* via `1.4.105`–`1.4.108` *yuṣmady upapade...*).  
  * For `KRDANTA` (participial, e.g., *\-kta*, *\-ktavatu*, *\-śatṛ*, *\-śānac*, *kṛtya*) predicates: additionally enforces *liṅga* (gender) agreement between predicate and *abhihita* `V1_PRATHAMA` argument.  
* **Gate G4 — Ekasaṁjñādhikāra (`1.4.1`) & Apavāda/Para Conflict Resolution Gate**:  
  * Within the *ekasaṁjñādhikāra* section (`1.4.1` *ā kaḍārād ekā saṁjñā*, spanning `1.4.1`–`2.2.38`), a single token cannot simultaneously hold two competing *kāraka* labels for the same predicate.  
  * Competing candidates on the same `token_id` are ordered strictly by:  
1. **Apavāda precedence**: specific exception sūtra (`is_apavada == True`) overrides general *utsarga* sūtra;  
2. **Para precedence (`1.4.2` *vipratiṣedhe paraṁ kāryam*)**: among rules of equal generality, the later sūtra in *Aṣṭādhyāyī* linear order (`1.1.1` ≺ … ≺ `8.4.68`) wins;  
3. **Morphological confidence**: tie-breaker `morph_confidence`.  
* **Gate G5 — Dhātupāṭha Valence, Transitivity & Clause-Level Role Cardinality Gate**:  
  * Queries the Pāṇinian *Dhātupāṭha* entry for `predicate.root`:  
    * **Akarmaka (intransitive) roots**: rejects `KARMA` unless licensed by causal *\-ṇic-* (`1.4.52`), motion-goal sūtras (`2.3.12`), or explicit *sūtra* exception (`allows_intransitive_karma`, e.g., time/distance/locus *adhikaraṇa*\-to-*karma* rules `1.4.46`–`1.4.48` *adhiśīṅsthāsāṁ karma*, *abhiniviśaś ca*, *upānvadhyāṅvasaḥ*).  
    * **Sakarmaka (monotransitive) vs. Dvikarmaka (ditransitive, `1.4.51` *duh-yāc-pac-daṇḍ...*) roots**: non-*dvikarmaka*, non-causative active clauses allow at most one primary `KARMA` (excluding coordinated NPs); *dvikarmaka* or *\-ṇic-* clauses allow both *pradhāna* (primary) and *apradhāna*/*prayojya* (secondary) `KARMA` edges.  
  * Enforces clause-level uniqueness for non-repeatable core roles (`KARTA`, `KARANA`, `SAMPRADANA`, `APADANA`) per predicate unless explicitly coordinated.  
* **Gate G6 — Calibrated Confidence Scoring & Atomic Graph Commit Gate**:  
  * Computes calibrated edge confidence: *C(e) \= round(c\_morph(e) × w\_witness(e) × w\_rule(e), 4\)*, where *w\_witness ∈ {1.0, 0.70}* (`VERIFIED` vs. `PROVISIONAL`) and *w\_rule ∈ {1.0, 0.90}* (*apavāda* vs. *utsarga*).  
  * Drops any edge with *C(e) \< τ\_min* (default threshold *τ\_min \= 0.50*) and emits an atomic graph transaction for all surviving edges.

#### Step-by-Step Validator Pseudocode

`def validate_clause_graph(`  
    `clause_graph,`  
    `corpus_store,`  
    `sutra_index,`  
    `sandhi_verifier,`  
    `dhatupatha,`  
    `min_confidence=0.50,`  
`):`  
    `"""`  
    `Executes deterministic validation gates G1 -> G6 over a candidate clause graph.`  
    `Returns {clause_id, committed_edges, rejected_edges, audit_log}.`  
    `"""`  
    `g2_passed = []`  
    `rejected_edges = []`  
    `audit_log = []`  
    `pred = clause_graph.predicate`

    `# Gate G1 (Schema & Voice-Role Compatibility) & Gate G2 (Citation Bridge)`  
    `for edge in clause_graph.candidate_edges:`  
        `if not edge.has_required_fields():`  
            `rejected_edges.append((edge, "G1_SCHEMA_ERROR"))`  
            `continue`  
        `if pred.prayoga == "BHAVE" and (edge.role == "KARMA" or edge.target_np.vibhakti == "V1_PRATHAMA"):`  
            `rejected_edges.append((edge, "G1_BHAVE_VOICE_VIOLATION"))`  
            `continue`

        `ok, status, diags = verify_citation_bridge(edge, corpus_store, sutra_index, sandhi_verifier)`  
        `audit_log.extend(diags)`  
        `if not ok:`  
            `rejected_edges.append((edge, f"G2_CITATION_FAILED: {diags}"))`  
            `continue`  
        `edge.verification_status = status`  
        `g2_passed.append(edge)`

    `# Gate G3: Abhihita Morphological Agreement & Uniqueness (2.3.1 / 2.3.46)`  
    `g3_passed = []`  
    `abhihita_edges = [e for e in g2_passed if e.target_np.vibhakti == "V1_PRATHAMA"]`  
    `if pred.predicate_class == "TINANTA" and len(abhihita_edges) > 1 and not clause_graph.is_coordinated(abhihita_edges):`  
        `for edge in abhihita_edges:`  
            `rejected_edges.append((edge, "G3_MULTIPLE_UNCOORDINATED_ABHIHITA"))`  
        `abhihita_edges = []`

    `for edge in g2_passed:`  
        `if edge.target_np.vibhakti == "V1_PRATHAMA":`  
            `if edge not in abhihita_edges:`  
                `continue`  
            `check_gender = (pred.predicate_class == "KRDANTA")`  
            `if not pred.agrees_with(edge.target_np, check_gender=check_gender, coordinated_group=abhihita_edges):`  
                `rejected_edges.append((edge, "G3_ABHIHITA_AGREEMENT_MISMATCH"))`  
                `continue`  
        `g3_passed.append(edge)`

    `# Gate G4: Ekasamjnadhikara (1.4.1) single-role & Apavada/Para (1.4.2) conflict resolution`  
    `edges_by_token = group_by(g3_passed, key=lambda e: e.target_np.token_id)`  
    `g4_passed = []`  
    `for token_id, competing_edges in edges_by_token.items():`  
        `if len(competing_edges) == 1:`  
            `g4_passed.append(competing_edges[0])`  
        `else:`  
            `winner = max(`  
                `competing_edges,`  
                `key=lambda e: (`  
                    `sutra_index.is_apavada(e.sutra_ref),`  
                    `sutra_index.numeric_order(e.sutra_ref),  # 1.4.2 vipratisedhe param karyam`  
                    `e.morph_confidence,`  
                `),`  
            `)`  
            `g4_passed.append(winner)`  
            `for loser in competing_edges:`  
                `if loser is not winner:`  
                    `rejected_edges.append((loser, f"G4_PREEMPTED_BY_{winner.sutra_ref}"))`

    `# Gate G5: Dhatupatha Valence, Transitivity & Clause-Level Role Cardinality`  
    `dhatu = dhatupatha.lookup(pred.root)`  
    `if dhatu is None:`  
        `return {`  
            `"clause_id": clause_graph.id,`  
            `"committed_edges": [],`  
            `"rejected_edges": rejected_edges + [(e, "G5_UNKNOWN_DHATU") for e in g4_passed],`  
            `"audit_log": audit_log + [f"Unknown verbal root: {pred.root}"],`  
        `}`

    `g5_temp = []`  
    `for edge in g4_passed:`  
        `if edge.role == "KARMA" and dhatu.is_intransitive and pred.predicate_class != "SANADI_NIC":`  
            `if not sutra_index.allows_intransitive_karma(edge.sutra_ref):`  
                `rejected_edges.append((edge, "G5_AKARMAKA_KARMA_VIOLATION"))`  
                `continue`  
        `g5_temp.append(edge)`

    `# Enforce role cardinality per predicate (allowing Dvikarmaka/NIC dual Karma or coordinated NPs)`  
    `g5_passed = []`  
    `for role, role_edges in group_by(g5_temp, key=lambda e: e.role).items():`  
        `max_allowed = 2 if (role == "KARMA" and (dhatu.is_dvikarmaka or pred.predicate_class == "SANADI_NIC")) else 1`  
        `if len(role_edges) <= max_allowed or clause_graph.is_coordinated(role_edges):`  
            `g5_passed.extend(role_edges)`  
        `else:`  
            `ranked = sorted(role_edges, key=lambda e: e.morph_confidence, reverse=True)`  
            `g5_passed.extend(ranked[:max_allowed])`  
            `for overflow in ranked[max_allowed:]:`  
                `rejected_edges.append((overflow, f"G5_ROLE_CARDINALITY_EXCEEDED_{role}"))`

    `# Gate G6: Calibrated Confidence Scoring, Threshold Gate & Atomic Commit Preparation`  
    `committed_edges = []`  
    `for edge in g5_passed:`  
        `witness_weight = 1.0 if edge.verification_status == "VERIFIED" else 0.70`  
        `rule_weight = 1.0 if sutra_index.is_apavada(edge.sutra_ref) else 0.90`  
        `edge.final_confidence = round(edge.morph_confidence * witness_weight * rule_weight, 4)`  
        `if edge.final_confidence < min_confidence:`  
            `rejected_edges.append((edge, f"G6_BELOW_CONFIDENCE_THRESHOLD_{edge.final_confidence}"))`  
            `continue`  
        `committed_edges.append(edge)`

    `return {`  
        `"clause_id": clause_graph.id,`  
        `"committed_edges": committed_edges,`  
        `"rejected_edges": rejected_edges,`  
        `"audit_log": audit_log,`  
    `}`