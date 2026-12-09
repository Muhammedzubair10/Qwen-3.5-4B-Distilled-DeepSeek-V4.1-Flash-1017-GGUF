"""Shared helpers for the Phase 2 dataset tooling.

Single source of truth for:
  - schema loading (enums / required fields come from dataset/schemas/dataset_schema.json)
  - JSONL iteration
  - text normalization + duplicate keys (exact & normalized prompt)
  - per-record structural validation (messages, approval, teacher, length sanity)

Stdlib only. Deterministic. No network, no model, no GPU required.
"""

import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

DEFAULT_SCHEMA = Path(__file__).resolve().parent.parent / "dataset" / "schemas" / "dataset_schema.json"

DEFAULT_SCAN_PATHS = [
    "dataset/raw",
    "dataset/reviewed",
    "dataset/approved",
    "dataset/splits/train.jsonl",
    "dataset/splits/validation.jsonl",
    "dataset/splits/test.jsonl",
]

SPLIT_FILES = ("train.jsonl", "validation.jsonl", "test.jsonl")

SPLIT_NAMES = ("train", "validation", "test")

PLACEHOLDER_RE = re.compile(
    r"\b(TODO|FIXME|TBD|XXX+|PLACEHOLDER|LOREM\s+IPSUM|<INSERT|<YOUR_|YOUR_[A-Z_]+|EXAMPLE\s+(RESPONSE|ANSWER|OUTPUT))\b",
    re.IGNORECASE,
)

ISO8601_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$"
)

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{7,63}$")

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,}).*?$", re.MULTILINE)

# Length sanity bounds (chars). Errors are hard, warnings are soft.
USER_MIN_CHARS = 10
USER_WARN_CHARS = 40
USER_MAX_CHARS = 20000
ASSISTANT_MIN_CHARS = 20
ASSISTANT_WARN_CHARS = 50
ASSISTANT_MAX_CHARS = 40000


def out_utf8():
    """Windows consoles default to cp1252; force UTF-8-tolerant output."""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def load_schema(path=None):
    p = Path(path) if path else DEFAULT_SCHEMA
    if not p.exists():
        raise FileNotFoundError(f"schema not found: {p}")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def schema_enums(schema):
    """Extract the enums/consts this tooling enforces, driven by the schema file."""
    props = schema.get("properties", {})
    msgs = props.get("messages", {}).get("items", {}).get("properties", {})
    return {
        "schema_version": props.get("schema_version", {}).get("const"),
        "task_category": props.get("task_category", {}).get("enum", []),
        "difficulty": props.get("difficulty", {}).get("enum", []),
        "approval_status": props.get("approval_status", {}).get("enum", []),
        "verification_status": props.get("verification_status", {}).get("enum", []),
        "source_type": props.get("source", {}).get("properties", {}).get("type", {}).get("enum", []),
        "roles": msgs.get("role", {}).get("enum", []),
    }


def iter_jsonl(path):
    """Yield (lineno, obj|None, raw) per non-empty line; obj=None means parse error."""
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            raw = line.strip()
            if not raw:
                continue
            try:
                yield lineno, json.loads(raw), raw
            except json.JSONDecodeError as e:
                yield lineno, None, f"invalid JSON ({e})"


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def record_hash(record):
    return hashlib.sha256(canonical_json(record).encode("utf-8")).hexdigest()


def normalize_text(text):
    """Deterministic normalization for duplicate/leakage keys.

    NFKC fold, casefold, drop markdown fence markers (keep code bodies),
    collapse all whitespace runs to single spaces.
    """
    t = unicodedata.normalize("NFKC", text)
    t = FENCE_RE.sub(" ", t)
    t = t.casefold()
    t = " ".join(t.split())
    return t


def user_texts(record):
    return [m.get("content", "") for m in record.get("messages", []) if m.get("role") == "user"]


def assistant_texts(record):
    return [m.get("content", "") for m in record.get("messages", []) if m.get("role") == "assistant"]


def prompt_key(record):
    joined = " || ".join(normalize_text(t) for t in user_texts(record))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def record_id(record):
    return record.get("id", f"<no-id@line>")


def approx_tokens(text):
    """Cheap deterministic token estimate (~4 chars/token). Clearly approximate."""
    return max(1, round(len(text) / 4))


def shingles(text, k=5):
    toks = normalize_text(text).split()
    if len(toks) < k:
        return {" ".join(toks)} if toks else set()
    return {" ".join(toks[i : i + k]) for i in range(len(toks) - k + 1)}


def jaccard(a, b):
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


