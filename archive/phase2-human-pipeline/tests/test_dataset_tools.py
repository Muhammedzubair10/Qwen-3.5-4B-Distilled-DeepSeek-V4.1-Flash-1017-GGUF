"""Tooling tests for the Phase 2 dataset pipeline.

No dataset records are committed anywhere: every fixture is generated at
runtime inside a temp directory, used to exercise the CLI tools, and deleted.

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

VALID_BASE = {
    "id": "pycode-20260920-0001",
    "schema_version": "1.0.0",
    "task_category": "python-coding",
    "difficulty": "hard",
    "messages": [
        {"role": "user",
         "content": "Implement a function that merges two sorted lists without using sorted() and explain the complexity. " * 2},
        {"role": "assistant",
         "content": "Use the two-pointer technique. Walk both lists, always taking the smaller head, "
                    "which yields O(n+m) time and O(1) extra space beyond the output.\n\n"
                    "```python\ndef merge(a, b):\n    out = []\n    i = j = 0\n    while i < len(a) and j < len(b):\n"
                    "        if a[i] <= b[j]:\n            out.append(a[i]); i += 1\n        else:\n"
                    "            out.append(b[j]); j += 1\n    out.extend(a[i:]); out.extend(b[j:])\n    return out\n```\n"
                    "The two while-loop tails handle leftovers. Edge cases: empty inputs fall through to extend()."},
    ],
    "teacher_model": "deepseek-v4.1-flash",
    "approval_status": "approved",
    "human_approved": True,
    "verification_status": "executed",
    "source": {"type": "workbuddy_session", "ref": "session-2026-09-20"},
    "tags": ["two-pointer", "sorting"],
    "created_at": "2026-09-20T10:00:00Z",
}


def write_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return path


def run_tool(script, *args):
    return subprocess.run(
        [PY, str(SCRIPTS / script), *map(str, args)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def rec(**over):
    r = json.loads(json.dumps(VALID_BASE))
    for k, v in over.items():
        if k == "id_suffix":
            r["id"] = VALID_BASE["id"].replace("0001", v)
        else:
            r[k] = v
    return r


class ValidatorTests(unittest.TestCase):
    def test_valid_record_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = write_jsonl(Path(tmp) / "approved" / "ok.jsonl", [rec()])
            p = run_tool("validate_dataset.py", f)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("VALIDATION REPORT", p.stdout)
            self.assertIn("errors            : 0", p.stdout)

    def test_bad_enum_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = write_jsonl(Path(tmp) / "reviewed" / "bad.jsonl", [rec(task_category="cooking")])
            p = run_tool("validate_dataset.py", f)
            self.assertEqual(p.returncode, 1)
            self.assertIn("task_category", p.stdout)

    def test_unknown_field_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = rec()
            r["answer_backup"] = "duplicated answer"
            f = write_jsonl(Path(tmp) / "reviewed" / "bad.jsonl", [r])
            p = run_tool("validate_dataset.py", f)
            self.assertEqual(p.returncode, 1)
            self.assertIn("unknown field", p.stdout)

    def test_approval_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = write_jsonl(Path(tmp) / "reviewed" / "bad.jsonl",
                            [rec(human_approved=False), rec(id_suffix="0002", approval_status="raw", human_approved=True)])
            p = run_tool("validate_dataset.py", f)
            self.assertEqual(p.returncode, 1)
            self.assertIn("human_approved", p.stdout)

    def test_approved_requires_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = write_jsonl(Path(tmp) / "approved" / "bad.jsonl", [rec(verification_status="unverified")])
            p = run_tool("validate_dataset.py", f)
            self.assertEqual(p.returncode, 1)
            self.assertIn("unverified", p.stdout)

    def test_duplicate_ids_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = write_jsonl(Path(tmp) / "approved" / "dup.jsonl", [rec(), rec()])
            p = run_tool("validate_dataset.py", f)
            self.assertEqual(p.returncode, 1)
            self.assertIn("duplicate id", p.stdout)

    def test_placeholder_in_assistant_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = rec()
            r["messages"][1]["content"] = "TODO implement the answer here with sufficient length padding padding."
            f = write_jsonl(Path(tmp) / "raw" / "bad.jsonl", [r])
            p = run_tool("validate_dataset.py", f)
            self.assertEqual(p.returncode, 1)
            self.assertIn("placeholder", p.stdout)

    def test_mixed_teachers_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = write_jsonl(Path(tmp) / "reviewed" / "mix.jsonl",
                            [rec(), rec(id_suffix="0002", teacher_model="some-other-model")])
            p = run_tool("validate_dataset.py", f)
            self.assertEqual(p.returncode, 1)
            self.assertIn("mixes multiple teacher_models", p.stdout)

    def test_leakage_same_id_two_splits(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / "splits"
            write_jsonl(sp / "train.jsonl", [rec()])
            write_jsonl(sp / "test.jsonl", [rec()])
            p = run_tool("validate_dataset.py", sp)
            self.assertEqual(p.returncode, 1)
            self.assertIn("leakage: id", p.stdout)

    def test_leakage_near_duplicate_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / "splits"
            long_prompt = VALID_BASE["messages"][0]["content"] * 4
            a = rec()
            a["messages"][0]["content"] = long_prompt
            b = rec(id_suffix="0002")
            b["messages"][0]["content"] = long_prompt + "  Please."  # tiny change -> near-duplicate
            write_jsonl(sp / "train.jsonl", [a])
            write_jsonl(sp / "test.jsonl", [b])
            p = run_tool("validate_dataset.py", sp)
            self.assertEqual(p.returncode, 0, p.stdout)  # warning only
            self.assertIn("leakage-risk", p.stdout)

    def test_malformed_line_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "raw" / "broken.jsonl"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text('{"id": "ok-12345678"}\n{not json}\n', encoding="utf-8")
            p = run_tool("validate_dataset.py", f)
            self.assertEqual(p.returncode, 1)
            self.assertIn("malformed record", p.stdout)


class DuplicateTests(unittest.TestCase):
    def test_exact_and_normalized_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = rec()
            exact = rec()
            norm = rec(id_suffix="0002")
            norm["messages"][1]["content"] = norm["messages"][1]["content"].replace("two-pointer", "Two Pointer")
            norm["messages"][0]["content"] = norm["messages"][0]["content"].upper() + " "
            f = write_jsonl(Path(tmp) / "reviewed" / "d.jsonl", [a, exact, norm])
            p = run_tool("check_duplicates.py", f)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("EXACT group 1", p.stdout)
            self.assertIn("NORMALIZED-PROMPT group 1", p.stdout)

    def test_fuzzy_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = rec()
            b = rec(id_suffix="0002")
            b["messages"][0]["content"] += " Also handle empty inputs."
            f = write_jsonl(Path(tmp) / "reviewed" / "f.jsonl", [a, b])
            p = run_tool("check_duplicates.py", f, "--fuzzy", "--threshold", 0.5)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("FUZZY group 1", p.stdout)

    def test_nothing_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = write_jsonl(Path(tmp) / "reviewed" / "d.jsonl", [rec(), rec()])
            before = f.read_text(encoding="utf-8")
            run_tool("check_duplicates.py", f)
            self.assertEqual(f.read_text(encoding="utf-8"), before)


class SplitTests(unittest.TestCase):
    def _approved(self, n, tmp):
        recs = [rec(id_suffix=f"{i:04d}") for i in range(n)]
        return write_jsonl(Path(tmp) / "approved" / "approved.jsonl", recs)

    def test_reproducible_and_clustered(self):
        with tempfile.TemporaryDirectory() as tmp:
            inp = self._approved(20, tmp)
            out = Path(tmp) / "splits"
            r1 = run_tool("split_dataset.py", "--input", inp, "--out", out, "--seed", "7")
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            manifest1 = json.loads((out / "split_manifest.json").read_text(encoding="utf-8"))
            # rerun -> identical hashes
            r2 = run_tool("split_dataset.py", "--input", inp, "--out", out, "--seed", "7")
            manifest2 = json.loads((out / "split_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest1["sha256"], manifest2["sha256"])
            self.assertEqual(sum(manifest2["counts"].values()), 20)
            # near-duplicate cluster (same normalized prompt) stays in one split
            a = rec(id_suffix="9001")
            b = rec(id_suffix="9002")
            b["messages"][0]["content"] += "  "
            write_jsonl(inp, [rec(id_suffix=f"{i:04d}") for i in range(18)] + [a, b])
            r3 = run_tool("split_dataset.py", "--input", inp, "--out", out, "--seed", "7")
            self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
            locs = {}
            for name in ("train", "validation", "test"):
                for line in (out / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        rid = json.loads(line)["id"]
                        locs[rid] = name
            self.assertEqual(locs["pycode-20260920-9001"], locs["pycode-20260920-9002"])

    def test_only_approved_enter_splits(self):
        with tempfile.TemporaryDirectory() as tmp:
            inp = write_jsonl(Path(tmp) / "approved" / "a.jsonl", [
                rec(),
                rec(id_suffix="0002", approval_status="raw", human_approved=False),
                rec(id_suffix="0003", approval_status="rejected", human_approved=False),
            ])
            out = Path(tmp) / "splits"
            p = run_tool("split_dataset.py", "--input", inp, "--out", out)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            manifest = json.loads(p.stdout)
            self.assertEqual(manifest["approved_records"], 1)
            self.assertEqual(sum(manifest["counts"].values()), 1)

    def test_lock_protects_test_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            inp = self._approved(10, tmp)
            out = Path(tmp) / "splits"
            p = run_tool("split_dataset.py", "--input", inp, "--out", out, "--lock-test")
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue((out / "test.lock").exists())
            before = (out / "test.jsonl").read_text(encoding="utf-8")
            p2 = run_tool("split_dataset.py", "--input", inp, "--out", out)
            self.assertEqual(p2.returncode, 2)
            self.assertIn("REFUSING", p2.stdout)
            self.assertEqual((out / "test.jsonl").read_text(encoding="utf-8"), before)
            p3 = run_tool("split_dataset.py", "--input", inp, "--out", out, "--unlock-test")
            self.assertEqual(p3.returncode, 0, p3.stdout + p3.stderr)

    def test_empty_input_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            inp = write_jsonl(Path(tmp) / "approved" / "empty.jsonl", [])
            p = run_tool("split_dataset.py", "--input", inp, "--out", Path(tmp) / "splits")
            self.assertEqual(p.returncode, 2)


class StatsTests(unittest.TestCase):
    def test_stats_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = write_jsonl(Path(tmp) / "approved" / "a.jsonl",
                            [rec(), rec(id_suffix="0002", approval_status="rejected", human_approved=False)])
            p = run_tool("dataset_stats.py", f, "--json")
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            data = json.loads(p.stdout)
            for key in ("total_records", "approved_records", "rejected_records", "by_task_category",
                        "by_difficulty", "prompt_chars", "response_chars", "approx_tokens_per_record",
                        "exact_duplicate_records", "by_verification_status", "by_teacher_model"):
                self.assertIn(key, data)
            self.assertEqual(data["total_records"], 2)
            self.assertEqual(data["approved_records"], 1)


if __name__ == "__main__":
    unittest.main()
