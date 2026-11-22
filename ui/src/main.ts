import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
  type McpUiHostCapabilities,
  type McpUiHostContext,
} from "@modelcontextprotocol/ext-apps";
import { z } from "zod/v4";

type SourceFilter = "all" | "app" | "cli";
type ForkMode = "smart" | "compact" | "full";
type Lang = "zh" | "en";

interface ConversationSummary {
  conversation_id: string;
  source: "app" | "cli";
  title: string;
  is_subagent: boolean;
  model: string;
  created_at: string;
  updated_at: string;
  size_bytes: number;
  has_full_transcript: boolean;
}

interface TurnSummary {
  turn_index: number;
  step_start: number;
  step_end: number;
  created_at: string;
  user_preview: string;
  user_text_len: number;
  assistant_preview: string;
  assistant_text_len: number;
  model: string;
  tool_count: number;
  tools_used: string[];
  files_touched: string[];
  has_truncated: boolean;
  has_thinking: boolean;
}

interface TurnDetail {
  conversation_id: string;
  source: string;
  turn_index: number;
  created_at: string;
  models: string[];
  user_text: string;
  assistant_blocks: Array<{ step_index: number; text: string }>;
  thinking_blocks: Array<{ step_index: number; text: string }>;
  tool_calls: Array<{ step_index: number; name: string; args: Record<string, unknown> }>;
  tool_outputs: Array<{ step_index: number; status: string; text: string; resolved_from_full: boolean }>;
  files_touched: string[];
}

interface ForkRecord {
  fork_id: string;
  created_at: string;
  parent_conversation_id: string;
  parent_title: string;
  parent_source: string;
  upto_turn: number;
  total_turns: number;
  mode: string;
  confirm_only: boolean;
  branch_prompt_preview: string;
  snapshot_path: string;
  snapshot_uri: string;
  snapshot_bytes: number;
  snapshot_exists?: boolean;
  child_conversation_id?: string | null;
  status: string;
}

interface SnapshotResult {
  fork_id: string;
  record: ForkRecord;
  snapshot_path: string;
  snapshot_uri: string;
  delivery_mode: string;
  snapshot_bytes: number;
  fork_message_chars: number;
  fork_message: string;
}

const UiMessageResponseSchema = z
  .object({
    isError: z.boolean().optional(),
    _meta: z.record(z.string(), z.unknown()).optional(),
  })
  .passthrough();

const TogglePaneResponseSchema = z
  .object({
    isError: z.boolean().optional(),
  })
  .passthrough();