def check_record(record, enums, *, file="<memory>", lineno=0):
    """Validate one record; returns (errors, warnings) with prefixed messages."""
    errors, warnings = [], []
    where = f"{file}:{lineno}"

    def err(msg):
        errors.append(f"[ERROR] {where} {msg}")

    def warn(msg):
        warnings.append(f"[WARN]  {where} {msg}")

    if record is None:
        err("malformed record: not valid JSON")
        return errors, warnings

    if not isinstance(record, dict):
        err("malformed record: JSON value is not an object")
        return errors, warnings

    # ---- required fields / unknown fields ----------------------------------
    required = [
        "id", "schema_version", "task_category", "difficulty", "messages",
        "teacher_model", "approval_status", "human_approved", "verification_status",
        "source", "tags", "created_at",
    ]
    for field in required:
        if field not in record:
            err(f"missing required field: {field}")
    allowed = set(required)
    unknown = sorted(set(record) - allowed)
    if unknown:
        err(f"unknown field(s) not allowed by schema: {', '.join(unknown)}")

    # ---- enums / simple types ----------------------------------------------
    if "id" in record:
        rid = record["id"]
        if not isinstance(rid, str) or not ID_RE.match(rid):
            err(f"id must match {ID_RE.pattern!r}, got {rid!r}")
    if "schema_version" in record:
        want = enums["schema_version"]
        if want is not None and record["schema_version"] != want:
            err(f"schema_version {record['schema_version']!r} != required {want!r}")
    for field in ("task_category", "difficulty", "approval_status", "verification_status"):
        if field in record:
            allowed_vals = enums[field]
            if allowed_vals and record[field] not in allowed_vals:
                err(f"{field} {record[field]!r} not in allowed values {allowed_vals}")
    if "human_approved" in record and not isinstance(record["human_approved"], bool):
        err("human_approved must be a boolean")
    if "created_at" in record:
        ca = record["created_at"]
        if not isinstance(ca, str) or not ISO8601_RE.match(ca):
            err(f"created_at is not ISO 8601: {ca!r}")
    if "teacher_model" in record:
        tm = record["teacher_model"]
        if not isinstance(tm, str) or not tm.strip():
            err("teacher_model must be a non-empty string")
    if "tags" in record:
        tags = record["tags"]
        if not isinstance(tags, list) or not all(isinstance(t, str) and t.strip() for t in tags):
            err("tags must be a list of non-empty strings")
        elif len(tags) != len(set(tags)):
            warn("tags contain duplicates")
    if "source" in record:
        src = record["source"]
        if not isinstance(src, dict):
            err("source must be an object")
        else:
            if "type" not in src:
                err("source.type is required")
            elif enums["source_type"] and src["type"] not in enums["source_type"]:
                err(f"source.type {src['type']!r} not in {enums['source_type']}")
            if "ref" in src and not isinstance(src["ref"], str):
                err("source.ref must be a string when present")

    # ---- messages structure -------------------------------------------------
    if "messages" in record:
        msgs = record["messages"]
        if not isinstance(msgs, list) or len(msgs) < 2:
            err("messages must be a list with at least 2 entries")
        else:
            roles = []
            for i, m in enumerate(msgs):
                if not isinstance(m, dict):
                    err(f"messages[{i}] is not an object")
                    roles.append(None)
                    continue
                role = m.get("role")
                content = m.get("content")
                if role not in enums["roles"]:
                    err(f"messages[{i}].role {role!r} not in {enums['roles']}")
                if not isinstance(content, str) or not content.strip():
                    err(f"messages[{i}].{role} content is empty or not a string")
                roles.append(role)
            # conversation shape rules
            if roles and roles[0] not in ("system", "user"):
                err(f"first message role must be 'system' or 'user', got {roles[0]!r}")
            if roles and roles[-1] != "assistant":
                err(f"last message role must be 'assistant', got {roles[-1]!r}")
            n_system = sum(1 for r in roles if r == "system")
            if n_system > 1:
                err(f"at most one system message allowed, found {n_system}")
            if roles and roles[0] != "system" and "system" in roles:
                err("system message (if present) must be first")
            prev = None
            for i, r in enumerate(roles):
                if r is None:
                    continue
                if r == prev and r is not None and not (i == 1 and roles[0] == "system"):
                    err(f"consecutive messages with the same role {r!r} at index {i}")
                prev = r
            if "user" not in roles:
                err("messages must contain at least one user message")
            if "assistant" not in roles:
                err("messages must contain at least one assistant message")

            # ---- length sanity + placeholders --------------------------------
            user_chars = sum(len(t) for t in user_texts(record) if isinstance(t, str))
            asst_chars = sum(len(t) for t in assistant_texts(record) if isinstance(t, str))
            if user_chars < USER_MIN_CHARS:
                err(f"prompt too short: {user_chars} chars (< {USER_MIN_CHARS})")
            elif user_chars < USER_WARN_CHARS:
                warn(f"prompt short: {user_chars} chars (< {USER_WARN_CHARS})")
            if user_chars > USER_MAX_CHARS:
                err(f"prompt too long: {user_chars} chars (> {USER_MAX_CHARS})")
            if asst_chars < ASSISTANT_MIN_CHARS:
                err(f"response too short: {asst_chars} chars (< {ASSISTANT_MIN_CHARS})")
            elif asst_chars < ASSISTANT_WARN_CHARS:
                warn(f"response short: {asst_chars} chars (< {ASSISTANT_WARN_CHARS})")
            if asst_chars > ASSISTANT_MAX_CHARS:
                err(f"response too long: {asst_chars} chars (> {ASSISTANT_MAX_CHARS})")

            for t in user_texts(record):
                if isinstance(t, str) and PLACEHOLDER_RE.search(t):
                    warn("prompt contains placeholder-like text")
                    break
            for t in assistant_texts(record):
                if isinstance(t, str) and PLACEHOLDER_RE.search(t):
                    err("assistant content contains placeholder-like text (TODO/lorem/etc.)")
                    break

    # ---- approval / verification consistency -------------------------------
    status = record.get("approval_status")
    human = record.get("human_approved")
    verif = record.get("verification_status")
    if status == "approved" and human is not True:
        err("approval_status 'approved' requires human_approved == true")
    if human is True and status != "approved":
        err("human_approved == true requires approval_status 'approved'")
    if status == "approved" and verif == "unverified":
        err("approved record has verification_status 'unverified' (minimum: syntax_checked)")
    if status == "rejected" and verif not in (None, "unverified"):
        warn(f"rejected record carries verification_status {verif!r} (usually irrelevant)")

    return errors, warnings


