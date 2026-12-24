"""Tamper-evident SHA-256 hash-chained StateLedger requiring explicit caller-supplied HMAC keys."""

from __future__ import annotations

import hashlib, hmac, json, sqlite3, time
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel


class LedgerBlock(BaseModel):
    block_index: int
    timestamp: float
    edge_id: str
    source_id: str
    target_id: str
    payload_hash: str
    previous_hash: str
    block_hash: str
    source_signature: str = ""
    target_signature: str = ""

    @classmethod
    def compute_hash(cls, index: int, ts: float, edge: str, src: str, tgt: str, p_hash: str, prev_hash: str) -> str:
        return hashlib.sha256(f"{index}:{ts}:{edge}:{src}:{tgt}:{p_hash}:{prev_hash}".encode("utf-8")).hexdigest()

    @classmethod
    def sign_hash(cls, message: str, secret_key: str) -> str:
        if not secret_key or not secret_key.strip():
            raise ValueError("Explicit non-empty HMAC secret_key required for ledger signing.")
        return hmac.new(secret_key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


class StateLedger:
    """Append-only cryptographic receipt chain verifying edge execution order and authenticity."""

    def __init__(self) -> None:
        self.blocks: List[LedgerBlock] = []

    def append_entry(
        self,
        edge_id: str,
        source: str,
        target: str,
        payload_hash: str,
        source_key: str,
        target_key: str,
    ) -> LedgerBlock:
        if not source_key.strip() or not target_key.strip():
            raise ValueError("Dummy or empty HMAC keys forbidden; supply explicit per-worker keys.")
        idx, ts = len(self.blocks), time.time()
        prev_hash = self.blocks[-1].block_hash if self.blocks else "0" * 64
        b_hash = LedgerBlock.compute_hash(idx, ts, edge_id, source, target, payload_hash, prev_hash)
        block = LedgerBlock(
            block_index=idx,
            timestamp=ts,
            edge_id=edge_id,
            source_id=source,
            target_id=target,
            payload_hash=payload_hash,
            previous_hash=prev_hash,
            block_hash=b_hash,
            source_signature=LedgerBlock.sign_hash(b_hash, source_key),
            target_signature=LedgerBlock.sign_hash(b_hash, target_key),
        )
        self.blocks.append(block)
        return block

    def verify_chain_integrity(self) -> bool:
        for i, b in enumerate(self.blocks):
            prev = self.blocks[i - 1].block_hash if i > 0 else "0" * 64
            if b.previous_hash != prev:
                return False
            if b.block_hash != LedgerBlock.compute_hash(b.block_index, b.timestamp, b.edge_id, b.source_id, b.target_id, b.payload_hash, b.previous_hash):
                return False
        return True

    def verify_signatures(self, block: LedgerBlock, source_key: Optional[str] = None, target_key: Optional[str] = None) -> bool:
        if source_key is not None and not hmac.compare_digest(block.source_signature, LedgerBlock.sign_hash(block.block_hash, source_key)):
            return False
        if target_key is not None and not hmac.compare_digest(block.target_signature, LedgerBlock.sign_hash(block.block_hash, target_key)):
            return False
        return True

    def save_sqlite(self, db_path: str | Path) -> Path:
        """Persists append-only ledger blocks to SQLite for crash-safe receipt recovery."""
        target = Path(db_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(target) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS ledger_blocks (block_index INTEGER PRIMARY KEY, data TEXT NOT NULL)")
            conn.execute("DELETE FROM ledger_blocks")
            conn.executemany(
                "INSERT INTO ledger_blocks VALUES (?, ?)",
                [(b.block_index, json.dumps(b.model_dump())) for b in self.blocks],
            )
        return target

    @classmethod
    def load_sqlite(cls, db_path: str | Path) -> "StateLedger":
        """Reloads persisted ledger blocks from SQLite (call verify_chain_integrity() after load)."""
        inst = cls()
        with sqlite3.connect(db_path) as conn:
            inst.blocks = [
                LedgerBlock(**json.loads(raw))
                for (raw,) in conn.execute("SELECT data FROM ledger_blocks ORDER BY block_index")
            ]
        return inst