const STRINGS = {
  zh: {
    subtitle: "按轮次切片继承记忆 · 同项目一键分叉新对话",
    tabFork: "时间线分叉",
    tabHistory: "分叉记录",
    refresh: "刷新",
    searchPlaceholder: "搜索对话标题、ID 或模型…",
    sourceAll: "全部",
    sourceApp: "桌面端",
    sourceCli: "CLI",
    includeSubagents: "显示子代理会话",
    pickConversation: "选择要分叉的对话",
    turnsHeader: "选择分叉节点 (点击任意轮次作为继承终点)",
    inherited: "已继承",
    forkPoint: "分叉点",
    excluded: "已排除",
    inspect: "展开全文",
    collapse: "收起",
    loadingDetail: "正在读取完整轮次内容…",
    toolsLabel: "工具",
    filesLabel: "涉及文件",
    modeTitle: "记忆继承模式",
    modeSmart: "智能均衡",
    modeSmartDesc: "全量用户提问 + 最近4轮完整 + 早期摘要",
    modeCompact: "省额度精简",
    modeCompactDesc: "只保留各轮意图、核心结论与文件清单",
    modeFull: "全量无损",
    modeFullDesc: "解析 transcript_full 完整原文（超限自动挂载快照）",
    optToolOutputs: "包含工具输出",
    optThinking: "包含思考链",
    optConfirmOnly: "只确认记忆，先不动手",
    branchLabel: "新分支起点指令（可选）",
    branchPlaceholder: "例如：从这里改用方案 B（基于 Redis 粘性会话实现），先检查现有模块再动手…",
    forkBtn: "分叉到新对话",
    forkingBtn: "正在分叉…",
    copyBtn: "生成并复制提示词",
    attachBtn: "挂载到下条消息",
    noMessageCapTip:
      "当前处于全局侧边栏视图（无所属项目上下文）。请从某个对话右侧栏的「+ → Conversation Forker」打开即可一键同项目开新对话；你仍可先在下方生成并复制分叉提示词。",
    forkLaunched: "已创建分叉新对话",
    snapshotOnly: "已生成分叉快照（请在左侧或复制提示词新开对话使用）",
    childId: "新对话 ID",
    openSnapshot: "在侧边栏打开快照",
    copyPrompt: "复制完整分叉提示词",
    copyId: "复制 ID",
    copied: "已复制",
    attachedOk: "已挂载为下条消息的上下文胶囊",
    noConversations: "未找到符合条件的本地对话记录。",
    noTurns: "该对话暂无可分叉的轮次。",
    noForks: "暂无历史分叉记录。",
    deleteFork: "删除",
    parentLabel: "来源",
    userHeading: "用户",
    assistantHeading: "助手",
    toolResultsHeading: "工具结果",
  },
  en: {
    subtitle: "Turn-level memory slicing · One-click in-project branch",
    tabFork: "Timeline Fork",
    tabHistory: "Fork Lineage",
    refresh: "Refresh",
    searchPlaceholder: "Search conversation title, ID, or model…",
    sourceAll: "All",
    sourceApp: "App",
    sourceCli: "CLI",
    includeSubagents: "Include subagents",
    pickConversation: "Source Conversation",
    turnsHeader: "Pick Fork Cutoff Turn (click any turn)",
    inherited: "Inherited",
    forkPoint: "Fork Cutoff",
    excluded: "Excluded",
    inspect: "Inspect",
    collapse: "Collapse",
    loadingDetail: "Loading untruncated turn details…",
    toolsLabel: "tools",
    filesLabel: "Files",
    modeTitle: "Inheritance Mode",
    modeSmart: "Smart",
    modeSmartDesc: "Full user prompts + recent 4 turns rich + earlier concise",
    modeCompact: "Compact",
    modeCompactDesc: "Intent, final answers & file list only (lowest quota)",
    modeFull: "Full",
    modeFullDesc: "Resolves transcript_full verbatim (auto-links file if large)",
    optToolOutputs: "Include tool outputs",
    optThinking: "Include thinking",
    optConfirmOnly: "Confirm memory only (wait before acting)",
    branchLabel: "New Branch Starter Prompt (optional)",
    branchPlaceholder:
      "e.g., Branch from here to try approach B instead; inspect the affected files first…",
    forkBtn: "Fork into New Conversation",
    forkingBtn: "Forking…",
    copyBtn: "Generate & Copy Prompt",
    attachBtn: "Attach to Next Message",
    noMessageCapTip:
      "Opened in Global view (outside a conversation/project context). Open Conversation Forker from a conversation's '+' Side Pane for one-click in-project forking, or generate & copy the fork prompt below.",
    forkLaunched: "Forked into New Conversation",
    snapshotOnly: "Fork Snapshot Created (copy prompt or open file)",
    childId: "New Conversation ID",
    openSnapshot: "Open Snapshot File",
    copyPrompt: "Copy Fork Prompt",
    copyId: "Copy ID",
    copied: "Copied",
    attachedOk: "Attached as context pill for your next message",
    noConversations: "No matching local conversations found.",
    noTurns: "No turns found in this conversation.",
    noForks: "No fork records yet.",
    deleteFork: "Delete",
    parentLabel: "Parent",
    userHeading: "User",
    assistantHeading: "Assistant",
    toolResultsHeading: "Tool Results",
  },
} as const;

interface AppState {
  lang: Lang;
  activeTab: "fork" | "history";
  sourceFilter: SourceFilter;
  includeSubagents: boolean;
  searchQuery: string;
  conversations: ConversationSummary[];
  selectedConversationId: string;
  selectedConversationMeta: ConversationSummary | null;
  turns: TurnSummary[];
  uptoTurn: number;
  expandedTurn: number | null;
  turnDetails: Record<string, TurnDetail>;
  loadingTurnDetail: boolean;
  mode: ForkMode;
  includeToolOutputs: boolean;
  includeThinking: boolean;
  confirmOnly: boolean;
  branchPrompt: string;
  busy: boolean;
  statusMsg: { kind: "info" | "success" | "warning" | "danger"; text: string } | null;
  lastLaunch: {
    forkId: string;
    childConversationId: string | null;
    snapshotPath: string;
    snapshotUri: string;
    forkMessage: string;
    deliveryMode: string;
    uptoTurn: number;
    totalTurns: number;
    launched: boolean;
  } | null;
  forks: ForkRecord[];
  hostCapabilities: McpUiHostCapabilities | undefined;
}

const state: AppState = {
  lang: "zh",
  activeTab: "fork",
  sourceFilter: "all",
  includeSubagents: false,
  searchQuery: "",
  conversations: [],
  selectedConversationId: "",
  selectedConversationMeta: null,
  turns: [],
  uptoTurn: 1,
  expandedTurn: null,
  turnDetails: {},
  loadingTurnDetail: false,
  mode: "smart",
  includeToolOutputs: true,
  includeThinking: false,
  confirmOnly: false,
  branchPrompt: "",
  busy: false,
  statusMsg: null,
  lastLaunch: null,
  forks: [],
  hostCapabilities: undefined,
};

function t() {
  return STRINGS[state.lang];
}

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toFileUri(rawPath: string): string {
  const norm = rawPath.replace(/\\/g, "/");
  if (/^[a-zA-Z]:\//.test(norm)) {
    return encodeURI(`file:///${norm}`);
  }
  return encodeURI(norm.startsWith("/") ? `file://${norm}` : `file:///${norm}`);
}

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fallback below when iframe clipboard permission is restricted
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

let userToggledLang = false;

function applyHostCtx(ctx: McpUiHostContext | undefined): void {
  if (!ctx) return;
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
  if (!userToggledLang && ctx.locale && typeof ctx.locale === "string") {
    state.lang = ctx.locale.toLowerCase().startsWith("zh") ? "zh" : "en";
  }
}

