"""Command line for the trajectory corpus.

    python -m trajgen.cli plan --write
    python -m trajgen.cli validate data/trajectory_batches/pilot01.jsonl
    python -m trajgen.cli stats data/trajectory_batches/*.jsonl
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from collections import Counter
from pathlib import Path

from .schema import validate_file, iter_records, validate_record
from .gate import _quality_warnings
from .taxonomy import (
    CATEGORIES, CATEGORY_COUNTS, DIFFICULTY_COUNTS, SHAPE_COUNTS,
    TOTAL, plan_document, summary_rows,
)


def _table(rows, headers) -> None:
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  ".join(str(h).ljust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(str(cell).ljust(w) for cell, w in zip(row, widths)))


def cmd_plan(args) -> int:
    print(f"\nTrajectory plan: {TOTAL:,} examples / 10 waves / 50 shards of 100\n")
    rows = [(c.key, c.label, f"{c.count:,}", c.shape, c.verification) for c in CATEGORIES]
    _table(rows, ("category", "label", "count", "shape", "verification"))
    print(f"\n  total: {TOTAL:,}")
    print(f"  shapes: {SHAPE_COUNTS}")
    print(f"  difficulty: {DIFFICULTY_COUNTS}")
    if args.write:
        doc = plan_document(args.seed)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  wrote {out} ({out.stat().st_size:,} bytes)")
    return 0


def cmd_validate(args) -> int:
    paths = _expand(args.paths)
    if not paths:
        print("no files matched", file=sys.stderr)
        return 2
    total = 0
    all_errors = []
    for path in paths:
        count, errors = validate_file(path)
        total += count
        all_errors.extend(errors)
        print(f"{path}: {count} records, {len(errors)} errors")
        for err in errors[:args.max_errors]:
            print(f"  {err}")
        if len(errors) > args.max_errors:
            print(f"  ... {len(errors) - args.max_errors} more")
    print(f"\ntotal: {total} records, {len(all_errors)} errors")
    return 1 if all_errors else 0


def cmd_stats(args) -> int:
    paths = _expand(args.paths)
    if not paths:
        print("no files matched", file=sys.stderr)
        return 2
    rows = list(iter_records(paths))
    cats = Counter(r.get("task_category", "?") for r in rows)
    diffs = Counter(r.get("difficulty", "?") for r in rows)
    shapes = Counter(r.get("record_shape", "?") for r in rows)
    terms = Counter((r.get("outcome") or {}).get("termination_reason", "?") for r in rows)
    print(f"records: {len(rows):,}")
    print("\ncategory:")
    for key, count in cats.most_common():
        print(f"  {key:<28} {count:5d}  {count/max(1,len(rows)):6.1%}")
    print("\ndifficulty:", dict(diffs))
    print("shapes:", dict(shapes))
    print("termination:", dict(terms))
    calls = sum((r.get("outcome") or {}).get("tool_calls", 0) for r in rows)
    steps = sum((r.get("outcome") or {}).get("steps", 0) for r in rows)
    print(f"tool calls: {calls:,}; assistant steps: {steps:,}")
    return 0


def cmd_quality(args) -> int:
    paths = _expand(args.paths)
    if not paths:
        print("no files matched", file=sys.stderr)
        return 2
    rows = list(iter_records(paths))
    warnings = _quality_warnings(rows)
    print(json.dumps(warnings, indent=2, ensure_ascii=False))
    return 1 if warnings["unverified_execution_claims"] else 0


def cmd_smoke(args) -> int:
    """Validate an inline record to check the schema installation."""
    sample = {
        "id": "TRJ-0001", "schema_version": "trajectory-v1", "record_type": "trajectory",
        "task_category": "terminal-environment", "difficulty": "hard",
        "record_shape": "multi_turn", "source_type": "smoke",
        "teacher_model": "smoke", "human_approved": False,
        "verification_status": "unverified", "tags": ["smoke"],
        "environment": {"image": "python:3.12-slim", "workdir": "/workspace", "network": "disabled", "seed": 64},
        "tools": [{"type": "function", "function": {"name": "terminal", "description": "run", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"], "additionalProperties": False}}}],
        "messages": [
            {"role": "system", "content": "You are a coding agent."},
            {"role": "user", "content": "Run the tests."},
            {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "terminal", "arguments": {"command": "pytest -q"}}}]},
            {"role": "tool", "tool_call_id": "c1", "name": "terminal", "content": "1 passed", "meta": {"exit_code": 0, "truncated": False, "trust": "untrusted"}},
            {"role": "assistant", "content": "All tests pass."},
        ],
        "outcome": {"status": "success", "termination_reason": "done", "steps": 2, "tool_calls": 1, "final_answer": "All tests pass."},
        "verification": {"status": "not_executed", "checks": []},
    }
    errors = validate_record(sample)
    print("smoke:", "ok" if not errors else "FAILED")
    for err in errors:
        print(" ", err)
    return 1 if errors else 0


def _expand(patterns) -> list[str]:
    out = []
    for pattern in patterns:
        matched = glob.glob(pattern)
        out.extend(matched if matched else [pattern])
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="trajgen")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("plan", help="print or write the 5,000-example allocation")
    p.add_argument("--write", action="store_true")
    p.add_argument("--out", default="trajgen/plan.json")
    p.add_argument("--seed", type=int, default=64)
    p.set_defaults(func=cmd_plan)

    v = sub.add_parser("validate", help="validate trajectory JSONL files")
    v.add_argument("paths", nargs="+")
    v.add_argument("--max-errors", type=int, default=10)
    v.set_defaults(func=cmd_validate)

    s = sub.add_parser("stats", help="summarize trajectory JSONL files")
    s.add_argument("paths", nargs="+")
    s.set_defaults(func=cmd_stats)

    q = sub.add_parser("quality", help="flag execution claims in unverified records")
    q.add_argument("paths", nargs="+")
    q.set_defaults(func=cmd_quality)

    m = sub.add_parser("smoke", help="validate an inline record")
    m.set_defaults(func=cmd_smoke)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
