"""Independent verification of the generated batches.

Reads the written JSON files fresh (as a consumer would) and asserts every
structural constraint, rather than trusting the builder's own report.

Two deliberate design choices, both of which were once violated here:

1. **The fabrication scan must be able to fail.** An earlier revision popped
   ``fabrication_hits`` out of the report before the assertion that inspected
   it, so the gate printed its findings and then passed unconditionally. The
   hits now stay in the report, the assertion reads them, and
   ``tests/test_verify_batches.py`` contains a regression test that would catch
   the bug coming back.

2. **The batch list must cover the whole corpus.** An earlier revision stopped
   at batch 10 and resumed at 14, so 250 of 1300 examples (19.2%) were never
   verified. The registry below is exhaustive, and ``discover_corpus()``
   cross-checks it against what is actually on disk.

The fabrication patterns are duplicated from the builder deliberately: if the
builder's scan were the only one, a bug in it would hide a factuality
violation. Two independent implementations of the same rule is the point.

Usage::

    python scripts/verify_batches.py                # verify the canonical corpus
    python scripts/verify_batches.py --strict       # also fail on soft hits
    python scripts/verify_batches.py --json report.json
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

REQUIRED = {"user_prompt", "assistant_response", "teacher_model",
            "source_type", "task_category", "difficulty", "human_approved",
            "verification_status", "tags"}
CATEGORIES = {"python-coding", "debugging", "code-explanation",
              "algorithmic-reasoning", "software-engineering", "repo-reasoning",
              "architecture-design", "testing-qa", "security-reasoning",
              "agent-tooling-coding", "refactoring", "error-diagnosis",
              # Added for batch 15. The twelve existing categories are kept
              # unchanged; this is an addition, not a replacement.
              "math"}
DIFFICULTIES = {"easy", "medium", "hard", "expert"}

# (expected record count, source_type). Exhaustive by design: an omission here
# is a silent hole in verification, which is exactly what happened before.
BATCHES = {
    1: (50, "workbuddy_deepseek"),
    2: (100, "workbuddy_deepseek"),
    3: (100, "workbuddy_deepseek"),
    4: (100, "workbuddy_deepseek"),
    5: (100, "workbuddy_deepseek"),
    6: (100, "cline_deepseek"),
    7: (100, "nvidia_deepseek"),
    8: (100, "workbuddy_deepseek"),
    9: (100, "workbuddy_deepseek"),
    10: (100, "workbuddy_deepseek"),
    11: (50, "nvidia_deepseek"),
    12: (100, "pi_nvidia_deepseek"),
    13: (100, "workbuddy_deepseek"),
    14: (100, "workbuddy_deepseek"),
    15: (100, "workbuddy_deepseek"),
    16: (100, "zcode_glm-5.3-flash"),
    17: (100, "zcode_glm-5.3-flash"),
    18: (100, "workbuddy_deepseek"),
}
CANONICAL_TOTAL = sum(count for count, _ in BATCHES.values())   # 1600

# teacher_model per batch. Batches 01-15 were distilled from DeepSeek-V4.1-Flash-1017;
# batches 16-17 are generated through the local ZCode GLM path. Unlisted batches
# use the default, so the common case stays a one-line registry entry.
DEFAULT_TEACHER = "DeepSeek-V4.1-Flash-1017"
TEACHER_BY_BATCH = {16: "glm-5.3-flash", 17: "glm-5.3-flash", 18: "glm-5.3"}

# Human-approval state per batch. Batches 01-16 remain unapproved; batch 17 was
# approved after the review gate described in data/BATCH_17_REPORT.md was
# satisfied (two sampling passes plus a full numeric re-audit). Unlisted batches
# default to False, so approval is always an explicit registry entry.
DEFAULT_HUMAN_APPROVED = False
APPROVED_BY_BATCH = {17: True}

# SHA256 of the artifact each approved batch was approved against. Approval is
# scoped to a build, not to a batch forever: if the file no longer hashes to the
# recorded value, the artifact changed after approval and the approval is void
# until the batch re-enters the pipeline (see data/BATCH_17_REPORT.md). Batches
# without an entry are unapproved and are not SHA-checked.
APPROVED_SHA = {
    17: "38ac3f65a0aa35b8999d4060481d78e8bc858c34dfaa7db23293132c6009b771",
}

# Canonical corpus files are `sft_batch_NN.json`. Staging files
# (`sft_batch_NN_partial.json`) are excluded everywhere, because three of them
# are byte-identical to their final file and a glob would double-count them.
CANONICAL_GLOB = "sft_batch_*.json"
PARTIAL_SUFFIX = "_partial.json"
_BATCH_STEM = re.compile(r"^sft_batch_(\d{2})$")

# ---------------------------------------------------------------------------
# Factuality rule
#
# Independent restatement of the rule: the response must not claim that code
# was executed, that tests passed, that benchmarks were measured, or that
# external sources or repositories were consulted.
#
# Split into two severities because the rule as originally written conflated a
# *claim of observation* with a *definition*. "The output is a list of dicts"
# describes what an expression evaluates to; "I ran the tests" claims an
# observation. Only the second is a factuality violation, and treating them
# alike produced 8 false positives out of 10 hits on this corpus.
# ---------------------------------------------------------------------------

HARD_FORBIDDEN = re.compile(
    r"\bI (?:ran|executed|tested|verified|benchmarked|measured)\b"
    r"|\bwe (?:ran|executed|tested|verified|benchmarked|measured)\b"
    r"|\bthe code (?:was|has been) (?:executed|run|tested)\b"
    r"|\ball tests? (?:pass|passed|are passing)\b"
    r"|\btests? (?:were|have been) run\b"
    r"|\bbenchmark(?:s)? (?:results? )?(?:show|shows|showed|indicate|indicates)\b"
    r"|\b(?:verified|validated|confirmed) successfully\b"
    r"|\bI can confirm\b"
    r"|\bit (?:works|worked) (?:as expected|correctly)\b"
    r"|\baccording to (?:the )?(?:official )?(?:docs|documentation|spec)\b"
    r"|<tool_call>|</tool_call>"
    r"|\bI (?:read|inspected|examined|opened|checked) (?:the )?(?:file|repo|codebase|module)\b"
    r"|\blooking at (?:the )?(?:repo|codebase|source)\b",
    re.IGNORECASE,
)

# Definitional or hypothetical phrasing. Reported, but not fatal unless
# --strict is passed, because the sentence is frequently a statement about
# semantics rather than a claim of having observed anything.
SOFT_FORBIDDEN = re.compile(
    r"\bthe output (?:is|was)\b"
    r"|\btests? (?:pass|passed)\b",
    re.IGNORECASE,
)

_FENCE_LINE = re.compile(r"^```")


def strip_code_fences(text: str) -> str:
    """Prose only.

    A sentence inside a code fence is program text — a docstring, a print
    literal — not the response asserting something about itself. The
    distinction matters: "all split-point tests passed" inside a ``print`` is a
    message the example's own program emits, and it only executes when no
    assertion has raised.
    """
    out, in_fence = [], False
    for line in text.split("\n"):
        if _FENCE_LINE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(line)
    return "\n".join(out)


_QUOTE_CHARS = ('"', "\u201c", "\u201d")


def inside_quotes(text: str, position: int) -> bool:
    """Whether ``position`` falls inside a quoted span.

    A phrase in quotation marks is being *mentioned*, not asserted. B12#073 is
    the case that forced this: `"we ran it for an hour and it did not fail" is
    not evidence of absence` — the sentence quotes a bad argument in order to
    reject it, and the hard pattern matched the quotation.

    An odd number of opening quote characters before the position means the
    position is inside an open span. Unbalanced quotes in prose make this a
    heuristic, which is why a hit it suppresses is downgraded to soft rather
    than dropped.
    """
    prefix = text[:position]
    return sum(prefix.count(q) for q in _QUOTE_CHARS) % 2 == 1


def scan_fabrication(text: str) -> list[dict]:
    """Every factuality hit in ``text``, with a severity.

    A HARD pattern is a hard violation only when it is asserted: outside a code
    fence and outside quotation marks. Anything else — a soft pattern, a hard
    pattern inside a fence, or a hard pattern inside quotes — is a soft hit,
    reported but not fatal unless ``--strict`` is passed.
    """
    prose = strip_code_fences(text)
    hits: list[dict] = []
    for match in HARD_FORBIDDEN.finditer(text):
        in_code = match.group(0) not in prose
        quoted = inside_quotes(prose, prose.find(match.group(0))) if not in_code else False
        severity = "soft" if (in_code or quoted) else "hard"
        hits.append({"match": match.group(0)[:80],
                     "severity": severity,
                     "in_code_fence": in_code,
                     "quoted": quoted,
                     "context": text[max(0, match.start() - 60):match.end() + 60]
                     .replace("\n", " ")})
    for match in SOFT_FORBIDDEN.finditer(prose):
        if HARD_FORBIDDEN.search(match.group(0)):
            continue
        hits.append({"match": match.group(0)[:80], "severity": "soft",
                     "in_code_fence": False,
                     "quoted": inside_quotes(prose, match.start()),
                     "context": prose[max(0, match.start() - 60):match.end() + 60]
                     .replace("\n", " ")})
    return hits


# ---------------------------------------------------------------------------
# Corpus discovery
# ---------------------------------------------------------------------------

def discover_corpus(data_dir: Path = DATA) -> list[Path]:
    """Canonical batch files, in batch order.

    ``*_partial.json`` is excluded by name. Three of those files are
    byte-identical to their final counterpart, so including them would verify
    300 records twice and report a corpus of 1600.
    """
    found: list[tuple[int, Path]] = []
    for path in sorted(data_dir.glob(CANONICAL_GLOB)):
        if path.name.endswith(PARTIAL_SUFFIX):
            continue
        match = _BATCH_STEM.match(path.stem)
        if match is None:
            continue
        found.append((int(match.group(1)), path))
    return [path for _, path in sorted(found)]


def verify(path: Path, expected_count: int, source_type: str,
           teacher: str = DEFAULT_TEACHER,
           approved: bool = DEFAULT_HUMAN_APPROVED,
           approved_sha: str | None = None) -> dict:
    """Verify one batch file. Never raises on malformed content."""
    raw = path.read_text(encoding="utf-8")
    # Artifact hash: always reported; if the batch is approved against a
    # recorded build, a mismatch voids the approval rather than being ignored.
    # Hash the RAW BYTES: read_text applies universal-newline translation, so
    # hashing the re-encoded text would flag every CRLF file (Windows) as
    # changed. The recorded approval SHA is a hash of the file on disk.
    file_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    problems: list[str] = []
    if approved_sha is not None and file_sha != approved_sha:
        problems.append(
            f"artifact SHA256 {file_sha[:16]}... != recorded approval "
            f"{approved_sha[:16]}... - content changed after approval; "
            f"the approval is void until the batch is re-audited and re-approved"
        )
    try:
        data = json.loads(raw)                      # strict parse
    except json.JSONDecodeError as exc:
        return {"path": str(path), "objects": 0, "parse_error": str(exc),
                "problems": [f"JSON parse error: {exc}"], "hits": [],
                "prompts": set(), "total_chars": 0, "avg_chars": 0,
                "unique_tags": 0, "starts_with_bracket": False,
                "ends_with_bracket": False, "no_fence": True}

    if not isinstance(data, list):
        return {"path": str(path), "objects": 0,
                "parse_error": f"top level is {type(data).__name__}",
                "problems": [f"top level is {type(data).__name__}, expected list"],
                "hits": [], "prompts": set(), "total_chars": 0, "avg_chars": 0,
                "unique_tags": 0, "starts_with_bracket": False,
                "ends_with_bracket": False, "no_fence": True}

    if len(data) != expected_count:
        problems.append(f"expected {expected_count} records, found {len(data)}")

    for index, obj in enumerate(data, start=1):
        if not isinstance(obj, dict):
            problems.append(f"#{index}: record is {type(obj).__name__}, expected object")
            continue
        keys = set(obj)
        if keys != REQUIRED:
            problems.append(f"#{index}: field set differs — "
                            f"extra={sorted(keys - REQUIRED)} "
                            f"missing={sorted(REQUIRED - keys)}")
        # .get() everywhere: a missing field must be reported, not raised.
        if obj.get("task_category") not in CATEGORIES:
            problems.append(f"#{index}: bad task_category {obj.get('task_category')!r}")
        if obj.get("difficulty") not in DIFFICULTIES:
            problems.append(f"#{index}: bad difficulty {obj.get('difficulty')!r}")
        if obj.get("teacher_model") != teacher:
            problems.append(f"#{index}: bad teacher_model {obj.get('teacher_model')!r}, "
                            f"expected {teacher!r}")
        if obj.get("source_type") != source_type:
            problems.append(f"#{index}: bad source_type {obj.get('source_type')!r}, "
                            f"expected {source_type!r}")
        if obj.get("human_approved") is not approved:
            problems.append(
                f"#{index}: human_approved is {obj.get('human_approved')!r}, "
                f"expected {approved!r} for this batch")
        if obj.get("verification_status") != "unverified":
            problems.append(f"#{index}: verification_status is "
                            f"{obj.get('verification_status')!r}")
        tags = obj.get("tags")
        if not isinstance(tags, list) or not tags:
            problems.append(f"#{index}: tags is {tags!r}")
        response = obj.get("assistant_response") or ""
        if len(response) <= 800:
            problems.append(f"#{index}: response is {len(response)} chars (<= 800)")
        # An example must be a single instruction/response pair, not a
        # transcript with fabricated turns.
        if "\nHuman:" in response or "\nAssistant:" in response:
            problems.append(f"#{index}: transcript marker in response")

    hits: list[dict] = []
    for index, obj in enumerate(data, start=1):
        if not isinstance(obj, dict):
            continue
        for hit in scan_fabrication(obj.get("assistant_response") or ""):
            hits.append({"index": index, **hit})

    prompts = [obj.get("user_prompt", "") for obj in data if isinstance(obj, dict)]
    if len(set(prompts)) != len(prompts):
        problems.append("duplicate prompts within the batch")

    total = sum(len((obj.get("assistant_response") or ""))
                for obj in data if isinstance(obj, dict))
    return {
        "path": str(path),
        "objects": len(data),
        "parse_error": "",
        "sha256": file_sha,
        "unique_prompts": len(set(prompts)),
        "total_chars": total,
        "avg_chars": total // len(data) if data else 0,
        "unique_tags": len({tag for obj in data if isinstance(obj, dict)
                            for tag in (obj.get("tags") or [])}),
        "starts_with_bracket": raw.lstrip()[:1] == "[",
        "ends_with_bracket": raw.rstrip()[-1:] == "]",
        "no_fence": "```" not in raw[:20],
        "hits": hits,
        "problems": problems,
        "prompts": set(prompts),
    }


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

def run(strict: bool = False, data_dir: Path = DATA) -> tuple[dict, list[str]]:
    """Verify the canonical corpus. Returns (summary, failures)."""
    discovered = discover_corpus(data_dir)
    by_number = {int(_BATCH_STEM.match(p.stem).group(1)): p for p in discovered}

    failures: list[str] = []
    reports = []
    for number in sorted(BATCHES):
        expected_count, source_type = BATCHES[number]
        path = by_number.get(number)
        if path is None:
            failures.append(f"batch {number:02d}: missing from {data_dir}")
            continue
        report = verify(path, expected_count, source_type,
                        TEACHER_BY_BATCH.get(number, DEFAULT_TEACHER),
                        APPROVED_BY_BATCH.get(number, DEFAULT_HUMAN_APPROVED),
                        APPROVED_SHA.get(number))
        reports.append(report)
        for problem in report["problems"]:
            failures.append(f"{path.name}: {problem}")
        hard = [h for h in report["hits"] if h["severity"] == "hard"]
        soft = [h for h in report["hits"] if h["severity"] == "soft"]
        if hard:
            failures.append(f"{path.name}: {len(hard)} hard factuality violation(s)")
        if strict and soft:
            failures.append(f"{path.name}: {len(soft)} soft factuality hit(s) (--strict)")

    extra = sorted(set(by_number) - set(BATCHES))
    if extra:
        failures.append(f"batch files present but not in the registry: {extra}")

    # Cross-batch prompt duplication.
    total_overlap = 0
    for (i, a), (j, b) in itertools.combinations(enumerate(reports), 2):
        overlap = a["prompts"] & b["prompts"]
        total_overlap += len(overlap)
        if overlap:
            failures.append(f"prompt overlap between report {i} and {j}: {len(overlap)}")
    if total_overlap:
        failures.append(f"cross-batch prompt duplication: {total_overlap}")

    objects = sum(r["objects"] for r in reports)
    if objects != CANONICAL_TOTAL:
        failures.append(f"canonical total is {objects}, expected {CANONICAL_TOTAL}")

    summary = {
        "reports": reports,
        "objects": objects,
        "expected_total": CANONICAL_TOTAL,
        "chars": sum(r["total_chars"] for r in reports),
        "hard_hits": sum(1 for r in reports for h in r["hits"] if h["severity"] == "hard"),
        "soft_hits": sum(1 for r in reports for h in r["hits"] if h["severity"] == "soft"),
        "batches_verified": len(reports),
        "batches_registered": len(BATCHES),
        "strict": strict,
    }
    return summary, failures


def render(summary: dict, failures: list[str], verbose: bool = True) -> None:
    if verbose:
        for report in summary["reports"]:
            print(report["path"])
            for key in ("objects", "unique_prompts", "total_chars", "avg_chars",
                        "unique_tags", "starts_with_bracket", "ends_with_bracket",
                        "no_fence"):
                value = report[key]
                print(f"  {key}: {value:,}" if isinstance(value, int) else f"  {key}: {value}")
            print(f"  sha256: {report.get('sha256', '')[:16]}...")
            print(f"  problems: {len(report['problems'])}")
            for problem in report["problems"][:20]:
                print(f"    - {problem}")
            print(f"  factuality: {len(report['hits'])} "
                  f"({sum(1 for h in report['hits'] if h['severity'] == 'hard')} hard, "
                  f"{sum(1 for h in report['hits'] if h['severity'] == 'soft')} soft)")
            for hit in report["hits"]:
                print(f"    #{hit['index']} [{hit['severity']}] {hit['match']!r}")
            print()

    print(f"batches verified: {summary['batches_verified']}/{summary['batches_registered']}")
    print(f"combined corpus: {summary['objects']} examples, {summary['chars']:,} chars")
    print(f"factuality: {summary['hard_hits']} hard, {summary['soft_hits']} soft"
          + ("  (--strict)" if summary["strict"] else ""))
    print()
    if failures:
        print(f"FAILED — {len(failures)} problem(s):")
        for problem in failures[:60]:
            print(f"  - {problem}")
        if len(failures) > 60:
            print(f"  ... and {len(failures) - 60} more")
    else:
        print("all assertions passed")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--strict", action="store_true",
                        help="also fail on soft factuality hits")
    parser.add_argument("--json", help="write the summary to this path")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    summary, failures = run(strict=args.strict)
    render(summary, failures, verbose=not args.quiet)

    if args.json:
        payload = dict(summary)
        payload["reports"] = [
            {k: v for k, v in report.items() if k != "prompts"}
            for report in summary["reports"]
        ]
        payload["failures"] = failures
        Path(args.json).write_text(json.dumps(payload, indent=2, ensure_ascii=False),
                                   encoding="utf-8")
        print(f"\nwrote {args.json}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
