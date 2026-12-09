"""Emit pairwise near-duplicate findings in the shape the scorer consumes.

``score_examples.py`` expects ``audit/findings/novelty_findings.jsonl`` with
``{"a": ref, "b": ref, "jaccard": float}``.

Metric: **set Jaccard over word 8-grams of the prose only** (code fences
stripped). Set Jaccard, not sequence containment: it is the scale the scorer's
thresholds are written against, and it is the right question for "are these two
answers saying the same thing in similar words".

Pairs below ``--emit-above`` are not written, so the file stays small; the
driver reports the observed distribution so the thresholds can be calibrated
against reality rather than assumption.

Read-only.
"""
from __future__ import annotations

import argparse
import glob
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
AUDIT = ROOT / "audit"


def prose_only(text: str) -> str:
    out, infence = [], False
    for line in text.split("\n"):
        if re.match(r"^```", line):
            infence = not infence
            continue
        if not infence:
            out.append(line)
    return "\n".join(out)


def grams(text: str, n: int) -> set[str]:
    toks = re.findall(r"[a-z0-9]+", text.lower())
    if len(toks) < n:
        return set()
    return {" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--emit-above", type=float, default=0.004,
                    help="calibrated to the measured distribution: the corpus "
                         "maximum is ~0.02, p99 ~0.0065")
    args = ap.parse_args()

    records = []
    for path in sorted(glob.glob(str(DATA / "sft_batch_*.json"))):
        if path.endswith("_partial.json"):
            continue
        num = int(re.search(r"sft_batch_(\d+)", path).group(1))
        for i, obj in enumerate(json.loads(Path(path).read_text(encoding="utf-8")), 1):
            records.append((f"B{num:02d}#{i:03d}", obj))

    G = {ref: grams(prose_only(obj["assistant_response"]), args.n)
         for ref, obj in records}
    index: dict[str, list[str]] = defaultdict(list)
    for ref, gs in G.items():
        for g in gs:
            index[g].append(ref)

    inter: dict[tuple[str, str], int] = defaultdict(int)
    for g, refs in index.items():
        if len(refs) > 400:
            continue
        for i in range(len(refs)):
            for j in range(i + 1, len(refs)):
                inter[(refs[i], refs[j])] += 1

    scored = []
    for (a, b), c in inter.items():
        union = len(G[a] | G[b])
        if union:
            scored.append((a, b, c / union))
    scored.sort(key=lambda p: -p[2])

    out = AUDIT / "findings" / "novelty_findings.jsonl"
    emitted = 0
    with out.open("w", encoding="utf-8") as fh:
        for a, b, j in scored:
            if j >= args.emit_above:
                fh.write(json.dumps({"a": a, "b": b, "jaccard": round(j, 4)}) + "\n")
                emitted += 1

    vals = [j for _, _, j in scored]
    print(f"n-gram={args.n}; pairs compared: {len(scored)}; emitted (>= {args.emit_above}): {emitted}")
    if vals:
        print(f"  max jaccard  : {vals[0]:.4f}")
        print(f"  p99          : {vals[len(vals) // 100]:.4f}")
        print(f"  median       : {vals[len(vals) // 2]:.4f}")
    print("  top 12 pairs:")
    for a, b, j in scored[:12]:
        print(f"    {a} ~ {b}  {j:.4f}")
    print(f"\nwrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
