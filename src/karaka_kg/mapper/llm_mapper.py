"""Layer 3a: Neuro-symbolic LLMMapper candidate extractor with bounded schema repair."""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Callable, Dict, List, Optional

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
DEFAULT_MODEL = "muse-glimmer-1.5"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
_REQUIRED_KEYS = ("predicate", "nominals", "candidate_edges")


def _default_ollama_transport(prompt: str, model: str = DEFAULT_MODEL, url: str = DEFAULT_OLLAMA_URL) -> Dict[str, Any]:
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json"}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return json.loads(body.get("response", "{}"))


def _gemini_transport(prompt: str, model: Optional[str] = None, api_key: Optional[str] = None) -> Dict[str, Any]:
    key = api_key or os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise ValueError("GEMINI_API_KEY is required when using the Gemini cloud transport.")
    mdl = model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={key}"
    body_dict = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    req = urllib.request.Request(url, data=json.dumps(body_dict).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    text = body["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


def resolve_default_transport(provider: Optional[str] = None) -> Callable[[str], Dict[str, Any]]:
    """Selects Gemini cloud transport when configured, falling back to local Ollama."""
    choice = (provider or os.environ.get("KARAKA_LLM_PROVIDER", "")).strip().lower()
    if choice == "gemini":
        return _gemini_transport
    if choice == "ollama":
        return _default_ollama_transport
    if choice in ("", "auto") and os.environ.get("GEMINI_API_KEY", "").strip():
        return _gemini_transport
    return _default_ollama_transport


class LLMMapper:
    """Proposes CandidateClauseGraph triples with up to max_repairs schema repair retries."""

    def __init__(self, transport: Optional[Callable[[str], Dict[str, Any]]] = None, max_repairs: int = 2, provider: Optional[str] = None) -> None:
        self._transport = transport or resolve_default_transport(provider)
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
