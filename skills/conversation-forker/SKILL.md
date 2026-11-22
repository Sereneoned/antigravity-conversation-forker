---
name: conversation-forker
description: >-
  Fork or branch any Antigravity conversation from a chosen turn into a new
  in-project conversation with inherited memory. Use whenever the user asks to
  fork a conversation, branch a chat from an earlier turn, clone context for a
  secondary experiment, or open the Conversation Forker UI panel.
---

# Conversation Forker

Use this skill when the user wants to **fork/branch a conversation** inside the Antigravity Desktop App (similar to Codex conversation forking) or create a turn-sliced memory snapshot.

## Workflow

1. **Interactive UI Fork (Default in Antigravity App):**
   - Call `forker` -> `open_forker` (with no arguments, or passing `conversation_id`, `upto_turn`, `mode`, or `branch_prompt` if specified).
   - This opens the **Conversation Forker** MCP App UI directly in the Side Pane (`aux_pane`), where the user can browse turns `1..N`, inspect truncated outputs, pick any turn cutoff, and click **Fork into New Conversation** (which opens a real new conversation in the same project).
   - Remind the user they can also open it anytime from the Side Pane **`+`** menu -> **Conversation Forker**, or from the left sidebar **Conversation Forker** entry.

2. **Headless / Direct Snapshot (CLI or Scripted Handoff):**
   - If the user asks to immediately generate a fork snapshot without using the UI (or asks for a prompt to paste into another account/session), call `fork_conversation_snapshot` with `conversation_id`, `upto_turn`, `mode` (`"smart"`, `"compact"`, or `"full"`), and `branch_prompt`.
   - Share the generated `snapshot_path` and fork prompt cleanly.
