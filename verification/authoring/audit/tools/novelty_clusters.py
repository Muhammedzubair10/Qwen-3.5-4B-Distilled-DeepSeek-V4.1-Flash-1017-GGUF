"""Find structural / capability duplication across the corpus.

Exact prompt duplication is already zero. The interesting duplication is
semantic: two examples with different wording that teach the same lesson.

Method — deliberately cheap and explainable:

1. Strip code fences, keeping only the prose. Two answers about the same
   lesson share their explanatory sentences even when the code differs.
2. Tokenise to lowercase word shingles (n=10).
3. Candidate pairs come from an inverted index, so only pairs that actually
   share shingles are compared. This keeps 1300 examples tractable.
4. Score with **containment** (|A∩B| / min(|A|,|B|)), not Jaccard. A response
   carries 137–3036 shingles, so a genuine shared lesson is a small fraction of
   the union and Jaccard would score every real pair near zero. Containment
   asks the question that matters: "how much of the shorter answer is already
   in the longer one?"
5. Union-find groups the pairs into clusters.

A pair above the threshold is a *candidate*; shingle overlap cannot tell a
shared lesson from a shared idiom, so the report says so.

Read-only. Writes ``audit/findings/semantic_clusters.jsonl``.
"""
from __future__ import annotations

import argparse
import glob
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "audit"
N = 10


def prose_only(text: str) -> str:
    out, infence = [], False
    for line in text.split("\n"):
        if re.match(r"^```", line):
            infence = not infence
            continue
        if not infence:
            out.append(line)
    return "\n".join(out)


def shingles(text: str, n: int = N) -> set[str]:
    toks = re.findall(r"[a-z0-9]+", text.lower())
    if len(toks) < n:
        return {" ".join(toks)} if toks else set()
    return {" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=float, default=0.15,
                    help="containment above which a pair is a duplication candidate")
    ap.add_argument("--min-shared", type=int, default=8)
    ap.add_argument("--n", type=int, default=N,
                    help="shingle length; smaller is more sensitive to paraphrase")
    args = ap.parse_args()
    n = args.n

    records = []
    for path in sorted(glob.glob(str(ROOT / "data" / "sft_batch_*.json"))):
        if path.endswith("_partial.json"):
            continue
        num = int(re.search(r"sft_batch_(\d+)", path).group(1))
        for i, obj in enumerate(json.loads(Path(path).read_text(encoding="utf-8")), 1):
            records.append((f"B{num:02d}#{i:03d}", obj))

    sh: dict[str, set[str]] = {}
    for ref, obj in records:
        sh[ref] = shingles(prose_only(obj["assistant_response"]), n)

    index: dict[str, list[str]] = defaultdict(list)
    for ref, s in sh.items():
        for g in s:
            index[g].append(ref)

    shared: dict[tuple[str, str], int] = defaultdict(int)
    for g, refs in index.items():
        if len(refs) > 400:            # a stop-phrase; not discriminative
            continue
        for i in range(len(refs)):
            for j in range(i + 1, len(refs)):
                shared[(refs[i], refs[j])] += 1

    pairs = []
    for (a, b), count in shared.items():
        if count < args.min_shared:
            continue
        containment = count / min(len(sh[a]), len(sh[b]))
        if containment >= args.threshold:
            pairs.append((a, b, round(containment, 3), count))
    pairs.sort(key=lambda p: -p[2])

    all_pairs = sorted(
        ((a, b, c / min(len(sh[a]), len(sh[b])), c)
         for (a, b), c in shared.items() if c >= args.min_shared),
        key=lambda p: -p[2])

    parent = {ref: ref for ref, _ in records}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for a, b, _j, _c in pairs:
        union(a, b)

    clusters: dict[str, list[str]] = defaultdict(list)
    for ref, _ in records:
        clusters[find(ref)].append(ref)
    multi = {k: sorted(v) for k, v in clusters.items() if len(v) > 1}

    meta = {ref: obj for ref, obj in records}
    out = AUDIT / "findings" / "semantic_clusters.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        for members in sorted(multi.values(), key=len, reverse=True):
            cats = sorted({meta[m]["task_category"] for m in members})
            fh.write(json.dumps({
                "size": len(members),
                "members": members,
                "categories": cats,
                "prompts": {m: meta[m]["user_prompt"][:110] for m in members},
            }, ensure_ascii=False) + "\n")

    print(f"prose shingles n={n}; containment threshold={args.threshold}, "
          f"min_shared={args.min_shared}")
    print(f"examples compared: {len(records)}; "
          f"shingles/example median={sorted(len(s) for s in sh.values())[len(sh)//2]}")
    print(f"candidate pairs above threshold: {len(pairs)}")
    print(f"clusters with more than one member: {len(multi)}")
    print(f"examples inside a cluster: {sum(len(v) for v in multi.values())}")
    print()
    print("=== highest-containment pairs observed (whether or not above threshold) ===")
    for a, b, cont, count in all_pairs[:15]:
        print(f"  {a} ~ {b}  containment={cont:.3f}  shared_10grams={count}")
    print()
    print("=== largest clusters ===")
    for members in sorted(multi.values(), key=len, reverse=True)[:12]:
        cats = sorted({meta[m]["task_category"] for m in members})
        print(f"\n  size {len(members)}  categories={cats}")
        for m in members[:6]:
            print(f"    {m}  {meta[m]['user_prompt'][:88]!r}")
        if len(members) > 6:
            print(f"    ... and {len(members) - 6} more")
    print(f"\nwrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
