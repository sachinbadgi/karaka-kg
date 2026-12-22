"""Layer 3a: Neuro-symbolic LLMMapper candidate extractor with bounded schema repair."""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Callable, Dict, List, Optional

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
DEFAULT_MODEL = "muse-glimmer-1.5"
_REQUIRED_KEYS = ("predicate", "nominals", "candidate_edges")


def _default_ollama_transport(prompt: str, model: str = DEFAULT_MODEL, url: str = DEFAULT_OLLAMA_URL) -> Dict[str, Any]:
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json"}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return json.loads(body.get("response", "{}"))


class LLMMapper:
    """Proposes CandidateClauseGraph triples with up to max_repairs schema repair retries."""

    def __init__(self, transport: Optional[Callable[[str], Dict[str, Any]]] = None, max_repairs: int = 2) -> None:
        self._transport = transport or _default_ollama_transport
        self.max_repairs = max_repairs
        self.rejection_history: List[str] = []

    def record_rejection(self, reason: str) -> None:
        """Records a Viparyaya (misparse/hallucination) rejection reason for closed-loop prompt avoidance."""
        if reason and reason not in self.rejection_history:
            self.rejection_history.append(reason)

    @staticmethod
    def _validate_proposal_shape(proposal: Dict[str, Any]) -> Optional[str]:
        if not isinstance(proposal, dict):
            return "Proposal must be a JSON object."
        missing = [k for k in _REQUIRED_KEYS if k not in proposal]
        if missing:
            return f"Missing required keys: {missing}"
        if not isinstance(proposal["nominals"], list) or not isinstance(proposal["candidate_edges"], list):
            return "'nominals' and 'candidate_edges' must be lists."
        return None

    def map_clause(self, clause_payload: Dict[str, Any], candidate_sutras: List[Dict[str, Any]]) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"clause": clause_payload, "candidate_sutras": candidate_sutras}
        if self.rejection_history:
            payload["avoid_errors"] = self.rejection_history[-10:]
        prompt = json.dumps(payload, ensure_ascii=False)
        proposal = self._transport(prompt)
        for _ in range(self.max_repairs):
            err = self._validate_proposal_shape(proposal)
            if err is None:
                return proposal
            proposal = self.repair_clause(clause_payload, err)
        err = self._validate_proposal_shape(proposal)
        if err is not None:
            raise ValueError(f"LLMMapper schema repair exhausted: {err}")
        return proposal

    def repair_clause(self, clause_payload: Dict[str, Any], error_feedback: str) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"clause": clause_payload, "schema_error": error_feedback}
        if self.rejection_history:
            payload["avoid_errors"] = self.rejection_history[-10:]
        return self._transport(json.dumps(payload, ensure_ascii=False))
