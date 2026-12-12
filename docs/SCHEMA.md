# Schemas

## v1 — `corpus-v1` (one-shot)

One JSON object per line in `train.jsonl`.

| Field | Type | Notes |
|---|---|---|
| `id` | string | `B01#002`–`B65#046` |
| `schema_version` | string | `corpus-v1` |
| `user_prompt` | string | single user request |
| `assistant_response` | string | teacher answer; code fences where relevant |
| `teacher_model` | string | `DeepSeek-V4.1-Flash-1017` |
| `source_type` | string | `Tokenrouter` |
| `task_category` | string | 18 categories |
| `difficulty` | string | `easy`, `medium`, `hard`, `expert` |
| `human_approved` | bool | `false` in this release |
| `verification_status` | string | `unverified` in this release |
| `tags` | string[] | 3–5 tags |
| `gate_evidence` | string | `format_only`, `executed_pass`, `explanation_only` |
| `source_batch` | string | `B01`–`B65` |

`train.parquet` adds `messages`:
`[{role: "user", content: ...}, {role: "assistant", content: ...}]`.

## v2/v3/v4 — `trajectory-v1` (multi-turn, tool-using)

One JSON object per line in `train.jsonl`.

| Field | Type | Notes |
|---|---|---|
| `id` | string | v2 `TRJ-0001`–`TRJ-5200`; v3 `TRJ-5201`–`TRJ-10200`; v4 `TRJ-11001`–`TRJ-14000` |
| `schema_version` | string | `trajectory-v1` |
| `record_type` | string | `trajectory` |
| `task_category` | string | 12 v2 categories; 12 v3 categories; 7 v4 categories |
| `difficulty` | string | `easy`, `medium`, `hard`, `expert` |
| `record_shape` | string | `tool_trajectory`, `multi_turn`, `single_turn`, `verification` |
| `source_type` | string | `Tokenrouter` |
| `teacher_model` | string | `DeepSeek-V4.1-Flash-1017` |
| `human_approved` | bool | `false` |
| `verification_status` | string | `unverified` |
| `verification` | object | `{"status": "not_executed", "checks": []}` |
| `tags` | string[] | 3–6 tags |
| `environment` | object | `image`, `workdir`, `network`, `seed` |
| `tools` | object[] | typed function declarations |
| `constraints` | string[] | optional; required for instruction-following |
| `messages` | object[] | system → user → assistant/tool turns |
| `outcome` | object | `status`, `termination_reason`, `steps`, `tool_calls`, `final_answer` |

Message rules:

- first message is `system`; exactly one `user`;
- v3 may include `developer` messages after the system message. The Qwen3.5
  chat template accepts only `system/user/assistant/tool`; merge developer
  content into the leading system message before rendering;
- assistant messages have non-empty `content` or `tool_calls`;
- each tool call has a unique id, declared tool name, object arguments;
- each tool result has the matching `tool_call_id` and same name;
- final assistant has content and no pending calls;
- `outcome.steps` equals assistant messages;
- `outcome.tool_calls` equals tool calls;
- `outcome.final_answer` equals the final assistant content.

Every tool result must carry:

```json
"meta": {"exit_code": 0, "truncated": false, "trust": "untrusted", "simulated": true}
```

In v2/v3/v4 parquet, `tags`, `environment`, `tools`, `constraints`, `messages`,
`outcome` and `verification` are JSON strings.