type AntigravityRequestPayload = Parameters<App["request"]>[0];

const app = new App({ name: "Conversation Forker", version: "1.0.0" }, {});

function ingestOpenPayload(structured: Record<string, unknown>): void {
  const convs = Array.isArray(structured.conversations)
    ? (structured.conversations as ConversationSummary[])
    : [];
  if (convs.length > 0) {
    state.conversations = convs;
  }
  const forks = Array.isArray(structured.forks)
    ? (structured.forks as ForkRecord[])
    : [];
  if (forks.length > 0 || Array.isArray(structured.forks)) {
    state.forks = forks;
  }
  const initOpts = (structured.initial_options ?? {}) as Record<string, unknown>;
  if (initOpts.source === "all" || initOpts.source === "app" || initOpts.source === "cli") {
    state.sourceFilter = initOpts.source;
  }
  if (initOpts.mode === "smart" || initOpts.mode === "compact" || initOpts.mode === "full") {
    state.mode = initOpts.mode;
  }
  if (typeof initOpts.branch_prompt === "string" && initOpts.branch_prompt) {
    state.branchPrompt = initOpts.branch_prompt;
  }

  const sel = structured.selected as
    | {
        conversation?: ConversationSummary;
        turns?: TurnSummary[];
        total_turns?: number;
        error?: string;
      }
    | undefined;
  if (sel && sel.conversation && Array.isArray(sel.turns)) {
    state.selectedConversationMeta = sel.conversation;
    state.selectedConversationId = sel.conversation.conversation_id;
    state.turns = sel.turns;
    const presetTurn = typeof initOpts.upto_turn === "number" ? initOpts.upto_turn : 0;
    state.uptoTurn =
      presetTurn >= 1 && presetTurn <= sel.turns.length
        ? presetTurn
        : Math.max(1, sel.turns.length);
  } else if (!state.selectedConversationId && convs.length > 0) {
    state.selectedConversationId = convs[0].conversation_id;
    state.selectedConversationMeta = convs[0];
  }
}

// Register handlers BEFORE app.connect()
app.ontoolinput = ({ arguments: args }) => {
  if (args && typeof args.branch_prompt === "string" && args.branch_prompt) {
    state.branchPrompt = args.branch_prompt;
  }
  render();
};

app.ontoolresult = (result) => {
  const sc = result?.structuredContent;
  if (sc && typeof sc === "object") {
    ingestOpenPayload(sc as Record<string, unknown>);
  }
  render();
};

app.onhostcontextchanged = (ctx) => {
  applyHostCtx(ctx);
  render();
};

async function callTool<T = Record<string, unknown>>(
  name: string,
  args: Record<string, unknown>
): Promise<T> {
  const res = await app.callServerTool({ name, arguments: args });
  if (res.isError) {
    const firstText = res.content?.find((c) => c.type === "text") as
      | { type: "text"; text: string }
      | undefined;
    throw new Error(firstText?.text || `Tool ${name} failed`);
  }
  return (res.structuredContent ?? {}) as T;
}

async function refreshConversations(): Promise<void> {
  state.busy = true;
  state.statusMsg = null;
  render();
  try {
    const data = await callTool<{ conversations: ConversationSummary[] }>(
      "app_list_conversations",
      {
        source: state.sourceFilter,
        include_subagents: state.includeSubagents,
        query: state.searchQuery,
        limit: 80,
      }
    );
    state.conversations = data.conversations || [];
    if (
      state.conversations.length > 0 &&
      !state.conversations.some((c) => c.conversation_id === state.selectedConversationId)
    ) {
      await selectConversation(state.conversations[0].conversation_id);
    }
  } catch (err) {
    state.statusMsg = { kind: "danger", text: String(err) };
  } finally {
    state.busy = false;
    render();
  }
}

async function selectConversation(convId: string): Promise<void> {
  if (!convId) return;
  state.selectedConversationId = convId;
  state.expandedTurn = null;
  state.lastLaunch = null;
  state.busy = true;
  render();
  try {
    const data = await callTool<{
      conversation: ConversationSummary;
      turns: TurnSummary[];
      total_turns: number;
    }>("app_get_conversation_turns", {
      conversation_id: convId,
      source: state.sourceFilter === "all" ? undefined : state.sourceFilter,
    });
    state.selectedConversationMeta = data.conversation;
    state.turns = data.turns || [];
    state.uptoTurn = Math.max(1, state.turns.length);
  } catch (err) {
    state.statusMsg = { kind: "danger", text: String(err) };
  } finally {
    state.busy = false;
    render();
  }
}

async function toggleExpandTurn(turnIndex: number): Promise<void> {
  if (state.expandedTurn === turnIndex) {
    state.expandedTurn = null;
    render();
    return;
  }
  state.expandedTurn = turnIndex;
  const key = `${state.selectedConversationId}:${turnIndex}`;
  if (!state.turnDetails[key]) {
    state.loadingTurnDetail = true;
    render();
    try {
      const detail = await callTool<TurnDetail>("app_get_turn_detail", {
        conversation_id: state.selectedConversationId,
        turn_index: turnIndex,
        source: state.selectedConversationMeta?.source || undefined,
      });
      state.turnDetails[key] = detail;
    } catch (err) {
      state.statusMsg = { kind: "danger", text: String(err) };
    } finally {
      state.loadingTurnDetail = false;
    }
  }
  render();
}

