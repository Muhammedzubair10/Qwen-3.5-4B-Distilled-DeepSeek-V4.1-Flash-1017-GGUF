"""Detect truncation and termination anomalies.

The Batch 12 incident was a part file truncated during a cleanup operation, so
a mechanical check for responses that stop mid-token is worth having. A
response ending inside a word, or a prompt with no terminator, is a candidate
for truncation rather than a stylistic choice.

Read-only; prints a report.
"""
from __future__ import annotations

import glob
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OK_END = set('.!`)"*>:|]}`~-—…')
OK_PROMPT_END = set('.?!`"\'):')


def ends_in_fence(text: str) -> bool:
    """True when the text's final line is inside or closes a code fence."""
    fences = sum(1 for line in text.split("\n") if line.startswith("```"))
    return fences % 2 == 1 or text.rstrip().endswith("```")


# A prompt may legitimately end with code even with no fence at all — several
# do, quoting the snippet under discussion as the last thing in the message.
_CODE_TAIL = re.compile(
    r"^\s|^[}\])]|^return\b|^raise\b|^pass\b|^\.\.\.|^#|=\s*$|:\s*$|;\s*$")


def ends_with_code(text: str) -> bool:
    last = text.rstrip().split("\n")[-1]
    return bool(_CODE_TAIL.search(last)) or last.rstrip().endswith(("}", "]", ")", '"""', "'''"))


def main() -> int:
    bad = []
    n = 0
    for path in sorted(glob.glob(str(ROOT / "data" / "sft_batch_*.json"))):
        if path.endswith("_partial.json"):
            continue
        num = int(re.search(r"sft_batch_(\d+)", path).group(1))
        for i, obj in enumerate(json.loads(Path(path).read_text(encoding="utf-8")), 1):
            n += 1
            ref = f"B{num:02d}#{i:03d}"
            a = obj["assistant_response"].rstrip()
            p = obj["user_prompt"].rstrip()
            if not a:
                bad.append((ref, "empty response"))
                continue
            if not (a.endswith("```") or a[-1] in OK_END):
                bad.append((ref, f"response ends {a[-1]!r}: ...{a[-60:]!r}"))
            if not p:
                bad.append((ref, "empty prompt"))
            elif not (p[-1] in OK_PROMPT_END or ends_in_fence(p) or ends_with_code(p)):
                bad.append((ref, f"prompt ends {p[-1]!r}: ...{p[-50:]!r}"))

    print(f"scanned {n} examples")
    print(f"suspicious terminations: {len(bad)}")
    for ref, why in bad[:40]:
        print(f"  {ref}  {why}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
