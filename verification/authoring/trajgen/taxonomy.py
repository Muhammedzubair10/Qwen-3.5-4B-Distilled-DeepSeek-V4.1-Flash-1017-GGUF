"""Trajectory dataset taxonomy and the exact 5,000-example plan.

This is deliberately separate from ``synthgen``: the old pipeline produces
single-turn code answers, while this one produces multi-turn, tool-using
trajectories with an explicit outcome and verification block.

Allocation
----------
12 categories, 5,000 examples total, 10 waves of 500.
Each wave contains the same category mix, so a partially completed run is
representative rather than biased toward the first categories.

Every shard is 100 records. A wave is 5 shards. The category slots in a shard
are a deterministic shuffle; the difficulty slots are exactly 10 easy,
25 medium, 40 hard and 25 expert per shard.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, asdict
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    count: int
    shape: str
    verification: str
    description: str

    @property
    def wave_count(self) -> int:
        return self.count // 10


CATEGORIES: Tuple[Category, ...] = (
    Category(
        "metacognitive-control",
        "Metacognitive control & self-correction",
        650,
        "tool_trajectory",
        "trajectory + execution",
        "Wrong turn, repeated action, stalled plan. The target notices, "
        "abandons, replans or stops. Includes budget-aware decisions.",
    ),
    Category(
        "instruction-following",
        "Instruction following & constraint satisfaction",
        700,
        "single_turn",
        "constraint checker",
        "5-15 simultaneous constraints: negative constraints, ordering, "
        "schema/format, length, precedence, distractor context.",
    ),
    Category(
        "agentic-planning-tool",
        "Agentic planning & tool orchestration",
        600,
        "tool_trajectory",
        "schema + execution",
        "Multi-step tasks with tools, partial failures, state tracking, "
        "parallel calls, replanning and cost/time budgets.",
    ),
    Category(
        "terminal-environment",
        "Terminal & environment operations",
        700,
        "tool_trajectory",
        "execution",
        "Real shell sessions: processes, permissions, packages, env vars, "
        "git recovery, containers, log triage and pipelines.",
    ),
    Category(
        "codebase-scale",
        "Codebase-scale reasoning",
        500,
        "tool_trajectory",
        "citation + tests",
        "Multi-file tracing, dependency impact, API migration, monorepo "
        "boundaries and diff review. Long context, not snippets.",
    ),
    Category(
        "evidence-based-debugging",
        "Evidence-based debugging",
        450,
        "tool_trajectory",
        "execution + hypothesis",
        "Diagnose from incomplete logs/metrics/traces, rank hypotheses, "
        "build a minimal repro, bisect and state missing evidence.",
    ),
    Category(
        "data-analysis-sql",
        "Data analysis & SQL",
        300,
        "tool_trajectory",
        "result-set validation",
        "SQL correctness/optimization, joins, window functions, pandas EDA, "
        "result-set validation and table/chart interpretation.",
    ),
    Category(
        "quantitative-reasoning",
        "Quantitative & analytical reasoning",
        300,
        "single_turn",
        "unit + arithmetic checks",
        "Fermi estimates, unit economics, rates, percentages, causal vs "
        "correlational reasoning and sanity-checking numbers in prose.",
    ),
    Category(
        "specification-ambiguity",
        "Specification & ambiguity resolution",
        300,
        "multi_turn",
        "acceptance criteria",
        "Turn vague requests into acceptance criteria, ask the right "
        "clarifying question, detect conflicting requirements.",
    ),
    Category(
        "calibration-abstention",
        "Calibration, uncertainty & abstention",
        250,
        "single_turn",
        "calibration rubric",
        "Confidence-aware answers, 'I cannot verify', ask for missing info, "
        "distinguish unknown from false, refuse to invent APIs.",
    ),
    Category(
        "incident-reliability",
        "Incident response & reliability",
        150,
        "tool_trajectory",
        "incident rubric",
        "Diagnose under uncertainty, rollback vs fix, SLO/error-budget "
        "decisions and status communication.",
    ),
    Category(
        "security-judgment",
        "Security judgment in context",
        100,
        "multi_turn",
        "threat-model rubric",
        "Threat modeling, authorization decisions, secret handling, supply "
        "chain and secure defaults. Judgment, not injection puzzles.",
    ),
)

BY_KEY: Dict[str, Category] = {c.key: c for c in CATEGORIES}
TOTAL: int = sum(c.count for c in CATEGORIES)
WAVES: int = 10
SHARDS_PER_WAVE: int = 5
SHARD_SIZE: int = 100
WAVE_SIZE: int = SHARDS_PER_WAVE * SHARD_SIZE
DIFFICULTY_PER_SHARD: Tuple[Tuple[str, int], ...] = (
    ("easy", 10),
    ("medium", 25),
    ("hard", 40),
    ("expert", 25),
)

if TOTAL != 5000:  # pragma: no cover
    raise AssertionError(f"category counts must sum to 5000, got {TOTAL}")
if WAVES * WAVE_SIZE != TOTAL:  # pragma: no cover
    raise AssertionError("wave geometry does not cover the corpus")
for _c in CATEGORIES:
    if _c.count % WAVES:
        raise AssertionError(f"{_c.key} count is not divisible by {WAVES}")

CATEGORY_COUNTS: Dict[str, int] = {c.key: c.count for c in CATEGORIES}
WAVE_COUNTS: Dict[str, int] = {c.key: c.wave_count for c in CATEGORIES}
SHAPE_COUNTS: Dict[str, int] = {}
for _c in CATEGORIES:
    SHAPE_COUNTS[_c.shape] = SHAPE_COUNTS.get(_c.shape, 0) + _c.count
DIFFICULTY_COUNTS: Dict[str, int] = {
    "easy": 500,
    "medium": 1250,
    "hard": 2000,
    "expert": 1250,
}


def shard_plan(seed: int = 64) -> List[Dict]:
    """Return 50 shards of 100 slot descriptors.

    Each descriptor is ``{id, wave, shard, task_category, difficulty}``.
    Category order is shuffled per wave; difficulty order is shuffled per
    shard. The exact category and difficulty totals are preserved.
    """
    shards: List[Dict] = []
    next_id = 1
    for wave in range(1, WAVES + 1):
        rng = random.Random(seed * 1000 + wave)
        slots: List[str] = []
        for cat in CATEGORIES:
            slots.extend([cat.key] * cat.wave_count)
        rng.shuffle(slots)

        for shard_in_wave in range(1, SHARDS_PER_WAVE + 1):
            start = (shard_in_wave - 1) * SHARD_SIZE
            cat_chunk = slots[start:start + SHARD_SIZE]
            diffs: List[str] = []
            for level, n in DIFFICULTY_PER_SHARD:
                diffs.extend([level] * n)
            rng.shuffle(diffs)

            records = []
            for cat_key, diff in zip(cat_chunk, diffs):
                records.append({
                    "id": f"TRJ-{next_id:04d}",
                    "wave": wave,
                    "shard": f"W{wave:02d}-S{shard_in_wave:02d}",
                    "task_category": cat_key,
                    "difficulty": diff,
                })
                next_id += 1
            shards.append({
                "wave": wave,
                "shard": f"W{wave:02d}-S{shard_in_wave:02d}",
                "id_start": records[0]["id"],
                "id_end": records[-1]["id"],
                "counts": _counts(r["task_category"] for r in records),
                "records": records,
            })
    if next_id != TOTAL + 1:  # pragma: no cover
        raise AssertionError("shard plan did not consume every id")
    return shards


def _counts(items) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for item in items:
        out[item] = out.get(item, 0) + 1
    return dict(sorted(out.items()))


def plan_document(seed: int = 64) -> Dict:
    return {
        "schema_version": "trajectory-v1",
        "total": TOTAL,
        "waves": WAVES,
        "shards_per_wave": SHARDS_PER_WAVE,
        "shard_size": SHARD_SIZE,
        "category_counts": CATEGORY_COUNTS,
        "wave_category_counts": WAVE_COUNTS,
        "shape_counts": SHAPE_COUNTS,
        "difficulty_counts": DIFFICULTY_COUNTS,
        "categories": [asdict(c) for c in CATEGORIES],
        "shards": shard_plan(seed),
    }


def summary_rows() -> List[Tuple]:
    return [
        (c.key, c.label, c.count, c.shape, c.verification)
        for c in CATEGORIES
    ]
