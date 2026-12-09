"""Recompute data/ship_set_manifest.json from data/ship_set.jsonl.

`audit/v2/tools/gate_batch.py` appends passing records to the ship set but never
touches the manifest, so `total`, `per_batch` and the execution sample go stale
the moment a batch is gated. This script rebuilds exactly those fields from the
JSONL, which is the authority, and leaves every other manifest field alone.

It is deliberately write-once-against-the-jsonl: the JSONL is only ever read, so
running this cannot lose shipped records.

    python scripts/update_ship_manifest.py --dry-run   # show what would change
    python scripts/update_ship_manifest.py             # rewrite the manifest

Never use `audit/v2/tools/ship_set.py` for this. Despite the name, that tool
*rewrites* the ship set from `scope.canonical_files()` -- B01-B14 only, 1,300
records -- and would replace everything shipped since. This script and
`gate_batch.py` are the only ship-set writers, and only `gate_batch.py` writes
the JSONL.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ROOT_MARKER = ROOT / "scripts" / "build_sft_batch.py"
SHIP = ROOT / "data" / "ship_set.jsonl"
MANIFEST = ROOT / "data" / "ship_set_manifest.json"

# Kept from the existing manifest; recomputed fields are listed in RECOMPUTED.
PRESERVED = ("gate", "excluded", "sign_off_covers", "signed_off")
RECOMPUTED = ("total", "per_batch", "execution_sample_size", "execution_sample")


def load_records() -> list[dict]:
    if not SHIP.exists():
        raise SystemExit(f"no ship set at {SHIP}")
    recs = []
    bad = 0
    with SHIP.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                recs.append(json.loads(line))
            except json.JSONDecodeError as exc:
                bad += 1
                print(f"  line {lineno}: not JSON ({exc})")
    if bad:
        raise SystemExit(f"{bad} unparseable line(s); refusing to rewrite the manifest")
    return recs


def recompute(recs: list[dict]) -> dict:
    ids = [r["id"] for r in recs]
    dupes = [i for i, n in collections.Counter(ids).items() if n > 1]

    per_batch = collections.Counter(i.split("#")[0] for i in ids)
    # Same convention the existing manifest uses: every tenth record, not a
    # true 10% sample when the last block is short.
    sample = [r["id"] for i, r in enumerate(recs) if i % 10 == 0]

    return {
        "total": len(recs),
        "per_batch": dict(sorted(per_batch.items())),
        "execution_sample_size": len(sample),
        "execution_sample": sample,
        "_dupes": dupes,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="print the diff and exit without writing")
    ap.add_argument("--note", default=None,
                    help="text to prepend to the manifest note")
    args = ap.parse_args()

    if not ROOT_MARKER.exists():
        raise SystemExit(f"not in the repository root: {ROOT}")

    recs = load_records()
    new = recompute(recs)
    dupes = new.pop("_dupes")

    old = {}
    if MANIFEST.exists():
        old = json.loads(MANIFEST.read_text(encoding="utf-8"))

    print(f"ship set: {SHIP.relative_to(ROOT)} -> {new['total']} records")
    if dupes:
        print(f"WARNING: {len(dupes)} duplicate id(s), first few: {dupes[:5]}")

    changed = {k: (old.get(k), new[k]) for k in RECOMPUTED if old.get(k) != new[k]}
    if changed:
        for k, (before, after) in changed.items():
            if k in ("execution_sample",):
                print(f"  {k}: {len(before or [])} ids -> {len(after)} ids")
            else:
                print(f"  {k}: {before!r} -> {after!r}")
    else:
        print("  manifest already consistent; nothing to change")

    per_batch_sum = sum(new["per_batch"].values())
    if per_batch_sum != new["total"]:
        print(f"WARNING: per_batch sums to {per_batch_sum}, total is {new['total']}")
        return 1

    if args.dry_run:
        print("\ndry run: manifest not written")
        return 0

    manifest = {}
    for key in PRESERVED:
        if key in old:
            manifest[key] = old[key]
    manifest.setdefault("gate", "format-OK AND not denylisted AND (PASS or accepted) AND provenance")
    manifest.update({k: new[k] for k in RECOMPUTED})
    manifest.setdefault("signed_off", False)

    note = old.get("note", "")
    if args.note:
        note = f"{args.note}\n\n{note}".strip()
    if note:
        manifest["note"] = note

    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"\nwrote {MANIFEST.relative_to(ROOT)}")
    print(f"per batch: {manifest['per_batch']}")
    print(f"execution sample: {manifest['execution_sample_size']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
