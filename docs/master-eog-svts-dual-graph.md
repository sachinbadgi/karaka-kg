# **Master Architecture: Evolve-on-Graph (EoG), SVTS & Dual-Graph Integration**

# **1\. System Vision & Three-Document Modular Architecture**

This master specification unifies the **Evolve-on-Graph (EoG)** self-evolving multi-hop reasoning framework, **Symbolically Verifiable Topology Synthesis (SVTS)**, **dual-graph execution (G\_macro / G\_micro)**, and **Graph Harness** integration with the Pāṇinian kāraka neuro-symbolic layer. It is structured so a code-generation agent (such as Gemini) can translate the architecture directly into production Python code without ambiguity.

## **Modular Specification Suite**

| Document | Scope | Primary Components |
| :---- | :---- | :---- |
| **Doc 1 (This Document) — Master EoG & Dual-Graph Spec** | Top-level orchestration, self-training, and Graph Harness integration | SVTS topology generator, G\_macro / G\_micro dual-graph engine, RL self-training loop, YAML requirement/state-machine harness |
| **Doc 2 — Core Framework Architecture** | Entity identity, LLM mapping, and transactional storage | NodeRegistry, LLMMapper, KarakaPipelineOrchestrator, GraphStore |
| **Doc 3 — Citation-Backed Kāraka Spec** | Formal linguistic extraction and hallucination prevention | EBNF kāraka grammar, citation bridge invariants (I1–I5), 6-gate deterministic validator (G1–G6) |

# **2\. Dual-Graph Execution Architecture (G\_macro & G\_micro)**

To decouple stochastic LLM navigation from deterministic structural and semantic verification, the engine operates over two synchronized graph layers:

1. **Schema-Level Macro Graph (G\_macro)**:  
   * Encodes allowed entity types, relation ontologies, Pāṇinian kāraka frames, sūtra precedence rules, and Graph Harness state-machine transition contracts.  
   * Treated as immutable during an inference or training episode; updated only through versioned YAML migrations.  
   * Serves as the hard structural oracle that constrains valid transitions during both extraction and multi-hop reasoning.  
2. **Instance-Level Micro Graph (G\_micro)**:  
   * Stores extracted, citation-verified domain facts, entity instances, provenance spans (CorpusSpanNode), and kāraka dependency edges committed by the Core Framework (Doc 2).  
   * Every vertex and edge in G\_micro must instantiate a typed template defined in G\_macro and pass Citation Bridge invariants (I1–I5) before commit.

## **Dual-Graph Synchronization Invariants**

* **Type Conformance**: For every instance edge e \= (u, r, v) in G\_micro, the triple (type(u), r, type(v)) must exist as an active edge schema in G\_macro.  
* **Provenance Grounding**: Every micro-graph edge retains a cryptographic corpus span reference (corpus\_id, source\_hash, line\_range, token offsets) verified against G\_macro's citation policy.  
* **Decoupled Agent Navigation**: Stochastic LLM agents explore G\_micro paths freely, but every proposed state transition or fact write is intercepted and validated deterministically against G\_macro and the 6-gate validator (G1–G6).

# **3\. Symbolically Verifiable Topology Synthesis (SVTS)**

**SVTS** enables the framework to synthesize multi-hop reasoning tasks and training topologies programmatically from G\_macro and G\_micro—without relying on human-labeled datasets.

## **SVTS Pipeline Stages**

1. **Seed Sampling on G\_micro**: Select a grounded starting node v\_0 in G\_micro (e.g., a verified PredicateNode, NominalNode, or domain concept).  
2. **Constrained Multi-Hop Walk (Macro-Guided)**: Perform a k-hop walk (typically k \= 2 to 5\) across G\_micro where each hop transition must follow an allowed schema pattern in G\_macro (supporting chains, forks, bridges, and cyclic cross-references).  
3. **Symbolic Ground-Truth Construction**: Compute the exact target node set, intermediate path constraints, and supporting citation spans directly via deterministic graph traversal (eliminating synthetic label noise).  
4. **Question/Prompt Realization**: Verbalize the synthesized topology into a natural-language or structured query using deterministic templates (optionally paraphrased by a local LLM, followed by a reverse-check verifying that the paraphrase preserves the target symbolic query).  
5. **Symbolic Verification Oracle**: Package each generated episode as a tuple (query, seed\_nodes, valid\_hops, target\_answer, gold\_citations) so the RL loop can score agent rollouts objectively.

