"""Build the v1 release from the private authoring corpus.

The public release contains only the 5,800 records that passed the legacy gate.
It does not contain the 546 rejected source records. Source batch files are kept
private, so this script requires --source pointing at the authoring workspace.

    python scripts/release_build_v1.py --source "C:/path/to/authoring/repo"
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


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True,
                    help="authoring workspace containing data/ship_set.jsonl "
                         "and data/sft_batch_*.json")
    ap.add_argument("--out", default="datasets/v1")
    args = ap.parse_args()

    source = pathlib.Path(args.source).resolve()
    out = pathlib.Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    ship = [json.loads(line) for line in
            (source / "data/ship_set.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()]
    batches = {}
    for path in sorted((source / "data").glob("sft_batch_*.json")):
        number = int(path.stem.split("_")[-1])
        batches[number] = json.loads(path.read_text(encoding="utf-8"))

    records = []
    for row in ship:
        batch_id, index = row["id"].split("#")
        number = int(batch_id[1:])
        index = int(index)
        rec = batches[number][index - 1]
        if rec["user_prompt"] != row["prompt"]:
            raise SystemExit(f"prompt mismatch at {row['id']}")
        if rec["assistant_response"] != row["response"]:
            raise SystemExit(f"response mismatch at {row['id']}")
        records.append({
            "id": row["id"],
            "schema_version": "corpus-v1",
            "user_prompt": rec["user_prompt"],
            "assistant_response": rec["assistant_response"],
            "teacher_model": rec["teacher_model"],
            "source_type": rec["source_type"],
            "task_category": rec["task_category"],
            "difficulty": rec["difficulty"],
            "human_approved": rec["human_approved"],
            "verification_status": rec["verification_status"],
            "tags": rec["tags"],
            "gate_evidence": row["evidence"],
            "source_batch": batch_id,
        })

    if len(records) != 5800:
        raise SystemExit(f"expected 5800 records, got {len(records)}")
    if len({r["id"] for r in records}) != len(records):
        raise SystemExit("duplicate ids")
    if len({r["user_prompt"] for r in records}) != len(records):
        raise SystemExit("duplicate prompts")

    train = out / "train.jsonl"
    with train.open("w", encoding="utf-8", newline="\n") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    parquet_records = []
    for rec in records:
        row = dict(rec)
        row["messages"] = [
            {"role": "user", "content": rec["user_prompt"]},
            {"role": "assistant", "content": rec["assistant_response"]},
        ]
        parquet_records.append(row)

    schema = pa.schema([
        ("id", pa.string()),
        ("schema_version", pa.string()),
        ("user_prompt", pa.string()),
        ("assistant_response", pa.string()),
        ("teacher_model", pa.string()),
        ("source_type", pa.string()),
        ("task_category", pa.string()),
        ("difficulty", pa.string()),
        ("human_approved", pa.bool_()),
        ("verification_status", pa.string()),
        ("tags", pa.list_(pa.string())),
        ("gate_evidence", pa.string()),
        ("source_batch", pa.string()),
        ("messages", pa.list_(pa.struct([
            ("role", pa.string()), ("content", pa.string())]))),
    ])
    table = pa.Table.from_pylist(parquet_records, schema=schema)
    parquet = out / "train.parquet"
    pq.write_table(table, parquet, compression="zstd")

    lengths = [len(r["assistant_response"]) for r in records]
    stats = {
        "schema_version": "corpus-v1",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(
            timespec="seconds"),
        "total": len(records),
        "unique_ids": len({r["id"] for r in records}),
        "unique_prompts": len({r["user_prompt"] for r in records}),
        "by_category": dict(sorted(collections.Counter(
            r["task_category"] for r in records).items())),
        "by_difficulty": dict(sorted(collections.Counter(
            r["difficulty"] for r in records).items())),
        "by_evidence": dict(sorted(collections.Counter(
            r["gate_evidence"] for r in records).items())),
        "response_chars_total": sum(lengths),
        "response_chars_avg": round(sum(lengths) / len(lengths), 1),
        "response_chars_min": min(lengths),
        "response_chars_max": max(lengths),
        "teacher_model": "DeepSeek-V4.1-Flash",
        "source_type": "workbuddy_deepseek",
        "human_approved": False,
        "verification_status": "unverified",
        "note": ("Format/provenance-gated corpus. Not human-approved; "
                 "verification_status is unverified for every record."),
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=2) + "\n",
                                    encoding="utf-8")

    dataset_info = {
        "qwen35_v1": {
            "file_name": "train.jsonl",
            "formatting": "alpaca",
            "columns": {
                "prompt": "user_prompt",
                "response": "assistant_response",
            },
        }
    }
    (out / "dataset_info.json").write_text(
        json.dumps(dataset_info, indent=2) + "\n", encoding="utf-8")

    checks = []
    for name in ("train.jsonl", "train.parquet", "stats.json",
                 "dataset_info.json"):
        checks.append(f"{sha256(out / name)}  {name}")
    (out / "checksums.sha256").write_text("\n".join(checks) + "\n",
                                          encoding="utf-8", newline="\n")

    print(json.dumps({
        "out": str(out),
        "train_jsonl_bytes": train.stat().st_size,
        "train_parquet_bytes": parquet.stat().st_size,
        "records": len(records),
        "categories": len(stats["by_category"]),
        "difficulties": stats["by_difficulty"],
        "evidence": stats["by_evidence"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
