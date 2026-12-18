"""Tests for live memory HTML explorer generation and multi-step snapshot capture."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
from live_memory_server import run_demo_and_export  # noqa: E402


def test_live_memory_html_generation(tmp_path: Path):
    out = run_demo_and_export(tmp_path / "live_memory.html")
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert "bhu_loka/anupa|kali_yuga/varsha|rogi_001" in text
    assert "bhu_loka/jangala|kali_yuga/grishma|rogi_001" in text
    assert "POCKET_CACHE_HIT" in text
