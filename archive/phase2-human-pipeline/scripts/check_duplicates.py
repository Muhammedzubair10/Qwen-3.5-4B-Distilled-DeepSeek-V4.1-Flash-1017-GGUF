#!/usr/bin/env python3
"""Duplicate detection for the Phase 2 dataset.

Layers:
  1. exact        — identical canonical record JSON (sha256)
  2. normalized   — identical normalized user prompt (NFKC + casefold + ws-collapse,
                    fence markers stripped, code kept)
  3. fuzzy (opt)  — token 5-gram shingle Jaccard >= threshold (deterministic; O(n^2))

Nothing is ever deleted: duplicates are REPORTED for human review only.

Usage:
  python scripts/check_duplicates.py [paths ...] [--fuzzy] [--threshold 0.85] [--report PATH] [--json]
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dataset_lib import (  # noqa: E402
    DEFAULT_SCAN_PATHS,
    fuzzy_clusters,
    load_all,
    normalize_text,
    prompt_key,
    record_hash,
    record_id,
    user_texts,
    out_utf8,
)


def main():
    out_utf8()
    ap = argparse.ArgumentParser(description="Report duplicate candidates (never deletes)")
    ap.add_argument("paths", nargs="*", default=None)
    ap.add_argument("--fuzzy", action="store_true", help="add deterministic shingle-Jaccard near-dup scan")
    ap.add_argument("--threshold", type=float, default=0.85, help="fuzzy Jaccard threshold (default 0.85)")
    ap.add_argument("--report", default=None, help="also write a Markdown report to this path")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    paths = args.paths or DEFAULT_SCAN_PATHS
    records, load_errors = load_all(paths)

    exact_groups = {}
    norm_groups = {}
    for idx, item in enumerate(records):
        rid = record_id(item["record"])
        loc = f"{item['file']}:{item['lineno']}"
        exact_groups.setdefault(record_hash(item["record"]), []).append((rid, loc))
        norm_groups.setdefault(prompt_key(item["record"]), []).append((rid, loc))

    exact_dupes = {h: g for h, g in exact_groups.items() if len(g) > 1}
    norm_dupes = {h: g for h, g in norm_groups.items() if len(g) > 1}

    fuzzy_pairs = []
    fuzzy_groups = []
    if args.fuzzy and len(records) > 1:
        clusters = fuzzy_clusters(records, threshold=args.threshold)
        multi = {root: idxs for root, idxs in clusters.items() if len(idxs) > 1}
        for root in sorted(multi, key=lambda r: min(multi[r])):
            members = sorted((record_id(records[i]["record"]) for i in multi[root]))
            fuzzy_groups.append(members)

    result = {
        "records_scanned": len(records),
        "load_errors": load_errors,
        "exact_duplicate_groups": [
            {"ids": [x[0] for x in g], "locations": [x[1] for x in g]}
            for g in exact_dupes.values()
        ],
        "normalized_prompt_duplicate_groups": [
            {"ids": [x[0] for x in g], "locations": [x[1] for x in g]}
            for g in norm_dupes.values()
        ],
        "fuzzy_near_duplicate_groups": fuzzy_groups,
        "duplicate_records_total": sum(len(g) - 1 for g in exact_dupes.values())
        + sum(len(g) - 1 for g in norm_dupes.values()),
        "policy": "report-only; a human decides keep/drop; nothing is deleted automatically",
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        print("=" * 64)
        print("DUPLICATE REPORT (report-only — nothing deleted)")
        print("=" * 64)
        print(f"records scanned                : {result['records_scanned']}")
        print(f"exact duplicate groups         : {len(result['exact_duplicate_groups'])}")
        print(f"normalized prompt dup groups   : {len(result['normalized_prompt_duplicate_groups'])}")
        print(f"fuzzy near-dup groups          : {len(fuzzy_groups)}")
        print(f"duplicate records (excl first) : {result['duplicate_records_total']}")
        for line in load_errors:
            print(line)
        print("-" * 64)
        for title, groups in (
            ("EXACT", result["exact_duplicate_groups"]),
            ("NORMALIZED-PROMPT", result["normalized_prompt_duplicate_groups"]),
        ):
            for i, g in enumerate(groups, 1):
                print(f"{title} group {i}: {g['ids']}")
                for loc in g["locations"]:
                    print(f"    {loc}")
        for i, g in enumerate(fuzzy_groups, 1):
            print(f"FUZZY group {i} (threshold {args.threshold}): {g}")
        print("=" * 64)

    if args.report:
        with open(args.report, "w", encoding="utf-8", newline="\n") as f:
            f.write("# Duplicate report\n\n")
            f.write(f"Records scanned: {result['records_scanned']}\n\n")
            f.write("Policy: report-only; a human decides keep/drop.\n\n")
            for title, groups in (
                ("Exact duplicates", result["exact_duplicate_groups"]),
                ("Normalized-prompt duplicates", result["normalized_prompt_duplicate_groups"]),
            ):
                f.write(f"## {title} ({len(groups)} groups)\n\n")
                for i, g in enumerate(groups, 1):
                    f.write(f"- group {i}: {', '.join(g['ids'])}\n")
                    for loc in g["locations"]:
                        f.write(f"  - {loc}\n")
            f.write(f"\n## Fuzzy near-duplicates ({len(fuzzy_groups)} groups, threshold {args.threshold})\n\n")
            for i, g in enumerate(fuzzy_groups, 1):
                f.write(f"- group {i}: {', '.join(g)}\n")
        print(f"report written: {args.report}")

    sys.exit(0)


if __name__ == "__main__":
    main()