def resolve_scan_paths(paths):
    """Expand dirs to their *.jsonl files; keep only existing paths; preserve order."""
    out = []
    for p in paths:
        pp = Path(p)
        if pp.is_dir():
            out.extend(sorted(pp.glob("*.jsonl")))
        elif pp.exists():
            out.append(pp)
    # de-dup, preserve order
    seen, res = set(), []
    for p in out:
        key = str(p.resolve())
        if key not in seen:
            seen.add(key)
            res.append(p)
    return res


def load_all(paths, source_of=None):
    """Load records from files/dirs. Returns (records, load_errors) where records
    are dicts of {record, file, lineno, raw_hash}."""
    records, load_errors = [], []
    for path in resolve_scan_paths(paths):
        for lineno, obj, raw in iter_jsonl(path):
            if obj is None:
                load_errors.append(f"[ERROR] {path}:{lineno} malformed record: {raw[:120]}")
                continue
            records.append({"record": obj, "file": str(path), "lineno": lineno})
    return records, load_errors


def cross_split_near_dups(split_records_by_name, threshold=0.85, k=5, max_total=30000):
    """Deterministic cross-split near-duplicate detection.

    Containment test: |A ∩ B| / min(|A|, |B|) >= threshold over token-k shingles
    of the normalized prompt. Uses an inverted shingle index per split pair, so
    it scales far better than a pairwise scan. Returns a sorted list of
    (name_a, id_a, name_b, id_b, score).
    """
    names = sorted(split_records_by_name)
    total = sum(len(v) for v in split_records_by_name.values())
    if total > max_total or len(names) < 2:
        return []
    per_split = {}
    for name in names:
        per_split[name] = [
            (record_id(r["record"]), shingles(" || ".join(user_texts(r["record"])), k=k))
            for r in split_records_by_name[name]
        ]
    len_by = {}
    for name in names:
        for rid, sh in per_split[name]:
            len_by[(name, rid)] = len(sh)

    from collections import Counter

    found = set()
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a_name, b_name = names[i], names[j]
            if len(per_split[a_name]) > len(per_split[b_name]):
                a_name, b_name = b_name, a_name
            index = {}
            for rid, sh in per_split[a_name]:
                for s in sh:
                    index.setdefault(s, []).append(rid)
            for rid_b, sh_b in per_split[b_name]:
                if not sh_b:
                    continue
                overlap = Counter()
                for s in sh_b:
                    for rid_a in index.get(s, ()):
                        overlap[rid_a] += 1
                for rid_a, ov in overlap.items():
                    mn = min(len_by[(a_name, rid_a)], len_by[(b_name, rid_b)])
                    if mn and ov / mn >= threshold:
                        pair = tuple(sorted([(a_name, rid_a), (b_name, rid_b)]))
                        found.add((pair[0][0], pair[0][1], pair[1][0], pair[1][1], round(ov / mn, 3)))
    return sorted(found)


class UnionFind:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def fuzzy_clusters(records, threshold=0.85, k=5):
    """Deterministic near-duplicate clustering via token-k shingle Jaccard.

    O(n^2) pair scan with sorted iteration -> reproducible groups.
    Returns {cluster_root_index: [indices]} over the given records list.
    """
    uf = UnionFind()
    sh = [shingles(" || ".join(user_texts(r["record"])), k=k) for r in records]
    n = len(records)
    for i in range(n):
        uf.find(i)
        for j in range(i + 1, n):
            if jaccard(sh[i], sh[j]) >= threshold:
                uf.union(i, j)
    clusters = {}
    for i in range(n):
        clusters.setdefault(uf.find(i), []).append(i)
    return clusters