async function buildSnapshot(): Promise<SnapshotResult> {
  return await callTool<SnapshotResult>("app_create_fork_snapshot", {
    conversation_id: state.selectedConversationId,
    source: state.selectedConversationMeta?.source || undefined,
    upto_turn: state.uptoTurn,
    mode: state.mode,
    branch_prompt: state.branchPrompt,
    include_thinking: state.includeThinking,
    include_tool_outputs: state.includeToolOutputs,
    confirm_only: state.confirmOnly,
  });
}

async function handleForkIntoNewConversation(): Promise<void> {
  if (!state.selectedConversationId || state.busy) return;
  state.busy = true;
  state.statusMsg = null;
  render();
  try {
    const snap = await buildSnapshot();
    let childConvId: string | null = null;
    let launched = false;

    if (state.hostCapabilities?.message) {
      const forkMessageReq = {
        method: "ui/message",
        params: {
          role: "user",
          content: [{ type: "text", text: snap.fork_message }],
          _meta: {
            "com.google.antigravity/message": { target: "new" },
          },
        },
      } as unknown as AntigravityRequestPayload;
      const msgRes = await app.request(forkMessageReq, UiMessageResponseSchema);
      if (msgRes.isError) {
        throw new Error("Host rejected launching the forked conversation.");
      }
      const agMeta = msgRes._meta?.["com.google.antigravity/message"] as
        | { conversationId?: string }
        | undefined;
      childConvId = agMeta?.conversationId || null;
      launched = true;

      const recRes = await callTool<{ forks: ForkRecord[] }>("app_record_fork_result", {
        fork_id: snap.fork_id,
        child_conversation_id: childConvId || "",
        status: "launched",
      });
      if (recRes.forks) state.forks = recRes.forks;
    } else {
      const listRes = await callTool<{ forks: ForkRecord[] }>("app_list_forks", { limit: 25 });
      if (listRes.forks) state.forks = listRes.forks;
    }

    state.lastLaunch = {
      forkId: snap.fork_id,
      childConversationId: childConvId,
      snapshotPath: snap.snapshot_path,
      snapshotUri: snap.snapshot_uri,
      forkMessage: snap.fork_message,
      deliveryMode: snap.delivery_mode,
      uptoTurn: snap.record.upto_turn,
      totalTurns: snap.record.total_turns,
      launched,
    };
  } catch (err) {
    state.statusMsg = { kind: "danger", text: String(err) };
  } finally {
    state.busy = false;
    render();
  }
}

async function handleCopyOnly(): Promise<void> {
  if (!state.selectedConversationId || state.busy) return;
  state.busy = true;
  state.statusMsg = null;
  render();
  try {
    const snap = await buildSnapshot();
    const ok = await copyText(snap.fork_message);
    const listRes = await callTool<{ forks: ForkRecord[] }>("app_list_forks", { limit: 25 });
    if (listRes.forks) state.forks = listRes.forks;

    state.lastLaunch = {
      forkId: snap.fork_id,
      childConversationId: null,
      snapshotPath: snap.snapshot_path,
      snapshotUri: snap.snapshot_uri,
      forkMessage: snap.fork_message,
      deliveryMode: snap.delivery_mode,
      uptoTurn: snap.record.upto_turn,
      totalTurns: snap.record.total_turns,
      launched: false,
    };
    state.statusMsg = {
      kind: ok ? "success" : "info",
      text: ok ? `${t().copied} (${snap.fork_message_chars} chars)` : t().snapshotOnly,
    };
  } catch (err) {
    state.statusMsg = { kind: "danger", text: String(err) };
  } finally {
    state.busy = false;
    render();
  }
}

async function handleAttachContext(): Promise<void> {
  if (!state.selectedConversationId || state.busy || !state.hostCapabilities?.updateModelContext) {
    return;
  }
  state.busy = true;
  state.statusMsg = null;
  render();
  try {
    const snap = await buildSnapshot();
    await app.updateModelContext({
      content: [
        { type: "text", text: snap.fork_message },
        {
          type: "resource_link",
          uri: snap.snapshot_uri,
          name: `Fork Snapshot (${snap.fork_id})`,
          mimeType: "text/markdown",
        },
      ],
    });
    state.statusMsg = { kind: "success", text: t().attachedOk };
  } catch (err) {
    state.statusMsg = { kind: "danger", text: String(err) };
  } finally {
    state.busy = false;
    render();
  }
}

