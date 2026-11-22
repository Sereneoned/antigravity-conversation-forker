"""Persistent storage for fork snapshots and parent -> child lineage."""

from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_VALID_FORK_ID = re.compile(r"^[a-zA-Z0-9_-]{4,64}$")


def validate_fork_id(fork_id: str) -> str:
    """Validate fork_id to prevent path traversal."""
    if not isinstance(fork_id, str) or not _VALID_FORK_ID.match(fork_id):
        raise ValueError(f"Invalid fork_id: {fork_id!r}")
    return fork_id


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ForkStore:
    """Manages saved fork snapshots (<data_dir>/forks/<fork_id>.md) and index.json."""

    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.forks_dir = self.data_dir / "forks"
        self.index_path = self.forks_dir / "index.json"
        self.forks_dir.mkdir(parents=True, exist_ok=True)

    def _read_index(self) -> list[dict[str, Any]]:
        if not self.index_path.exists():
            return []
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict)]
        except Exception:
            pass
        return []

    def _write_index(self, records: list[dict[str, Any]]) -> None:
        self.forks_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(records, ensure_ascii=False, indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            prefix=".index_", suffix=".tmp", dir=str(self.forks_dir)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(payload)
            os.replace(tmp_name, self.index_path)
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass

    def generate_fork_id(self, parent_conversation_id: str, upto_turn: int) -> str:
        """Create a URL-safe, unique fork identifier."""
        prefix = re.sub(r"[^a-zA-Z0-9_-]", "", parent_conversation_id)[:8] or "conv"
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        rand = uuid.uuid4().hex[:6]
        return f"fork_{prefix}_t{upto_turn}_{ts}_{rand}"

    def snapshot_path(self, fork_id: str) -> Path:
        validate_fork_id(fork_id)
        path = (self.forks_dir / f"{fork_id}.md").resolve()
        if path.parent != self.forks_dir.resolve():
            raise ValueError("Resolved path escapes forks directory")
        return path

    def save_fork(
        self,
        *,
        fork_id: str | None = None,
        parent_conversation_id: str,
        parent_title: str,
        parent_source: str,
        upto_turn: int,
        total_turns: int,
        mode: str,
        branch_prompt: str,
        snapshot_markdown: str,
        files_touched: list[str] | None = None,
        confirm_only: bool = False,
    ) -> dict[str, Any]:
        """Persist a snapshot Markdown file and prepend a lineage record."""
        fid = validate_fork_id(fork_id) if fork_id else self.generate_fork_id(
            parent_conversation_id, upto_turn
        )
        snap_path = self.snapshot_path(fid)

        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{fid}_", suffix=".tmp", dir=str(self.forks_dir)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(snapshot_markdown)
            os.replace(tmp_name, snap_path)
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass

        record: dict[str, Any] = {
            "fork_id": fid,
            "created_at": _utc_now_iso(),
            "parent_conversation_id": parent_conversation_id,
            "parent_title": parent_title,
            "parent_source": parent_source,
            "upto_turn": upto_turn,
            "total_turns": total_turns,
            "mode": mode,
            "confirm_only": confirm_only,
            "branch_prompt_preview": (branch_prompt or "").strip().replace("\n", " ")[:140],
            "files_touched_count": len(files_touched or []),
            "snapshot_path": str(snap_path),
            "snapshot_uri": f"fork://snapshots/{fid}.md",
            "snapshot_bytes": snap_path.stat().st_size,
            "child_conversation_id": None,
            "status": "snapshot_created",
        }

        records = [r for r in self._read_index() if r.get("fork_id") != fid]
        records.insert(0, record)
        self._write_index(records)
        return record

    def update_fork_child(
        self,
        fork_id: str,
        child_conversation_id: str | None,
        status: str = "launched",
    ) -> dict[str, Any] | None:
        """Update lineage record with launched child conversation ID and status."""
        validate_fork_id(fork_id)
        records = self._read_index()
        updated: dict[str, Any] | None = None
        for rec in records:
            if rec.get("fork_id") == fork_id:
                if child_conversation_id:
                    rec["child_conversation_id"] = child_conversation_id
                rec["status"] = status
                rec["updated_at"] = _utc_now_iso()
                updated = rec
                break
        if updated is not None:
            self._write_index(records)
        return updated

    def list_forks(
        self, parent_conversation_id: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        """List saved forks, newest first."""
        records = self._read_index()
        if parent_conversation_id:
            records = [
                r
                for r in records
                if r.get("parent_conversation_id") == parent_conversation_id
            ]
        out: list[dict[str, Any]] = []
        for rec in records[: max(1, limit)]:
            item = dict(rec)
            fid = item.get("fork_id", "")
            try:
                item["snapshot_exists"] = self.snapshot_path(fid).exists()
            except ValueError:
                item["snapshot_exists"] = False
            out.append(item)
        return out

    def get_record(self, fork_id: str) -> dict[str, Any] | None:
        validate_fork_id(fork_id)
        for rec in self._read_index():
            if rec.get("fork_id") == fork_id:
                return rec
        return None

    def get_snapshot(self, fork_id: str) -> str:
        """Read saved Markdown snapshot text."""
        snap_path = self.snapshot_path(fork_id)
        if not snap_path.exists():
            raise FileNotFoundError(f"Snapshot not found: {fork_id}")
        return snap_path.read_text(encoding="utf-8", errors="replace")

    def delete_fork(self, fork_id: str) -> bool:
        """Delete snapshot file and remove from lineage index."""
        validate_fork_id(fork_id)
        records = self._read_index()
        new_records = [r for r in records if r.get("fork_id") != fork_id]
        removed_index = len(new_records) != len(records)
        snap_path = self.snapshot_path(fork_id)
        removed_file = False
        if snap_path.exists():
            snap_path.unlink()
            removed_file = True
        if removed_index:
            self._write_index(new_records)
        return removed_index or removed_file
