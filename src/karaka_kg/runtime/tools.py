"""Pāṇinian Karaṇa (1.4.42) typed tool executors with Prayojaka/Prayojya HITL gate and HMAC receipts."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, Literal, Mapping, Optional, Tuple

from karaka_kg.commitment.ledger import StateLedger
from karaka_kg.factory.context_gate import Escalation
from karaka_kg.schema.contracts import BaseNodeContract

ActionRisk = Literal["READ", "DRAFT", "IRREVERSIBLE"]


@dataclass(frozen=True)
class KaranaToolContract(BaseNodeContract):
    """Self-contained NodeBehavior for a typed tool executor tagged by reversibility."""

    tool_name: str = "unnamed_tool"
    risk: ActionRisk = "READ"
    requires_citation: bool = False
    require_intent: bool = False
    allowed_states: FrozenSet[str] = field(default_factory=lambda: frozenset({"READY", "ESCALATED", "EXECUTED", "BLOCKED"}))

    def check_admit(self, node_data: Mapping[str, Any], ctx: Optional[Mapping[str, Any]] = None) -> Tuple[bool, str]:
        ok, msg = super().check_admit(node_data, ctx)
        if not ok:
            return ok, msg
        context = ctx or {}
        if context.get("mahavrata_blocked", False):
            return False, f"MAHAVRATA_BLOCKED: tool {self.tool_name!r} vetoed (YS 2.31)."
        if self.require_intent and not str(context.get("intent", "")).strip():
            return False, f"ICCHA_REQUIRED: tool {self.tool_name!r} requires explicit verified intent (Jñāna → Icchā → Prayatna)."
        if self.risk == "IRREVERSIBLE" and not context.get("prayojaka_approved", False):
            return False, f"RAJA_NIVEDANA_REQUIRED: irreversible tool {self.tool_name!r} requires human Prayojaka approval."
        return True, "ALLOWED"


@dataclass(frozen=True)
class ToolResult:
    """Structured receipt from a Karaṇa tool invocation (no open-ended prose leak)."""

    tool_name: str
    risk: ActionRisk
    status: Literal["EXECUTED", "ESCALATED", "BLOCKED"]
    output: Any = None
    escalation: Optional[Escalation] = None
    receipt_hash: Optional[str] = None


def execute_karana_tool(
    contract: KaranaToolContract,
    fn: Callable[[Dict[str, Any]], Any],
    args: Dict[str, Any],
    *,
    worker_id: str,
    mahavrata_blocked: bool = False,
    prayojaka_approved: bool = False,
    intent: Optional[str] = None,
    ledger: Optional[StateLedger] = None,
    hmac_keys: Optional[Mapping[str, str]] = None,
) -> ToolResult:
    """Executes a typed tool only when its Karaṇa contract admits it; pauses with Rāja-Nivedana otherwise."""
    ok, msg = contract.check_admit(
        args,
        {"mahavrata_blocked": mahavrata_blocked, "prayojaka_approved": prayojaka_approved, "intent": intent or ""},
    )
    if not ok:
        status: Literal["BLOCKED", "ESCALATED"] = "BLOCKED" if mahavrata_blocked else "ESCALATED"
        kind = "MAHAVRATA_VETO" if mahavrata_blocked else ("ICCHA_MISSING" if "ICCHA_REQUIRED" in msg else "IRREVERSIBLE_APPROVAL")
        return ToolResult(
            tool_name=contract.tool_name,
            risk=contract.risk,
            status=status,
            escalation=Escalation(worker_id=worker_id, kind=kind, reason=msg, evidence={"tool": contract.tool_name, "risk": contract.risk}),
        )
    output = fn(args)
    receipt: Optional[str] = None
    if ledger is not None and hmac_keys is not None:
        p_hash = hashlib.sha256(f"{contract.tool_name}:{args}:{output}".encode("utf-8")).hexdigest()
        blk = ledger.append_entry(f"karana:{contract.tool_name}", worker_id, contract.tool_name, p_hash, source_key=hmac_keys["worker"], target_key=hmac_keys["tool"])
        receipt = blk.block_hash
    return ToolResult(tool_name=contract.tool_name, risk=contract.risk, status="EXECUTED", output=output, receipt_hash=receipt)
