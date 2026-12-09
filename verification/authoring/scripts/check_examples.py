"""Syntax-check every Python code fence in the generated batches.

The builder validates structure, metadata and wording. It cannot tell
whether the code inside an answer is even parseable, which matters
because the whole point of these examples is that the code is real.

This script extracts every fenced Python block from every assistant
response and compiles it. A block that does not compile is a defect in
the training data: a model trained on it learns broken syntax.

Usage:

    python scripts/check_examples.py                 # all batches
    python scripts/check_examples.py --batch 05      # one batch
    python scripts/check_examples.py --execute       # also run the code

`--execute` additionally runs blocks that look self-contained, which is
slower and can have side effects, so it is opt-in.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# Derived from the one registry rather than restated. This list used to be
# written out by hand and silently omitted batches 11, 12 and 13, so 250
# examples were never syntax-checked. Importing it means a batch added to the
# registry is checked here automatically.
sys.path.insert(0, str(ROOT / "scripts"))
from verify_batches import BATCHES as _REGISTRY  # noqa: E402

BATCHES = [f"{number:02d}" for number in sorted(_REGISTRY)]

# A Markdown fence opens on a line that is only the fence plus a
# language tag, and closes on a line that is only backticks. Matching
# that way rather than with a non-greedy `.*?` is what stops an inner
# fence from terminating the block early — several examples teach fence
# parsing, so they legitimately contain backticks inside their own code.
_OPEN = re.compile(r"^```(?:python|py)[ \t]*$", re.MULTILINE)
_CLOSE = re.compile(r"^```[ \t]*$", re.MULTILINE)


def extract_fences(text: str) -> list[str]:
    """Every Python fence in `text`, matched by line-anchored delimiters."""
    fences: list[str] = []
    position = 0
    while True:
        opening = _OPEN.search(text, position)
        if opening is None:
            return fences
        start = opening.end()
        closing = _CLOSE.search(text, start)
        if closing is None:
            return fences
        fences.append(text[start:closing.start()])
        position = closing.end()


# A block that cannot compile may be a deliberate fragment rather than a
# defect: an answer that shows one method of a class, one branch of a
# function, or a REPL transcript. The signatures are specific enough to
# separate the two, which is what makes the report actionable instead of
# noisy.
_FRAGMENT_MESSAGES = (
    "outside function",
    "outside async function",
    "unexpected indent",
    "expected an indented block",
    "'nonlocal'",
    "'break' outside loop",
    "'continue' not properly in loop",
)


def looks_like_fragment(source: str, error: str) -> bool:
    """Whether a failing block is an illustrative fragment.

    The dominant signal is indentation: an answer showing one method of
    a class emits a block whose first line is already indented. Note
    that the check has to look at the *raw* first line — `strip()` would
    remove exactly the indentation being tested for.
    """
    body = source.lstrip("\n")
    if not body.strip():
        return True

    first_line = body.splitlines()[0]
    if first_line[:1].isspace():
        return True
    if ">>>" in source:
        return True
    # An ellipsis used as a placeholder is never valid Python, and it is
    # the conventional way to sketch a signature or a call.
    if "..." in source:
        return True
    # A decorator with nothing to decorate: a comparison of two
    # decorator forms, or a decorator shown on its own. A real block
    # that opens with `@` always reaches a `def` or a `class`.
    if first_line.lstrip().startswith("@"):
        defines = any(
            line[:1] not in (" ", "\t", "\n")
            and line.startswith(("def ", "class ", "async def "))
            for line in body.splitlines()
        )
        if not defines:
            return True
    return any(message in error for message in _FRAGMENT_MESSAGES)


# Tokens that only appear in something shaped like a Python program. A
# block with none of them is a snippet in another language — SQL, TOML,
# a diagram — that was put in a Python fence by mistake.
_PYTHON_TOKENS = (
    "def ", "class ", "import ", "from ", "return", "if ", "for ",
    "while ", "with ", "try:", "except", "assert", "yield", "lambda",
    "raise ", "async ", "await ", " = ", "print(", "@",
)


def looks_like_other_language(source: str) -> bool:
    """Whether a failing block contains nothing that looks like Python.

    Reported separately from a defect because the code is not wrong —
    the fence label is. The fix is to relabel the fence, which is a
    different action from correcting the code.
    """
    return not any(token in source for token in _PYTHON_TOKENS)


@dataclass(frozen=True)
class Classification:
    """How a block was judged."""

    ok: bool
    fragment: bool
    mislabelled: bool

    @property
    def defect(self) -> bool:
        """A block that should compile, does not, and is labelled correctly."""
        return not self.ok and not self.fragment and not self.mislabelled


def classify_block(source: str) -> Classification:
    """Compile a block and say what kind of problem, if any, it has."""
    ok, error = check_block(source)
    if ok:
        return Classification(ok=True, fragment=False, mislabelled=False)
    if looks_like_fragment(source, error):
        return Classification(ok=False, fragment=True, mislabelled=False)
    if looks_like_other_language(source):
        return Classification(ok=False, fragment=False, mislabelled=True)
    return Classification(ok=False, fragment=False, mislabelled=False)


@dataclass
class BlockResult:
    """One code block's outcome."""

    index: int
    example_number: int
    category: str
    lines: int
    ok: bool
    error: str = ""
    first_line: str = ""
    fragment: bool = False
    mislabelled: bool = False

    @property
    def defect(self) -> bool:
        return not self.ok and not self.fragment and not self.mislabelled


