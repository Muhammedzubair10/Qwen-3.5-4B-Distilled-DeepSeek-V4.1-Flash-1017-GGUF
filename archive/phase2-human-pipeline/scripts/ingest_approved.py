#!/usr/bin/env python3
"""Human-approved teacher-data ingestion (Phase 3).

Converts ONE human-prepared, human-approved WorkBuddy example into a canonical
Phase 2 schema record. Deterministic, offline, stdlib-only.

STRICT RULES ENFORCED HERE:
  - The record is rejected unless the human explicitly set human_approved=true.
    There is NO flag to bypass this (no --force-approve exists).
  - Teacher content is copied VERBATIM into messages. Nothing is rewritten,
    summarized, "improved", or executed.
  - No LLM calls, no network, no code execution, no scraping. Ever.
  - Duplicate ID or exact-duplicate record -> REJECT (nothing overwritten).
  - Near-duplicate normalized prompt -> prominent WARNING; the record stays in
    the normal review/validation workflow (never silently discarded).

Usage:
  python scripts/ingest_approved.py <input.json> [--out dataset/approved] [--dry-run]

Input format (see dataset/templates/ingest_template.json):
  {
    "user_prompt": "...",            # required, verbatim
    "assistant_response": "...",     # required, verbatim teacher answer
    "system_instruction": "...",     # optional
    "teacher_model": "...",          # required, e.g. deepseek-v4.1-flash
    "source_type": "workbuddy_session" | "manual",  # required
    "source_ref": "...",             # optional provenance pointer
    "task_category": "<12 enum>",    # required
    "difficulty": "<4 enum>",        # required
    "tags": ["...", ...],            # optional (default [])
    "human_approved": true,          # required, must be boolean true
    "verification_status": "<4 enum>",  # required
    "id": "...",                     # optional (auto-generated if omitted)
    "created_at": "<ISO 8601>"       # optional (defaults to ingestion time, UTC)
  }
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dataset_lib import (  # noqa: E402
    DEFAULT_SCAN_PATHS,
    ID_RE,
    ISO8601_RE,
    canonical_json,
    check_record,
    load_all,
    load_schema,
    prompt_key,
    record_hash,
    record_id,
    schema_enums,
    user_texts,
    out_utf8,
)

CATEGORY_PREFIX = {
    "python-coding": "pycode",
    "debugging": "debug",
    "code-explanation": "explain",
    "algorithmic-reasoning": "algo",
    "software-engineering": "seng",
    "repo-reasoning": "repo",
    "architecture-design": "arch",
    "testing-qa": "test",
    "security-reasoning": "sec",
    "agent-tooling-coding": "agent",
    "refactoring": "refactor",
    "error-diagnosis": "diag",
}

REQUIRED_INPUT_FIELDS = [
    "user_prompt",
    "assistant_response",
    "teacher_model",
    "source_type",
    "task_category",
    "difficulty",
    "human_approved",
    "verification_status",
]

OPTIONAL_INPUT_FIELDS = [
    "system_instruction",
    "source_ref",
    "tags",
    "id",
    "created_at",
]


class Rejection(Exception):
    pass


def reject(reason):
    raise Rejection(reason)


def generate_id(ingest, enums, created_at):
    cat = ingest["task_category"]
    prefix = CATEGORY_PREFIX.get(cat, "rec")
    date_part = created_at[:10].replace("-", "")
    payload = canonical_json({k: ingest.get(k) for k in sorted(ingest)})
    h8 = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{date_part}-{h8}"


def check_duplicates_everywhere(record, out_dir):
    """Reject duplicate ID / exact record; warn on near-duplicate prompt."""
    scan_paths = list(DEFAULT_SCAN_PATHS) + [str(out_dir)]
    existing, _load_errors = load_all(scan_paths)
    locations = {}
    for item in existing:
        locations.setdefault(record_id(item["record"]), []).append(
            f"{item['file']}:{item['lineno']}"
        )
    rid = record["id"]
    if rid in locations:
        reject(
            f"duplicate id {rid!r} already exists at: {', '.join(locations[rid])}. "
            f"Nothing was written. Pick a different id or remove the old record deliberately."
        )
    h = record_hash(record)
    for item in existing:
        if record_hash(item["record"]) == h:
            reject(
                f"exact duplicate of existing record {item['file']}:{item['lineno']}. "
                f"Nothing was written."
            )
    k = prompt_key(record)
    for item in existing:
        if prompt_key(item["record"]) == k:
            print(
                f"[WARNING] near-duplicate: an existing record has the same normalized "
                f"prompt ({item['file']}:{item['lineno']}). The record will be ingested and "
                f"remains subject to the review/validation workflow "
                f"(scripts/check_duplicates.py reports it; nothing is deleted automatically).",
                file=sys.stderr,
            )
            break


def main():
    out_utf8()
    ap = argparse.ArgumentParser(
        description="Ingest ONE human-approved WorkBuddy example into the canonical schema"
    )
    ap.add_argument("input", help="human-prepared JSON file (see dataset/templates/ingest_template.json)")
    ap.add_argument("--out", default="dataset/approved", help="output dir (one <id>.jsonl per record)")
    ap.add_argument("--dry-run", action="store_true", help="validate and build the record without writing")
    args = ap.parse_args()

    in_path = Path(args.input)
    if not in_path.exists():
        print(f"REJECTED: input file not found: {in_path}")
        sys.exit(2)

    # ---- parse input (deterministic, offline) ------------------------------
    try:
        raw_text = in_path.read_text(encoding="utf-8")
        ingest = json.loads(raw_text)
    except UnicodeDecodeError as e:
        print(f"REJECTED: input file is not valid UTF-8: {e}")
        sys.exit(2)
    except json.JSONDecodeError as e:
        print(f"REJECTED: malformed JSON in {in_path}: {e}")
        sys.exit(2)

    try:
        if not isinstance(ingest, dict):
            reject("input must be a single JSON object")

        # ---- structure: required + unknown fields ---------------------------
        missing = [f for f in REQUIRED_INPUT_FIELDS if f not in ingest]
        if missing:
            reject(f"missing required field(s): {', '.join(missing)}")
        unknown = sorted(set(ingest) - set(REQUIRED_INPUT_FIELDS) - set(OPTIONAL_INPUT_FIELDS))
        if unknown:
            reject(f"unknown field(s): {', '.join(unknown)} (see dataset/templates/ingest_template.json)")

        # ---- HUMAN APPROVAL GATE (no bypass flag exists) --------------------
        approved_flag = ingest["human_approved"]
        if approved_flag is not True:
            reject(
                "HUMAN APPROVAL GATE: this record cannot be ingested. "
                f"human_approved must be the boolean true (got {approved_flag!r}). "
                "Teacher-generated does NOT mean trusted: only a record the human "
                "explicitly approved may enter dataset/approved/."
            )

        # ---- enums from the schema file (single source of truth) ------------
        schema = load_schema()
        enums = schema_enums(schema)
        for field in ("task_category", "difficulty", "verification_status", "source_type"):
            allowed = enums[field]
            if allowed and ingest[field] not in allowed:
                reject(f"{field} {ingest[field]!r} is not an allowed value {allowed}")

        # ---- content types / non-emptiness ---------------------------------
        for field in ("user_prompt", "assistant_response", "teacher_model"):
            if not isinstance(ingest[field], str) or not ingest[field].strip():
                reject(f"{field} must be a non-empty string")
        for field in ("system_instruction", "source_ref"):
            if field in ingest and (not isinstance(ingest[field], str)):
                reject(f"{field} must be a string when present")
        if "tags" in ingest:
            if not isinstance(ingest["tags"], list) or not all(
                isinstance(t, str) and t.strip() for t in ingest["tags"]
            ):
                reject("tags must be a list of non-empty strings")

        # ---- created_at (optional) ------------------------------------------
        if "created_at" in ingest:
            if not isinstance(ingest["created_at"], str) or not ISO8601_RE.match(ingest["created_at"]):
                reject(f"created_at must be ISO 8601 like 2026-09-21T10:00:00Z, got {ingest['created_at']!r}")
            created_at = ingest["created_at"]
        else:
            # Ingestion time (UTC) as the record creation timestamp; the human
            # can supply their own created_at to record the actual approval time.
            created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # ---- id: provided or deterministic ----------------------------------
        if "id" in ingest:
            rid = ingest["id"]
            if not isinstance(rid, str) or not ID_RE.match(rid):
                reject(f"id must match {ID_RE.pattern!r}, got {rid!r}")
        else:
            rid = generate_id(ingest, enums, created_at)

        # ---- build canonical record (content copied VERBATIM) ---------------
        messages = []
        if "system_instruction" in ingest:
            messages.append({"role": "system", "content": ingest["system_instruction"]})
        # VERBATIM: no strip, no rewrite, no summary, no fix.
        messages.append({"role": "user", "content": ingest["user_prompt"]})
        messages.append({"role": "assistant", "content": ingest["assistant_response"]})

        source = {"type": ingest["source_type"]}
        if "source_ref" in ingest:
            source["ref"] = ingest["source_ref"]

        record = {
            "id": rid,
            "schema_version": enums["schema_version"],
            "task_category": ingest["task_category"],
            "difficulty": ingest["difficulty"],
            "messages": messages,
            "teacher_model": ingest["teacher_model"],
            "approval_status": "approved",
            "human_approved": True,
            "verification_status": ingest["verification_status"],
            "source": source,
            "tags": list(ingest.get("tags", [])),
            "created_at": created_at,
        }

        # ---- canonical Phase 2 validation BEFORE writing ---------------------
        errs, warns = check_record(record, enums, file=str(in_path), lineno=0)
        if errs:
            reject("record failed canonical schema validation:\n    " + "\n    ".join(errs))
        for w in warns:
            print(w, file=sys.stderr)

        # ---- duplicate safety (id / exact / near) ---------------------------
        out_dir = Path(args.out)
        check_duplicates_everywhere(record, out_dir)

        target = out_dir / f"{rid}.jsonl"
        if target.exists():
            reject(f"output file already exists: {target}. Nothing was written.")

        # ---- write (or dry-run) ---------------------------------------------
        if args.dry_run:
            print("DRY RUN — record built and validated, nothing written:")
        else:
            out_dir.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="\n") as f:
                f.write(canonical_json(record) + "\n")
            print(f"INGESTED: {target}")

        print(f"  id                 : {rid}")
        print(f"  task_category      : {record['task_category']}")
        print(f"  difficulty         : {record['difficulty']}")
        print(f"  verification_status: {record['verification_status']}")
        print(f"  teacher_model      : {record['teacher_model']}")
        print(f"  source             : {record['source']}")
        print(f"  messages           : {len(record['messages'])} (content copied verbatim)")
        print()
        print("Next steps (human-controlled):")
        print("  python scripts/validate_dataset.py")
        print("  python scripts/dataset_stats.py")
        sys.exit(0)
    except Rejection as e:
        print(f"REJECTED: {e}")
        print("Nothing was written.")
        sys.exit(1)


if __name__ == "__main__":
    main()
