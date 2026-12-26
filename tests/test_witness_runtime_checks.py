"""Tests for deterministic runtime hygiene witness checks in karaka_kg.factory.witness."""

from pathlib import Path

from karaka_kg.factory.witness import verify_raw_artifacts


def test_witness_rejects_swallowed_exception_and_undefined_logger(tmp_path: Path):
    spec_dir = tmp_path / "specs"
    spec_dir.mkdir()
    bad_py = tmp_path / "bad.py"
    bad_py.write_text(
        "def run():\n"
        "    try:\n"
        "        return 1\n"
        "    except Exception:\n"
        "        pass\n"
        "def log_fail():\n"
        "    try:\n"
        "        return 2\n"
        "    except Exception as exc:\n"
        "        logger.warning('err %s', exc)\n",
        encoding="utf-8",
    )
    verdict = verify_raw_artifacts(
        spec_dir=spec_dir,
        allow_no_spec=True,
        code_paths=(str(bad_py),),
    )
    assert verdict.accepted is False
    joined = "\n".join(verdict.lint_errors)
    assert "swallowed_exception" in joined
    assert "undefined_logger" in joined


def test_witness_accepts_clean_code_paths(tmp_path: Path):
    good_py = tmp_path / "good.py"
    good_py.write_text(
        "import logging\n"
        "logger = logging.getLogger(__name__)\n"
        "def run():\n"
        "    try:\n"
        "        return 1\n"
        "    except ValueError as exc:\n"
        "        logger.error('fail %s', exc)\n"
        "        raise\n",
        encoding="utf-8",
    )
    verdict = verify_raw_artifacts(
        spec_dir=None,
        allow_no_spec=True,
        code_paths=(str(good_py),),
    )
    assert verdict.accepted is True
    assert verdict.lint_errors == []
