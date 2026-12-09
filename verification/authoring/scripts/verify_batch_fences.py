"""Execute every code fence in a built batch and report pass/fail per example.

The batch gate (`audit/v2/tools/gate_batch.py`) checks structure, provenance and
format. It cannot tell whether an example's own tests pass -- so every batch
goes through this first, one example at a time, in a fresh temporary directory.

    python scripts/verify_batch_fences.py 20

Exit code is the number of failing examples (0 means every fence ran green).
Examples with no code fence (prose-only architecture or math answers) are
skipped and counted separately.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    batch = sys.argv[1] if len(sys.argv) > 1 else "20"
    path = ROOT / "data" / f"sft_batch_{batch}.json"
    rows = json.loads(path.read_text(encoding="utf-8"))

    # A directory left behind by an interrupted run can hold files that refuse
    # to be overwritten (the same failure mode that poisons
    # run_corpus(resume=True)), so every run gets a new one.
    work = Path(tempfile.mkdtemp(prefix=f"verify_b{batch}_",
                                 dir=str(ROOT / ".scratch")))

    green = code = 0
    failures = []
    for index, record in enumerate(rows, start=1):
        response = record["assistant_response"]
        # An odd number of fence markers means one answer lost its closing
        # fence: the tests then sit inside the code block and nothing runs.
        # That is invisible to the gate, so it is checked here.
        if response.count("```") % 2:
            failures.append((index, ["unbalanced fence markers"]))
            continue
        blocks = re.findall(r"```python\n(.*?)```", response, re.S)
        if not blocks:
            continue
        code += 1
        target = work / f"ex{index:02d}.py"
        target.write_text("\n".join(blocks), encoding="utf-8")
        env = dict(os.environ)
        env["PYTEST_DEBUG_TEMPROOT"] = str(work)
        try:
            proc = subprocess.run(
                # -p no:approvaltests_pytest: that plugin writes
                # .approval_tests_temp/.gitignore on startup; a write shim here
                # refuses .gitignore, so pytest dies before collecting anything
                # and every example looks red.
                [sys.executable, "-E", "-m", "pytest", "-q",
                 "-p", "no:cacheprovider", "-p", "no:approvaltests_pytest",
                 str(target)],
                # errors="replace": a failing assertion prints pytest.approx's
                # "±" in the child's console encoding, and a strict decode of
                # that output kills the verifier instead of reporting the failure.
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", env=env, timeout=120,
            )
        except subprocess.TimeoutExpired:
            # A hung pytest must be reported, not allowed to stall the batch
            # for hours. subprocess.run kills the child on timeout.
            failures.append((index, ["pytest timed out after 120 s"]))
            continue
        if proc.returncode == 0:
            green += 1
        else:
            lines = [l for l in proc.stdout.splitlines()
                     if l.startswith(("FAILED", "E "))]
            failures.append((index, lines[:3]))

    print(f"batch {batch}: {len(rows)} records, {code} with code, "
          f"green {green}/{code} (work {work.name})")
    for index, lines in failures:
        print(f"FAIL ex{index:02d}")
        for line in lines:
            print("   ", line[:160])
    return len(failures)


if __name__ == "__main__":
    sys.exit(main())
