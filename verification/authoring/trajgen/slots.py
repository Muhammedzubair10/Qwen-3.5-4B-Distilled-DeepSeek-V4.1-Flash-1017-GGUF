"""Generate a per-shard SLOTS.md from trajgen/plan.json.

Keeping the slot list in a file rather than pasting ten category/difficulty
lists into every dispatch is less error-prone and makes a shard auditable
before authoring starts.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List

STRICT = """# {shard} slots — {id_start}..{id_end}

Strict authoring rules:

- `verification_status: unverified`, `verification.status: not_executed`, empty checks.
- No `tests passed`, `N passed`, `exit=0`, `green`, `verified`, `confirmed` anywhere in content.
- Every tool result has `meta.simulated: true` and `meta.trust: untrusted`.
- If a command would execute tests, show `NOT EXECUTED` or do not run it; the final answer says execution was not performed.
- `record_shape`: tool_trajectory for terminal/agentic/codebase/evidence/data/incident/metacognitive (>=2 calls; metacognitive >=2 assistant steps and end replanned/stopped/done/budget_exhausted); multi_turn for specification/security; single_turn for instruction/quantitative/calibration.
- `outcome.steps` = assistant messages; `outcome.tool_calls` = calls; `final_answer` = last assistant content.
- No secrets, real URLs, or copied pilot prompts.
- Run `$PY -m trajgen.cli validate <file>` and `$PY -m trajgen.cli quality <file>`; both must be 0.

## Parts
"""


def build(plan_path: str | Path, shard_name: str) -> str:
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    shard = next((s for s in plan["shards"] if s["shard"] == shard_name), None)
    if shard is None:
        raise SystemExit(f"unknown shard {shard_name!r}")
    lines = [STRICT.format(shard=shard["shard"], id_start=shard["id_start"], id_end=shard["id_end"])]
    records = shard["records"]
    for i in range(0, len(records), 10):
        chunk = records[i:i + 10]
        lines.append(f"### part{i // 10 + 1:02d}.jsonl\n")
        for r in chunk:
            lines.append(f"- `{r['id']}` — `{r['task_category']}` / `{r['difficulty']}`")
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="trajgen.slots")
    p.add_argument("--shard", required=True)
    p.add_argument("--plan", default="trajgen/plan.json")
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)
    text = build(args.plan, args.shard)
    out = Path(args.out) if args.out else Path("data/trajectory_parts") / args.shard.lower().replace("-", "/") / "SLOTS.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