async function openSnapshotInSidePane(snapshotPath: string): Promise<void> {
  try {
    const togglePaneReq = {
      method: "com.google.antigravity/toggle-aux-pane",
      params: { tabType: "fileView", uri: toFileUri(snapshotPath) },
    } as unknown as AntigravityRequestPayload;
    const res = await app.request(togglePaneReq, TogglePaneResponseSchema);
    if (res.isError) {
      await copyText(snapshotPath);
      state.statusMsg = { kind: "info", text: `${t().copied}: ${snapshotPath}` };
      render();
    }
  } catch {
    await copyText(snapshotPath);
    state.statusMsg = { kind: "info", text: `${t().copied}: ${snapshotPath}` };
    render();
  }
}

async function handleDeleteFork(forkId: string): Promise<void> {
  try {
    const res = await callTool<{ forks: ForkRecord[] }>("app_delete_fork", {
      fork_id: forkId,
    });
    state.forks = res.forks || [];
    render();
  } catch (err) {
    state.statusMsg = { kind: "danger", text: String(err) };
    render();
  }
}

function renderTurnDetailHtml(turnIndex: number): string {
  const s = t();
  const key = `${state.selectedConversationId}:${turnIndex}`;
  const detail = state.turnDetails[key];
  if (!detail) {
    return `<div class="turn-detail"><div class="brand-sub">${esc(s.loadingDetail)}</div></div>`;
  }
  const replyText = detail.assistant_blocks.map((b) => b.text).join("\n\n").trim();
  const toolText = detail.tool_outputs
    .slice(0, 8)
    .map((o) => `# Step ${o.step_index} (${o.status})\n${o.text.slice(0, 1200)}`)
    .join("\n\n");

  return `
    <div class="turn-detail" data-stop-select="1">
      <div><strong>${esc(s.userHeading)}</strong></div>
      <pre class="detail-pre">${esc(detail.user_text || "")}</pre>
      ${
        replyText
          ? `<div><strong>${esc(s.assistantHeading)}</strong></div><pre class="detail-pre">${esc(replyText)}</pre>`
          : ""
      }
      ${
        toolText
          ? `<div><strong>${esc(s.toolResultsHeading)}</strong></div><pre class="detail-pre">${esc(toolText)}</pre>`
          : ""
      }
      ${
        detail.files_touched.length
          ? `<div class="conv-meta">${esc(s.filesLabel)}: ${detail.files_touched
              .slice(0, 12)
              .map((f) => `<span class="pill">${esc(f)}</span>`)
              .join("")}</div>`
          : ""
      }
    </div>
  `;
}

