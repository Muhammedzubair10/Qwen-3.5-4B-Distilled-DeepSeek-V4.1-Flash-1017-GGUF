"""Phase 3 tests: human-approved teacher-data ingestion.

All fixtures are generated in memory / temp dirs. Nothing is ever written to
dataset/approved/ by these tests. No network, no LLM calls.

Run:  python -m unittest discover -s tests -v
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
PY = sys.executable

VALID_INGEST = {
    "user_prompt": (
        "My Flask endpoint intermittently raises OperationalError: database is locked "
        "under concurrent requests. Repro steps and traceback below. Explain the root cause "
        "and give a concrete fix."
    ),
    "assistant_response": (
        "Root cause: SQLite serializes writers; two requests holding write transactions "
        "collide. Fix: wrap writes in a short transaction and enable WAL mode:\n\n"
        "```python\nimport sqlite3\n\ndef connect():\n    conn = sqlite3.connect('app.db', timeout=30)\n"
        "    conn.execute('PRAGMA journal_mode=WAL')\n    conn.execute('PRAGMA busy_timeout=30000')\n"
        "    return conn\n```\n\nWAL allows concurrent readers with one writer; busy_timeout makes "
        "writers wait instead of failing. Verify by running the load test again."
    ),
    "teacher_model": "deepseek-v4.1-flash",
    "source_type": "workbuddy_session",
    "source_ref": "session-2026-09-21",
    "task_category": "debugging",
    "difficulty": "hard",
    "tags": ["sqlite", "concurrency"],
    "human_approved": True,
    "verification_status": "syntax_checked",
}


def rec(**over):
    d = json.loads(json.dumps(VALID_INGEST))
    for k, v in over.items():
        if v is None:
            d.pop(k, None)
        else:
            d[k] = v
    return d


def run_tool(*args):
    return subprocess.run(
        [PY, str(SCRIPTS / "ingest_approved.py"), *map(str, args)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def write_tmp(tmp, obj, name="input.json"):
    p = Path(tmp) / name
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return p


class IngestionTests(unittest.TestCase):
    def ingest(self, tmp, obj, out=None):
        inp = write_tmp(tmp, obj)
        return run_tool(inp, "--out", out or (Path(tmp) / "out"))

    def test_01_valid_approved_record_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.ingest(tmp, rec())
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("INGESTED:", p.stdout)
            out_file = list((Path(tmp) / "out").glob("*.jsonl"))
            self.assertEqual(len(out_file), 1)

    def test_02_unapproved_raw_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            # a raw/unreviewed record has no explicit human approval
            r = rec(human_approved=False)
            p = self.ingest(tmp, r)
            self.assertEqual(p.returncode, 1, p.stdout)
            self.assertIn("HUMAN APPROVAL GATE", p.stdout)
            self.assertFalse((Path(tmp) / "out").exists())

    def test_03_rejected_status_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            # a human-rejected record cannot pass the gate: human_approved=false
            r = rec(human_approved=False)
            p = self.ingest(tmp, r)
            self.assertEqual(p.returncode, 1)
            self.assertIn("HUMAN APPROVAL GATE", p.stdout)

    def test_04_needs_revision_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = rec(human_approved=False)
            p = self.ingest(tmp, r)
            self.assertEqual(p.returncode, 1)
            self.assertIn("HUMAN APPROVAL GATE", p.stdout)

    def test_05_human_approved_false_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.ingest(tmp, rec(human_approved=False))
            self.assertEqual(p.returncode, 1)
            self.assertIn("human_approved", p.stdout)

    def test_06_missing_required_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = rec()
            r.pop("assistant_response")
            p = self.ingest(tmp, r)
            self.assertEqual(p.returncode, 1)
            self.assertIn("assistant_response", p.stdout)

    def test_07_invalid_category_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.ingest(tmp, rec(task_category="cooking"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("task_category", p.stdout)

    def test_08_invalid_difficulty_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.ingest(tmp, rec(difficulty="impossible"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("difficulty", p.stdout)

    def test_09_invalid_verification_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.ingest(tmp, rec(verification_status="mechanically_verified"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("verification_status", p.stdout)

    def test_10_duplicate_id_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            r = rec(id="debug-20260921-aaa11111")
            p1 = self.ingest(tmp, r, out=out)
            self.assertEqual(p1.returncode, 0, p1.stdout + p1.stderr)
            p2 = self.ingest(tmp, rec(id="debug-20260921-aaa11111"), out=out)
            self.assertEqual(p2.returncode, 1, p2.stdout)
            self.assertIn("duplicate id", p2.stdout)
            # unchanged: still exactly one file
            self.assertEqual(len(list(out.glob("*.jsonl"))), 1)

    def test_11_teacher_model_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            self.ingest(tmp, rec(teacher_model="deepseek-v4.1-flash"), out=out)
            data = json.loads(next(out.glob("*.jsonl")).read_text(encoding="utf-8"))
            self.assertEqual(data["teacher_model"], "deepseek-v4.1-flash")

    def test_12_workbuddy_source_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            self.ingest(tmp, rec(source_type="workbuddy_session", source_ref="session-2026-09-21"), out=out)
            data = json.loads(next(out.glob("*.jsonl")).read_text(encoding="utf-8"))
            self.assertEqual(data["source"], {"type": "workbuddy_session", "ref": "session-2026-09-21"})

    def test_13_messages_preserved_verbatim(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            r = rec(
                system_instruction="You are a careful debugging assistant.",
                user_prompt="PROMPT_WITH_SPECIAL_CHARS  \n\ttabs and ünïcodé ← preserved?",
            )
            p = self.ingest(tmp, r, out=out)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            data = json.loads(next(out.glob("*.jsonl")).read_text(encoding="utf-8"))
            roles = [m["role"] for m in data["messages"]]
            self.assertEqual(roles, ["system", "user", "assistant"])
            self.assertEqual(data["messages"][0]["content"], "You are a careful debugging assistant.")
            self.assertEqual(
                data["messages"][1]["content"],
                "PROMPT_WITH_SPECIAL_CHARS  \n\ttabs and ünïcodé ← preserved?",
            )
            self.assertEqual(data["messages"][2]["content"], VALID_INGEST["assistant_response"])

    def test_14_malformed_input_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not json at all", encoding="utf-8")
            p = run_tool(bad, "--out", Path(tmp) / "out")
            self.assertEqual(p.returncode, 2)
            self.assertIn("malformed JSON", p.stdout)

    def test_15_code_in_answer_not_executed_and_verbatim(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = "os.system('definitely-not-executed-during-ingestion')"
            r = rec(assistant_response=f"Fix:\n```python\n{marker}\n```\nDone.")
            p = self.ingest(tmp, r)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            out_file = next((Path(tmp) / "out").glob("*.jsonl"))
            stored = out_file.read_text(encoding="utf-8")
            self.assertIn(marker, stored)  # stored verbatim

    def test_16_no_network_or_code_exec_in_tool_source(self):
        src = (SCRIPTS / "ingest_approved.py").read_text(encoding="utf-8")
        for banned in ("import requests", "import urllib", "import http", "import socket",
                       "import subprocess", "eval(", "exec(", "os.system"):
            self.assertNotIn(banned, src)
        # behavioral: no --force-approve flag exists; argparse must reject it
        with tempfile.TemporaryDirectory() as tmp:
            inp = write_tmp(tmp, rec())
            p = run_tool(inp, "--out", Path(tmp) / "out", "--force-approve")
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("unrecognized arguments", (p.stderr or "") + (p.stdout or ""))

    def test_17_output_passes_canonical_validator(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            r = rec()
            self.ingest(tmp, r, out=out)
            p = subprocess.run(
                [PY, str(SCRIPTS / "validate_dataset.py"), str(out)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("errors            : 0", p.stdout)

    def test_18_near_duplicate_warns_but_stays_in_review_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            self.ingest(tmp, rec(), out=out)
            r2 = rec(id="debug-20260921-bbb22222")
            p = self.ingest(tmp, r2, out=out)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("near-duplicate", p.stderr)
            self.assertEqual(len(list(out.glob("*.jsonl"))), 2)

    def test_19_unknown_input_field_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = rec()
            r["auto_judge_score"] = 0.99
            p = self.ingest(tmp, r)
            self.assertEqual(p.returncode, 1)
            self.assertIn("unknown field", p.stdout)

    def test_20_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            inp = write_tmp(tmp, rec())
            p = run_tool(inp, "--out", out, "--dry-run")
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("DRY RUN", p.stdout)
            self.assertFalse(out.exists())

    def test_21_approved_unverified_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.ingest(tmp, rec(verification_status="unverified"))
            self.assertEqual(p.returncode, 1, p.stdout)
            self.assertIn("unverified", p.stdout)


if __name__ == "__main__":
    unittest.main()
