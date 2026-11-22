# Antigravity Conversation Forker

[English](README.md) | [简体中文](README.zh-CN.md)

**Bring Codex-style turn-level conversation forking directly inside the Google Antigravity Desktop App UI — without modifying the client binary.**

Antigravity's terminal client (`agy`) ships `/fork`, while the **Antigravity Desktop App** currently lacks a graphical one-click conversation branch button. Built purely on Antigravity's official **Plugin + MCP App (`SEP-1865`)** extension system, **Conversation Forker** adds an interactive timeline panel directly inside the Desktop App's **Side Pane (`+`)** and **Left Sidebar**, letting you pick any historical turn `K` and spawn a brand-new conversation in the same project that inherits turns `1..K`.

---

## Why This Exists (Pain Points Solved)

1. **No graphical `/fork` in Antigravity Desktop App**: Switching to a terminal with `agy` `/resume` -> `Other` creates a CLI session, not a regular clickable conversation inside your Desktop App project sidebar.
2. **Manual copy/paste or bare `@conversation:` is lossy**: `@conversation:` only injects the referenced conversation title and ID so the new agent can search/read it on demand; if you want to branch from **Turn 4 out of 12** cleanly without leaking Turns `5..12`, you previously had to reconstruct everything by hand.
3. **Token & quota control when branching / switching accounts**: Long debugging branches accumulate noisy logs. Conversation Forker lets you choose **Smart**, **Compact**, or **Full** inheritance modes and saves a lossless Markdown snapshot to disk so you can either launch an in-project fork immediately or copy the sliced prompt across accounts.

---

## Honest Comparison vs. Native Codex Fork

| Aspect | Native Codex Fork | Antigravity Conversation Forker (MCP App) |
| :--- | :--- | :--- |
| **Graphical turn-level cutoff (`1..K`)** | Built-in | **Yes** — interactive timeline in the Side Pane |
| **Spawns real new Desktop conversation in same project** | Built-in | **Yes** — via Antigravity `ui/message` (`target: "new"`) |
| **Strict exclusion of turns `> K`** | Built-in | **Yes** — strictly sliced at Turn `K` |
| **Full untruncated transcript recovery** | Built-in | **Yes** — resolves `truncated_fields` from `transcript_full.jsonl` |
| **Zero client binary patching / survives updates** | Native | **Yes** — pure official plugin (`~/.gemini/config/plugins/`) |
| **Upstream prompt-cache reuse across parent/fork** | Shares prefix cache | **No** — child starts as a fresh conversation receiving the inherited snapshot on Turn 1 |

---

## Features

- **Zero runtime dependencies**: Python 3.10+ standard library MCP server + prebuilt self-contained single-file HTML bundle (`ui/dist/app.html`, no Node.js required for end users).
- **App + CLI conversation browser**: Scans `~/.gemini/antigravity/brain` and `~/.gemini/antigravity-cli/brain`, automatically hiding internal subagent logs unless toggled on.
- **Interactive Turn `1..N` timeline**: Displays prompt/reply previews, models, tool counts, touched files, and expandable full turn inspection.
- **Three memory inheritance modes**:
  - `smart`: Full user prompts + rich recent 4 turns + concise earlier turns.
  - `compact`: User intent, final assistant answers, and touched files only (lowest token cost).
  - `full`: Resolves `transcript_full.jsonl` verbatim; when larger than 24,000 chars, auto-inlines a full index + recent turns and instructs the child agent to `read_file` the saved lossless Markdown snapshot before acting.
- **Persistent fork lineage**: Saves every snapshot to `${PLUGIN_DATA}/forks/<fork_id>.md` and tracks `parent -> turn -> child` lineage in `index.json`.
- **Companion Skill**: Includes `skills/conversation-forker/SKILL.md`, so asking *"fork this conversation from turn 3"* in chat automatically opens the panel or generates a snapshot.

---

## Installation (Zero Node.js Needed)

Requires **Python 3.10+** and **Google Antigravity**.

```bash
git clone https://github.com/Sereneoned/antigravity-conversation-forker.git
cd antigravity-conversation-forker
python scripts/install.py
```

The installer copies the plugin bundle into `~/.gemini/config/plugins/conversation-forker/` and binds `mcp_config.json` to your working Python executable while using `${PLUGIN_ROOT}` and `${PLUGIN_DATA}`.

To uninstall:

```bash
python scripts/install.py --uninstall
```

---

## Usage in Antigravity Desktop App

1. Open any conversation inside your project in the **Antigravity App**.
2. Click **`+`** in the top-right **Side Pane** and select **Conversation Forker** (or ask the agent: *"Open Conversation Forker"*).
3. Select the source conversation (defaults to your most recent active conversation) and click any turn card `Turn K` to set the fork cutoff.
4. Pick `Smart` / `Compact` / `Full`, optionally write a new branch prompt (or check **Confirm memory only**), and click **Fork into New Conversation**.
5. Antigravity immediately creates a brand-new conversation inside the same project with Turns `1..K` inherited!

> **Note:** When opened from the left-sidebar **Global** entry (outside any conversation/project), Antigravity does not provide the `ui/message` capability (`target: "new"`), so the UI switches smoothly to **Generate & Copy Fork Prompt** mode and reminds you to use the Side Pane `+` menu for one-click launching.

---

## Architecture & Developer Build

See [docs/architecture.md](docs/architecture.md) for protocol flow (`tools/list`, `_meta.com.google.antigravity/ui.entrypoints`, `ui/message`, and `transcript_full.jsonl` resolution).

If you modify files under `ui/src/`:

```bash
cd ui
npm install
npm run typecheck
npm run build
```

Run the test suite:

```bash
python -m unittest discover -s tests -v
```

---

## License

[MIT](LICENSE)