function renderForkTab(): string {
  const s = t();
  const canLaunchNew = Boolean(state.hostCapabilities?.message);
  const canAttach = Boolean(state.hostCapabilities?.updateModelContext);

  const convOptions = state.conversations
    .map((c) => {
      const sel = c.conversation_id === state.selectedConversationId ? "selected" : "";
      const tag = c.source === "cli" ? "[CLI]" : "[App]";
      const subTag = c.is_subagent ? "[Sub] " : "";
      return `<option value="${esc(c.conversation_id)}" ${sel}>${esc(
        `${tag} ${subTag}${c.title} (${c.conversation_id.slice(0, 8)})`
      )}</option>`;
    })
    .join("");

  const meta = state.selectedConversationMeta;

  const timelineHtml =
    state.turns.length === 0
      ? `<div class="empty">${esc(
          state.conversations.length === 0 ? s.noConversations : s.noTurns
        )}</div>`
      : state.turns
          .map((turn) => {
            const cls =
              turn.turn_index < state.uptoTurn
                ? "inherited"
                : turn.turn_index === state.uptoTurn
                ? "cutoff"
                : "excluded";
            const badgeText =
              turn.turn_index < state.uptoTurn
                ? s.inherited
                : turn.turn_index === state.uptoTurn
                ? s.forkPoint
                : s.excluded;
            const badgeCls =
              turn.turn_index < state.uptoTurn
                ? "inherited"
                : turn.turn_index === state.uptoTurn
                ? "cutoff"
                : "excluded";
            const isExpanded = state.expandedTurn === turn.turn_index;
            return `
              <div class="turn-card ${cls}" data-turn="${turn.turn_index}">
                <div class="turn-head">
                  <div class="turn-title">
                    <span>Turn ${turn.turn_index}</span>
                    <span class="pill ${badgeCls}">${esc(badgeText)}</span>
                    ${turn.model ? `<span class="pill">${esc(turn.model)}</span>` : ""}
                    ${
                      turn.tool_count > 0
                        ? `<span class="pill">${turn.tool_count} ${esc(s.toolsLabel)}</span>`
                        : ""
                    }
                  </div>
                  <button class="btn btn-xs" type="button" data-inspect="${turn.turn_index}">
                    ${esc(isExpanded ? s.collapse : s.inspect)}
                  </button>
                </div>
                <div class="turn-prompt">${esc(turn.user_preview || "—")}</div>
                ${
                  turn.assistant_preview
                    ? `<div class="turn-reply">${esc(turn.assistant_preview)}</div>`
                    : ""
                }
                ${
                  turn.files_touched.length
                    ? `<div class="conv-meta">${turn.files_touched
                        .slice(0, 4)
                        .map((f) => `<span class="pill">${esc(f.split(/[\\/]/).pop() || f)}</span>`)
                        .join("")}${
                        turn.files_touched.length > 4
                          ? `<span>+${turn.files_touched.length - 4}</span>`
                          : ""
                      }</div>`
                    : ""
                }
                ${isExpanded ? renderTurnDetailHtml(turn.turn_index) : ""}
              </div>
            `;
          })
          .join("");

  const launchBanner = state.lastLaunch
    ? `
      <div class="banner ${state.lastLaunch.launched ? "success" : "info"}">
        <div><strong>${esc(
          state.lastLaunch.launched ? s.forkLaunched : s.snapshotOnly
        )}</strong> · Turns 1..${state.lastLaunch.uptoTurn}/${state.lastLaunch.totalTurns}</div>
        ${
          state.lastLaunch.childConversationId
            ? `<div class="mono">${esc(s.childId)}: ${esc(state.lastLaunch.childConversationId)}</div>`
            : ""
        }
        <div class="mono">${esc(state.lastLaunch.snapshotPath)}</div>
        <div class="row">
          <button class="btn btn-xs" type="button" id="btn-copy-last">${esc(s.copyPrompt)}</button>
          <button class="btn btn-xs" type="button" id="btn-open-snap">${esc(s.openSnapshot)}</button>
          ${
            state.lastLaunch.childConversationId
              ? `<button class="btn btn-xs" type="button" id="btn-copy-child">${esc(s.copyId)}</button>`
              : ""
          }
        </div>
      </div>
    `
    : "";

  return `
    ${!canLaunchNew ? `<div class="banner warning">${esc(s.noMessageCapTip)}</div>` : ""}
    ${
      state.statusMsg
        ? `<div class="banner ${state.statusMsg.kind}">${esc(state.statusMsg.text)}</div>`
        : ""
    }
    ${launchBanner}

    <div class="card">
      <div class="row">
        <div class="grow">
          <input class="input" id="search-input" type="search" value="${esc(
            state.searchQuery
          )}" placeholder="${esc(s.searchPlaceholder)}" />
        </div>
        <div class="tabs">
          <button class="tab-btn ${state.sourceFilter === "all" ? "active" : ""}" data-src="all" type="button">${esc(s.sourceAll)}</button>
          <button class="tab-btn ${state.sourceFilter === "app" ? "active" : ""}" data-src="app" type="button">${esc(s.sourceApp)}</button>
          <button class="tab-btn ${state.sourceFilter === "cli" ? "active" : ""}" data-src="cli" type="button">${esc(s.sourceCli)}</button>
        </div>
        <button class="btn btn-xs" id="btn-refresh" type="button" ${state.busy ? "disabled" : ""}>${esc(s.refresh)}</button>
      </div>

      <div class="row">
        <div class="grow">
          <label class="brand-sub" for="conv-select">${esc(s.pickConversation)}</label>
          <select class="select" id="conv-select" ${state.busy ? "disabled" : ""}>
            ${convOptions || `<option value="">${esc(s.noConversations)}</option>`}
          </select>
        </div>
      </div>

      <div class="row">
        <label class="check-label">
          <input type="checkbox" id="chk-subagents" ${state.includeSubagents ? "checked" : ""} />
          <span>${esc(s.includeSubagents)}</span>
        </label>
        ${
          meta
            ? `<div class="conv-meta">
                <span class="pill">${esc(meta.source.toUpperCase())}</span>
                <span class="pill">${esc(meta.conversation_id.slice(0, 8))}</span>
                ${meta.model ? `<span class="pill">${esc(meta.model)}</span>` : ""}
                <span class="pill">${state.turns.length} turns</span>
              </div>`
            : ""
        }
      </div>
    </div>

    <div class="card">
      <div class="row" style="justify-content:space-between">
        <strong>${esc(s.turnsHeader)}</strong>
        ${
          state.turns.length
            ? `<span class="pill cutoff">1..${state.uptoTurn} / ${state.turns.length}</span>`
            : ""
        }
      </div>
      <div class="timeline" id="timeline-list">${timelineHtml}</div>
    </div>

    <div class="card">
      <strong>${esc(s.modeTitle)}</strong>
      <div class="mode-grid">
        ${(
          [
            ["smart", s.modeSmart, s.modeSmartDesc],
            ["compact", s.modeCompact, s.modeCompactDesc],
            ["full", s.modeFull, s.modeFullDesc],
          ] as const
        )
          .map(
            ([val, title, desc]) => `
          <button class="mode-btn ${state.mode === val ? "active" : ""}" data-mode="${val}" type="button">
            <span class="mode-name">${esc(title)}</span>
            <span class="mode-desc">${esc(desc)}</span>
          </button>
        `
          )
          .join("")}
      </div>

      <div class="check-row">
        <label class="check-label">
          <input type="checkbox" id="chk-tool-outputs" ${state.includeToolOutputs ? "checked" : ""} />
          <span>${esc(s.optToolOutputs)}</span>
        </label>
        <label class="check-label">
          <input type="checkbox" id="chk-thinking" ${state.includeThinking ? "checked" : ""} />
          <span>${esc(s.optThinking)}</span>
        </label>
        <label class="check-label">
          <input type="checkbox" id="chk-confirm-only" ${state.confirmOnly ? "checked" : ""} />
          <span>${esc(s.optConfirmOnly)}</span>
        </label>
      </div>

      <div>
        <label class="brand-sub" for="branch-input">${esc(s.branchLabel)}</label>
        <textarea class="textarea" id="branch-input" placeholder="${esc(
          s.branchPlaceholder
        )}">${esc(state.branchPrompt)}</textarea>
      </div>

      <div class="row">
        ${
          canLaunchNew
            ? `<button class="btn btn-primary grow" id="btn-fork-new" type="button" ${
                state.busy || state.turns.length === 0 ? "disabled" : ""
              }>${esc(state.busy ? s.forkingBtn : s.forkBtn)}</button>`
            : ""
        }
        <button class="btn ${canLaunchNew ? "" : "btn-primary grow"}" id="btn-copy-prompt" type="button" ${
          state.busy || state.turns.length === 0 ? "disabled" : ""
        }>${esc(s.copyBtn)}</button>
        ${
          canAttach
            ? `<button class="btn" id="btn-attach-ctx" type="button" ${
                state.busy || state.turns.length === 0 ? "disabled" : ""
              }>${esc(s.attachBtn)}</button>`
            : ""
        }
      </div>
    </div>
  `;
}

