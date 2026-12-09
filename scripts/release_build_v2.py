"""Build the v2 trajectory release from the private authoring workspace.

The public release contains the gated trajectory shards. Source shards stay
private. The teacher name is normalized to DeepSeek-V4.1-Flash-1017.

    python scripts/release_build_v2.py --source "C:/path/to/authoring/repo"
    python scripts/release_build_v2.py --source ... --expected 5200
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import pathlib

import pyarrow as pa
import pyarrow.parquet as pq

TEACHER = "DeepSeek-V4.1-Flash-1017"
SOURCE = "Tokenrouter"
COMPLEX = ("tags", "environment", "tools", "constraints", "messages", "outcome",
           "verification")


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True,
                    help="authoring workspace containing data/trajectory_batches")
    ap.add_argument("--out", default="datasets/v2")
    ap.add_argument("--expected", type=int, default=5000,
                    help="expected number of gated records")
    args = ap.parse_args()

    source = pathlib.Path(args.source).resolve()
    out = pathlib.Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    records = []
    for path in sorted((source / "data" / "trajectory_batches").glob("wave*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))
    if len(records) != args.expected:
        raise SystemExit(f"expected {args.expected} records, got {len(records)}")
    if len({r["id"] for r in records}) != len(records):
        raise SystemExit("duplicate ids")
    prompts = [r["messages"][1]["content"] for r in records]
    if len(set(prompts)) != len(prompts):
        raise SystemExit("duplicate user prompts")

    for r in records:
        r["teacher_model"] = TEACHER
        r["source_type"] = SOURCE

    jsonl_records = []
    parquet_records = []
    for r in records:
        jsonl_records.append(r)
        row = dict(r)
        for key in COMPLEX:
            row[key] = json.dumps(row.get(key), ensure_ascii=False)
        parquet_records.append(row)

    (out / "train.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in jsonl_records),
        encoding="utf-8", newline="\n")
    table = pa.Table.from_pylist(parquet_records)
    pq.write_table(table, out / "train.parquet", compression="zstd")

    stats = {
        "schema_version": "trajectory-v1",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(
            timespec="seconds"),
        "total": len(records),
        "unique_ids": len({r["id"] for r in records}),
        "unique_prompts": len(set(prompts)),
        "by_category": dict(sorted(collections.Counter(
            r["task_category"] for r in records).items())),
        "by_difficulty": dict(sorted(collections.Counter(
            r["difficulty"] for r in records).items())),
        "by_shape": dict(sorted(collections.Counter(
            r["record_shape"] for r in records).items())),
        "by_verification": dict(sorted(collections.Counter(
            r["verification_status"] for r in records).items())),
        "teacher_model": TEACHER,
        "source_type": "Tokenrouter",
        "human_approved": False,
        "verification_status": "unverified",
        "note": ("Format/provenance-gated, simulated-tool corpus. Every record "
                 "is unverified and not executed."),
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=2) + "\n",
                                    encoding="utf-8")
    info = {
        "qwen35_v2": {
            "file_name": "train.jsonl",
            "formatting": "trajectory",
            "columns": {
                "id": "id",
                "category": "task_category",
                "difficulty": "difficulty",
                "messages": "messages",
            },
        }
    }
    (out / "dataset_info.json").write_text(
        json.dumps(info, indent=2) + "\n", encoding="utf-8")
    checks = [f"{sha256(out / name)}  {name}" for name in
              ("train.jsonl", "train.parquet", "stats.json", "dataset_info.json")]
    (out / "checksums.sha256").write_text("\n".join(checks) + "\n",
                                          encoding="utf-8", newline="\n")
    print(json.dumps({"records": len(records), "out": str(out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
