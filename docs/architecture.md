# Architecture: Antigravity Conversation Forker

## 1. High-Level Flow

```text
Antigravity Desktop App (Host)
  │
  ├── Side Pane "+" / Global Sidebar / Chat Skill
  │     └── calls MCP tool: open_forker({})
  │           (_meta.ui.resourceUri = "ui://conversation-forker/app.html")
  │
  ├── Reads UI resource: ui://conversation-forker/app.html
  │     (single self-contained HTML bundled by esbuild + @modelcontextprotocol/ext-apps)
  │
  └── Isolated MCP App Iframe <── postMessage JSON-RPC ──> Host
        │                                                    │
        ├── callServerTool("app_get_conversation_turns") ───▶ server/mcp_server.py
        │                                                        ├── server/transcript_parser.py
        │                                                        │     ├── ~/.gemini/antigravity/brain/*/transcript.jsonl
        │                                                        │     ├── ~/.gemini/antigravity-cli/brain/*/transcript.jsonl
        │                                                        │     └── streams transcript_full.jsonl only for truncated steps
        │                                                        └── server/fork_store.py
        │                                                              └── ${PLUGIN_DATA}/forks/<fork_id>.md + index.json
        │
        ├── callServerTool("app_create_fork_snapshot") ────▶ slices Turns 1..K strictly, saves lossless .md, builds fork_message
        │
        ├── app.request("ui/message", { _meta: {"com.google.antigravity/message": {"target": "new"}} })
        │     └── Host launches a brand-new conversation in the SAME project and returns { _meta: { conversationId } }
        │
        └── callServerTool("app_record_fork_result") ──────▶ updates lineage index.json with child conversationId
```

## 2. Transcript Slicing & Truncation Resolution

Antigravity logs every conversation under:
- Desktop App: `~/.gemini/antigravity/brain/<conversation-id>/.system_generated/logs/transcript.jsonl`
- CLI (`agy`): `~/.gemini/antigravity-cli/brain/<conversation-id>/.system_generated/logs/transcript.jsonl`

Key structural facts verified against real Antigravity logs:
1. Main user conversations start with `type == "USER_INPUT"` and `source == "USER_EXPLICIT"`, whereas delegated internal subagent runs start with `type == "SYSTEM_MESSAGE"` (`source == "SYSTEM"`). `list_conversations` caches header inspections by `(path, mtime_ns, size)` so scanning 500+ directories stays fast.
2. Each `USER_INPUT` step opens a new 1-based **Turn**, aggregating subsequent `PLANNER_RESPONSE`, `GENERIC` (tool results), and `SYSTEM_MESSAGE` records until the next `USER_INPUT`.
3. Large steps in `transcript.jsonl` carry `"truncated_fields": [...]`. When `get_turn_detail` or `build_fork_payload` needs full text for specific steps inside `1..K`, `_load_full_steps` streams `transcript_full.jsonl` line-by-line until only those `step_index` records are collected.
4. Slicing strictly takes `turns[:cutoff]` before rendering snapshots or fork messages, guaranteeing that post-cutoff turns (`K+1..N`) cannot leak into the forked branch.

## 3. Inline vs. File-Backed Handoff

To stay concise and responsive inside Turn 1 of the child conversation:
- When the rendered memory body is `<= 24,000` characters, it is inlined verbatim inside the `ui/message` prompt alongside the exact `snapshot_path`.
- When larger than `24,000` characters, `build_fork_payload` inlines a complete Turn `1..K` index, touched-files summary, and as many verbatim recent turns as fit within budget, and explicitly instructs the forked agent to call `read_file` on the persisted lossless `${PLUGIN_DATA}/forks/<fork_id>.md` file first.

## 4. Security & CSP Boundaries

- `ui/dist/app.html` bundles all TypeScript and CSS inline with zero external `http(s)://` script, style, or font origins, matching the strict MCP Apps default CSP (`default-src 'none'`).
- Browser storage (`localStorage`, `IndexedDB`, cookies) is never used; all persistent state lives in `${PLUGIN_DATA}/forks/` via server tools with strict `fork_id` regex validation (`^[a-zA-Z0-9_-]{4,64}$`).
