"""Mutation-test the regression suite.

A regression test that passes against the fixed code proves nothing unless it
fails against the broken code. This reintroduces each original defect in turn
and asserts that the corresponding test catches it.

Run: python audit/tools/mutation_check.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "scripts" / "verify_batches.py"
PYTHON = sys.executable

MUTATIONS = [
    (
        "dead factuality gate (the original bug: hits removed before the assert)",
        "            failures.append(f\"{path.name}: {len(hard)} hard factuality violation(s)\")",
        "            pass  # MUTATED: hard hits are computed and then discarded",
        "test_verify_batches.TestFactualityGateCanFail.test_a_hard_violation_makes_the_run_fail",
    ),
    (
        "registry hole (the original bug: batches 11-13 never verified)",
        "    11: (50, \"nvidia_deepseek\"),",
        "    # 11 removed  # MUTATED",
        "test_verify_batches.TestBatchRegistryIsExhaustive.test_registry_covers_every_batch",
    ),
]


def run_test(name: str) -> tuple[bool, str]:
    proc = subprocess.run(
        [PYTHON, "-m", "unittest", name, "-v"],
        cwd=ROOT, capture_output=True, text=True, timeout=300,
    )
    return proc.returncode == 0, (proc.stdout + proc.stderr)


def main() -> int:
    original = TARGET.read_text(encoding="utf-8")
    failures = []
    try:
        for label, old, new, test_name in MUTATIONS:
            if old not in original:
                print(f"SKIP  {label}: anchor not found")
                failures.append(label)
                continue
            TARGET.write_text(original.replace(old, new, 1), encoding="utf-8")
            try:
                passed, output = run_test(test_name)
            finally:
                TARGET.write_text(original, encoding="utf-8")
            if passed:
                print(f"BAD   {label}: test STILL PASSED against the mutant")
                failures.append(label)
            else:
                print(f"GOOD  {label}: test failed as required "
                      f"({test_name.split('.')[-1]})")
    finally:
        TARGET.write_text(original, encoding="utf-8")

    print()
    if failures:
        print(f"{len(failures)} mutation(s) not caught — the suite has a hole")
        return 1
    print(f"all {len(MUTATIONS)} mutations caught; the suite is not vacuous")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
