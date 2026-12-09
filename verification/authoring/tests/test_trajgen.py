"""Tests for the trajectory schema and gate.

Run:
    python -m unittest tests.test_trajgen -v
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import unittest

from trajgen.schema import validate_record
from trajgen.gate import gate


ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "tests" / "fixtures" / "pilot01.jsonl"


def load_first():
    with PILOT.open(encoding="utf-8") as fh:
        return json.loads(next(line for line in fh if line.strip()))


class TestTrajectorySchema(unittest.TestCase):
    def setUp(self):
        self.rec = load_first()

    def test_pilot_record_is_valid(self):
        self.assertEqual(validate_record(self.rec), [])

    def test_orphan_tool_result_is_rejected(self):
        rec = copy.deepcopy(self.rec)
        rec["messages"].insert(3, {
            "role": "tool", "tool_call_id": "nope", "name": "terminal",
            "content": "x", "meta": {"exit_code": 0},
        })
        errors = validate_record(rec)
        self.assertTrue(any("no pending call" in e for e in errors), errors)

    def test_unanswered_tool_call_is_rejected(self):
        rec = copy.deepcopy(self.rec)
        rec["messages"] = [m for m in rec["messages"] if m.get("role") != "tool"]
        errors = validate_record(rec)
        self.assertTrue(any("unanswered tool calls" in e for e in errors), errors)

    def test_bad_tool_argument_is_rejected(self):
        rec = copy.deepcopy(self.rec)
        for msg in rec["messages"]:
            for call in msg.get("tool_calls") or []:
                call["function"]["arguments"] = {}
        errors = validate_record(rec)
        self.assertTrue(any("missing required argument" in e for e in errors), errors)

    def test_outcome_step_count_is_checked(self):
        rec = copy.deepcopy(self.rec)
        rec["outcome"]["steps"] += 1
        errors = validate_record(rec)
        self.assertTrue(any("must equal assistant messages" in e for e in errors), errors)

    def test_instruction_constraints_are_required(self):
        rec = copy.deepcopy(self.rec)
        rec["task_category"] = "instruction-following"
        rec["record_shape"] = "single_turn"
        rec["constraints"] = ["one", "two"]
        errors = validate_record(rec)
        self.assertTrue(any("at least 3 constraints" in e for e in errors), errors)

    def test_executed_verification_needs_checks(self):
        rec = copy.deepcopy(self.rec)
        rec["verification"] = {"status": "executed", "checks": []}
        rec["verification_status"] = "executed"
        errors = validate_record(rec)
        self.assertTrue(any("executed records need checks" in e for e in errors), errors)


class TestTrajectoryGate(unittest.TestCase):
    def test_pilot_gate_passes(self):
        result = gate([PILOT], out=None, manifest=None)
        self.assertEqual(result["status"], "pass", result["validation"])
        self.assertEqual(result["total"], 12)
        self.assertEqual(result["duplicates"]["exact_duplicates"], 0)


if __name__ == "__main__":
    unittest.main()
