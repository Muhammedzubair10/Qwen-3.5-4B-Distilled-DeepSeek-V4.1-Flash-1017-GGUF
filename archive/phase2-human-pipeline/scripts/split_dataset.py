#!/usr/bin/env python3
"""Reproducible train/validation/test splitter (Phase 2).

Rules enforced:
  - ONLY records with approval_status == 'approved' enter splits
  - fixed seed, stable sort -> fully reproducible
  - related/near-duplicate prompts stay in the SAME split (clustered assignment)
  - test set can be locked: once dataset/splits/test.lock exists, split_dataset
    refuses to touch test.jsonl unless --unlock-test is passed
  - writes a manifest (ratios, seed, counts, sha256) next to the splits

Usage:
  python scripts/split_dataset.py --input dataset/approved [options]

The final split is NOT created until the pilot approved dataset exists.
"""

import argparse
import hashlib
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dataset_lib import (  # noqa: E402
    SPLIT_NAMES,
    check_record,
    fuzzy_clusters,
    load_schema,
    load_all,
    prompt_key,
    record_id,
    schema_enums,
    out_utf8,
)

LOCK_NAME = "test.lock"
MANIFEST_NAME = "split_manifest.json"


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    out_utf8()
    ap = argparse.ArgumentParser(description="Create reproducible splits from approved records")
    ap.add_argument("--input", default="dataset/approved", help="approved records file or dir (*.jsonl)")
    ap.add_argument("--schema", default=None)
    ap.add_argument("--out", default="dataset/splits")
    ap.add_argument("--train", type=float, default=0.8)
    ap.add_argument("--validation", type=float, default=0.1)
    ap.add_argument("--test", type=float, default=0.1)
    ap.add_argument("--seed", type=int, default=1337)
    ap.add_argument("--fuzzy", action="store_true", help="cluster near-duplicate prompts across splits")
    ap.add_argument("--threshold", type=float, default=0.85)
    ap.add_argument("--lock-test", action="store_true", help="after writing, lock test.jsonl")
    ap.add_argument("--unlock-test", action="store_true", help="allow overwriting a locked test.jsonl")
    args = ap.parse_args()

    out_dir = Path(args.out)
    lock_path = out_dir / LOCK_NAME
    if lock_path.exists() and not args.unlock_test:
        print(f"REFUSING to run: {lock_path} exists (test set is locked). "
              f"Pass --unlock-test to unlock deliberately.")
        sys.exit(2)

    ratio_sum = args.train + args.validation + args.test
    if abs(ratio_sum - 1.0) > 1e-9:
        print(f"ratios must sum to 1.0 (got {ratio_sum})")
        sys.exit(2)

    schema = load_schema(args.schema)
    enums = schema_enums(schema)

    records, load_errors = load_all([args.input])
    for line in load_errors:
        print(line)

    approved = []
    skipped = Counter_ = 0
    skipped_status = []
    for item in records:
        rec = item["record"]
        errs, _ = check_record(rec, enums, file=item["file"], lineno=item["lineno"])
        hard = [e for e in errs if "human_approved" in e or "approved" in e or "unverified" in e]
        if hard:
            skipped_status.append((record_id(rec), "; ".join(hard)))
            continue
        if rec.get("approval_status") != "approved":
            skipped += 1
            skipped_status.append((record_id(rec), f"status={rec.get('approval_status')!r}"))
            continue
        approved.append(item)

    if not approved:
        print("No approved records found — nothing to split. "
              "This is expected until the pilot dataset completes human review.")
        sys.exit(2)

    # sort for determinism, then group into clusters that must share a split
    approved.sort(key=lambda it: record_id(it["record"]))
    clusters = {}
    key_to_root = {}
    for idx, item in enumerate(approved):
        k = prompt_key(item["record"])
        if k not in key_to_root:
            key_to_root[k] = idx
        clusters.setdefault(key_to_root[k], []).append(idx)
    if args.fuzzy and len(approved) > 1:
        for root, members in fuzzy_clusters(approved, threshold=args.threshold).items():
            base = min(members)
            for m in members:
                k = prompt_key(approved[m]["record"])
                root_k = key_to_root.setdefault(k, base)
                if root_k != base:
                    # merge clusters by re-pointing all members of root_k's cluster to base
                    for kk, rr in list(key_to_root.items()):
                        if rr == root_k:
                            key_to_root[kk] = base

    merged = {}
    for idx, item in enumerate(approved):
        merged.setdefault(key_to_root[prompt_key(item["record"])], []).append(idx)

    cluster_list = [merged[r] for r in sorted(merged)]
    rng = random.Random(args.seed)
    rng.shuffle(cluster_list)

    targets = {
        "train": args.train * len(approved),
        "validation": args.validation * len(approved),
        "test": args.test * len(approved),
    }
    counts = {k: 0 for k in SPLIT_NAMES}
    assignment = {}
    for cluster in cluster_list:
        # assign the whole cluster to the split with the largest remaining deficit
        deficits = {k: targets[k] - counts[k] for k in SPLIT_NAMES}
        target = max(SPLIT_NAMES, key=lambda k: (deficits[k], k))
        for i in cluster:
            assignment[i] = target
        counts[target] += len(cluster)

    out_dir.mkdir(parents=True, exist_ok=True)
    written = {}
    for name in SPLIT_NAMES:
        idxs = sorted(i for i, a in assignment.items() if a == name)
        path = out_dir / f"{name}.jsonl"
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for i in idxs:
                f.write(json.dumps(approved[i]["record"], ensure_ascii=False, sort_keys=False) + "\n")
        written[name] = {"path": str(path), "records": len(idxs)}

    manifest = {
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "seed": args.seed,
        "ratios": {"train": args.train, "validation": args.validation, "test": args.test},
        "fuzzy": args.fuzzy,
        "threshold": args.threshold if args.fuzzy else None,
        "input_records": len(records),
        "approved_records": len(approved),
        "skipped_non_approved": skipped,
        "skipped_detail": skipped_status[:20],
        "counts": {k: v["records"] for k, v in written.items()},
        "sha256": {name: sha256_file(v["path"]) for name, v in written.items()},
    }
    with open(out_dir / MANIFEST_NAME, "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    print(json.dumps(manifest, ensure_ascii=False, indent=1))

    if args.lock_test:
        payload = {
            "sha256": manifest["sha256"]["test"],
            "records": manifest["counts"]["test"],
            "locked_at": manifest["created_at"],
        }
        lock_path.write_text(json.dumps(payload, indent=1), encoding="utf-8", newline="\n")
        print(f"test set locked: {lock_path}")

    sys.exit(0)


if __name__ == "__main__":
    main()
