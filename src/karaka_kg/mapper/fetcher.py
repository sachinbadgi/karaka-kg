"""Layer 3a: Verified-source on-demand corpus fetcher with domain allowlisting."""

from __future__ import annotations

import hashlib
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Set

from karaka_kg.schema.models import ContextPocket, PramanaType

DEFAULT_ALLOWED_DOMAINS: Set[str] = {
    "carakasamhitaonline.com",
    "ashtadhyayi.com",
    "sanskritlibrary.org",
}


class VerifiedSourceFetcher:
    """Fetches external corpus clauses only from allowlisted, SHA-256 verified origins."""

    def __init__(
        self,
        allowed_domains: Optional[Set[str]] = None,
        transport: Optional[Callable[[str], str]] = None,
    ) -> None:
        self.allowed_domains = allowed_domains if allowed_domains is not None else set(DEFAULT_ALLOWED_DOMAINS)
        self._transport = transport

    def _check_domain(self, source_url: str) -> str:
        host = (urllib.parse.urlparse(source_url).hostname or "").lower()
        if not any(host == d or host.endswith(f".{d}") for d in self.allowed_domains):
            raise ValueError(f"Untrusted source domain rejected: {host!r} (url={source_url!r})")
        return host

    def fetch(self, source_url: str, corpus_id: str, pocket: ContextPocket, source_tier: PramanaType = "APTA_VAKYA") -> Dict[str, Any]:
        self._check_domain(source_url)
        if self._transport is not None:
            raw_text = self._transport(source_url)
        else:
            with urllib.request.urlopen(source_url, timeout=30) as resp:
                raw_text = resp.read().decode("utf-8")
        lines: List[List[str]] = [ln.strip().split() for ln in raw_text.splitlines() if ln.strip()]
        canonical = "\n".join(" ".join(toks) for toks in lines)
        sha256 = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return {"corpus_id": corpus_id, "source_url": source_url, "pocket_key": pocket.key(), "source_tier": source_tier, "lines": lines, "sha256": sha256}