@dataclass
class BatchResult:
    """Every block in one batch."""

    batch: str
    examples: int = 0
    examples_with_code: int = 0
    blocks: list[BlockResult] = field(default_factory=list)

    @property
    def total_blocks(self) -> int:
        return len(self.blocks)

    @property
    def failures(self) -> list[BlockResult]:
        """Blocks that are defective: should compile, do not, labelled right."""
        return [b for b in self.blocks if b.defect]

    @property
    def fragments(self) -> list[BlockResult]:
        return [b for b in self.blocks if b.fragment]

    @property
    def mislabelled(self) -> list[BlockResult]:
        return [b for b in self.blocks if b.mislabelled]

    @property
    def code_coverage(self) -> float:
        return (
            self.examples_with_code / self.examples if self.examples else 0.0
        )

    def render(self) -> str:
        status = "ok" if not self.failures else f"{len(self.failures)} DEFECT(S)"
        notes = []
        if self.fragments:
            notes.append(f"{len(self.fragments)} fragment(s)")
        if self.mislabelled:
            notes.append(f"{len(self.mislabelled)} mislabelled fence(s)")
        note = ", " + ", ".join(notes) if notes else ""
        return (
            f"batch {self.batch}: {self.examples} example(s), "
            f"{self.examples_with_code} with code "
            f"({self.code_coverage:.0%}), "
            f"{self.total_blocks} block(s){note} — {status}"
        )


def check_block(source: str) -> tuple[bool, str]:
    """Compile a block. Returns `(ok, error_message)`.

    Compilation rather than execution: it catches a syntax error, an
    unbalanced bracket, and a bad indentation, which are the defects
    that make an example actively harmful. It does not catch a wrong
    algorithm, which needs a human or a test run.
    """
    try:
        compile(source, "<example>", "exec")
    except SyntaxError as exc:
        return False, f"{exc.msg} (line {exc.lineno})"
    return True, ""


def execute_block(source: str) -> tuple[bool, str]:
    """Execute a block in a scratch namespace.

    Only useful for blocks that are self-contained — a class or a
    function definition with no external imports beyond the standard
    library. A block that raises `ImportError` for a project module is
    expected and is not reported as a failure; anything else is.

    The module is registered in `sys.modules` before exec because
    `@dataclass` with `from __future__ import annotations` resolves
    string annotations through `sys.modules.get(cls.__module__)`, which
    is `None` for an unregistered module and raises an AttributeError
    that is an artefact of the harness, not a defect in the code.
    """
    import sys as _sys
    import types as _types

    name = "_example_block_" + str(abs(hash(source)))
    module = _types.ModuleType(name)
    module.__name__ = name
    _sys.modules[name] = module
    try:
        exec(compile(source, "<example>", "exec"), module.__dict__)
    except ImportError as exc:
        return True, f"skipped: {exc}"
    except Exception as exc:                          # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"
    finally:
        _sys.modules.pop(name, None)
    return True, ""


