"""Zero-dependency MCP JSON-RPC 2.0 stdio server & MCP App host for Conversation Forker."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

# Ensure sibling modules under server/ are importable regardless of cwd
_SERVER_DIR = Path(__file__).resolve().parent
_PLUGIN_ROOT = _SERVER_DIR.parent
if str(_SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(_SERVER_DIR))

from fork_store import ForkStore, validate_fork_id  # noqa: E402
from transcript_parser import TranscriptRepository  # noqa: E402

APP_URI = "ui://conversation-forker/app.html"
UI_MIME_TYPE = "text/html;profile=mcp-app"
DEFAULT_PROTOCOL_VERSION = "2025-03-26"
SNAPSHOT_URI_PREFIX = "fork://snapshots/"


def _default_data_dir() -> Path:
    return Path.home() / ".gemini" / "antigravity" / "scratch" / "conversation-forker-data"


def _resolve_app_html_path() -> Path:
    env_override = os.environ.get("AGY_FORKER_APP_HTML", "").strip()
    if env_override:
        return Path(env_override).expanduser()
    return _PLUGIN_ROOT / "ui" / "dist" / "app.html"


def _tool_definitions() -> list[dict[str, Any]]:
    app_only = {"ui": {"visibility": ["app"]}}
    return [
        {
            "name": "open_forker",
            "title": "Conversation Forker",
            "description": (
                "Open the interactive Conversation Forker timeline UI in the Antigravity side pane "
                "or sidebar so the user can pick any conversation and turn to fork into a new "
                "in-project conversation with inherited memory."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "conversation_id": {
                        "type": "string",
                        "description": "Optional conversation ID to pre-select in the timeline.",
                    },
                    "source": {
                        "type": "string",
                        "enum": ["all", "app", "cli"],
                        "description": "Conversation source filter (default: all).",
                    },
                    "upto_turn": {
                        "type": "integer",
                        "minimum": 1,
                        "description": "Optional 1-based turn cutoff to pre-select.",
                    },
                    "mode": {
                        "type": "string",
                        "enum": ["smart", "compact", "full"],
                        "description": "Memory inheritance mode (default: smart).",
                    },
                    "branch_prompt": {
                        "type": "string",
                        "description": "Optional starter prompt for the forked branch.",
                    },
                },
                "additionalProperties": False,
            },
            "_meta": {
                "ui": {"resourceUri": APP_URI},
                "com.google.antigravity/ui": {
                    "entrypoints": [
                        {"type": "aux_pane", "title": "Conversation Forker"},
                        {"type": "global", "title": "Conversation Forker"},
                    ]
                },
            },
        },
        {
            "name": "fork_conversation_snapshot",
            "title": "Create Conversation Fork Snapshot",
            "description": (
                "Create and persist a turn-sliced conversation memory snapshot and return both the "
                "saved file path and a ready-to-use fork prompt for starting a secondary branch."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "conversation_id": {
                        "type": "string",
                        "description": "Source conversation UUID/ID to fork from.",
                    },
                    "source": {
                        "type": "string",
                        "enum": ["all", "app", "cli"],
                        "description": "Optional source hint (app or cli).",
                    },
                    "upto_turn": {
                        "type": "integer",
                        "minimum": 1,
                        "description": "1-based turn number to slice through (defaults to latest turn).",
                    },
                    "mode": {
                        "type": "string",
                        "enum": ["smart", "compact", "full"],
                        "description": "smart (balanced), compact (low token), or full (verbatim).",
                    },
                    "branch_prompt": {
                        "type": "string",
                        "description": "Instructions for the new forked conversation.",
                    },
                    "include_thinking": {
                        "type": "boolean",
                        "description": "Whether to include model thinking blocks (default: false).",
                    },
                    "include_tool_outputs": {
                        "type": "boolean",
                        "description": "Whether to include tool execution outputs (default: true).",
                    },
                    "confirm_only": {
                        "type": "boolean",
                        "description": "Ask the new conversation to confirm memory inheritance before acting.",
                    },
                },
                "required": ["conversation_id"],
                "additionalProperties": False,
            },
        },
        {
            "name": "app_list_conversations",
            "title": "List Conversations",
            "description": "App-only: list App and CLI conversations from local brain directories.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "source": {"type": "string", "enum": ["all", "app", "cli"]},
                    "include_subagents": {"type": "boolean"},
                    "query": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                "additionalProperties": False,
            },
            "_meta": app_only,
        },
        {
            "name": "app_get_conversation_turns",
            "title": "Get Conversation Turns",
            "description": "App-only: inspect turn-by-turn summaries for a conversation.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "conversation_id": {"type": "string"},
                    "source": {"type": "string", "enum": ["all", "app", "cli"]},
                },
                "required": ["conversation_id"],
                "additionalProperties": False,
            },
            "_meta": app_only,
        },
        {
            "name": "app_get_turn_detail",
            "title": "Get Turn Detail",
            "description": "App-only: inspect full untruncated details of a single turn.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "conversation_id": {"type": "string"},
                    "turn_index": {"type": "integer", "minimum": 1},
                    "source": {"type": "string", "enum": ["all", "app", "cli"]},
                },
                "required": ["conversation_id", "turn_index"],
                "additionalProperties": False,
            },
            "_meta": app_only,
        },
        {
            "name": "app_create_fork_snapshot",
            "title": "Create Fork Snapshot",
            "description": "App-only: slice transcript up to turn K, persist snapshot, and generate fork prompt.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "conversation_id": {"type": "string"},
                    "source": {"type": "string", "enum": ["all", "app", "cli"]},
                    "upto_turn": {"type": "integer", "minimum": 1},
                    "mode": {"type": "string", "enum": ["smart", "compact", "full"]},
                    "branch_prompt": {"type": "string"},
                    "include_thinking": {"type": "boolean"},
                    "include_tool_outputs": {"type": "boolean"},
                    "confirm_only": {"type": "boolean"},
                },
                "required": ["conversation_id"],
                "additionalProperties": False,
            },
            "_meta": app_only,
        },
        {
            "name": "app_record_fork_result",
            "title": "Record Fork Result",
            "description": "App-only: store child conversation ID returned by host after launching fork.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "fork_id": {"type": "string"},
                    "child_conversation_id": {"type": "string"},
                    "status": {"type": "string"},
                },
                "required": ["fork_id", "status"],
                "additionalProperties": False,
            },
            "_meta": app_only,
        },
        {
            "name": "app_list_forks",
            "title": "List Fork Lineage",
            "description": "App-only: list saved fork records and snapshot paths.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "parent_conversation_id": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 200},
                },
                "additionalProperties": False,
            },
            "_meta": app_only,
        },
        {
            "name": "app_delete_fork",
            "title": "Delete Fork Snapshot",
            "description": "App-only: delete a saved fork snapshot and its lineage entry.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "fork_id": {"type": "string"},
                },
                "required": ["fork_id"],
                "additionalProperties": False,
            },
            "_meta": app_only,
        },
    ]


class ConversationForkerServer:
    """Handles MCP JSON-RPC 2.0 requests for Conversation Forker."""

    def __init__(self, data_dir: str | Path | None = None) -> None:
        self.repo = TranscriptRepository()
        self.store = ForkStore(data_dir or _default_data_dir())

    def _call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "open_forker":
            return self._handle_open_forker(args)
        if name == "fork_conversation_snapshot":
            return self._handle_create_snapshot(args, include_fork_message_in_text=True)
        if name == "app_list_conversations":
            return self._handle_list_conversations(args)
        if name == "app_get_conversation_turns":
            return self._handle_get_turns(args)
        if name == "app_get_turn_detail":
            return self._handle_get_turn_detail(args)
        if name == "app_create_fork_snapshot":
            return self._handle_create_snapshot(args, include_fork_message_in_text=False)
        if name == "app_record_fork_result":
            return self._handle_record_fork_result(args)
        if name == "app_list_forks":
            return self._handle_list_forks(args)
        if name == "app_delete_fork":
            return self._handle_delete_fork(args)
        raise ValueError(f"Unknown tool: {name}")

    def _handle_open_forker(self, args: dict[str, Any]) -> dict[str, Any]:
        source = str(args.get("source") or "all")
        conv_id = str(args.get("conversation_id") or "").strip()
        conversations = self.repo.list_conversations(
            source=source, include_subagents=False, limit=60
        )

        selected_detail: dict[str, Any] | None = None
        target_id = conv_id or (conversations[0]["conversation_id"] if conversations else "")
        if target_id:
            try:
                selected_detail = self.repo.get_conversation_turns(
                    target_id, source=None if source == "all" else source
                )
                # Ensure selected conversation appears in the list if older than top 60
                if not any(c["conversation_id"] == target_id for c in conversations):
                    conversations.insert(0, selected_detail["conversation"])
            except Exception as exc:
                selected_detail = {"error": str(exc), "conversation_id": target_id}

        forks = self.store.list_forks(limit=25)
        structured = {
            "conversations": conversations,
            "selected": selected_detail,
            "forks": forks,
            "initial_options": {
                "source": source,
                "upto_turn": args.get("upto_turn"),
                "mode": args.get("mode") or "smart",
                "branch_prompt": args.get("branch_prompt") or "",
            },
        }
        summary = (
            f"Loaded Conversation Forker ({len(conversations)} conversations"
            + (
                f", active={target_id[:8]} with {selected_detail.get('total_turns', 0)} turns"
                if isinstance(selected_detail, dict) and "total_turns" in selected_detail
                else ""
            )
            + ")."
        )
        return {
            "content": [{"type": "text", "text": summary}],
            "structuredContent": structured,
        }

    def _handle_list_conversations(self, args: dict[str, Any]) -> dict[str, Any]:
        source = str(args.get("source") or "all")
        include_subagents = bool(args.get("include_subagents", False))
        query = str(args.get("query") or "")
        limit = int(args.get("limit") or 60)
        conversations = self.repo.list_conversations(
            source=source,
            include_subagents=include_subagents,
            query=query,
            limit=limit,
        )
        return {
            "content": [
                {"type": "text", "text": f"Found {len(conversations)} conversations."}
            ],
            "structuredContent": {"conversations": conversations},
        }

    def _handle_get_turns(self, args: dict[str, Any]) -> dict[str, Any]:
        conv_id = str(args["conversation_id"])
        source = args.get("source")
        detail = self.repo.get_conversation_turns(
            conv_id, source=None if source in (None, "", "all") else str(source)
        )
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Conversation {conv_id[:8]} has {detail['total_turns']} turn(s).",
                }
            ],
            "structuredContent": detail,
        }

    def _handle_get_turn_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        conv_id = str(args["conversation_id"])
        turn_index = int(args["turn_index"])
        source = args.get("source")
        detail = self.repo.get_turn_detail(
            conv_id,
            turn_index,
            source=None if source in (None, "", "all") else str(source),
            resolve_full=True,
        )
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Loaded turn {turn_index} of conversation {conv_id[:8]}.",
                }
            ],
            "structuredContent": detail,
        }

    def _handle_create_snapshot(
        self, args: dict[str, Any], *, include_fork_message_in_text: bool
    ) -> dict[str, Any]:
        conv_id = str(args["conversation_id"])
        source = args.get("source")
        upto_turn = args.get("upto_turn")
        mode = str(args.get("mode") or "smart")
        branch_prompt = str(args.get("branch_prompt") or "")
        include_thinking = bool(args.get("include_thinking", False))
        include_tool_outputs = bool(args.get("include_tool_outputs", True))
        confirm_only = bool(args.get("confirm_only", False))

        # Determine fork_id and target file path beforehand so fork_message references exact path
        turns_info = self.repo.get_conversation_turns(
            conv_id, source=None if source in (None, "", "all") else str(source)
        )
        total_turns = max(1, int(turns_info["total_turns"]))
        cutoff = total_turns if upto_turn is None else min(max(1, int(upto_turn)), total_turns)
        fork_id = self.store.generate_fork_id(conv_id, cutoff)
        snap_path = self.store.snapshot_path(fork_id)
        snap_uri = f"{SNAPSHOT_URI_PREFIX}{fork_id}.md"

        built = self.repo.build_fork_payload(
            conversation_id=conv_id,
            source=None if source in (None, "", "all") else str(source),
            upto_turn=cutoff,
            mode=mode,
            branch_prompt=branch_prompt,
            include_thinking=include_thinking,
            include_tool_outputs=include_tool_outputs,
            confirm_only=confirm_only,
            fork_id=fork_id,
            snapshot_path=snap_path,
            snapshot_uri=snap_uri,
        )

        record = self.store.save_fork(
            fork_id=fork_id,
            parent_conversation_id=built["parent_conversation_id"],
            parent_title=built["parent_title"],
            parent_source=built["parent_source"],
            upto_turn=built["upto_turn"],
            total_turns=built["total_turns"],
            mode=built["mode"],
            branch_prompt=branch_prompt,
            snapshot_markdown=built["snapshot_markdown"],
            files_touched=built["files_touched"],
            confirm_only=built["confirm_only"],
        )

        structured = {
            "fork_id": fork_id,
            "record": record,
            "snapshot_path": str(snap_path),
            "snapshot_uri": snap_uri,
            "delivery_mode": built["delivery_mode"],
            "snapshot_bytes": built["snapshot_bytes"],
            "fork_message_chars": built["fork_message_chars"],
            "fork_message": built["fork_message"],
        }

        if include_fork_message_in_text:
            text_out = (
                f"Saved fork snapshot `{fork_id}` (Turns 1..{built['upto_turn']}/{built['total_turns']}).\n"
                f"Snapshot file: `{snap_path}` (`{snap_uri}`)\n\n"
                f"--- FORK PROMPT ---\n{built['fork_message']}"
            )
        else:
            text_out = (
                f"Created fork snapshot {fork_id} (Turns 1..{built['upto_turn']}/{built['total_turns']}, "
                f"{built['snapshot_bytes']} bytes)."
            )

        return {
            "content": [{"type": "text", "text": text_out}],
            "structuredContent": structured,
        }

    def _handle_record_fork_result(self, args: dict[str, Any]) -> dict[str, Any]:
        fork_id = str(args["fork_id"])
        child_id = str(args.get("child_conversation_id") or "").strip() or None
        status = str(args.get("status") or "launched")
        updated = self.store.update_fork_child(fork_id, child_id, status=status)
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Updated fork {fork_id} -> status={status}, child={child_id or 'none'}.",
                }
            ],
            "structuredContent": {"record": updated, "forks": self.store.list_forks(limit=25)},
        }

    def _handle_list_forks(self, args: dict[str, Any]) -> dict[str, Any]:
        parent_id = args.get("parent_conversation_id")
        limit = int(args.get("limit") or 50)
        forks = self.store.list_forks(
            parent_conversation_id=str(parent_id) if parent_id else None, limit=limit
        )
        return {
            "content": [{"type": "text", "text": f"Listed {len(forks)} fork record(s)."}],
            "structuredContent": {"forks": forks},
        }

    def _handle_delete_fork(self, args: dict[str, Any]) -> dict[str, Any]:
        fork_id = str(args["fork_id"])
        deleted = self.store.delete_fork(fork_id)
        forks = self.store.list_forks(limit=25)
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"{'Deleted' if deleted else 'Not found:'} {fork_id}",
                }
            ],
            "structuredContent": {"deleted": deleted, "fork_id": fork_id, "forks": forks},
        }

    def _read_resource(self, uri: str) -> dict[str, Any]:
        if uri == APP_URI:
            html_path = _resolve_app_html_path()
            if not html_path.is_file():
                raise FileNotFoundError(
                    f"MCP App UI bundle not found at {html_path}. Run `npm run build` inside ui/."
                )
            html_text = html_path.read_text(encoding="utf-8")
            return {
                "contents": [
                    {
                        "uri": APP_URI,
                        "mimeType": UI_MIME_TYPE,
                        "text": html_text,
                        "_meta": {"ui": {"prefersBorder": False}},
                    }
                ]
            }

        if uri.startswith(SNAPSHOT_URI_PREFIX):
            raw_id = uri[len(SNAPSHOT_URI_PREFIX) :]
            if raw_id.endswith(".md"):
                raw_id = raw_id[:-3]
            fork_id = validate_fork_id(raw_id)
            md_text = self.store.get_snapshot(fork_id)
            return {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "text/markdown",
                        "text": md_text,
                    }
                ]
            }

        raise FileNotFoundError(f"Unknown resource URI: {uri}")

    def handle_request(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

        # Notifications have no id and expect no reply
        if req_id is None:
            return None

        def ok(result: dict[str, Any]) -> dict[str, Any]:
            return {"jsonrpc": "2.0", "id": req_id, "result": result}

        def err(code: int, message: str) -> dict[str, Any]:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": code, "message": message},
            }

        try:
            if method == "initialize":
                client_ver = str(params.get("protocolVersion") or DEFAULT_PROTOCOL_VERSION)
                return ok(
                    {
                        "protocolVersion": client_ver,
                        "capabilities": {
                            "tools": {},
                            "resources": {},
                        },
                        "serverInfo": {
                            "name": "conversation-forker",
                            "version": "1.0.1",
                        },
                    }
                )
            if method == "ping":
                return ok({})
            if method == "tools/list":
                return ok({"tools": _tool_definitions()})
            if method == "tools/call":
                tool_name = str(params.get("name") or "")
                tool_args = params.get("arguments")
                if not isinstance(tool_args, dict):
                    tool_args = {}
                try:
                    result = self._call_tool(tool_name, tool_args)
                    return ok(result)
                except Exception as exc:
                    return ok(
                        {
                            "isError": True,
                            "content": [{"type": "text", "text": f"Error: {exc}"}],
                        }
                    )
            if method == "resources/list":
                resources: list[dict[str, Any]] = [
                    {
                        "uri": APP_URI,
                        "name": "Conversation Forker UI",
                        "description": "Interactive timeline UI for forking Antigravity conversations.",
                        "mimeType": UI_MIME_TYPE,
                        "_meta": {"ui": {"prefersBorder": False}},
                    }
                ]
                for rec in self.store.list_forks(limit=30):
                    if rec.get("snapshot_exists"):
                        resources.append(
                            {
                                "uri": rec["snapshot_uri"],
                                "name": f"Fork Snapshot {rec['fork_id']}",
                                "description": f"Parent {rec['parent_conversation_id'][:8]} up to Turn {rec['upto_turn']}",
                                "mimeType": "text/markdown",
                            }
                        )
                return ok({"resources": resources})
            if method == "resources/read":
                uri = str(params.get("uri") or "")
                return ok(self._read_resource(uri))

            return err(-32601, f"Method not found: {method}")
        except Exception as exc:
            return err(-32603, str(exc))


def _read_stdio_message(stdin_buf: Any) -> tuple[dict[str, Any] | None, str]:
    """Read one JSON-RPC message over stdio (supports newline JSON and Content-Length framing)."""
    while True:
        line = stdin_buf.readline()
        if not line:
            return None, "newline"
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(b"content-length:"):
            length = int(stripped.split(b":", 1)[1].strip())
            # Consume remaining headers up to blank line
            while True:
                hdr = stdin_buf.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stdin_buf.read(length)
            if not body:
                return None, "lsp"
            return json.loads(body.decode("utf-8")), "lsp"
        return json.loads(stripped.decode("utf-8")), "newline"


def _write_stdio_message(stdout_buf: Any, payload: dict[str, Any], framing: str) -> None:
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if framing == "lsp":
        header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
        stdout_buf.write(header + encoded)
    else:
        stdout_buf.write(encoded + b"\n")
    stdout_buf.flush()


def run_stdio(data_dir: str | Path | None = None) -> None:
    server = ConversationForkerServer(data_dir=data_dir)
    stdin_buf = sys.stdin.buffer
    stdout_buf = sys.stdout.buffer
    while True:
        try:
            msg, framing = _read_stdio_message(stdin_buf)
        except Exception as exc:
            sys.stderr.write(f"[conversation-forker] parse error: {exc}\n")
            sys.stderr.flush()
            continue
        if msg is None:
            break
        resp = server.handle_request(msg)
        if resp is not None:
            _write_stdio_message(stdout_buf, resp, framing)


def main() -> None:
    parser = argparse.ArgumentParser(description="Antigravity Conversation Forker MCP Server")
    parser.add_argument(
        "--data-dir",
        default="",
        help="Persistent directory for fork snapshots and lineage index",
    )
    args = parser.parse_args()
    data_dir = Path(args.data_dir) if args.data_dir.strip() else _default_data_dir()
    run_stdio(data_dir=data_dir)


if __name__ == "__main__":
    main()
