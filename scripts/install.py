#!/usr/bin/env python3
"""Cross-platform installer for the Antigravity Conversation Forker plugin."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

PLUGIN_DIR_NAME = "conversation-forker"


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def default_target_dir() -> Path:
    return Path.home() / ".gemini" / "config" / "plugins" / PLUGIN_DIR_NAME


def _ignore_pycache(_dir: str, names: list[str]) -> set[str]:
    return {n for n in names if n == "__pycache__" or n.endswith(".pyc") or n.endswith(".pyo")}


def install(target: Path, python_exe: str, dry_run: bool = False) -> None:
    src = repo_root()
    bundle_html = src / "ui" / "dist" / "app.html"
    if not bundle_html.is_file():
        raise FileNotFoundError(
            f"Missing prebuilt UI bundle at {bundle_html}. Run `npm run build` in ui/ first."
        )

    print(f"Source repository : {src}")
    print(f"Target plugin dir : {target}")
    print(f"Python executable : {python_exe}")

    if dry_run:
        print("[dry-run] Would copy plugin.json, assets/, skills/, server/, ui/dist/app.html, README.md, LICENSE")
        print("[dry-run] Would write mcp_config.json with ${PLUGIN_ROOT} and ${PLUGIN_DATA}")
        return

    target.mkdir(parents=True, exist_ok=True)

    for fname in ("plugin.json", "README.md", "LICENSE"):
        fp = src / fname
        if fp.is_file():
            shutil.copy2(fp, target / fname)

    for dname in ("assets", "skills", "server"):
        sdir = src / dname
        if sdir.is_dir():
            shutil.copytree(
                sdir, target / dname, ignore=_ignore_pycache, dirs_exist_ok=True
            )

    ui_dist_dst = target / "ui" / "dist"
    ui_dist_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(bundle_html, ui_dist_dst / "app.html")

    mcp_cfg = {
        "mcpServers": {
            "forker": {
                "command": python_exe,
                "args": [
                    "-u",
                    "${PLUGIN_ROOT}/server/mcp_server.py",
                    "--data-dir",
                    "${PLUGIN_DATA}",
                ],
            }
        }
    }
    (target / "mcp_config.json").write_text(
        json.dumps(mcp_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("Installed successfully!")
    print("Next step: In Antigravity App, click '+' in the side pane -> 'Conversation Forker' (or open Customizations).")


def uninstall(target: Path, dry_run: bool = False) -> None:
    if not target.exists():
        print(f"Nothing to uninstall; directory does not exist: {target}")
        return
    if dry_run:
        print(f"[dry-run] Would remove {target}")
        return
    shutil.rmtree(target)
    print(f"Uninstalled plugin directory: {target}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Install Antigravity Conversation Forker plugin")
    parser.add_argument(
        "--target",
        default="",
        help="Override destination directory (default: ~/.gemini/config/plugins/conversation-forker)",
    )
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Python executable path for mcp_config.json (default: current Python)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print actions without writing files")
    parser.add_argument("--uninstall", action="store_true", help="Remove installed plugin directory")
    args = parser.parse_args()

    target = Path(args.target).expanduser().resolve() if args.target.strip() else default_target_dir()
    if args.uninstall:
        uninstall(target, dry_run=args.dry_run)
    else:
        install(target, python_exe=args.python, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