function renderHistoryTab(): string {
  const s = t();
  if (state.forks.length === 0) {
    return `<div class="card"><div class="empty">${esc(s.noForks)}</div></div>`;
  }
  return `
    <div class="fork-list">
      ${state.forks
        .map(
          (f) => `
        <div class="fork-item">
          <div class="row" style="justify-content:space-between">
            <div class="row">
              <span class="pill cutoff">Turn ${f.upto_turn}/${f.total_turns}</span>
              <span class="pill">${esc(f.mode)}</span>
              <span class="pill">${esc(f.status)}</span>
            </div>
            <div class="row">
              <button class="btn btn-xs" type="button" data-open-snap="${esc(f.snapshot_path)}">${esc(s.openSnapshot)}</button>
              <button class="btn btn-xs btn-danger" type="button" data-del-fork="${esc(f.fork_id)}">${esc(s.deleteFork)}</button>
            </div>
          </div>
          <div><strong>${esc(f.parent_title || f.parent_conversation_id)}</strong></div>
          <div class="mono">${esc(s.parentLabel)}: ${esc(f.parent_conversation_id)}${
            f.child_conversation_id ? ` → ${esc(f.child_conversation_id)}` : ""
          }</div>
          ${
            f.branch_prompt_preview
              ? `<div class="turn-reply">${esc(f.branch_prompt_preview)}</div>`
              : ""
          }
          <div class="brand-sub">${esc(f.created_at)} · ${(f.snapshot_bytes / 1024).toFixed(1)} KiB</div>
        </div>
      `
        )
        .join("")}
    </div>
  `;
}

