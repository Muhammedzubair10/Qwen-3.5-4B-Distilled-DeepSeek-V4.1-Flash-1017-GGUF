"""Validate the released v1, v2, v3 and v4 datasets without a GPU.

    python scripts/validate_release.py
    python scripts/validate_release.py --root .

Checks counts, IDs, required fields, teacher name, verification status,
checksums and parquet row counts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

import pyarrow.parquet as pq

TEACHER = "DeepSeek-V4.1-Flash-1017"
SOURCE = "Tokenrouter"
V1_FIELDS = {
    "id", "schema_version", "user_prompt", "assistant_response", "teacher_model",
    "source_type", "task_category", "difficulty", "human_approved",
    "verification_status", "tags", "gate_evidence", "source_batch",
}
V2_FIELDS = {
    "id", "schema_version", "record_type", "task_category", "difficulty",
    "record_shape", "source_type", "teacher_model", "human_approved",
    "verification_status", "tags", "environment", "tools", "messages",
    "outcome", "verification",
}


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_checksums(version_dir: pathlib.Path, errors: list[str]) -> None:
    path = version_dir / "checksums.sha256"
    if not path.exists():
        errors.append(f"{version_dir.name}: missing checksums.sha256")
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, name = line.split("  ", 1)
        target = version_dir / name
        if not target.exists():
            errors.append(f"{version_dir.name}: missing {name}")
        elif sha256(target) != digest:
            errors.append(f"{version_dir.name}: checksum mismatch {name}")


def validate(root: pathlib.Path, version: str, fields: set[str],
             prompt_field) -> list[str]:
    errors: list[str] = []
    d = root / "datasets" / version
    stats = json.loads((d / "stats.json").read_text(encoding="utf-8"))
    expected = stats["total"]
    rows = [json.loads(line) for line in
            (d / "train.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()]
    if len(rows) != expected:
        errors.append(f"{version}: {len(rows)} records, stats says {expected}")
    ids = [r.get("id") for r in rows]
    if len(set(ids)) != len(ids):
        errors.append(f"{version}: duplicate ids")
    prompts = []
    for r in rows:
        missing = fields - set(r)
        if missing:
            errors.append(f"{version}: {r.get('id')} missing {sorted(missing)}")
            continue
        if r.get("teacher_model") != TEACHER:
            errors.append(f"{version}: {r.get('id')} teacher_model "
                          f"{r.get('teacher_model')!r}")
        if r.get("source_type") != SOURCE:
            errors.append(f"{version}: {r.get('id')} source_type "
                          f"{r.get('source_type')!r}")
        if r.get("human_approved") is not False:
            errors.append(f"{version}: {r.get('id')} human_approved true")
        if r.get("verification_status") != "unverified":
            errors.append(f"{version}: {r.get('id')} verification_status "
                          f"{r.get('verification_status')!r}")
        if version in ("v2", "v3", "v4"):
            v = r.get("verification") or {}
            if v.get("status") != "not_executed" or v.get("checks"):
                errors.append(f"{version}: {r.get('id')} verification not clean")
        if callable(prompt_field):
            prompts.append(prompt_field(r))
        elif prompt_field:
            prompts.append(r[prompt_field])
    if prompts and len(set(prompts)) != len(prompts):
        errors.append(f"{version}: duplicate prompts")
    try:
        rows_parquet = pq.read_table(d / "train.parquet").num_rows
        if rows_parquet != expected:
            errors.append(f"{version}: parquet {rows_parquet}, expected {expected}")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"{version}: parquet read failed: {exc}")
    check_checksums(d, errors)
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    args = ap.parse_args()
    root = pathlib.Path(args.root).resolve()
    errors = []
    def first_user(record: dict) -> str:
        for message in record.get("messages", []):
            if message.get("role") == "user":
                return message.get("content") or ""
        return ""

    errors += validate(root, "v1", V1_FIELDS, "user_prompt")
    errors += validate(root, "v2", V2_FIELDS, None)
    errors += validate(root, "v3", V2_FIELDS, first_user)
    errors += validate(root, "v4", V2_FIELDS, first_user)
    if errors:
        print("FAIL")
        for e in errors[:40]:
            print(" -", e)
        if len(errors) > 40:
            print(f" ... and {len(errors) - 40} more")
        return 1
    for version in ("v1", "v2", "v3", "v4"):
        stats = json.loads((root / "datasets" / version / "stats.json").read_text(
            encoding="utf-8"))
        print(f"{version}: PASS ({stats['total']} records, teacher {TEACHER})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
