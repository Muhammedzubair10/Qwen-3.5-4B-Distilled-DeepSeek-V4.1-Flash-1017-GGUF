"""Smoke-test the released v1-v4 datasets."""
from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_release_validation() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/validate_release.py"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "v1: PASS" in result.stdout
    assert "v2: PASS" in result.stdout
    assert "v3: PASS" in result.stdout
    assert "v4: PASS" in result.stdout