# **4\. Evolve-on-Graph (EoG) Self-Evolving RL Loop**

EoG trains the local reasoning model (e.g., Qwen-4 on a 36GB unified memory Mac via MLX / llama.cpp) to navigate dual graphs and avoid hallucinations through verifiable reinforcement learning.

## **Rollout & Reward Formulation**

During each training episode, the LLM agent executes multi-hop actions (EXPAND\_NODE, TRAVERSE\_EDGE, VERIFY\_CITATION, SUBMIT\_ANSWER) over G\_micro while referencing G\_macro schemas.

The composite reward R(tau) for a trajectory tau is computed deterministically:

* **R\_acc (Answer Correctness, weight 0.50)**: 1.0 if the submitted answer set matches the symbolic SVTS ground truth; partial F1 credit otherwise.  
* **R\_path (Macro Schema Validity, weight 0.20)**: Fraction of traversed hops that conform to valid G\_macro transition rules (invalid hops trigger immediate negative penalties).  
* **R\_cite (Citation Bridge Grounding, weight 0.20)**: 1.0 if every claimed fact is backed by a verified CitationSpan passing invariants I1–I5; 0.0 if any ungrounded or hallucinated claim is present.  
* **R\_eff (Hop Efficiency, weight 0.10)**: 1.0 / (1.0 \+ max(0, len(tau) \- len(optimal\_path))) to discourage redundant looping.

Total reward: R(tau) \= 0.50 \* R\_acc \+ 0.20 \* R\_path \+ 0.20 \* R\_cite \+ 0.10 \* R\_eff.

## **Self-Evolution Cycle**

1. **Generate**: SVTS synthesizes a batch of multi-hop tasks spanning increasing difficulty (k \= 2 \-\> 3 \-\> 4 hops).  
2. **Rollout**: The current LLM policy generates candidate trajectories over G\_micro.  
3. **Verify**: The deterministic symbolic oracle and Citation Bridge validator assign R(tau) without human intervention.  
4. **Update**: Policy weights (or LoRA adapters) are updated via group-relative / advantage-weighted RL, retaining only trajectories passing G\_macro and Citation Bridge checks.  
5. **Expand**: High-confidence, newly verified insights are promoted back into G\_micro (Doc 2 transactional commit) to enrich future SVTS synthesis rounds.

# **5\. Graph Harness Integration (YAML & State Machine)**

The entire EoG \+ Pāṇinian pipeline integrates with the **Graph Harness** repository using a modular, multi-dimensional YAML specification separating functional requirements from implementation layers.

## **YAML Configuration Blueprint**

l  
harness\_version: "1.0"  
framework: "eog-paninian-dual-graph"  
dimensions:  
macro\_schema:  
ontology\_ref: "schemas/karaka\_macro\_v1.yaml"  
strict\_type\_check: true  
micro\_store:  
backend: "neo4j" \# or local in-memory LPG  
idempotency\_key: "sha256\_natural\_key"  
svts:  
min\_hops: 2  
max\_hops: 4  
require\_citation\_grounding: true  
allow\_cycles: false  
validation:  
gates: \["G1", "G2", "G3", "G4", "G5", "G6"\]  
citation\_invariants: \["I1", "I2", "I3", "I4", "I5"\]  
min\_confidence: 0.50  
rl\_loop:  
model\_runtime: "mlx"  
reward\_weights:  
accuracy: 0.50  
schema\_validity: 0.20  
citation\_grounding: 0.20  
efficiency: 0.10  
state\_machine:  
initial: "INGEST"  
transitions:  
INGEST: \["MAP\_PROPOSAL"\]  
MAP\_PROPOSAL: \["STAGE\_REGISTRY", "REPAIR\_SCHEMA"\]  
REPAIR\_SCHEMA: \["STAGE\_REGISTRY", "ABORT\_INVALID"\]  
STAGE\_REGISTRY: \["VALIDATE\_GATES"\]  
VALIDATE\_GATES: \["COMMIT\_MICRO", "LOG\_REJECTED"\]  
COMMIT\_MICRO: \["SVTS\_SYNTHESIZE"\]  
SVTS\_SYNTHESIZE: \["RL\_ROLLOUT"\]  
RL\_ROLLOUT: \["SCORE\_ORACLE"\]  
SCORE\_ORACLE: \["POLICY\_UPDATE"\]  
POLICY\_UPDATE: \["INGEST"\]

````

## 6. Reference Python Blueprint (SVTS & EoG Engine)

