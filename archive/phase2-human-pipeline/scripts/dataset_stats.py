#!/usr/bin/env python3
"""Dataset statistics (Phase 2).

Reports: totals, approval distribution, category/difficulty breakdowns,
prompt/response length stats, approximate token stats, duplicate counts,
verification + teacher-model distributions. Stdlib only; no GPU/model needed.

Usage:
  python scripts/dataset_stats.py [paths ...] [--json]
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dataset_lib import (  # noqa: E402
    DEFAULT_SCAN_PATHS,
    approx_tokens,
    assistant_texts,
    load_all,
    prompt_key,
    record_hash,
    record_id,
    user_texts,
    out_utf8,
)


def median(v):
    if not v:
        return 0
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def main():
    out_utf8()
    ap = argparse.ArgumentParser(description="Dataset statistics report")
    ap.add_argument("paths", nargs="*", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    paths = args.paths or DEFAULT_SCAN_PATHS
    records, load_errors = load_all(paths)

    appr, cat, diff, verif, teachers = Counter(), Counter(), Counter(), Counter(), Counter()
    user_lens, asst_lens, tok = [], [], []
    hashes = Counter()
    keys = Counter()
    for item in records:
        rec = item["record"]
        appr[rec.get("approval_status", "<invalid>")] += 1
        cat[rec.get("task_category", "<invalid>")] += 1
        diff[rec.get("difficulty", "<invalid>")] += 1
        verif[rec.get("verification_status", "<invalid>")] += 1
        teachers[str(rec.get("teacher_model", "<invalid>"))] += 1
        u = " ".join(user_texts(rec))
        a = " ".join(assistant_texts(rec))
        user_lens.append(len(u))
        asst_lens.append(len(a))
        tok.append(approx_tokens(u + a))
        hashes[record_hash(rec)] += 1
        keys[prompt_key(rec)] += 1

    stats = {
        "total_records": len(records),
        "by_approval_status": dict(appr),
        "approved_records": appr.get("approved", 0),
        "rejected_records": appr.get("rejected", 0),
        "needs_revision_records": appr.get("needs_revision", 0),
        "raw_records": appr.get("raw", 0),
        "by_task_category": dict(cat),
        "by_difficulty": dict(diff),
        "by_verification_status": dict(verif),
        "by_teacher_model": dict(teachers),
        "prompt_chars": {
            "avg": round(sum(user_lens) / len(user_lens), 1) if user_lens else 0,
            "median": median(user_lens),
            "min": min(user_lens) if user_lens else 0,
            "max": max(user_lens) if user_lens else 0,
        },
        "response_chars": {
            "avg": round(sum(asst_lens) / len(asst_lens), 1) if asst_lens else 0,
            "median": median(asst_lens),
            "min": min(asst_lens) if asst_lens else 0,
            "max": max(asst_lens) if asst_lens else 0,
        },
        "approx_tokens_per_record": {
            "note": "chars/4 estimate — no tokenizer dependency",
            "avg": round(sum(tok) / len(tok), 1) if tok else 0,
            "median": median(tok),
            "min": min(tok) if tok else 0,
            "max": max(tok) if tok else 0,
        },
        "exact_duplicate_records": sum(c - 1 for c in hashes.values() if c > 1),
        "normalized_prompt_duplicate_records": sum(c - 1 for c in keys.values() if c > 1),
        "malformed_records": len(load_errors),
        "unique_ids": len({record_id(r["record"]) for r in records}),
        "load_errors": load_errors,
    }

    if args.json:
        print(json.dumps(stats, ensure_ascii=False, indent=1))
        sys.exit(0)

    print("=" * 64)
    print("DATASET STATISTICS")
    print("=" * 64)
    print(f"total records                 : {stats['total_records']}")
    print(f"approved                      : {stats['approved_records']}")
    print(f"rejected                      : {stats['rejected_records']}")
    print(f"needs_revision                : {stats['needs_revision_records']}")
    print(f"raw/unreviewed                : {stats['raw_records']}")
    print(f"unique ids                    : {stats['unique_ids']}")
    print(f"malformed records             : {stats['malformed_records']}")
    print()
    print("by task_category:")
    for k in sorted(cat):
        print(f"  {k:<26}: {cat[k]}")
    print("by difficulty:")
    for k in sorted(diff):
        print(f"  {k:<26}: {diff[k]}")
    print("by verification_status:")
    for k in sorted(verif):
        print(f"  {k:<26}: {verif[k]}")
    print("by teacher_model:")
    for k in sorted(teachers):
        print(f"  {k:<26}: {teachers[k]}")
    print()
    print(f"prompt chars    : avg {stats['prompt_chars']['avg']:>8} | median {stats['prompt_chars']['median']:>8} "
          f"| min {stats['prompt_chars']['min']:>6} | max {stats['prompt_chars']['max']:>7}")
    print(f"response chars  : avg {stats['response_chars']['avg']:>8} | median {stats['response_chars']['median']:>8} "
          f"| min {stats['response_chars']['min']:>6} | max {stats['response_chars']['max']:>7}")
    print(f"approx tokens   : avg {stats['approx_tokens_per_record']['avg']:>8} | median {stats['approx_tokens_per_record']['median']:>8} "
          f"(chars/4 estimate, no tokenizer needed)")
    print()
    print(f"exact duplicates (excl first)      : {stats['exact_duplicate_records']}")
    print(f"normalized prompt dupes (excl 1st) : {stats['normalized_prompt_duplicate_records']}")
    print("=" * 64)
    for line in load_errors:
        print(line)
    sys.exit(0)


if __name__ == "__main__":
    main()
