"""Merge, validate and manifest trajectory shards.

This is the trajectory equivalent of the legacy batch gate, but it checks the
things the legacy gate cannot see: tool-call pairing, role sequence, outcome
counts, verification evidence and cross-shard duplicates.

It never mutates an input shard. The merged file is written only after the
structural gate has run.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from .schema import validate_record, iter_records


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _shingles(text: str, n: int = 8) -> set:
    words = _norm(text).split()
    if len(words) < n:
        return {tuple(words)} if words else set()
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def _user_text(rec: Dict) -> str:
    for msg in rec.get("messages", []):
        if msg.get("role") == "user":
            return msg.get("content") or ""
    return ""


_EXEC_CLAIM = re.compile(
    r"(\b\d+\s+passed\b|\ball\s+\d+\s+tests?\s+pass\b|"
    r"\btests?\s+(?:pass|passed|succeed|succeeded|green)\b|"
    r"\bexit=0\b|\bexit code 0\b)",
    re.IGNORECASE,
)


def _quality_warnings(records: Sequence[Dict]) -> Dict:
    """Flag execution claims in records that were explicitly not executed.

    These are warnings, not structural errors: a draft trajectory may contain
    illustrative tool output. They must be resolved before training data is
    accepted, and the manifest records them so the weakness is visible.
    """
    flagged = []
    for rec in records:
        status = (rec.get("verification") or {}).get("status")
        if status == "executed":
            continue
        hits = []
        for msg in rec.get("messages", []):
            if msg.get("role") not in ("assistant", "tool"):
                continue
            content = msg.get("content") or ""
            match = _EXEC_CLAIM.search(content)
            if match:
                hits.append(match.group(0))
        if hits:
            flagged.append({
                "id": rec.get("id"),
                "category": rec.get("task_category"),
                "claims": sorted(set(hits))[:5],
            })
    return {
        "unverified_execution_claims": len(flagged),
        "examples": flagged[:20],
        "note": "Records marked not_executed must not be used as verified training data until replayed.",
    }



def _dedup(records: Sequence[Dict], threshold: float = 0.80) -> Dict:
    exact: Dict[str, int] = {}
    exact_dupes = 0
    postings: Dict[tuple, List[int]] = defaultdict(list)
    near = []
    worst = (0.0, None, None)
    for i, rec in enumerate(records):
        text = _norm(_user_text(rec))
        if text in exact:
            exact_dupes += 1
        exact[text] = i
        sh = _shingles(text)
        counts: Counter = Counter()
        for shingle in sh:
            for j in postings.get(shingle, ()):
                counts[j] += 1
        for j, shared in counts.items():
            score = shared / max(1, len(sh))
            if score > worst[0]:
                worst = (score, j, i)
            if score >= threshold:
                near.append({"a": records[j].get("id"), "b": rec.get("id"), "score": round(score, 4)})
        for shingle in sh:
            postings[shingle].append(i)
    return {
        "exact_duplicates": exact_dupes,
        "near_duplicates": len(near),
        "threshold": threshold,
        "worst": {
            "score": round(worst[0], 4),
            "a": records[worst[1]].get("id") if worst[1] is not None else None,
            "b": records[worst[2]].get("id") if worst[2] is not None else None,
        },
        "near_examples": near[:10],
    }


def gate(paths: Sequence[str | Path], out: str | Path | None = None,
         manifest: str | Path | None = None, threshold: float = 0.80,
         allow_errors: bool = False) -> Dict:
    files = []
    records: List[Dict] = []
    all_errors: List[str] = []
    for path in paths:
        p = Path(path)
        count = 0
        errors = []
        if not p.exists():
            errors.append(f"{p}: does not exist")
        else:
            with p.open("r", encoding="utf-8") as fh:
                for lineno, line in enumerate(fh, 1):
                    if not line.strip():
                        continue
                    count += 1
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError as exc:
                        errors.append(f"{p}:{lineno}: invalid JSON: {exc}")
                        continue
                    rec["_source_file"] = p.name
                    records.append(rec)
                    errs = validate_record(rec, where=f"{p}:{lineno}")
                    errors.extend(errs)
        all_errors.extend(errors)
        files.append({"path": str(p), "records": count, "errors": len(errors)})

    ids = Counter(r.get("id") for r in records)
    duplicate_ids = {k: v for k, v in ids.items() if v > 1}
    if duplicate_ids:
        all_errors.append(f"duplicate ids: {duplicate_ids}")

    dedup = _dedup(records, threshold)
    quality = _quality_warnings(records)
    by_cat = Counter(r.get("task_category", "?") for r in records)
    by_diff = Counter(r.get("difficulty", "?") for r in records)
    by_shape = Counter(r.get("record_shape", "?") for r in records)
    by_ver = Counter(r.get("verification_status", "?") for r in records)

    status = "pass" if not all_errors else "fail"
    result = {
        "schema_version": "trajectory-v1",
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "status": status,
        "total": len(records),
        "files": files,
        "by_category": dict(sorted(by_cat.items())),
        "by_difficulty": dict(sorted(by_diff.items())),
        "by_shape": dict(sorted(by_shape.items())),
        "by_verification": dict(sorted(by_ver.items())),
        "duplicates": dedup,
        "quality": quality,
        "validation": {
            "errors": len(all_errors),
            "error_examples": all_errors[:30],
            "duplicate_ids": duplicate_ids,
        },
    }

    if out and (status == "pass" or allow_errors):
        out_path = Path(out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as fh:
            for rec in records:
                clean = {k: v for k, v in rec.items() if k != "_source_file"}
                fh.write(json.dumps(clean, ensure_ascii=False) + "\n")
        result["merged_file"] = str(out_path)
        result["merged_sha256"] = _sha256(out_path)
        result["merged_bytes"] = out_path.stat().st_size

    if manifest:
        mpath = Path(manifest)
        mpath.parent.mkdir(parents=True, exist_ok=True)
        mpath.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        result["manifest_file"] = str(mpath)
    return result


def _expand(patterns: Sequence[str]) -> List[str]:
    import glob
    out: List[str] = []
    for pattern in patterns:
        matched = glob.glob(pattern)
        out.extend(matched if matched else [pattern])
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="trajgen.gate")
    p.add_argument("--inputs", nargs="+", required=True)
    p.add_argument("--out", default=None, help="merged JSONL path")
    p.add_argument("--manifest", default=None)
    p.add_argument("--threshold", type=float, default=0.80)
    p.add_argument("--allow-errors", action="store_true")
    args = p.parse_args(argv)
    paths = _expand(args.inputs)
    result = gate(paths, args.out, args.manifest, args.threshold, args.allow_errors)
    print(json.dumps({k: result[k] for k in ("status", "total", "by_category",
                                             "by_difficulty", "by_shape",
                                             "duplicates", "quality", "validation")},
                     indent=2))
    if result.get("merged_file"):
        print("merged:", result["merged_file"], result.get("merged_sha256"))
    if result.get("manifest_file"):
        print("manifest:", result["manifest_file"])
    return 0 if result["status"] == "pass" or args.allow_errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