def check_batch(
    batch: str,
    *,
    execute: bool = False,
    verbose: bool = False,
    path: pathlib.Path | None = None,
) -> BatchResult:
    path = path or DATA / f"sft_batch_{batch}.json"
    if not path.exists():
        raise SystemExit(f"missing {path}")

    data = json.loads(path.read_text(encoding="utf-8"))
    result = BatchResult(batch=batch, examples=len(data))

    for example_number, example in enumerate(data, start=1):
        fences = extract_fences(example["assistant_response"])
        if fences:
            result.examples_with_code += 1

        for index, source in enumerate(fences, start=1):
            verdict = classify_block(source)
            ok, error = verdict.ok, ""
            if not ok:
                ok, error = check_block(source)
            if ok and execute:
                ok, error = execute_block(source)
            block = BlockResult(
                index=index,
                example_number=example_number,
                category=example["task_category"],
                lines=source.count("\n") + 1,
                ok=ok,
                error=error,
                first_line=source.strip().splitlines()[0][:70] if source.strip() else "",
                fragment=verdict.fragment,
                mislabelled=verdict.mislabelled,
            )
            result.blocks.append(block)
            if block.defect:
                print(
                    f"  DEFECT batch {batch} example {example_number} "
                    f"(#{index}, {block.category}): {error}"
                )
                print(f"    {block.first_line}")
            elif block.mislabelled:
                print(
                    f"  MISLABELLED FENCE batch {batch} example "
                    f"{example_number} (#{index}): not Python"
                )
                print(f"    {block.first_line}")
            elif verbose and block.fragment:
                print(
                    f"  fragment batch {batch} example {example_number} "
                    f"(#{index}): {error}"
                )

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", help="a single batch number, e.g. 05")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="also execute self-contained blocks",
    )
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument(
        "--partial",
        action="store_true",
        help="read sft_batch_NN_partial.json when the final file is absent, "
             "so a batch can be checked while it is being written",
    )
    parser.add_argument(
        "--json",
        help="check an arbitrary built JSON file instead of a batch, so "
             "several parts can be validated in parallel without sharing "
             "one output path",
    )
    args = parser.parse_args()

    if args.json:
        path = pathlib.Path(args.json)
        if not path.exists():
            raise SystemExit(f"missing {path}")
        result = check_batch(
            path.stem,
            execute=args.execute,
            verbose=args.verbose,
            path=path,
        )
        print()
        print(result.render())
        return 1 if result.failures else 0

    batches = [args.batch] if args.batch else BATCHES
    results = []
    for batch in batches:
        path = DATA / f"sft_batch_{batch}.json"
        if not path.exists():
            if args.partial and (DATA / f"sft_batch_{batch}_partial.json").exists():
                path = DATA / f"sft_batch_{batch}_partial.json"
            else:
                # A batch that has not been built yet is not a failure.
                print(f"  batch {batch}: not built, skipped")
                continue
        results.append(
            check_batch(
                batch,
                execute=args.execute,
                verbose=args.verbose,
                path=path,
            )
        )

    print()
    for result in results:
        print(result.render())

    total_blocks = sum(r.total_blocks for r in results)
    total_failures = sum(len(r.failures) for r in results)
    total_examples = sum(r.examples for r in results)
    with_code = sum(r.examples_with_code for r in results)
    print()
    if not total_examples:
        print("combined: nothing to check")
        return 0
    print(
        f"combined: {total_examples} example(s), {with_code} with code "
        f"({with_code / total_examples:.0%}), {total_blocks} block(s), "
        f"{total_failures} failure(s)"
    )

    return 1 if total_failures else 0


if __name__ == "__main__":
    sys.exit(main())
