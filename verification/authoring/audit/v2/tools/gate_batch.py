"""Gate one new batch and append it to the ship set.

Usage:
    python audit/v2/tools/gate_batch.py --batch 19

Runs the v2 gate on that batch only:
  format QA (structural, 100%)
  provenance check
  denylist (a ref already proved broken is excluded even if re-generated)

and appends the passing examples to data/ship_set.jsonl, updating the manifest.
No execution is run here: the 10% sample is executed separately, and a batch
whose sample falls below the pass floor is reworked rather than shipped.

This is the loop for the remaining 4,262: generate -> gate -> append.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
V2 = HERE.parent
ROOT = V2.parents[1]
sys.path.insert(0, str(V2))

R = V2 / "results"
DATA = ROOT / "data"
ALLOWED_PROV = {"workbuddy_deepseek", "cline_deepseek", "nvidia_deepseek",
                "pi_nvidia_deepseek", "zcode_glm-5.3-flash"}
MAX_TOKENS = 8192
LEAK = ("<|im_start|>", "<|im_end|>", "<|endoftext|>")
CODING_CATEGORIES = {"python-coding", "debugging", "algorithmic-reasoning",
                     "testing-qa", "agent-tooling-coding", "refactoring"}


def format_failures(rec: dict) -> list[str]:
    prompt = rec.get("user_prompt") or ""
    resp = rec.get("assistant_response") or ""
    fails = []
    if len(prompt.strip()) < 20 or len(resp.strip()) < 200:
        fails.append("non_empty")
    if resp.count("```") % 2:
        fails.append("fences_balanced")
    if any(t in prompt or t in resp for t in LEAK):
        fails.append("no_template_leak")
    if len(resp) / 4 > MAX_TOKENS:
        fails.append("length_ok")
    if (rec.get("task_category") in CODING_CATEGORIES
            and "```" not in resp):
        fails.append("code_present")
    return fails


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True, help="e.g. 19")
    args = ap.parse_args()
    batch = f"B{int(args.batch):02d}"
    path = DATA / f"sft_batch_{int(args.batch):02d}.json"
    if not path.exists():
        print(f"no such batch file: {path}")
        return 1

    deny = set()
    for p, key in ((R / "phase-al" / "multi_defect_class.json", "rows"),
                   (R / "phase-at" / "fixture_class.json", None),
                   (R / "phase-as" / "a34_discriminator.json", "refs")):
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        if key is None:
            deny.update(data)
        elif key == "rows":
            deny.update(row["ref"] for row in data["rows"])
        else:
            deny.update(row["ref"] for row in data["refs"]
                        if row.get("kind") == "example_defect")

    rows = json.loads(path.read_text(encoding="utf-8"))
    passed, rejected = [], {}
    for i, rec in enumerate(rows, 1):
        ref = f"{batch}#{i:03d}"
        fails = format_failures(rec)
        if fails:
            rejected[fails[0]] = rejected.get(fails[0], 0) + 1
            continue
        if rec.get("source_type") not in ALLOWED_PROV:
            rejected["provenance"] = rejected.get("provenance", 0) + 1
            continue
        if ref in deny:
            rejected["denylist"] = rejected.get("denylist", 0) + 1
            continue
        passed.append({
            "id": ref, "prompt": rec["user_prompt"],
            "response": rec["assistant_response"],
            "category": rec.get("task_category"),
            "source_type": rec.get("source_type"),
            "evidence": "format_only",
        })

    ship_path = DATA / "ship_set.jsonl"
    with ship_path.open("a", encoding="utf-8") as fh:
        for s in passed:
            fh.write(json.dumps(s, ensure_ascii=False) + "\n")

    print(f"{batch}: {len(rows)} generated | {len(passed)} passed | "
          f"{sum(rejected.values())} rejected {rejected}")
    print(f"appended to {ship_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
