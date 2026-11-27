"""Comprehensive unit, MCP stdio E2E, and UI bundle CSP tests for Conversation Forker."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = REPO_ROOT / "server"
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from fork_store import ForkStore, validate_fork_id  # noqa: E402
from transcript_parser import (  # noqa: E402
    BrainRoot,
    INLINE_FORK_CHAR_BUDGET,
    TranscriptRepository,
)


def _write_jsonl(path: Path, records: list[dict | str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for item in records:
            if isinstance(item, str):
                f.write(item + "\n")
            else:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")


def _make_sample_brains(root: Path) -> tuple[Path, Path]:
    app_brain = root / "app_brain"
    cli_brain = root / "cli_brain"

    # 1. App main conversation with 3 turns + truncated step + malformed line
    conv1_logs = app_brain / "11111111-2222-3333-4444-555555555555" / ".system_generated" / "logs"
    short_records: list[dict | str] = [
        {
            "step_index": 0,
            "source": "USER_EXPLICIT",
            "type": "USER_INPUT",
            "status": "DONE",
            "created_at": "2026-11-22T01:00:00Z",
            "content": "<USER_REQUEST>\nBuild auth middleware in Python.\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nOS: win\n</ADDITIONAL_METADATA>",
        },
        {
            "step_index": 1,
            "source": "MODEL",
            "type": "PLANNER_RESPONSE",
            "status": "DONE",
            "created_at": "2026-11-22T01:00:05Z",
            "model": "gemini-4-neon-xhigh",
            "thinking": "Check existing files before editing.",
            "content": "",
            "tool_calls": [
                {"name": "read_file", "args": {"Path": '"src/auth.py"'}},
            ],
        },
        {
            "step_index": 2,
            "source": "MODEL",
            "type": "GENERIC",
            "status": "DONE",
            "created_at": "2026-11-22T01:00:06Z",
            "content": "TRUNCATED_PREVIEW_ONLY",
            "truncated_fields": ["content"],
        },
        "{not-valid-json-should-be-skipped",
        {
            "step_index": 3,
            "source": "MODEL",
            "type": "PLANNER_RESPONSE",
            "status": "DONE",
            "created_at": "2026-11-22T01:00:10Z",
            "model": "gemini-4-neon-xhigh",
            "content": "Turn 1 answer: inspected src/auth.py and outlined JWT strategy.",
        },
        {
            "step_index": 4,
            "source": "USER_EXPLICIT",
            "type": "USER_INPUT",
            "status": "DONE",
            "created_at": "2026-11-22T01:05:00Z",
            "content": "<USER_REQUEST>\nImplement refresh token rotation.\n</USER_REQUEST>",
        },
        {
            "step_index": 5,
            "source": "MODEL",
            "type": "PLANNER_RESPONSE",
            "status": "DONE",
            "created_at": "2026-11-22T01:05:12Z",
            "model": "gemini-4-neon-xhigh",
            "content": "Turn 2 answer: implemented rotation in src/tokens.py.",
            "tool_calls": [
                {"name": "write_file", "args": {"Path": '"src/tokens.py"'}},
            ],
        },
        {
            "step_index": 6,
            "source": "USER_EXPLICIT",
            "type": "USER_INPUT",
            "status": "DONE",
            "created_at": "2026-11-22T01:10:00Z",
            "content": "<USER_REQUEST>\nSECRET_POST_CUTOFF_TURN3_PROMPT\n</USER_REQUEST>",
        },
        {
            "step_index": 7,
            "source": "MODEL",
            "type": "PLANNER_RESPONSE",
            "status": "DONE",
            "created_at": "2026-11-22T01:10:15Z",
            "model": "gemini-4-neon-xhigh",
            "content": "SECRET_POST_CUTOFF_TURN3_REPLY",
            "tool_calls": [
                {"name": "edit_file", "args": {"Path": '"src/future_only.py"'}},
            ],
        },
    ]
    full_records = list(short_records)
    full_records[2] = {
        "step_index": 2,
        "source": "MODEL",
        "type": "GENERIC",
        "status": "DONE",
        "created_at": "2026-11-22T01:00:06Z",
        "content": "UNTRUNCATED_FULL_FILE_CONTENT_FROM_TRANSCRIPT_FULL",
    }
    _write_jsonl(conv1_logs / "transcript.jsonl", short_records)
    _write_jsonl(conv1_logs / "transcript_full.jsonl", full_records)

    # 2. Internal App subagent conversation (starts with SYSTEM_MESSAGE)
    sub_logs = app_brain / "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee" / ".system_generated" / "logs"
    _write_jsonl(
        sub_logs / "transcript.jsonl",
        [
            {
                "step_index": 0,
                "source": "SYSTEM",
                "type": "SYSTEM_MESSAGE",
                "status": "DONE",
                "created_at": "2026-11-22T02:00:00Z",
                "content": "Internal subagent prompt instructions.",
            },
            {
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "status": "DONE",
                "created_at": "2026-11-22T02:00:04Z",
                "model": "gemini-4-hydrogen-medium",
                "content": "Subagent finished scanning.",
            },
        ],
    )

    # 3. CLI conversation
    cli_logs = cli_brain / "99999999-8888-7777-6666-555555555555" / ".system_generated" / "logs"
    _write_jsonl(
        cli_logs / "transcript.jsonl",
        [
            {
                "step_index": 0,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "status": "DONE",
                "created_at": "2026-11-22T03:00:00Z",
                "content": "<USER_REQUEST>\nOptimize SQL query plan for orders table\n</USER_REQUEST>",
            },
            {
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "status": "DONE",
                "created_at": "2026-11-22T03:00:08Z",
                "model": "gemini-4-argon-high",
                "content": "Added composite index on (customer_id, created_at).",
            },
        ],
    )

    # 4. Huge conversation (> 24,000 chars) to test summary_plus_snapshot_file delivery
    huge_logs = app_brain / "77777777-6666-5555-4444-333333333333" / ".system_generated" / "logs"
    huge_steps: list[dict] = []
    for t in range(12):
        huge_steps.append(
            {
                "step_index": t * 2,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "status": "DONE",
                "created_at": f"2026-11-22T04:{t:02d}:00Z",
                "content": f"<USER_REQUEST>\nHuge Turn {t + 1}: " + ("A" * 1800) + "\n</USER_REQUEST>",
            }
        )
        huge_steps.append(
            {
                "step_index": t * 2 + 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "status": "DONE",
                "created_at": f"2026-11-22T04:{t:02d}:10Z",
                "model": "gemini-4-neon-xhigh",
                "content": f"Huge Reply {t + 1}: " + ("B" * 1800),
            }
        )
    _write_jsonl(huge_logs / "transcript.jsonl", huge_steps)

    return app_brain, cli_brain


class TestConversationForker(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.app_brain, self.cli_brain = _make_sample_brains(self.root)
        self.repo = TranscriptRepository(
            brain_roots=[
                BrainRoot(source="app", path=self.app_brain),
                BrainRoot(source="cli", path=self.cli_brain),
            ]
        )
        self.store = ForkStore(self.root / "data")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_list_filtering_and_subagent_exclusion(self) -> None:
        convs = self.repo.list_conversations(source="all", include_subagents=False)
        ids = {c["conversation_id"] for c in convs}
        self.assertIn("11111111-2222-3333-4444-555555555555", ids)
        self.assertIn("99999999-8888-7777-6666-555555555555", ids)
        self.assertNotIn("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", ids)

        with_subs = self.repo.list_conversations(source="all", include_subagents=True)
        self.assertIn(
            "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            {c["conversation_id"] for c in with_subs},
        )

        cli_only = self.repo.list_conversations(source="cli", include_subagents=False)
        self.assertEqual([c["source"] for c in cli_only], ["cli"])

        searched = self.repo.list_conversations(query="orders table")
        self.assertEqual(len(searched), 1)
        self.assertEqual(searched[0]["conversation_id"], "99999999-8888-7777-6666-555555555555")

    def test_turn_grouping_unquoting_and_full_truncation_resolution(self) -> None:
        turns_data = self.repo.get_conversation_turns("11111111-2222-3333-4444-555555555555")
        self.assertEqual(turns_data["total_turns"], 3)
        t1 = turns_data["turns"][0]
        self.assertEqual(t1["files_touched"], ["src/auth.py"])
        self.assertTrue(t1["has_truncated"])

        detail = self.repo.get_turn_detail("11111111-2222-3333-4444-555555555555", 1)
        self.assertEqual(len(detail["tool_outputs"]), 1)
        self.assertTrue(detail["tool_outputs"][0]["resolved_from_full"])
        self.assertIn(
            "UNTRUNCATED_FULL_FILE_CONTENT_FROM_TRANSCRIPT_FULL",
            detail["tool_outputs"][0]["text"],
        )

    def test_strict_turn_slicing_and_modes(self) -> None:
        cid = "11111111-2222-3333-4444-555555555555"
        for mode in ("smart", "compact", "full"):
            snap_path = self.store.snapshot_path(f"test_{mode}_t2")
            payload = self.repo.build_fork_payload(
                conversation_id=cid,
                upto_turn=2,
                mode=mode,
                branch_prompt="Try session cookies instead of JWT.",
                include_thinking=(mode == "full"),
                include_tool_outputs=True,
                fork_id=f"test_{mode}_t2",
                snapshot_path=snap_path,
                snapshot_uri=f"fork://snapshots/test_{mode}_t2.md",
            )
            self.assertEqual(payload["upto_turn"], 2)
            self.assertEqual(payload["total_turns"], 3)
            self.assertNotIn("SECRET_POST_CUTOFF_TURN3_PROMPT", payload["snapshot_markdown"])
            self.assertNotIn("SECRET_POST_CUTOFF_TURN3_REPLY", payload["snapshot_markdown"])
            self.assertNotIn("src/future_only.py", payload["snapshot_markdown"])
            self.assertNotIn("SECRET_POST_CUTOFF_TURN3_PROMPT", payload["fork_message"])
            self.assertNotIn("SECRET_POST_CUTOFF_TURN3_REPLY", payload["fork_message"])
            self.assertIn("Turn 2 answer", payload["fork_message"])
            self.assertIn("Try session cookies instead of JWT.", payload["fork_message"])

            if mode == "full":
                self.assertIn(
                    "UNTRUNCATED_FULL_FILE_CONTENT_FROM_TRANSCRIPT_FULL",
                    payload["snapshot_markdown"],
                )
                self.assertIn("Check existing files before editing.", payload["snapshot_markdown"])

    def test_large_fork_switches_to_snapshot_file_overflow_mode(self) -> None:
        cid = "77777777-6666-5555-4444-333333333333"
        snap_path = self.store.snapshot_path("huge_test_t12")
        payload = self.repo.build_fork_payload(
            conversation_id=cid,
            upto_turn=12,
            mode="full",
            branch_prompt="",
            confirm_only=True,
            fork_id="huge_test_t12",
            snapshot_path=snap_path,
            snapshot_uri="fork://snapshots/huge_test_t12.md",
        )
        self.assertEqual(payload["delivery_mode"], "summary_plus_snapshot_file")
        self.assertGreater(len(payload["snapshot_markdown"]), INLINE_FORK_CHAR_BUDGET)
        self.assertIn("read_file", payload["fork_message"])
        self.assertIn(str(snap_path), payload["fork_message"])
        self.assertIn("Do **NOT** edit files", payload["fork_message"])

    def test_fork_store_crud_and_path_traversal_protection(self) -> None:
        for bad in ("../escape", "a/b", "a\\b", "", "xx"):
            with self.assertRaises(ValueError):
                validate_fork_id(bad)

        rec = self.store.save_fork(
            parent_conversation_id="11111111-2222-3333-4444-555555555555",
            parent_title="Build auth middleware",
            parent_source="app",
            upto_turn=2,
            total_turns=3,
            mode="smart",
            branch_prompt="Branch B",
            snapshot_markdown="# Snapshot\nBody\n",
            files_touched=["src/auth.py", "src/tokens.py"],
        )
        fid = rec["fork_id"]
        self.assertTrue(Path(rec["snapshot_path"]).is_file())
        self.assertEqual(self.store.get_snapshot(fid), "# Snapshot\nBody\n")

        updated = self.store.update_fork_child(fid, "child-uuid-1234", status="launched")
        self.assertIsNotNone(updated)
        self.assertEqual(updated["child_conversation_id"], "child-uuid-1234")

        listed = self.store.list_forks()
        self.assertEqual(len(listed), 1)
        self.assertTrue(listed[0]["snapshot_exists"])

        self.assertTrue(self.store.delete_fork(fid))
        self.assertFalse(Path(rec["snapshot_path"]).exists())
        self.assertEqual(self.store.list_forks(), [])

    def test_mcp_stdio_end_to_end(self) -> None:
        server_py = SERVER_DIR / "mcp_server.py"
        data_dir = self.root / "mcp_data"
        env = dict(os.environ)
        env["AGY_FORKER_BRAIN_DIRS"] = f"app={self.app_brain}{os.pathsep}cli={self.cli_brain}"

        proc = subprocess.Popen(
            [sys.executable, "-u", str(server_py), "--data-dir", str(data_dir)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        assert proc.stdin and proc.stdout

        def rpc(msg: dict, expect_reply: bool = True) -> dict | None:
            proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
            proc.stdin.flush()
            if not expect_reply:
                return None
            line = proc.stdout.readline()
            self.assertTrue(line, f"EOF waiting for reply to {msg.get('method')}")
            return json.loads(line.decode("utf-8"))

        try:
            init = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
            self.assertEqual(init["result"]["serverInfo"]["name"], "conversation-forker")
            rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, expect_reply=False)

            ping = rpc({"jsonrpc": "2.0", "id": 2, "method": "ping"})
            self.assertEqual(ping["result"], {})

            tools_res = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
            tools = {t["name"]: t for t in tools_res["result"]["tools"]}
            self.assertIn("open_forker", tools)
            self.assertEqual(tools["open_forker"]["_meta"]["ui"]["resourceUri"], "ui://conversation-forker/app.html")
            entrypoints = tools["open_forker"]["_meta"]["com.google.antigravity/ui"]["entrypoints"]
            self.assertEqual({e["type"] for e in entrypoints}, {"aux_pane", "global"})
            self.assertEqual(tools["app_create_fork_snapshot"]["_meta"]["ui"]["visibility"], ["app"])

            res_list = rpc({"jsonrpc": "2.0", "id": 4, "method": "resources/list"})
            uris = [r["uri"] for r in res_list["result"]["resources"]]
            self.assertIn("ui://conversation-forker/app.html", uris)

            ui_read = rpc(
                {"jsonrpc": "2.0", "id": 5, "method": "resources/read", "params": {"uri": "ui://conversation-forker/app.html"}}
            )
            html_content = ui_read["result"]["contents"][0]
            self.assertEqual(html_content["mimeType"], "text/html;profile=mcp-app")
            self.assertIn("Conversation Forker", html_content["text"])

            open_res = rpc(
                {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "open_forker", "arguments": {}}}
            )
            sc = open_res["result"]["structuredContent"]
            self.assertGreaterEqual(len(sc["conversations"]), 2)
            self.assertIsNotNone(sc["selected"])

            snap_res = rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {
                        "name": "app_create_fork_snapshot",
                        "arguments": {
                            "conversation_id": "11111111-2222-3333-4444-555555555555",
                            "upto_turn": 2,
                            "mode": "smart",
                            "branch_prompt": "Test MCP fork",
                        },
                    },
                }
            )
            snap_sc = snap_res["result"]["structuredContent"]
            fid = snap_sc["fork_id"]
            self.assertIn("Test MCP fork", snap_sc["fork_message"])
            self.assertNotIn("SECRET_POST_CUTOFF_TURN3_PROMPT", snap_sc["fork_message"])

            rec_res = rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {
                        "name": "app_record_fork_result",
                        "arguments": {"fork_id": fid, "child_conversation_id": "new-child-999", "status": "launched"},
                    },
                }
            )
            self.assertEqual(rec_res["result"]["structuredContent"]["record"]["child_conversation_id"], "new-child-999")

            snap_read = rpc(
                {"jsonrpc": "2.0", "id": 9, "method": "resources/read", "params": {"uri": snap_sc["snapshot_uri"]}}
            )
            self.assertIn("Conversation Fork Snapshot", snap_read["result"]["contents"][0]["text"])

            del_res = rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {"name": "app_delete_fork", "arguments": {"fork_id": fid}},
                }
            )
            self.assertTrue(del_res["result"]["structuredContent"]["deleted"])
        finally:
            proc.stdin.close()
            proc.wait(timeout=5)
            proc.stdout.close()
            proc.stderr.close()

    def test_ui_bundle_csp_compliance(self) -> None:
        html_path = REPO_ROOT / "ui" / "dist" / "app.html"
        self.assertTrue(html_path.is_file(), "ui/dist/app.html must be built and committed")
        raw = html_path.read_text(encoding="utf-8")
        size_bytes = html_path.stat().st_size
        self.assertLess(size_bytes, 1_000_000, "UI bundle should stay well under 1 MiB")
        self.assertEqual(raw.count("<style>"), 1)
        self.assertEqual(raw.count("</style>"), 1)
        self.assertEqual(raw.count("<script>"), 1)
        self.assertEqual(raw.count("</script>"), 1)
        self.assertNotIn("<!-- __INLINE_", raw)
        self.assertIn("com.google.antigravity/message", raw)
        self.assertIn("com.google.antigravity/toggle-aux-pane", raw)
        self.assertIsNone(re.search(r"<script[^>]+src\s*=", raw, re.I))
        self.assertIsNone(re.search(r"<link[^>]+href\s*=\s*[\"']https?://", raw, re.I))
        self.assertNotIn("localStorage", raw)

        script_start = raw.index("<script>") + len("<script>")
        script_end = raw.index("</script>", script_start)
        script_body = raw[script_start:script_end]
        self.assertNotIn("<!doctype", script_body.lower())

        node_bin = shutil.which("node")
        if node_bin:
            with tempfile.TemporaryDirectory() as tmp:
                js_path = Path(tmp) / "bundle.js"
                js_path.write_text(script_body, encoding="utf-8")
                chk = subprocess.run(
                    [node_bin, "--check", str(js_path)],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                self.assertEqual(
                    chk.returncode,
                    0,
                    f"Inline <script> syntax check failed:\n{chk.stderr}",
                )


if __name__ == "__main__":
    unittest.main()
