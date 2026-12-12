"""Build the v3 or v4 trajectory release from the private authoring workspace.

The public release contains only the gated batch files. Source parts and the
audit workspace stay private. Teacher and source are normalized, and every
record is forced to the released provenance contract:

    teacher_model       DeepSeek-V4.1-Flash-1017
    source_type         Tokenrouter
    human_approved      false
    verification_status unverified
    verification        {"status": "not_executed", "checks": []}

Examples:
    python scripts/release_build_trajectory.py --version v3 --source "C:/path"
    python scripts/release_build_trajectory.py --version v4 --source "C:/path"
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


def user_text(record: dict) -> str:
    for message in record.get("messages", []):
        if message.get("role") == "user":
            return message.get("content") or ""
    return ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True, choices=("v3", "v4"))
    parser.add_argument("--source", required=True,
                        help="authoring workspace containing data/trajectory_vN")
    parser.add_argument("--out", default=None)
    parser.add_argument("--expected", type=int, default=None)
    args = parser.parse_args()

    defaults = {
        "v3": (5000, "datasets/v3", "TRJ-5201", "TRJ-10200"),
        "v4": (3000, "datasets/v4", "TRJ-11001", "TRJ-14000"),
    }
    expected, default_out, first_id, last_id = defaults[args.version]
    if args.expected is not None:
        expected = args.expected
    out = pathlib.Path(args.out or default_out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    source = pathlib.Path(args.source).resolve()
    batch_dir = source / "data" / f"trajectory_{args.version}" / "batches"
    files = sorted(batch_dir.glob("wave*.jsonl"))
    if len(files) != (50 if args.version == "v3" else 30):
        raise SystemExit(f"expected the full shard set, found {len(files)} files")

    records = []
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))

    if len(records) != expected:
        raise SystemExit(f"expected {expected} records, got {len(records)}")
    ids = [record.get("id") for record in records]
    if len(set(ids)) != len(ids):
        raise SystemExit("duplicate ids")
    nums = sorted(int(value.split("-")[1]) for value in ids)
    if nums[0] != int(first_id.split("-")[1]) or nums[-1] != int(last_id.split("-")[1]):
        raise SystemExit(f"id range is {nums[0]}..{nums[-1]}, "
                         f"expected {first_id}..{last_id}")

    prompts = [user_text(record) for record in records]
    if not all(prompts):
        raise SystemExit("record without a user message")
    if len(set(prompts)) != len(prompts):
        raise SystemExit("duplicate user prompts")

    for record in records:
        record["teacher_model"] = TEACHER
        record["source_type"] = SOURCE
        record["human_approved"] = False
        record["verification_status"] = "unverified"
        record["verification"] = {"status": "not_executed", "checks": []}

    jsonl_records = []
    parquet_records = []
    for record in records:
        jsonl_records.append(record)
        row = dict(record)
        for key in COMPLEX:
            row[key] = json.dumps(row.get(key), ensure_ascii=False)
        parquet_records.append(row)

    (out / "train.jsonl").write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n"
                for record in jsonl_records),
        encoding="utf-8", newline="\n")
    table = pa.Table.from_pylist(parquet_records)
    pq.write_table(table, out / "train.parquet", compression="zstd")

    stats = {
        "schema_version": "trajectory-v1",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(
            timespec="seconds"),
        "total": len(records),
        "unique_ids": len(set(ids)),
        "unique_prompts": len(set(prompts)),
        "by_category": dict(sorted(collections.Counter(
            record["task_category"] for record in records).items())),
        "by_difficulty": dict(sorted(collections.Counter(
            record["difficulty"] for record in records).items())),
        "by_shape": dict(sorted(collections.Counter(
            record["record_shape"] for record in records).items())),
        "by_verification": dict(sorted(collections.Counter(
            record["verification_status"] for record in records).items())),
        "teacher_model": TEACHER,
        "source_type": SOURCE,
        "human_approved": False,
        "verification_status": "unverified",
        "note": ("Format/provenance-gated, simulated-tool corpus. Every record "
                 "is unverified and not executed."),
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=2) + "\n",
                                    encoding="utf-8")

    info = {
        f"qwen35_{args.version}": {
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

    (out / "LICENSE").write_text(
        (pathlib.Path("datasets") / "v2" / "LICENSE").read_text(
            encoding="utf-8"),
        encoding="utf-8", newline="\n")

    checks = [f"{sha256(out / name)}  {name}" for name in
              ("train.jsonl", "train.parquet", "stats.json",
               "dataset_info.json", "LICENSE")]
    (out / "checksums.sha256").write_text(
        "\n".join(checks) + "\n", encoding="utf-8", newline="\n")

    print(json.dumps({
        "version": args.version,
        "records": len(records),
        "out": str(out),
        "by_category": stats["by_category"],
        "by_difficulty": stats["by_difficulty"],
        "by_shape": stats["by_shape"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