function bindEvents(root: HTMLElement): void {
  root.querySelector("#btn-lang")?.addEventListener("click", () => {
    userToggledLang = true;
    state.lang = state.lang === "zh" ? "en" : "zh";
    render();
  });

  root.querySelectorAll<HTMLButtonElement>("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const next = btn.dataset.tab as "fork" | "history";
      state.activeTab = next;
      if (next === "history") {
        try {
          const res = await callTool<{ forks: ForkRecord[] }>("app_list_forks", { limit: 30 });
          state.forks = res.forks || [];
        } catch {
          // ignore
        }
      }
      render();
    });
  });

  if (state.activeTab === "fork") {
    let searchTimer: number | undefined;
    const searchEl = root.querySelector<HTMLInputElement>("#search-input");
    searchEl?.addEventListener("input", () => {
      state.searchQuery = searchEl.value;
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(() => {
        void refreshConversations();
      }, 260);
    });

    root.querySelectorAll<HTMLButtonElement>("[data-src]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.sourceFilter = btn.dataset.src as SourceFilter;
        void refreshConversations();
      });
    });

    root.querySelector("#btn-refresh")?.addEventListener("click", () => {
      void refreshConversations();
    });

    const convSelect = root.querySelector<HTMLSelectElement>("#conv-select");
    convSelect?.addEventListener("change", () => {
      void selectConversation(convSelect.value);
    });

    const chkSub = root.querySelector<HTMLInputElement>("#chk-subagents");
    chkSub?.addEventListener("change", () => {
      state.includeSubagents = chkSub.checked;
      void refreshConversations();
    });

    root.querySelectorAll<HTMLElement>("[data-turn]").forEach((card) => {
      card.addEventListener("click", (ev) => {
        const target = ev.target as HTMLElement | null;
        if (target?.closest("[data-inspect]") || target?.closest("[data-stop-select]")) {
          return;
        }
        const idx = Number(card.dataset.turn || 1);
        if (idx >= 1) {
          state.uptoTurn = idx;
          render();
        }
      });
    });

    root.querySelectorAll<HTMLButtonElement>("[data-inspect]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const idx = Number(btn.dataset.inspect || 1);
        void toggleExpandTurn(idx);
      });
    });

    root.querySelectorAll<HTMLButtonElement>("[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.mode = btn.dataset.mode as ForkMode;
        render();
      });
    });

    const chkTools = root.querySelector<HTMLInputElement>("#chk-tool-outputs");
    chkTools?.addEventListener("change", () => {
      state.includeToolOutputs = chkTools.checked;
    });

    const chkThink = root.querySelector<HTMLInputElement>("#chk-thinking");
    chkThink?.addEventListener("change", () => {
      state.includeThinking = chkThink.checked;
    });

    const chkConfirm = root.querySelector<HTMLInputElement>("#chk-confirm-only");
    chkConfirm?.addEventListener("change", () => {
      state.confirmOnly = chkConfirm.checked;
    });

    const branchEl = root.querySelector<HTMLTextAreaElement>("#branch-input");
    branchEl?.addEventListener("input", () => {
      state.branchPrompt = branchEl.value;
    });

    root.querySelector("#btn-fork-new")?.addEventListener("click", () => {
      void handleForkIntoNewConversation();
    });
    root.querySelector("#btn-copy-prompt")?.addEventListener("click", () => {
      void handleCopyOnly();
    });
    root.querySelector("#btn-attach-ctx")?.addEventListener("click", () => {
      void handleAttachContext();
    });

    root.querySelector("#btn-copy-last")?.addEventListener("click", async () => {
      if (!state.lastLaunch) return;
      const ok = await copyText(state.lastLaunch.forkMessage);
      state.statusMsg = {
        kind: ok ? "success" : "info",
        text: ok ? t().copied : state.lastLaunch.snapshotPath,
      };
      render();
    });

    root.querySelector("#btn-open-snap")?.addEventListener("click", () => {
      if (!state.lastLaunch) return;
      void openSnapshotInSidePane(state.lastLaunch.snapshotPath);
    });

    root.querySelector("#btn-copy-child")?.addEventListener("click", async () => {
      if (!state.lastLaunch?.childConversationId) return;
      const ok = await copyText(state.lastLaunch.childConversationId);
      if (ok) {
        state.statusMsg = { kind: "success", text: `${t().copied}: ${state.lastLaunch.childConversationId}` };
        render();
      }
    });
  } else {
    root.querySelectorAll<HTMLButtonElement>("[data-open-snap]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const path = btn.dataset.openSnap || "";
        if (path) void openSnapshotInSidePane(path);
      });
    });

    root.querySelectorAll<HTMLButtonElement>("[data-del-fork]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const fid = btn.dataset.delFork || "";
        if (fid) void handleDeleteFork(fid);
      });
    });
  }
}

function render(): void {
  const root = document.getElementById("app");
  if (!root) return;
  const s = t();

  // Preserve active input focus/cursor across re-renders when typing in search/branch
  const activeId = (document.activeElement as HTMLElement | null)?.id;
  const activeSelStart = (document.activeElement as HTMLInputElement | null)?.selectionStart ?? null;
  const activeSelEnd = (document.activeElement as HTMLInputElement | null)?.selectionEnd ?? null;

  root.innerHTML = `
    <div class="shell">
      <div class="topbar">
        <div class="brand">
          <div class="brand-dot">Y</div>
          <div>
            <div class="brand-title">Conversation Forker</div>
            <div class="brand-sub">${esc(s.subtitle)}</div>
          </div>
        </div>
        <div class="topbar-actions">
          <div class="tabs">
            <button class="tab-btn ${state.activeTab === "fork" ? "active" : ""}" data-tab="fork" type="button">${esc(s.tabFork)}</button>
            <button class="tab-btn ${state.activeTab === "history" ? "active" : ""}" data-tab="history" type="button">${esc(s.tabHistory)} (${state.forks.length})</button>
          </div>
          <button class="btn btn-xs" id="btn-lang" type="button">${state.lang === "zh" ? "EN" : "中文"}</button>
        </div>
      </div>
      ${state.activeTab === "fork" ? renderForkTab() : renderHistoryTab()}
    </div>
  `;

  bindEvents(root);

  if (activeId && (activeId === "search-input" || activeId === "branch-input")) {
    const el = document.getElementById(activeId) as HTMLInputElement | HTMLTextAreaElement | null;
    if (el) {
      el.focus();
      if (activeSelStart !== null && activeSelEnd !== null) {
        try {
          el.setSelectionRange(activeSelStart, activeSelEnd);
        } catch {
          // ignore
        }
      }
    }
  }
}

async function boot(): Promise<void> {
  render();
  try {
    await app.connect();
    state.hostCapabilities = app.getHostCapabilities();
    applyHostCtx(app.getHostContext());

    // Fallback load if opened via entrypoint without cached toolresult yet
    if (state.conversations.length === 0) {
      const data = await callTool<{
        conversations: ConversationSummary[];
        selected?: { conversation?: ConversationSummary; turns?: TurnSummary[] };
        forks?: ForkRecord[];
      }>("open_forker", {});
      ingestOpenPayload(data as unknown as Record<string, unknown>);
    }
  } catch (err) {
    state.statusMsg = { kind: "danger", text: `MCP App connect error: ${String(err)}` };
  }
  render();
}

void boot();
