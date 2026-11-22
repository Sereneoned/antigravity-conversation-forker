"""Fast parser, turn slicer, and memory-snapshot builder for Antigravity transcripts."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_USER_REQ_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.S)
_ADD_META_RE = re.compile(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.S)
_ADD_META_TAIL_RE = re.compile(r"<ADDITIONAL_METADATA>.*", re.S)
_FILE_ARG_KEYS = ("Path", "path", "TargetFile", "target_file", "AbsolutePath", "file_path", "Uri", "uri")
_FILE_TOOL_HINTS = (
    "write_file",
    "edit_file",
    "read_file",
    "view_file",
    "replace_file_content",
    "multi_replace_file_content",
    "write_to_file",
    "find_by_name",
    "list_dir",
)

INLINE_FORK_CHAR_BUDGET = 24_000


@dataclass
class BrainRoot:
    source: str  # "app" or "cli"
    path: Path


def default_brain_roots() -> list[BrainRoot]:
    """Return brain directories from AGY_FORKER_BRAIN_DIRS or standard ~/.gemini locations."""
    override = os.environ.get("AGY_FORKER_BRAIN_DIRS", "").strip()
    roots: list[BrainRoot] = []
    if override:
        for entry in override.split(os.pathsep):
            entry = entry.strip()
            if not entry:
                continue
            if "=" in entry:
                src, raw_path = entry.split("=", 1)
                roots.append(BrainRoot(source=src.strip() or "app", path=Path(raw_path).expanduser()))
            else:
                roots.append(BrainRoot(source="app", path=Path(entry).expanduser()))
        return roots

    home = Path.home()
    return [
        BrainRoot(source="app", path=home / ".gemini" / "antigravity" / "brain"),
        BrainRoot(source="cli", path=home / ".gemini" / "antigravity-cli" / "brain"),
    ]


def _iso_from_mtime(mtime: float) -> str:
    return datetime.fromtimestamp(mtime, tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def extract_clean_user_text(raw: str) -> str:
    """Extract clean user prompt text from Antigravity USER_INPUT content."""
    if not raw:
        return ""
    m = _USER_REQ_RE.search(raw)
    if m:
        text = m.group(1)
    else:
        text = _ADD_META_RE.sub("", raw)
        text = _ADD_META_TAIL_RE.sub("", text)
        text = text.replace("<USER_REQUEST>", "").replace("</USER_REQUEST>", "")
    return text.strip()


def _unquote_arg(val: Any) -> str:
    if isinstance(val, str):
        s = val.strip()
        if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
            try:
                decoded = json.loads(s)
                if isinstance(decoded, str):
                    return decoded
            except Exception:
                return s[1:-1]
        return s
    return str(val)


def _normalize_tool_calls(raw_calls: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_calls, list):
        return []
    out: list[dict[str, Any]] = []
    for tc in raw_calls:
        if not isinstance(tc, dict):
            continue
        name = str(tc.get("name") or "")
        args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
        clean_args = {k: _unquote_arg(v) if isinstance(v, str) else v for k, v in args.items()}
        out.append({"name": name, "args": clean_args})
    return out


def _extract_files_from_tool_call(name: str, args: dict[str, Any]) -> list[str]:
    files: list[str] = []
    if any(hint in name.lower() for hint in _FILE_TOOL_HINTS) or any(k in args for k in _FILE_ARG_KEYS):
        for k in _FILE_ARG_KEYS:
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                val = v.strip()
                if val.startswith("file:///"):
                    val = val[8:]
                files.append(val)
    return files


def _clip(text: str, limit: int) -> str:
    t = (text or "").strip()
    if len(t) <= limit:
        return t
    return t[: max(0, limit - 1)].rstrip() + "…"


@dataclass
class _HeaderCacheEntry:
    mtime_ns: int
    size: int
    meta: dict[str, Any]


class TranscriptRepository:
    """Reads and slices Antigravity conversation transcripts from disk."""

    def __init__(self, brain_roots: list[BrainRoot] | None = None) -> None:
        self.brain_roots = brain_roots if brain_roots is not None else default_brain_roots()
        self._header_cache: dict[str, _HeaderCacheEntry] = {}

    def _transcript_paths(self, conv_dir: Path) -> tuple[Path, Path]:
        logs = conv_dir / ".system_generated" / "logs"
        return logs / "transcript.jsonl", logs / "transcript_full.jsonl"

    def find_conversation_dir(
        self, conversation_id: str, source: str | None = None
    ) -> tuple[str, Path, Path, Path]:
        """Locate conversation directory and transcript files by ID."""
        if not conversation_id or any(c in conversation_id for c in ("/", "\\", "..")):
            raise ValueError(f"Invalid conversation_id: {conversation_id!r}")

        candidates: list[tuple[float, str, Path, Path, Path]] = []
        for root in self.brain_roots:
            if source and source not in ("all", root.source):
                continue
            conv_dir = root.path / conversation_id
            tr_path, full_path = self._transcript_paths(conv_dir)
            if tr_path.is_file():
                candidates.append((tr_path.stat().st_mtime, root.source, conv_dir, tr_path, full_path))

        if not candidates:
            raise FileNotFoundError(
                f"Conversation {conversation_id!r} not found in configured brain directories"
            )
        candidates.sort(key=lambda item: item[0], reverse=True)
        _, found_source, conv_dir, tr_path, full_path = candidates[0]
        return found_source, conv_dir, tr_path, full_path

    def _inspect_header(self, source: str, conv_dir: Path, tr_path: Path) -> dict[str, Any]:
        st = tr_path.stat()
        key = f"{source}:{tr_path}"
        cached = self._header_cache.get(key)
        if cached and cached.mtime_ns == st.st_mtime_ns and cached.size == st.st_size:
            return cached.meta

        first_type = None
        first_source = None
        first_user_text = ""
        first_created_at = ""
        model_hint = ""
        user_turns_approx = 0

        try:
            with tr_path.open("r", encoding="utf-8", errors="replace") as f:
                for idx, raw_line in enumerate(f):
                    raw_line = raw_line.strip()
                    if not raw_line:
                        continue
                    try:
                        obj = json.loads(raw_line)
                    except Exception:
                        continue
                    tp = obj.get("type")
                    src = obj.get("source")
                    if first_type is None:
                        first_type = tp
                        first_source = src
                        first_created_at = str(obj.get("created_at") or "")
                    if tp == "USER_INPUT":
                        user_turns_approx += 1
                        if not first_user_text:
                            first_user_text = extract_clean_user_text(str(obj.get("content") or ""))
                    elif tp == "PLANNER_RESPONSE" and not model_hint:
                        model_hint = str(obj.get("model") or "")
                    # Stop early for O(1) header scanning across hundreds of brain directories.
                    # Subagent transcripts begin with SYSTEM_MESSAGE and have no USER_INPUT.
                    if first_type != "USER_INPUT" and idx >= 5:
                        break
                    if idx >= 20 or (first_user_text and model_hint):
                        break
        except OSError:
            pass

        is_subagent = not (first_type == "USER_INPUT" and first_source == "USER_EXPLICIT")
        if first_user_text:
            title = _clip(first_user_text.replace("\n", " "), 96)
        elif first_type == "SYSTEM_MESSAGE":
            title = f"[Subagent] {conv_dir.name[:8]}"
        else:
            title = conv_dir.name

        meta = {
            "conversation_id": conv_dir.name,
            "source": source,
            "title": title,
            "is_subagent": is_subagent,
            "model": model_hint,
            "created_at": first_created_at,
            "updated_at": _iso_from_mtime(st.st_mtime),
            "mtime": st.st_mtime,
            "size_bytes": st.st_size,
            "has_full_transcript": (tr_path.parent / "transcript_full.jsonl").is_file(),
        }
        self._header_cache[key] = _HeaderCacheEntry(
            mtime_ns=st.st_mtime_ns,
            size=st.st_size,
            meta=meta,
        )
        return meta

    def list_conversations(
        self,
        *,
        source: str = "all",
        include_subagents: bool = False,
        query: str = "",
        limit: int = 60,
    ) -> list[dict[str, Any]]:
        """List conversations across App and CLI brain directories sorted by recent update."""
        q = query.strip().lower()
        max_items = max(1, min(limit, 300))

        # Stat transcript files first and sort newest-first so unfiltered calls don't read old files
        candidates: list[tuple[float, str, Path, Path]] = []
        for root in self.brain_roots:
            if source not in ("", "all") and root.source != source:
                continue
            if not root.path.is_dir():
                continue
            try:
                entries = list(root.path.iterdir())
            except OSError:
                continue
            for conv_dir in entries:
                if not conv_dir.is_dir():
                    continue
                tr_path, _ = self._transcript_paths(conv_dir)
                try:
                    st = tr_path.stat()
                except OSError:
                    continue
                candidates.append((st.st_mtime, root.source, conv_dir, tr_path))

        candidates.sort(key=lambda item: item[0], reverse=True)

        trimmed: list[dict[str, Any]] = []
        for _, src, conv_dir, tr_path in candidates:
            meta = self._inspect_header(src, conv_dir, tr_path)
            if not include_subagents and meta["is_subagent"]:
                continue
            if q:
                haystack = f"{meta['title']} {meta['conversation_id']} {meta['model']}".lower()
                if q not in haystack:
                    continue
            clean = dict(meta)
            clean.pop("mtime", None)
            trimmed.append(clean)
            if len(trimmed) >= max_items:
                break
        return trimmed

    def _load_full_steps(
        self, full_path: Path, step_indices: set[int]
    ) -> dict[int, dict[str, Any]]:
        """Stream transcript_full.jsonl and extract only the requested step_index records."""
        if not step_indices or not full_path.is_file():
            return {}
        found: dict[int, dict[str, Any]] = {}
        remaining = set(step_indices)
        try:
            with full_path.open("r", encoding="utf-8", errors="replace") as f:
                for raw_line in f:
                    raw_line = raw_line.strip()
                    if not raw_line:
                        continue
                    try:
                        obj = json.loads(raw_line)
                    except Exception:
                        continue
                    idx = obj.get("step_index")
                    if isinstance(idx, int) and idx in remaining:
                        found[idx] = obj
                        remaining.remove(idx)
                        if not remaining:
                            break
        except OSError:
            pass
        return found

    def _parse_steps(self, tr_path: Path) -> list[dict[str, Any]]:
        steps: list[dict[str, Any]] = []
        with tr_path.open("r", encoding="utf-8", errors="replace") as f:
            for raw_line in f:
                raw_line = raw_line.strip()
                if not raw_line:
                    continue
                try:
                    obj = json.loads(raw_line)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    steps.append(obj)
        return steps

    def _group_turns(self, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Group flat JSONL steps into 1-based conversational turns."""
        turns: list[dict[str, Any]] = []
        current: dict[str, Any] | None = None

        def start_turn(
            user_step: dict[str, Any] | None,
            user_text: str,
            fallback_created_at: str = "",
            fallback_step_idx: int = 0,
        ) -> dict[str, Any]:
            idx = len(turns) + 1
            step_idx = (
                user_step.get("step_index", fallback_step_idx)
                if user_step is not None
                else fallback_step_idx
            )
            created_at = (
                str(user_step.get("created_at") or "")
                if user_step is not None
                else fallback_created_at
            )
            turn_obj = {
                "turn_index": idx,
                "step_start": step_idx,
                "step_end": step_idx,
                "created_at": created_at,
                "user_text": user_text,
                "assistant_contents": [],
                "thinking_blocks": [],
                "tool_calls": [],
                "tool_outputs": [],
                "system_messages": [],
                "files_touched": [],
                "models": [],
                "truncated_step_indices": [],
                "steps": [],
            }
            if user_step is not None:
                turn_obj["steps"].append(user_step)
                if user_step.get("truncated_fields"):
                    if isinstance(step_idx, int):
                        turn_obj["truncated_step_indices"].append(step_idx)
            turns.append(turn_obj)
            return turn_obj

        for pos, step in enumerate(steps):
            tp = step.get("type")
            step_idx = step.get("step_index", pos)
            if not isinstance(step_idx, int):
                step_idx = pos

            if tp == "USER_INPUT":
                user_text = extract_clean_user_text(str(step.get("content") or ""))
                current = start_turn(step, user_text, str(step.get("created_at") or ""), step_idx)
                continue

            if current is None:
                # Handle subagent or synthetic transcripts that begin without USER_INPUT
                lead = str(step.get("content") or "")
                current = start_turn(
                    None,
                    _clip(lead.replace("\n", " "), 120) or "[Initial System Context]",
                    str(step.get("created_at") or ""),
                    step_idx,
                )

            current["step_end"] = step_idx
            current["steps"].append(step)
            if step.get("truncated_fields") and step_idx not in current["truncated_step_indices"]:
                current["truncated_step_indices"].append(step_idx)

            if tp == "PLANNER_RESPONSE":
                model = str(step.get("model") or "")
                if model and model not in current["models"]:
                    current["models"].append(model)
                content = str(step.get("content") or "").strip()
                if content:
                    current["assistant_contents"].append(
                        {"step_index": step_idx, "text": content}
                    )
                thinking = str(step.get("thinking") or "").strip()
                if thinking:
                    current["thinking_blocks"].append(
                        {"step_index": step_idx, "text": thinking}
                    )
                for tc in _normalize_tool_calls(step.get("tool_calls")):
                    current["tool_calls"].append({"step_index": step_idx, **tc})
                    for fp in _extract_files_from_tool_call(tc["name"], tc["args"]):
                        if fp not in current["files_touched"]:
                            current["files_touched"].append(fp)
            elif tp == "GENERIC":
                out_text = str(step.get("content") or "").strip()
                current["tool_outputs"].append(
                    {
                        "step_index": step_idx,
                        "status": str(step.get("status") or ""),
                        "text": out_text,
                        "truncated": bool(step.get("truncated_fields")),
                    }
                )
            elif tp == "SYSTEM_MESSAGE":
                msg = str(step.get("content") or "").strip()
                if msg:
                    current["system_messages"].append(
                        {
                            "step_index": step_idx,
                            "text": msg,
                            "truncated": bool(step.get("truncated_fields")),
                        }
                    )

        return turns

    def _summarize_turn(self, turn: dict[str, Any]) -> dict[str, Any]:
        final_reply = (
            turn["assistant_contents"][-1]["text"]
            if turn["assistant_contents"]
            else ""
        )
        all_reply_len = sum(len(x["text"]) for x in turn["assistant_contents"])
        tools_used: list[str] = []
        for tc in turn["tool_calls"]:
            n = tc["name"]
            if n and n not in tools_used:
                tools_used.append(n)
        return {
            "turn_index": turn["turn_index"],
            "step_start": turn["step_start"],
            "step_end": turn["step_end"],
            "created_at": turn["created_at"],
            "user_preview": _clip(turn["user_text"].replace("\n", " "), 160),
            "user_text_len": len(turn["user_text"]),
            "assistant_preview": _clip(final_reply.replace("\n", " "), 200),
            "assistant_text_len": all_reply_len,
            "model": turn["models"][-1] if turn["models"] else "",
            "tool_count": len(turn["tool_calls"]),
            "tools_used": tools_used[:12],
            "files_touched": turn["files_touched"][:20],
            "has_truncated": bool(turn["truncated_step_indices"]),
            "has_thinking": bool(turn["thinking_blocks"]),
        }

    def get_conversation_turns(
        self, conversation_id: str, source: str | None = None
    ) -> dict[str, Any]:
        """Return metadata and turn-by-turn summaries for a conversation."""
        found_source, conv_dir, tr_path, _ = self.find_conversation_dir(
            conversation_id, source=source
        )
        meta = self._inspect_header(found_source, conv_dir, tr_path)
        steps = self._parse_steps(tr_path)
        turns = self._group_turns(steps)
        return {
            "conversation": meta,
            "total_turns": len(turns),
            "total_steps": len(steps),
            "turns": [self._summarize_turn(t) for t in turns],
        }

    def get_turn_detail(
        self,
        conversation_id: str,
        turn_index: int,
        source: str | None = None,
        resolve_full: bool = True,
    ) -> dict[str, Any]:
        """Return full content of a single turn, resolving truncated steps from transcript_full.jsonl."""
        found_source, conv_dir, tr_path, full_path = self.find_conversation_dir(
            conversation_id, source=source
        )
        steps = self._parse_steps(tr_path)
        turns = self._group_turns(steps)
        if not turns:
            raise ValueError(f"Conversation {conversation_id!r} has no turns")
        if turn_index < 1 or turn_index > len(turns):
            raise ValueError(
                f"turn_index {turn_index} out of range (1..{len(turns)})"
            )
        turn = turns[turn_index - 1]
        full_map = (
            self._load_full_steps(full_path, set(turn["truncated_step_indices"]))
            if resolve_full
            else {}
        )

        # Rebuild untruncated fields when full_map has them
        user_text = turn["user_text"]
        if turn["steps"] and turn["steps"][0].get("type") == "USER_INPUT":
            s0_idx = turn["steps"][0].get("step_index")
            if isinstance(s0_idx, int) and s0_idx in full_map:
                user_text = extract_clean_user_text(str(full_map[s0_idx].get("content") or ""))

        assistant_blocks = []
        for item in turn["assistant_contents"]:
            s_idx = item["step_index"]
            txt = (
                str(full_map[s_idx].get("content") or "").strip()
                if s_idx in full_map and full_map[s_idx].get("content")
                else item["text"]
            )
            assistant_blocks.append({"step_index": s_idx, "text": txt})

        thinking_blocks = []
        for item in turn["thinking_blocks"]:
            s_idx = item["step_index"]
            txt = (
                str(full_map[s_idx].get("thinking") or "").strip()
                if s_idx in full_map and full_map[s_idx].get("thinking")
                else item["text"]
            )
            thinking_blocks.append({"step_index": s_idx, "text": txt})

        tool_outputs = []
        for item in turn["tool_outputs"]:
            s_idx = item["step_index"]
            txt = (
                str(full_map[s_idx].get("content") or "").strip()
                if s_idx in full_map and full_map[s_idx].get("content")
                else item["text"]
            )
            tool_outputs.append(
                {
                    "step_index": s_idx,
                    "status": item["status"],
                    "text": txt,
                    "resolved_from_full": s_idx in full_map,
                }
            )

        return {
            "conversation_id": conversation_id,
            "source": found_source,
            "turn_index": turn_index,
            "created_at": turn["created_at"],
            "models": turn["models"],
            "user_text": user_text,
            "assistant_blocks": assistant_blocks,
            "thinking_blocks": thinking_blocks,
            "tool_calls": turn["tool_calls"],
            "tool_outputs": tool_outputs,
            "files_touched": turn["files_touched"],
        }

    def _resolve_turns_for_slice(
        self,
        sliced_turns: list[dict[str, Any]],
        full_path: Path,
        mode: str,
    ) -> dict[int, dict[str, Any]]:
        """Resolve truncated steps from transcript_full.jsonl according to mode."""
        need_indices: set[int] = set()
        if mode == "full":
            for t in sliced_turns:
                need_indices.update(t["truncated_step_indices"])
        elif mode == "smart":
            # Always resolve truncated USER_INPUTs and PLANNER_RESPONSEs, plus tool outputs in last 4 turns
            recent_start = max(0, len(sliced_turns) - 4)
            for pos, t in enumerate(sliced_turns):
                for st in t["steps"]:
                    if not st.get("truncated_fields"):
                        continue
                    s_idx = st.get("step_index")
                    if not isinstance(s_idx, int):
                        continue
                    if st.get("type") in ("USER_INPUT", "PLANNER_RESPONSE") or pos >= recent_start:
                        need_indices.add(s_idx)
        return self._load_full_steps(full_path, need_indices)

    def _render_turn_markdown(
        self,
        turn: dict[str, Any],
        full_map: dict[int, dict[str, Any]],
        *,
        mode: str,
        is_recent: bool,
        include_thinking: bool,
        include_tool_outputs: bool,
    ) -> str:
        lines: list[str] = []
        model_tag = f" | Model: `{turn['models'][-1]}`" if turn["models"] else ""
        ts_tag = f" | Time: `{turn['created_at']}`" if turn["created_at"] else ""
        lines.append(f"## Turn {turn['turn_index']}{ts_tag}{model_tag}")
        lines.append("")

        # User input (resolve if truncated)
        user_text = turn["user_text"]
        if turn["steps"] and turn["steps"][0].get("type") == "USER_INPUT":
            s0_idx = turn["steps"][0].get("step_index")
            if isinstance(s0_idx, int) and s0_idx in full_map:
                user_text = extract_clean_user_text(str(full_map[s0_idx].get("content") or ""))
        lines.append("### User")
        lines.append(user_text or "_(empty)_")
        lines.append("")

        if turn["files_touched"]:
            lines.append("**Files touched:** " + ", ".join(f"`{p}`" for p in turn["files_touched"]))
            lines.append("")

        if turn["tool_calls"]:
            if mode == "compact":
                tool_names = ", ".join(f"`{tc['name']}`" for tc in turn["tool_calls"][:20])
                extra = f" (+{len(turn['tool_calls']) - 20} more)" if len(turn["tool_calls"]) > 20 else ""
                lines.append(f"**Tools invoked ({len(turn['tool_calls'])}):** {tool_names}{extra}")
                lines.append("")
            else:
                lines.append(f"### Tool Calls ({len(turn['tool_calls'])})")
                for tc in turn["tool_calls"]:
                    arg_preview = json.dumps(tc["args"], ensure_ascii=False)
                    if mode == "smart" and not is_recent:
                        arg_preview = _clip(arg_preview, 220)
                    elif mode == "smart":
                        arg_preview = _clip(arg_preview, 600)
                    lines.append(f"- `{tc['name']}`: `{arg_preview}`")
                lines.append("")

        if include_tool_outputs and turn["tool_outputs"] and mode != "compact":
            lines.append("### Tool Results")
            for item in turn["tool_outputs"]:
                s_idx = item["step_index"]
                txt = (
                    str(full_map[s_idx].get("content") or "").strip()
                    if s_idx in full_map and full_map[s_idx].get("content")
                    else item["text"]
                )
                if mode == "smart":
                    txt = _clip(txt, 1600 if is_recent else 450)
                lines.append(f"- Step {s_idx} ({item['status'] or 'DONE'}):")
                if txt:
                    lines.append("```text")
                    lines.append(txt)
                    lines.append("```")
            lines.append("")

        if include_thinking and turn["thinking_blocks"]:
            lines.append("### Thinking")
            for tb in turn["thinking_blocks"]:
                s_idx = tb["step_index"]
                txt = (
                    str(full_map[s_idx].get("thinking") or "").strip()
                    if s_idx in full_map and full_map[s_idx].get("thinking")
                    else tb["text"]
                )
                if mode == "compact":
                    txt = _clip(txt, 300)
                elif mode == "smart" and not is_recent:
                    txt = _clip(txt, 700)
                lines.append(txt)
                lines.append("")

        if turn["assistant_contents"]:
            lines.append("### Assistant")
            blocks = turn["assistant_contents"]
            if mode == "compact":
                # Keep only the final visible reply in compact mode (or capped)
                s_idx = blocks[-1]["step_index"]
                txt = (
                    str(full_map[s_idx].get("content") or "").strip()
                    if s_idx in full_map and full_map[s_idx].get("content")
                    else blocks[-1]["text"]
                )
                lines.append(_clip(txt, 1200))
                lines.append("")
            else:
                for pos, blk in enumerate(blocks):
                    s_idx = blk["step_index"]
                    txt = (
                        str(full_map[s_idx].get("content") or "").strip()
                        if s_idx in full_map and full_map[s_idx].get("content")
                        else blk["text"]
                    )
                    if mode == "smart" and not is_recent and pos < len(blocks) - 1:
                        txt = _clip(txt, 500)
                    lines.append(txt)
                    lines.append("")

        return "\n".join(lines).rstrip() + "\n"

    def build_fork_payload(
        self,
        *,
        conversation_id: str,
        source: str | None = None,
        upto_turn: int | None = None,
        mode: str = "smart",
        branch_prompt: str = "",
        include_thinking: bool = False,
        include_tool_outputs: bool = True,
        confirm_only: bool = False,
        fork_id: str,
        snapshot_path: Path,
        snapshot_uri: str,
    ) -> dict[str, Any]:
        """Build both the lossless Markdown snapshot and the ready-to-send fork message."""
        if mode not in ("smart", "compact", "full"):
            raise ValueError(f"Unsupported mode: {mode!r}")

        found_source, conv_dir, tr_path, full_path = self.find_conversation_dir(
            conversation_id, source=source
        )
        meta = self._inspect_header(found_source, conv_dir, tr_path)
        steps = self._parse_steps(tr_path)
        turns = self._group_turns(steps)
        if not turns:
            raise ValueError(f"Conversation {conversation_id!r} has no turns to fork")

        total_turns = len(turns)
        if upto_turn is None or upto_turn <= 0:
            cutoff = total_turns
        else:
            cutoff = min(int(upto_turn), total_turns)

        # Strict slice: never include turns > cutoff
        sliced_turns = turns[:cutoff]
        full_map = self._resolve_turns_for_slice(sliced_turns, full_path, mode)

        all_files: list[str] = []
        for t in sliced_turns:
            for fp in t["files_touched"]:
                if fp not in all_files:
                    all_files.append(fp)

        recent_cutoff = max(0, len(sliced_turns) - 4)
        rendered_turns: list[str] = []
        for idx, t in enumerate(sliced_turns):
            rendered_turns.append(
                self._render_turn_markdown(
                    t,
                    full_map,
                    mode=mode,
                    is_recent=(idx >= recent_cutoff),
                    include_thinking=include_thinking,
                    include_tool_outputs=include_tool_outputs,
                )
            )

        now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        header_lines = [
            f"# Conversation Fork Snapshot (`{fork_id}`)",
            "",
            f"- **Parent Conversation ID**: `{conversation_id}` (`{found_source}`)",
            f"- **Parent Title**: {meta['title']}",
            f"- **Fork Cutoff**: Turns `1..{cutoff}` of `{total_turns}` (subsequent turns strictly excluded)",
            f"- **Snapshot Mode**: `{mode}` (thinking={'on' if include_thinking else 'off'}, tool_outputs={'on' if include_tool_outputs else 'off'})",
            f"- **Created At**: `{now_iso}`",
            f"- **Snapshot URI**: `{snapshot_uri}`",
            "",
        ]
        if all_files:
            header_lines.append("## Files Touched Across Forked Turns")
            for fp in all_files:
                header_lines.append(f"- `{fp}`")
            header_lines.append("")

        snapshot_markdown = "\n".join(header_lines) + "\n---\n\n" + "\n---\n\n".join(rendered_turns)

        # Build the message delivered to the new forked conversation (budget-aware)
        clean_branch = (branch_prompt or "").strip()
        if confirm_only or not clean_branch:
            next_directive = (
                "## Next Action\n"
                "Do **NOT** edit files or run commands yet. "
                "Confirm in 3–5 concise bullet points that you have inherited the context above "
                f"(up to Turn {cutoff}), state the current status/decisions, and ask how I would like to proceed on this new branch."
            )
            if clean_branch:
                next_directive += f"\n\nBranch note from user: {clean_branch}"
        else:
            next_directive = f"## New Branch Task (Continue from Turn {cutoff})\n{clean_branch}"

        memory_body = "\n---\n\n".join(rendered_turns)
        inline_mode = "full_inline"
        if len(memory_body) <= INLINE_FORK_CHAR_BUDGET:
            context_section = (
                f"## Inherited Conversation Memory (Turns 1..{cutoff})\n\n{memory_body}"
            )
        else:
            inline_mode = "summary_plus_snapshot_file"
            toc_lines = [
                f"## Turn Index (1..{cutoff})",
                *(
                    f"- **Turn {t['turn_index']}**: {_clip(t['user_text'].replace(chr(10), ' '), 100)}"
                    for t in sliced_turns
                ),
                "",
            ]
            # Fit as many recent turns verbatim as possible inside remaining budget
            tail_chunks: list[str] = []
            used = sum(len(x) for x in toc_lines)
            for chunk in reversed(rendered_turns):
                if used + len(chunk) + 16 > INLINE_FORK_CHAR_BUDGET and tail_chunks:
                    break
                tail_chunks.append(chunk)
                used += len(chunk) + 16
            tail_chunks.reverse()
            context_section = (
                "**IMPORTANT — Complete Memory File:** Because the sliced history exceeds inline size limits, "
                f"call `read_file` on `{snapshot_path}` BEFORE making assumptions or changes so you recover every earlier detail verbatim.\n\n"
                + "\n".join(toc_lines)
                + "\n## Recent Turns (Verbatim)\n\n"
                + "\n---\n\n".join(tail_chunks)
            )

        files_block = ""
        if all_files:
            files_block = "**Files touched in inherited turns:** " + ", ".join(f"`{p}`" for p in all_files[:30])
            if len(all_files) > 30:
                files_block += f" (+{len(all_files) - 30} more in snapshot)"
            files_block += "\n\n"

        fork_message = (
            f"# Forked Conversation Branch (from Turn {cutoff}/{total_turns})\n\n"
            f"- **Parent Conversation**: `{conversation_id}` (`{found_source}`) — {meta['title']}\n"
            f"- **Inherited Scope**: Turns `1..{cutoff}` only (any turns after Turn {cutoff} do not exist on this branch)\n"
            f"- **Lossless Snapshot File**: `{snapshot_path}` (`{snapshot_uri}`)\n\n"
            f"{files_block}"
            f"{context_section}\n\n"
            f"---\n\n"
            f"{next_directive}\n"
        )

        return {
            "fork_id": fork_id,
            "parent_conversation_id": conversation_id,
            "parent_title": meta["title"],
            "parent_source": found_source,
            "upto_turn": cutoff,
            "total_turns": total_turns,
            "mode": mode,
            "confirm_only": confirm_only or not clean_branch,
            "files_touched": all_files,
            "snapshot_markdown": snapshot_markdown,
            "fork_message": fork_message,
            "delivery_mode": inline_mode,
            "snapshot_bytes": len(snapshot_markdown.encode("utf-8")),
            "fork_message_chars": len(fork_message),
        }
