"""Thin runner host loop driving Explore -> Gate -> Execute (Karaṇa plugins) -> Verify -> Record."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from karaka_kg.commitment.ledger import StateLedger
from karaka_kg.runtime.apurva import ApurvaLedger
from karaka_kg.runtime.plugins import KaranaPlugin
from karaka_kg.runtime.tools import ToolResult, execute_karana_tool
from karaka_kg.store.graph_store import InMemoryGraphStore


@dataclass(frozen=True)
class StepProposal:
    """Single action proposed by a swappable planner (LLM or deterministic stub)."""

    tool: str = ""
    args: Dict[str, Any] = field(default_factory=dict)
    intent: str = ""
    done: bool = False
    summary: str = ""


@dataclass
class RunReport:
    """Structured final outcome from one governed AgentRunner.run() execution."""

    goal: str
    status: str
    steps: List[Dict[str, Any]] = field(default_factory=list)
    escalations: List[Dict[str, Any]] = field(default_factory=list)
    ledger_blocks: int = 0
    ledger_valid: bool = True


PlannerFn = Callable[[str, List[Dict[str, Any]], int], StepProposal]
ApproverFn = Callable[[str, Dict[str, Any], str], bool]


class AgentRunner:
    """Outer host loop (NOT a plugin): every tool call passes through KaranaToolContract & StateLedger."""

    def __init__(
        self,
        *,
        plugins: Mapping[str, KaranaPlugin],
        planner: PlannerFn,
        store: Optional[InMemoryGraphStore] = None,
        ledger: Optional[StateLedger] = None,
        apurva: Optional[ApurvaLedger] = None,
        hmac_keys: Optional[Mapping[str, str]] = None,
        approver: Optional[ApproverFn] = None,
        worker_id: str = "local_agent",
        state_dir: Optional[str | Path] = None,
        max_steps: int = 6,
    ) -> None:
        self.plugins = dict(plugins)
        self.planner = planner
        self.store = store if store is not None else InMemoryGraphStore()
        self.ledger = ledger if ledger is not None else StateLedger()
        self.apurva = apurva if apurva is not None else ApurvaLedger()
        self.hmac_keys = dict(hmac_keys or {"worker": "runner_worker_key", "tool": "runner_tool_key"})
        self.approver = approver
        self.worker_id = worker_id
        self.state_dir = Path(state_dir) if state_dir is not None else None
        self.max_steps = max_steps

    def _persist(self) -> None:
        if self.state_dir is None:
            return
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.store.save_sqlite(self.state_dir / "kg.db")
        self.ledger.save_sqlite(self.state_dir / "ledger.db")

    def run(self, goal: str, *, mahavrata_blocked_tools: Sequence[str] = ()) -> RunReport:
        history: List[Dict[str, Any]] = []
        escalations: List[Dict[str, Any]] = []
        blocked_set = set(mahavrata_blocked_tools)
        seen_calls: set[str] = set()
        status = "MAX_STEPS_REACHED"

        for idx in range(self.max_steps):
            prop = self.planner(goal, history, idx)
            if prop.done:
                status = "COMPLETED"
                history.append({"step": idx, "done": True, "summary": prop.summary})
                break
            plugin = self.plugins.get(prop.tool)
            if plugin is None:
                status = "UNKNOWN_TOOL"
                escalations.append({"step": idx, "tool": prop.tool, "kind": "UNKNOWN_TOOL"})
                break
            call_sig = f"{prop.tool}:{sorted(prop.args.items())}"
            if call_sig in seen_calls and plugin.contract.risk == "IRREVERSIBLE":
                status = "ESCALATED"
                escalations.append({"step": idx, "tool": prop.tool, "kind": "DUPLICATE_CALL_GUARD", "reason": "Blocked duplicate IRREVERSIBLE tool call."})
                break
            approved = False
            if plugin.contract.risk == "IRREVERSIBLE" and self.approver is not None and prop.tool not in blocked_set:
                approved = bool(self.approver(prop.tool, prop.args, prop.intent))
            res: ToolResult = execute_karana_tool(
                plugin.contract,
                plugin.fn,
                prop.args,
                worker_id=self.worker_id,
                mahavrata_blocked=prop.tool in blocked_set,
                prayojaka_approved=approved,
                intent=prop.intent,
                ledger=self.ledger,
                hmac_keys=self.hmac_keys,
            )
            entry: Dict[str, Any] = {"step": idx, "tool": prop.tool, "risk": res.risk, "status": res.status, "output": res.output, "receipt": res.receipt_hash}
            history.append(entry)
            if res.status in ("ESCALATED", "BLOCKED"):
                status = res.status
                if res.escalation is not None:
                    escalations.append({"step": idx, "tool": prop.tool, "kind": res.escalation.kind, "reason": res.escalation.reason})
                break
            if res.status == "EXECUTED" and res.risk == "IRREVERSIBLE":
                seen_calls.add(call_sig)
                self.apurva.register_pending(f"step_{idx}_{prop.tool}", self.worker_id, prop.tool, detail={"receipt": res.receipt_hash})

        self._persist()
        return RunReport(
            goal=goal,
            status=status,
            steps=history,
            escalations=escalations,
            ledger_blocks=len(self.ledger.blocks),
            ledger_valid=self.ledger.verify_chain_integrity(),
        )
