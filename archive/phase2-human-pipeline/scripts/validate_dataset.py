#!/usr/bin/env python3
"""Deterministic dataset validator (Phase 2).

Checks JSONL records against dataset/schemas/dataset_schema.json and reports
useful statistics. Exit code 1 on any ERROR, 0 otherwise (warnings don't fail).

Usage:
  python scripts/validate_dataset.py [paths ...] [--schema PATH] [--json] [--strict-warn]
Default paths: dataset/raw, dataset/reviewed, dataset/approved, dataset/splits/*.jsonl
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dataset_lib import (  # noqa: E402
    DEFAULT_SCAN_PATHS,
    SPLIT_FILES,
    approx_tokens,
    assistant_texts,
    check_record,
    load_all,
    load_schema,
    normalize_text,
    prompt_key,
    record_id,
    record_hash,
    resolve_scan_paths,
    schema_enums,
    user_texts,
    cross_split_near_dups,
    out_utf8,
)


def scan_split_dir(splits_dir):
    d = Path(splits_dir)
    return [d / name for name in SPLIT_FILES if (d / name).exists()]


def leakage_report(split_files):
    """IDs + normalized-prompt clusters across train/validation/test."""
    present = {p.name: p for p in split_files if p.name in SPLIT_FILES and p.exists()}
    info = {"splits_present": sorted(present), "errors": [], "warnings": []}
    if len(present) < 2:
        return info
    per_split = {}
    for name, path in present.items():
        recs, errs = load_all([path])
        info["errors"].extend(errs)
        per_split[name] = recs
        info[f"{name}_records"] = len(recs)

    id_owner = {}
    for name, recs in per_split.items():
        for r in recs:
            rid = record_id(r["record"])
            if rid in id_owner and id_owner[rid] != name:
                info["errors"].append(
                    f"[ERROR] leakage: id {rid!r} appears in both '{id_owner[rid]}' and '{name}'"
                )
            else:
                id_owner[rid] = name

    key_owner = {}
    for name, recs in per_split.items():
        for r in recs:
            k = prompt_key(r["record"])
            if k in key_owner and key_owner[k] != name:
                info["warnings"].append(
                    f"[WARN]  leakage-risk: identical normalized prompt in '{key_owner[k]}' and '{name}' "
                    f"(id {r['record'].get('id')!r})"
                )
            else:
                key_owner[k] = name

    for hit in cross_split_near_dups(per_split):
        _, id_a, _, id_b, score = hit
        info["warnings"].append(
            f"[WARN]  leakage-risk: near-duplicate prompts across splits "
            f"({id_a!r} vs {id_b!r}, containment {score}) — clusters should share one split"
        )

    lock = present.get("test.jsonl")
    if lock is not None:
        lock = lock.parent / "test.lock"
    if lock is not None and lock.exists():
        try:
            import hashlib

            want = json.loads(lock.read_text(encoding="utf-8")).get("sha256")
            have = hashlib.sha256(present["test.jsonl"].read_bytes()).hexdigest()
            if want and have and want != have:
                info["warnings"].append(
                    f"[WARN]  test.lock sha256 mismatch — test.jsonl changed after locking"
                )
        except Exception as e:
            info["warnings"].append(f"[WARN]  test.lock unreadable: {e}")
    return info


def main():
    out_utf8()
    ap = argparse.ArgumentParser(description="Deterministic SFT dataset validator")
    ap.add_argument("paths", nargs="*", help="files or dirs (default: dataset raw/reviewed/approved/splits)")
    ap.add_argument("--schema", default=None, help="schema JSON (default: dataset/schemas/dataset_schema.json)")
    ap.add_argument("--splits-dir", default="dataset/splits", help="split dir for leakage checks")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--strict-warn", action="store_true", help="treat warnings as errors for exit code")
    args = ap.parse_args()

    schema = load_schema(args.schema)
    enums = schema_enums(schema)

    paths = args.paths or DEFAULT_SCAN_PATHS
    resolved = resolve_scan_paths(paths)
    records, load_errors = load_all(paths)

    # leakage scope: split files among the scanned paths; else the default splits dir
    scanned_split_files = [p for p in resolved if p.name in SPLIT_FILES]
    if scanned_split_files:
        leak_scope = scanned_split_files
    else:
        d = Path(args.splits_dir)
        leak_scope = [d / n for n in SPLIT_FILES if (d / n).exists()]

    all_errors, all_warnings = [], list(load_errors)
    file_stats = {}
    cat, diff, appr, verif, teachers = Counter(), Counter(), Counter(), Counter(), Counter()
    id_seen = {}
    rec_hashes = Counter()
    user_lens, asst_lens, tok_est = [], [], []

    for item in records:
        rec = item["record"]
        errs, warns = check_record(rec, enums, file=item["file"], lineno=item["lineno"])
        all_errors.extend(errs)
        all_warnings.extend(warns)
        rid = record_id(rec)
        if rid in id_seen:
            all_errors.append(
                f"[ERROR] {item['file']}:{item['lineno']} duplicate id {rid!r} "
                f"(first seen {id_seen[rid]})"
            )
        else:
            id_seen[rid] = f"{item['file']}:{item['lineno']}"
        rec_hashes[record_hash(rec)] += 1
        cat[rec.get("task_category", "<invalid>")] += 1
        diff[rec.get("difficulty", "<invalid>")] += 1
        appr[rec.get("approval_status", "<invalid>")] += 1
        verif[rec.get("verification_status", "<invalid>")] += 1
        teachers[str(rec.get("teacher_model", "<invalid>"))] += 1
        u = sum(len(t) for t in user_texts(rec))
        a = sum(len(t) for t in assistant_texts(rec))
        user_lens.append(u)
        asst_lens.append(a)
        tok_est.append(approx_tokens(" ".join(user_texts(rec) + assistant_texts(rec))))
        fkey = item["file"]
        st = file_stats.setdefault(fkey, {"records": 0, "errors": 0, "warnings": 0})
        st["records"] += 1
        st["errors"] += len(errs)
        st["warnings"] += len(warns)

    # teacher-model consistency per file (pilot is single-teacher)
    per_file_teachers = {}
    for item in records:
        per_file_teachers.setdefault(item["file"], set()).add(str(item["record"].get("teacher_model")))
    for f, tset in sorted(per_file_teachers.items()):
        if len(tset) > 1:
            all_errors.append(f"[ERROR] {f} mixes multiple teacher_models: {sorted(tset)}")

    # per-file approval policy: approved records may only live in approved/ or splits/
    for item in records:
        status = item["record"].get("approval_status")
        f = Path(item["file"]).as_posix().replace("\\", "/")
        if status == "approved" and "/dataset/raw/" in f"/{f}":
            all_errors.append(f"[ERROR] {f}:{item['lineno']} approved record found in raw/ — move to approved/")
        if status == "raw" and "/dataset/approved/" in f"/{f}":
            all_errors.append(f"[ERROR] {f}:{item['lineno']} raw record found in approved/")

    exact_dupes = sum(c - 1 for c in rec_hashes.values() if c > 1)
    norm_seen = {}
    norm_dupe_ids = []
    for item in records:
        k = prompt_key(item["record"])
        if k in norm_seen:
            norm_dupe_ids.append((norm_seen[k], record_id(item["record"])))
        else:
            norm_seen[k] = record_id(item["record"])

    leak = leakage_report(leak_scope)
    all_errors.extend(leak["errors"])
    all_warnings.extend(leak["warnings"])

    def median(v):
        if not v:
            return 0
        s = sorted(v)
        n = len(s)
        return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2

    summary = {
        "files": {str(k): v for k, v in sorted(file_stats.items())},
        "total_records": len(records),
        "approval_status": dict(appr),
        "task_category": dict(cat),
        "difficulty": dict(diff),
        "verification_status": dict(verif),
        "teacher_model": dict(teachers),
        "duplicate_ids": sum(1 for _ in ()) or (len(records) - len(id_seen)),
        "exact_duplicate_records": exact_dupes,
        "normalized_prompt_duplicates": len(norm_dupe_ids),
        "prompt_chars": {"avg": round(sum(user_lens) / len(user_lens), 1) if user_lens else 0,
                          "median": median(user_lens), "min": min(user_lens) if user_lens else 0,
                          "max": max(user_lens) if user_lens else 0},
        "response_chars": {"avg": round(sum(asst_lens) / len(asst_lens), 1) if asst_lens else 0,
                            "median": median(asst_lens), "min": min(asst_lens) if asst_lens else 0,
                            "max": max(asst_lens) if asst_lens else 0},
        "approx_tokens_per_record": {"avg": round(sum(tok_est) / len(tok_est), 1) if tok_est else 0,
                                      "median": median(tok_est)},
        "leakage": {k: v for k, v in leak.items() if k not in ("errors", "warnings")},
        "error_count": len(all_errors),
        "warning_count": len(all_warnings),
    }

    if args.json:
        print(json.dumps({"summary": summary, "errors": all_errors, "warnings": all_warnings},
                         ensure_ascii=False, indent=1))
    else:
        print("=" * 64)
        print("DATASET VALIDATION REPORT")
        print("=" * 64)
        print(f"schema            : {Path(args.schema).name if args.schema else schema.get('$id', 'default')}")
        print(f"records           : {len(records)}")
        for f, st in sorted(file_stats.items()):
            print(f"  {f}: {st['records']} records, {st['errors']} errors, {st['warnings']} warnings")
        print(f"approval_status   : {dict(appr)}")
        print(f"task_category     : {dict(cat)}")
        print(f"difficulty        : {dict(diff)}")
        print(f"verification      : {dict(verif)}")
        print(f"teacher_model     : {dict(teachers)}")
        print(f"duplicate ids     : {len(records) - len(id_seen)}")
        print(f"exact dup records : {exact_dupes}")
        print(f"norm-prompt dupes : {len(norm_dupe_ids)}")
        print(f"prompt chars      : avg {summary['prompt_chars']['avg']}, median {summary['prompt_chars']['median']}")
        print(f"response chars    : avg {summary['response_chars']['avg']}, median {summary['response_chars']['median']}")
        print(f"approx tokens/rec : avg {summary['approx_tokens_per_record']['avg']}, "
              f"median {summary['approx_tokens_per_record']['median']} (chars/4 estimate)")
        print(f"splits present    : {summary['leakage'].get('splits_present', [])}")
        for k in ("train_records", "validation_records", "test_records"):
            if k in summary["leakage"]:
                print(f"  {k.replace('_records', '')}: {summary['leakage'][k]} records")
        print(f"errors            : {len(all_errors)}")
        print(f"warnings          : {len(all_warnings)}")
        if all_errors or all_warnings:
            print("-" * 64)
            for line in all_errors + all_warnings[:50]:
                print(line)
            if len(all_warnings) > 50:
                print(f"... and {len(all_warnings) - 50} more warnings")
        print("=" * 64)

    failed = len(all_errors) > 0 or (args.strict_warn and len(all_warnings) > 0)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
