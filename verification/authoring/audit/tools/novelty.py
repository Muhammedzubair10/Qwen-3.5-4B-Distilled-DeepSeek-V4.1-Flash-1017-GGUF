"""Semantic near-duplication analysis over the corpus.

Exact duplication is already known to be zero (verified independently). The
brief's Level 2 (structural) and Level 3 (capability) duplication need a
semantic signal, so this script compares assistant responses by token-shingle
Jaccard similarity, found via MinHash + LSH banding rather than all-pairs.

    python audit/tools/novelty.py [--threshold 0.30]

Writes ``audit/findings/novelty_findings.jsonl`` (candidate pairs) and
``audit/statistics/novelty_stats.json`` (cluster summary).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
AUDIT = ROOT / "audit"

TOKEN = re.compile(r"[a-z0-9_]+")
CODE_FENCE = re.compile(r"^```(?:python|py)[ \t]*$", re.MULTILINE)
CLOSE = re.compile(r"^```[ \t]*$", re.MULTILINE)

MASK = (1 << 64) - 1
# Fixed odd multipliers / offsets for the affine permutation family. Drawn once
# from a fixed seed so the signature is reproducible between runs.
_PERM = 64
_rng = hashlib.blake2b(b"audit-novelty-perm", digest_size=8).digest()
PERM_A = [((int.from_bytes(hashlib.blake2b(b"a%d" % k, digest_size=8).digest(), "big")
           | 1) & MASK) for k in range(_PERM)]
PERM_B = [int.from_bytes(hashlib.blake2b(b"b%d" % k, digest_size=8).digest(), "big") & MASK
          for k in range(_PERM)]


def prose_of(text: str) -> str:
    """The response with python fences removed.

    Duplication of *prose* is what matters: two examples that share a code
    idiom are not the same lesson, but two that share a paragraph of
    explanation usually are.
    """
    out, pos = [], 0
    while True:
        opening = CODE_FENCE.search(text, pos)
        if opening is None:
            out.append(text[pos:])
            return "".join(out)
        out.append(text[pos:opening.start()])
        closing = CLOSE.search(text, opening.end())
        if closing is None:
            return "".join(out)
        pos = closing.end()


def shingles(text: str, n: int = 7) -> set[str]:
    toks = TOKEN.findall(text.lower())
    if len(toks) < n:
        return {" ".join(toks)} if toks else set()
    return {" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def minhash(sh: set[str], num_perm: int = 64) -> list[int]:
    """MinHash signature.

    One blake2b per shingle, then ``num_perm`` cheap affine permutations of
    that value. Hashing per permutation would be 64x more work for the same
    estimate; the affine family is the standard way to avoid it.
    """
    sig = [MASK] * num_perm
    for s in sh:
        h = int.from_bytes(hashlib.blake2b(s.encode(), digest_size=8).digest(), "big")
        for k in range(num_perm):
            v = (PERM_A[k] * h + PERM_B[k]) & MASK
            if v < sig[k]:
                sig[k] = v
    return sig


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=float, default=0.30)
    ap.add_argument("--bands", type=int, default=24)
    ap.add_argument("--rows", type=int, default=4)
    args = ap.parse_args()

    records = []
    for path in sorted(DATA.glob("sft_batch_*.json")):
        if path.stem.endswith("_partial"):
            continue
        num = re.search(r"sft_batch_(\d+)", path.stem).group(1)
        for i, obj in enumerate(json.loads(path.read_text(encoding="utf-8")), start=1):
            records.append({"ref": f"B{int(num):02d}#{i:03d}", "batch": num,
                            "category": obj.get("task_category"),
                            "difficulty": obj.get("difficulty"),
                            "tags": obj.get("tags") or [],
                            "prompt": obj.get("user_prompt") or "",
                            "resp": obj.get("assistant_response") or ""})
    print(f"loaded {len(records)} example(s)")

    sigs, shs = [], []
    for r in records:
        sh = shingles(prose_of(r["resp"]))
        shs.append(sh)
        sigs.append(minhash(sh))
    print("signatures computed")

    buckets = defaultdict(list)
    for idx, sig in enumerate(sigs):
        for b in range(args.bands):
            lo = b * args.rows
            key = (b, tuple(sig[lo:lo + args.rows]))
            buckets[key].append(idx)

    cands = set()
    for members in buckets.values():
        if len(members) < 2 or len(members) > 60:
            continue
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                cands.add((members[i], members[j]))
    print(f"LSH candidate pairs: {len(cands)}")

    pairs = []
    for i, j in cands:
        jac = jaccard(shs[i], shs[j])
        if jac >= args.threshold:
            a, b = records[i], records[j]
            shared_tags = sorted(set(a["tags"]) & set(b["tags"]))
            pairs.append({
                "a": a["ref"], "b": b["ref"],
                "jaccard": round(jac, 3),
                "same_category": a["category"] == b["category"],
                "category_a": a["category"], "category_b": b["category"],
                "same_difficulty": a["difficulty"] == b["difficulty"],
                "shared_tags": shared_tags,
                "shared_tag_count": len(shared_tags),
            })
    pairs.sort(key=lambda p: -p["jaccard"])
    print(f"pairs at or above {args.threshold}: {len(pairs)}")

    out = AUDIT / "findings" / "novelty_findings.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        for p in pairs:
            fh.write(json.dumps(p, ensure_ascii=False) + "\n")

    # Union-find over the pairs to report clusters.
    parent = list(range(len(records)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    index = {r["ref"]: i for i, r in enumerate(records)}
    for p in pairs:
        ra, rb = find(index[p["a"]]), find(index[p["b"]])
        if ra != rb:
            parent[rb] = ra

    clusters = defaultdict(list)
    for r in records:
        clusters[find(index[r["ref"]])].append(r["ref"])
    big = {k: sorted(v) for k, v in clusters.items() if len(v) > 1}

    tag_counter = Counter(t for r in records for t in r["tags"])
    stats = {
        "examples": len(records),
        "candidate_pairs": len(cands),
        "pairs_at_or_above_threshold": len(pairs),
        "threshold": args.threshold,
        "duplicate_clusters": len(big),
        "clusters": sorted(big.values(), key=lambda v: -len(v))[:40],
        "pairs_by_category_pair": dict(Counter(
            f"{p['category_a']}~{p['category_b']}" for p in pairs).most_common(25)),
        "unique_tags": len(tag_counter),
        "tags_used_once": sum(1 for v in tag_counter.values() if v == 1),
        "top_tags": tag_counter.most_common(40),
    }
    (AUDIT / "statistics" / "novelty_stats.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== TOP NEAR-DUPLICATE PAIRS ===")
    for p in pairs[:25]:
        print(f"  {p['jaccard']:.3f}  {p['a']} ~ {p['b']}  "
              f"[{p['category_a']}] shared_tags={p['shared_tags'][:3]}")
    print(f"\n  clusters with >1 member : {len(big)}")
    for c in sorted(big.values(), key=lambda v: -len(v))[:8]:
        print(f"    {len(c):>3}: {c[:8]}")
    print(f"\n  unique tags: {len(tag_counter)}, used once: {stats['tags_used_once']}")
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
