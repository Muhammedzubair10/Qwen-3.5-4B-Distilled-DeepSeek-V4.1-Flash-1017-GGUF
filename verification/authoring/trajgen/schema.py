"""Validation for ``trajectory-v1`` records.

The old nine-key corpus cannot represent a tool call with a tool result, so
trajectory records get their own schema. This validator is intentionally
strict about sequence structure: a malformed tool pairing is not a cosmetic
defect, it is a training example that teaches the model to invent observations.

No third-party dependency is used, so the gate runs anywhere the repo's Python
runs.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

SCHEMA_VERSION = "trajectory-v1"
RECORD_TYPE = "trajectory"
ALLOWED_ROLES = {"system", "developer", "user", "assistant", "tool"}
ALLOWED_DIFFICULTY = {"easy", "medium", "hard", "expert"}
ALLOWED_SHAPES = {"tool_trajectory", "multi_turn", "single_turn", "verification"}
ALLOWED_STATUS = {"success", "failure", "abstained"}
ALLOWED_TERMINATION = {
    "done", "replanned", "stopped", "budget_exhausted", "blocked",
    "asked_user", "failed", "refused",
}
ALLOWED_VERIFICATION = {"executed", "not_executed", "unverified", "human_reviewed"}

REQUIRED_TOP = (
    "id", "schema_version", "record_type", "task_category", "difficulty",
    "record_shape", "source_type", "teacher_model", "human_approved",
    "verification_status", "tags", "environment", "tools", "messages",
    "outcome", "verification",
)

SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)


def _err(errors: List[str], where: str, message: str) -> None:
    errors.append(f"{where}: {message}")


def _is_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _tool_defs(record: Dict[str, Any], errors: List[str]) -> Dict[str, Dict]:
    tools = record.get("tools")
    if not isinstance(tools, list):
        _err(errors, "tools", "must be a list")
        return {}
    defs: Dict[str, Dict] = {}
    for i, tool in enumerate(tools):
        where = f"tools[{i}]"
        if not isinstance(tool, dict):
            _err(errors, where, "must be an object")
            continue
        if tool.get("type") != "function":
            _err(errors, where + ".type", "must be 'function'")
        fn = tool.get("function")
        if not isinstance(fn, dict):
            _err(errors, where + ".function", "must be an object")
            continue
        name = fn.get("name")
        if not _is_str(name):
            _err(errors, where + ".function.name", "must be a non-empty string")
            continue
        if name in defs:
            _err(errors, where + ".function.name", f"duplicate tool {name!r}")
        params = fn.get("parameters")
        if not isinstance(params, dict) or params.get("type") != "object":
            _err(errors, where + ".function.parameters", "must be an object schema")
            continue
        if not isinstance(params.get("properties", {}), dict):
            _err(errors, where + ".function.parameters.properties", "must be an object")
        required = params.get("required", [])
        if not isinstance(required, list) or any(not isinstance(x, str) for x in required):
            _err(errors, where + ".function.parameters.required", "must be a string list")
        defs[name] = fn
    return defs


def _check_arguments(fn: Dict, args: Any, where: str, errors: List[str]) -> None:
    if not isinstance(args, dict):
        _err(errors, where, "arguments must be an object")
        return
    params = fn.get("parameters") or {}
    props = params.get("properties") or {}
    required = params.get("required") or []
    for key in required:
        if key not in args:
            _err(errors, where, f"missing required argument {key!r}")
    if params.get("additionalProperties") is False:
        for key in args:
            if key not in props:
                _err(errors, where, f"unknown argument {key!r}")
    for key, value in args.items():
        spec = props.get(key)
        if not isinstance(spec, dict):
            continue
        typ = spec.get("type")
        expected = {
            "string": str,
            "integer": int,
            "number": (int, float),
            "boolean": bool,
            "object": dict,
            "array": list,
        }.get(typ)
        if expected is not None:
            if typ in ("integer", "number") and isinstance(value, bool):
                _err(errors, where + "." + key, f"expected {typ}, got bool")
            elif not isinstance(value, expected):
                _err(errors, where + "." + key, f"expected {typ}, got {type(value).__name__}")
    return


def _validate_messages(messages: Any, tools: Dict[str, Dict], errors: List[str]) -> Tuple[int, int, str]:
    """Validate role sequence; return (assistant_steps, tool_calls, final_text)."""
    if not isinstance(messages, list) or not messages:
        _err(errors, "messages", "must be a non-empty list")
        return 0, 0, ""
    if not isinstance(messages[0], dict) or messages[0].get("role") != "system":
        _err(errors, "messages[0]", "must be a system message")

    assistant_steps = 0
    tool_calls = 0
    pending: Dict[str, str] = {}
    seen_user = False
    final_text = ""

    for i, msg in enumerate(messages):
        where = f"messages[{i}]"
        if not isinstance(msg, dict):
            _err(errors, where, "must be an object")
            continue
        role = msg.get("role")
        if role not in ALLOWED_ROLES:
            _err(errors, where + ".role", f"invalid role {role!r}")
            continue

        if role in ("system", "developer"):
            if seen_user:
                _err(errors, where, "system/developer message after the first user turn")
            if msg.get("content") is None:
                _err(errors, where + ".content", "must not be null")
            continue

        if role == "user":
            if seen_user:
                _err(errors, where, "multiple user messages are not allowed in one trajectory")
            seen_user = True
            if not _is_str(msg.get("content")):
                _err(errors, where + ".content", "must be a non-empty string")
            continue

        if role == "assistant":
            if pending:
                _err(errors, where, "assistant message while tool results are still pending")
            assistant_steps += 1
            content = msg.get("content")
            calls = msg.get("tool_calls")
            if calls is not None and not isinstance(calls, list):
                _err(errors, where + ".tool_calls", "must be a list")
                calls = []
            if content is not None and not isinstance(content, str):
                _err(errors, where + ".content", "must be a string or null")
            if not calls and not _is_str(content):
                _err(errors, where, "must have non-empty content or tool_calls")
            ids = set()
            for j, call in enumerate(calls or []):
                cwhere = f"{where}.tool_calls[{j}]"
                if not isinstance(call, dict):
                    _err(errors, cwhere, "must be an object")
                    continue
                cid = call.get("id")
                if not _is_str(cid):
                    _err(errors, cwhere + ".id", "must be a non-empty string")
                    continue
                if cid in ids or cid in pending:
                    _err(errors, cwhere + ".id", f"duplicate or already-pending call id {cid!r}")
                ids.add(cid)
                if call.get("type") != "function":
                    _err(errors, cwhere + ".type", "must be 'function'")
                fn = call.get("function")
                if not isinstance(fn, dict):
                    _err(errors, cwhere + ".function", "must be an object")
                    continue
                name = fn.get("name")
                if name not in tools:
                    _err(errors, cwhere + ".function.name", f"tool {name!r} is not declared")
                    continue
                _check_arguments(tools[name], fn.get("arguments"), cwhere + ".function.arguments", errors)
                pending[cid] = name
                tool_calls += 1
            if not calls:
                final_text = content or ""
            continue

        if role == "tool":
            cid = msg.get("tool_call_id")
            if not _is_str(cid):
                _err(errors, where + ".tool_call_id", "must be a non-empty string")
                continue
            if cid not in pending:
                _err(errors, where + ".tool_call_id", f"no pending call {cid!r}")
                continue
            expected_name = pending[cid]
            if msg.get("name") != expected_name:
                _err(errors, where + ".name", f"expected {expected_name!r}, got {msg.get('name')!r}")
            if not isinstance(msg.get("content"), str):
                _err(errors, where + ".content", "must be a string")
            meta = msg.get("meta")
            if meta is not None and not isinstance(meta, dict):
                _err(errors, where + ".meta", "must be an object")
            pending.pop(cid, None)

    if pending:
        _err(errors, "messages", f"unanswered tool calls: {sorted(pending)}")
    if not messages or messages[-1].get("role") != "assistant":
        _err(errors, "messages", "last message must be assistant")
    elif not _is_str(messages[-1].get("content")):
        _err(errors, "messages", "last assistant message must have non-empty content")
    elif messages[-1].get("tool_calls"):
        _err(errors, "messages", "last assistant message must not request a tool")
    return assistant_steps, tool_calls, final_text


def validate_record(record: Any, where: str = "record") -> List[str]:
    errors: List[str] = []
    if not isinstance(record, dict):
        return [f"{where}: must be an object"]

    for key in REQUIRED_TOP:
        if key not in record:
            _err(errors, where, f"missing required key {key!r}")
    if errors:
        return errors

    rid = record.get("id")
    if not isinstance(rid, str) or not re.fullmatch(r"TRJ-\d{4}", rid):
        _err(errors, "id", "must match TRJ-0001 .. TRJ-5000")
    if record.get("schema_version") != SCHEMA_VERSION:
        _err(errors, "schema_version", f"must be {SCHEMA_VERSION!r}")
    if record.get("record_type") != RECORD_TYPE:
        _err(errors, "record_type", f"must be {RECORD_TYPE!r}")
    if record.get("task_category") not in _CATEGORY_KEYS:
        _err(errors, "task_category", f"unknown category {record.get('task_category')!r}")
    if record.get("difficulty") not in ALLOWED_DIFFICULTY:
        _err(errors, "difficulty", "must be easy/medium/hard/expert")
    if record.get("record_shape") not in ALLOWED_SHAPES:
        _err(errors, "record_shape", f"must be one of {sorted(ALLOWED_SHAPES)}")
    if not _is_str(record.get("source_type")):
        _err(errors, "source_type", "must be a non-empty string")
    if not _is_str(record.get("teacher_model")):
        _err(errors, "teacher_model", "must be a non-empty string")
    if record.get("human_approved") is not False:
        _err(errors, "human_approved", "must be false in generated data")
    if record.get("verification_status") not in ALLOWED_VERIFICATION:
        _err(errors, "verification_status", "must be executed/not_executed/human_reviewed")
    tags = record.get("tags")
    if not isinstance(tags, list) or not tags or any(not _is_str(t) for t in tags):
        _err(errors, "tags", "must be a non-empty list of strings")

    env = record.get("environment")
    if not isinstance(env, dict):
        _err(errors, "environment", "must be an object")
    else:
        if not _is_str(env.get("image")):
            _err(errors, "environment.image", "must be a non-empty string")
        if not _is_str(env.get("workdir")):
            _err(errors, "environment.workdir", "must be a non-empty string")
        if env.get("network") not in ("disabled", "limited", "enabled"):
            _err(errors, "environment.network", "must be disabled/limited/enabled")
        if not _is_int(env.get("seed")):
            _err(errors, "environment.seed", "must be an integer")

    tools = _tool_defs(record, errors)
    steps, calls, _ = _validate_messages(record.get("messages"), tools, errors)

    constraints = record.get("constraints", [])
    if not isinstance(constraints, list) or any(not _is_str(c) for c in constraints):
        _err(errors, "constraints", "must be a list of strings")
    if record.get("task_category") == "instruction-following" and len(constraints) < 3:
        _err(errors, "constraints", "instruction-following needs at least 3 constraints")

    outcome = record.get("outcome")
    if not isinstance(outcome, dict):
        _err(errors, "outcome", "must be an object")
    else:
        if outcome.get("status") not in ALLOWED_STATUS:
            _err(errors, "outcome.status", "must be success/failure/abstained")
        if outcome.get("termination_reason") not in ALLOWED_TERMINATION:
            _err(errors, "outcome.termination_reason", "invalid termination reason")
        if not _is_int(outcome.get("steps")):
            _err(errors, "outcome.steps", "must be an integer")
        elif outcome.get("steps") != steps:
            _err(errors, "outcome.steps", f"must equal assistant messages ({steps})")
        if not _is_int(outcome.get("tool_calls")):
            _err(errors, "outcome.tool_calls", "must be an integer")
        elif outcome.get("tool_calls") != calls:
            _err(errors, "outcome.tool_calls", f"must equal tool calls ({calls})")
        if not _is_str(outcome.get("final_answer")):
            _err(errors, "outcome.final_answer", "must be a non-empty string")

    verification = record.get("verification")
    if not isinstance(verification, dict):
        _err(errors, "verification", "must be an object")
    else:
        vstatus = verification.get("status")
        if vstatus not in ("executed", "not_executed", "human_reviewed"):
            _err(errors, "verification.status", "must be executed/not_executed/human_reviewed")
        if vstatus == "executed":
            checks = verification.get("checks")
            if not isinstance(checks, list) or not checks:
                _err(errors, "verification.checks", "executed records need checks")
            else:
                for i, check in enumerate(checks):
                    if not isinstance(check, dict) or not _is_str(check.get("name")):
                        _err(errors, f"verification.checks[{i}]", "must have a name")
                    elif not isinstance(check.get("passed"), bool):
                        _err(errors, f"verification.checks[{i}]", "must have passed: bool")
            if record.get("verification_status") != "executed":
                _err(errors, "verification_status", "must be executed when verification.status is executed")
        if vstatus == "not_executed" and record.get("verification_status") != "unverified":
            _err(errors, "verification_status", "must be unverified when not executed")
        if vstatus == "human_reviewed" and record.get("verification_status") != "human_reviewed":
            _err(errors, "verification_status", "must be human_reviewed when human_reviewed")

    shape = record.get("record_shape")
    if shape == "tool_trajectory" and calls < 2:
        _err(errors, "record_shape", "tool_trajectory needs at least 2 tool calls")
    if shape == "single_turn" and steps > 2:
        _err(errors, "record_shape", "single_turn must have at most 2 assistant messages")
    if shape == "multi_turn" and steps < 2:
        _err(errors, "record_shape", "multi_turn needs at least 2 assistant messages")

    cat = record.get("task_category")
    if cat == "terminal-environment" and calls < 1:
        _err(errors, "task_category", "terminal-environment needs a tool call")
    if cat == "agentic-planning-tool" and calls < 2:
        _err(errors, "task_category", "agentic-planning-tool needs at least 2 tool calls")
    if cat == "codebase-scale" and calls < 2:
        _err(errors, "task_category", "codebase-scale needs at least 2 tool calls")
    if cat in ("evidence-based-debugging", "data-analysis-sql",
               "incident-reliability") and calls < 1:
        _err(errors, "task_category", f"{cat} needs at least one tool call")
    if cat == "metacognitive-control":
        if steps < 2:
            _err(errors, "task_category", "metacognitive-control needs at least 2 assistant messages")
        if outcome and outcome.get("termination_reason") not in ("replanned", "stopped", "done", "budget_exhausted"):
            _err(errors, "outcome.termination_reason",
                 "metacognitive-control must end replanned/stopped/done/budget_exhausted")

    blob = json.dumps(record, ensure_ascii=False)
    for pattern in SECRET_PATTERNS:
        match = pattern.search(blob)
        if match:
            _err(errors, "secret_scan", f"possible secret ({pattern.pattern[:20]}...)")
            break
    return errors


_CATEGORY_KEYS = {
    "metacognitive-control", "instruction-following", "agentic-planning-tool",
    "terminal-environment", "codebase-scale", "evidence-based-debugging",
    "data-analysis-sql", "quantitative-reasoning", "specification-ambiguity",
    "calibration-abstention", "incident-reliability", "security-judgment",
}


def validate_file(path: str | Path) -> Tuple[int, List[str]]:
    p = Path(path)
    count = 0
    errors: List[str] = []
    if not p.exists():
        return 0, [f"{p}: does not exist"]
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
            for err in validate_record(rec, where=f"{p}:{lineno}"):
                errors.append(err)
    return count, errors


def iter_records(paths: Sequence[str | Path]) -> Iterable[Dict]:
    for path in paths:
        with Path(path).open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    yield json.loads(line)
