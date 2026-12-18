"""Tests for live memory HTML explorer generation and multi-step snapshot capture."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
from live_memory_server import run_demo_and_export  # noqa: E402


def test_live_memory_html_generation(tmp_path: Path):
    out = run_demo_and_export(tmp_path / "live_memory.html")
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert "bhu_loka/ayodhya|treta_yuga|rama" in text
    assert "bhu_loka/ayodhya|treta_yuga/14_years|context" in text
    assert "ikshvaku_dharma" in text
    assert "sahadharmini_dharma" in text
    assert "modern_constitutional_autonomy" in text
    assert "orbital_flight_surgeon_protocol" in text
    assert "POPULATE_SKP_AND_PARAMPARA" in text
    assert "14-year Vanavasa" in text
