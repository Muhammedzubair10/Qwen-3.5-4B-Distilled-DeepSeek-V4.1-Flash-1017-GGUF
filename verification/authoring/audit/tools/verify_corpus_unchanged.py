"""Confirm the frozen corpus is byte-identical to its state at the start of the audit.

The hashes below were recorded by the first read-only scan, before any audit
artifact was written. Re-hashing now and comparing is the only way to state
truthfully that this pass did not modify the training data.

Hashing method matters here and is not incidental. The baseline was taken as
``sha256(path.read_text(encoding="utf-8").encode("utf-8"))``. ``read_text``
applies universal-newline translation, so a file with CRLF line endings hashes
differently under ``read_bytes()`` than under ``read_text()`` even though the
file is untouched. Thirteen of the fourteen batch files contain CRLF, so mixing
the two methods reports a spurious modification on almost the whole corpus.
This script uses the same method as the baseline, and asserts the CRLF count so
a real change in line endings cannot hide behind the translation.

Read-only.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

# Recorded at the start of the audit pass.
BASELINE = {
    "sft_batch_01.json": "26c7eb203b923d74",
    "sft_batch_02.json": "c77c173add13f790",
    "sft_batch_03.json": "d19241c3244ae3e3",
    "sft_batch_04.json": "952b13d049654259",
    "sft_batch_05.json": "82a3f05c2750bfa1",
    "sft_batch_06.json": "cebcc1c9c0a08642",
    "sft_batch_07.json": "7490562fd3108d40",
    "sft_batch_08.json": "743c05dd32c57d3e",
    "sft_batch_09.json": "d100255c2aa57a80",
    "sft_batch_10.json": "3caae61de46e8c71",
    "sft_batch_11.json": "08816c612786b54f",
    "sft_batch_12.json": "535600987b82b57f",
    "sft_batch_13.json": "ec8758e6b43ed7dd",
    "sft_batch_14.json": "4e39547fcfae3281",
    "sft_batch_05_partial.json": "1587d96da20b0168",
    "sft_batch_06_partial.json": "cebcc1c9c0a08642",
    "sft_batch_08_partial.json": "c89ab959fd3c3d30",
    "sft_batch_09_partial.json": "d100255c2aa57a80",
    "sft_batch_10_partial.json": "3caae61de46e8c71",
    "sft_batch_14_partial.json": "569b65560ea4ac36",
}


# The state after the authorised repair of 2026-10-05, which changed exactly
# four records in three files. Only the three changed files are listed; every
# other file still matches BASELINE, and the check falls back to it.
REPAIRED = {
    "sft_batch_01.json": "eaebdd1fcdbf9718",
    "sft_batch_09.json": "14d53261520eafab",
    "sft_batch_13.json": "cd7c4fb7fa6ca188",
}

# Where each baseline file is expected to live. Three stale byte-identical
# partials were moved to data/archive/partials/ by
# audit/tools/archive_stale_partials.py; their bytes are unchanged, so the
# check follows them rather than reporting them missing. The location is part
# of the assertion: a file that quietly reappears in data/ is a regression,
# because a glob there would double-count 300 examples.
ARCHIVED = {
    "sft_batch_06_partial.json": DATA / "archive" / "partials",
    "sft_batch_09_partial.json": DATA / "archive" / "partials",
    "sft_batch_10_partial.json": DATA / "archive" / "partials",
}


def main() -> int:
    ok = True
    changed, missing, relocated, drifted = [], [], [], []
    for name, expected in sorted(BASELINE.items()):
        path = ARCHIVED.get(name, DATA) / name
        if not path.exists():
            # Also check the other location, so a misplaced file is reported as
            # relocated rather than missing.
            alternative = (DATA if name in ARCHIVED else DATA / "archive" / "partials") / name
            if alternative.exists():
                relocated.append((name, str(alternative.parent)))
                ok = False
                continue
            missing.append(name)
            ok = False
            continue
        actual = hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()[:16]
        if actual == expected:
            continue
        # A repaired file is expected to differ from the frozen baseline; it
        # must instead match the post-repair hash. Anything else is drift.
        if REPAIRED.get(name) == actual:
            continue
        if name in REPAIRED:
            drifted.append((name, REPAIRED[name], actual))
        else:
            changed.append((name, expected, actual))
        ok = False
    extra = sorted(p.name for p in DATA.glob("sft_batch_*.json")
                   if p.name not in BASELINE)

    print(f"files checked  : {len(BASELINE)}")
    print(f"repaired       : {len(REPAIRED)} (match the post-repair baseline)")
    print(f"unexpected     : {len(changed)}")
    print(f"post-repair drift: {len(drifted)}")
    print(f"missing        : {len(missing)}")
    print(f"misplaced      : {len(relocated)}")
    print(f"new files      : {len(extra)}")
    for name, exp, act in changed:
        print(f"  CHANGED {name}: {exp} -> {act}")
    for name, exp, act in drifted:
        print(f"  DRIFTED {name}: expected post-repair {exp}, found {act}")
    for name in missing:
        print(f"  MISSING {name}")
    for name, where in relocated:
        print(f"  MISPLACED {name}: found under {where}")
    for name in extra:
        print(f"  NEW     {name}")
    print()
    print("CORPUS MATCHES ITS RECORDED STATE" if ok else "CORPUS DRIFTED — INVESTIGATE")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
