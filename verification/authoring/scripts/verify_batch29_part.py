"""Verify one batch-29 part: imports, bands, and every Python fence runs under pytest.

Usage:
    python scripts/verify_batch29_part.py sft_parts/batch29/part01.py

For every ```python fence in an example's assistant_response, the fence body is
written to a temporary .py file and executed with `python -m pytest -q`. The
fence must be a self-contained pytest module (imports + tests). Any failure is
reported with the pytest output tail.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BANDS = {"easy": (1000, 2000), "medium": (3000, 5000),
         "hard": (6000, 10000), "expert": (10000, 16000)}
FENCE = re.compile(r"```python\n(.*?)```", re.DOTALL)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: verify_batch29_part.py <part.py>")
        return 2
    path = Path(sys.argv[1])
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    examples = mod.EXAMPLES
    failures: list[str] = []
    print(f"{path.name}: {len(examples)} examples")
    # Parts are normally ten examples; a batch may declare a different size
    # (batch 65's final part has six) via EXPECTED_EXAMPLES in the module.
    expected = getattr(mod, "EXPECTED_EXAMPLES", 10)
    if len(examples) != expected:
        failures.append(f"expected {expected} examples, got {len(examples)}")
    for i, ex in enumerate(examples, 1):
        diff = ex.get("difficulty")
        length = len(ex.get("assistant_response", ""))
        if diff not in BANDS or not (BANDS[diff][0] <= length <= BANDS[diff][1]):
            failures.append(f"#{i} band: {diff} {length}")
        fences = FENCE.findall(ex.get("assistant_response", ""))
        if not fences:
            print(f"  #{i} {diff:6} {length:6}  no python fence")
            continue
        for k, code in enumerate(fences, 1):
            with tempfile.TemporaryDirectory() as td:
                test_file = Path(td) / f"test_ex{i:02d}_{k}.py"
                test_file.write_text(code, encoding="utf-8")
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", str(test_file)],
                    cwd=td, capture_output=True, text=True, timeout=120)
                ok = proc.returncode == 0
                tail = (proc.stdout or proc.stderr).strip().splitlines()[-1:] or [""]
                print(f"  #{i} {diff:6} {length:6}  fence {k}: "
                      f"{'PASS' if ok else 'FAIL'} ({tail[0][:80]})")
                if not ok:
                    failures.append(f"#{i} fence {k}: {tail[0][:160]}")
    print()
    if failures:
        print(f"FAILED: {len(failures)}")
        for f in failures:
            print("  -", f)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