The following blueprint defines the exact interfaces connecting SVTS, the Dual-Graph Engine, and the Core Framework (`KarakaPipelineOrchestrator` and `KarakaValidator` from Docs 2 and 3).

```python
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple, Any, Protocol

@dataclass
class SVTSTask:
    task_id: str
    query: str
    seed_node_id: str
    gold_path: List[Tuple[str, str, str]]  # (src_id, rel_type, dst_id)
    target_node_ids: Set[str]
    gold_citations: List[Dict[str, Any]]
    hop_count: int

class MacroGraphOracle(Protocol):
    def is_valid_edge_type(self, src_label: str, rel_type: str, dst_label: str) -> bool: ...
    def allowed_outgoing_relations(self, src_label: str) -> List[str]: ...

class MicroGraphReader(Protocol):
    def get_node_label(self, node_id: str) -> str: ...
    def get_outgoing_edges(self, node_id: str, rel_type: str) -> List[Dict[str, Any]]: ...
    def sample_seed_nodes(self, limit: int) -> List[str]: ...

class SVTSGenerator:
    '''Synthesizes symbolically verifiable multi-hop tasks from G_macro and G_micro.'''
    def __init__(self, g_macro: MacroGraphOracle, g_micro: MicroGraphReader):
        self.g_macro = g_macro
        self.g_micro = g_micro

    def synthesize_task(self, task_id: str, seed_id: str, target_hops: int) -> SVTSTask:
        current = seed_id
        path: List[Tuple[str, str, str]] = []
        citations: List[Dict[str, Any]] = []
        visited: Set[str] = {seed_id}

        for _ in range(target_hops):
            src_label = self.g_micro.get_node_label(current)
            valid_rels = self.g_macro.allowed_outgoing_relations(src_label)
            candidates = []
            for rel in valid_rels:
                for edge in self.g_micro.get_outgoing_edges(current, rel):
                    dst = edge["target_id"]
                    if dst not in visited and edge.get("verification_status") in ("VERIFIED", "PROVISIONAL"):
                        dst_label = self.g_micro.get_node_label(dst)
                        if self.g_macro.is_valid_edge_type(src_label, rel, dst_label):
                            candidates.append((rel, edge))
            if not candidates:
                break
            rel, chosen = candidates[0]
            path.append((current, rel, chosen["target_id"]))
            citations.append(chosen["citation_span"])
            current = chosen["target_id"]
            visited.add(current)

        return SVTSTask(
            task_id=task_id,
            query=f"Trace verified {len(path)}-hop relation starting from {seed_id}.",
            seed_node_id=seed_id,
            gold_path=path,
            target_node_ids={current},
            gold_citations=citations,
            hop_count=len(path),
        )

class EoGRewardCalculator:
    '''Computes deterministic rewards for EoG RL rollouts.'''
    def __init__(self, w_acc: float = 0.50, w_path: float = 0.20,
                 w_cite: float = 0.20, w_eff: float = 0.10):
        self.w_acc = w_acc
        self.w_path = w_path
        self.w_cite = w_cite
        self.w_eff = w_eff

    def compute_reward(self, task: SVTSTask, predicted_targets: Set[str],
                       valid_hop_ratio: float, citation_verified: bool,
                       num_steps: int) -> float:
        intersection = len(task.target_node_ids & predicted_targets)
        union = len(task.target_node_ids | predicted_targets)
        r_acc = intersection / union if union > 0 else 0.0
        r_path = max(0.0, min(1.0, valid_hop_ratio))
        r_cite = 1.0 if citation_verified else 0.0
        optimal = max(1, task.hop_count)
        r_eff = 1.0 / (1.0 + max(0, num_steps - optimal))
        return round(
            self.w_acc * r_acc
            + self.w_path * r_path
            + self.w_cite * r_cite
            + self.w_eff * r_eff,
            4,
        )
````

# **7\. Integration Checklist for Implementation**

1. Implement `MacroGraphOracle` backed by the versioned YAML schema in Graph Harness.  
2. Connect `MicroGraphReader` directly to the `GraphStore` built from Doc 2\.  
3. Plug `verify_citation_bridge` (Doc 3, invariants I1–I5) into the EoG rollout verifier to compute `citation_verified`.  
4. Run SVTS generation in batches (k \= 2 to 4\) after each verified commit cycle in `KarakaPipelineOrchestrator`.  
5. Keep all state-machine transitions strictly validated against the Graph Harness YAML definition.

