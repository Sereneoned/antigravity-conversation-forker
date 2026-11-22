# Antigravity Conversation Forker

[English](README.md) | [简体中文](README.zh-CN.md)

**零客户端魔改、基于 Antigravity 官方 MCP App 插件体系实现的「桌面端对话分叉器」——像 Codex 一样按任意轮次切片继承记忆，在同项目内一键开出二次对话。**

---

## 为什么做这个项目（痛点说明）

Google Antigravity 的终端版 `agy` 原生提供了 `/fork`，但 **Antigravity 桌面端 App 至今没有图形化的一键分叉按钮**。日常重度使用时会有三个明显痛点：

1. **不想切去黑框终端**：在桌面端用内置终端敲 `agy` `/resume` 导入桌面对话再 `/fork`，生成的是 CLI 会话，不会变成桌面端左侧栏里可直接点开的常规项目对话。
2. **`@conversation:` 只是“按需读摘要”**：在桌面端开新对话 `@` 引用历史会话时，宿主只传过去标题和 ID，无法像 Codex 那样精确控制“**只继承截至第 K 轮的记忆，彻底排除第 K+1 轮之后试错弯路**”。
3. **长任务分叉或换号续跑烧额度**：想在长会话中途拆两条实验线，或者切账号前把上下文无损带走时，手工复制粘贴极容易遗漏工具调用与改过的文件清单。

**Conversation Forker** 通过 Antigravity 官方的 **MCP Apps（SEP-1865 + `com.google.antigravity/ui` 扩展）** 直接在桌面端右侧栏 **`+` 菜单** 和左侧栏嵌入原生面板，做到既安全抗升级，又接近 Codex 的图形化分叉体验。

---

## 与 Codex 原生分叉的真实对比（不吹不黑）

| 能力维度 | Codex 原生 Fork | Conversation Forker 插件 |
| :--- | :--- | :--- |
| **桌面端图形化选第 `K` 轮分叉** | 原生支持 | **支持** — 右侧栏可视化时间线，点击任意 Turn 即设为分叉终点 |
| **同项目内直接生成桌面端新对话** | 原生支持 | **支持** — 调用官方 `ui/message`（`target: "new"`）直接拉起 |
| **严格隔离第 `K+1..N` 轮试错污染** | 原生支持 | **支持** — 后端按轮次硬切片，绝不泄露分叉点之后的任何步骤 |
| **恢复被截断的工具输出与回复原文** | 原生支持 | **支持** — 自动按 `step_index` 流式回读 `transcript_full.jsonl` |
| **不魔改客户端 / 抗自动更新** | 原生 | **支持** — 纯标准用户插件目录（`~/.gemini/config/plugins/`） |
| **跨分支共享上游 Prompt Cache** | 同前缀可命中 | **不支持** — 新对话本质上是携带记忆快照起跑的新会话，首轮需重新计入输入上下文 |

---

## 核心特性

- **运行时零第三方依赖**：后端纯 Python 3.10+ 标准库 MCP stdio 服务；前端使用 `@modelcontextprotocol/ext-apps` 预编译为单文件 `ui/dist/app.html`，终端用户**无需安装 Node.js**。
- **App + CLI 双端会话扫描**：自动读取 `~/.gemini/antigravity/brain` 与 `~/.gemini/antigravity-cli/brain`，默认过滤内部子代理会话（也可勾选显示），支持搜索与最近排序。
- **单轮原文展开排查**：时间线展示每轮 Prompt 摘要、最终回复、模型、工具次数与改动文件胶囊；点「展开全文」可按需查看未截断的完整轮次内容。
- **三种记忆继承模式**：
  - `smart`（智能均衡）：完整保留所有用户提问 + 最近 4 轮富上下文 + 早期轮次精炼摘要。
  - `compact`（省额度精简）：只提取每轮意图、最终结论与涉及文件清单，把新会话冷启动 Token 压到最低。
  - `full`（全量无损）：从 `transcript_full.jsonl` 还原完整原文；当内联正文超过 24,000 字符时，自动内嵌全轮次目录 + 尾部原文，并指示新对话优先 `read_file` 完整快照文件。
- **可追溯分叉谱系**：每次分叉都会将完整 Markdown 快照落盘至 `${PLUGIN_DATA}/forks/<fork_id>.md`，并在 `index.json` 中记录 `父对话 ID -> 截止轮次 -> 新对话 ID`。
- **配套 Skill 支持**：自带 `skills/conversation-forker/SKILL.md`，在聊天里直接说“帮我把刚才对话从第 3 轮分叉出去”也能唤起面板或生成快照。

---

## 一键安装（无需 Node.js）

前置条件：**Python 3.10+** 与 **Google Antigravity 桌面端**。

```bash
git clone https://github.com/Sereneoned/antigravity-conversation-forker.git
cd antigravity-conversation-forker
python scripts/install.py
```

安装脚本会将插件打包复制到 `~/.gemini/config/plugins/conversation-forker/`，并自动将 `mcp_config.json` 指向当前可用的 Python 解释器。

卸载命令：

```bash
python scripts/install.py --uninstall
```

---

## 在 Antigravity 桌面端使用

1. 在某个项目的任意对话中，点击右上角 **Side Pane（侧边栏）的 `+` 按钮** → 选择 **Conversation Forker**（或直接在聊天框里让 AI 打开 Conversation Forker）。
2. 在下拉框中选择要分叉的对话（默认自动选中最近活跃对话），点击时间线中的任意一轮 **`Turn K`** 作为分叉点。
3. 选择继承模式（`智能均衡` / `省额度精简` / `全量无损`），可选勾选是否带思考链/工具输出，或勾选「只确认记忆，先不动手」。
4. 填写新分支起点指令，点击 **分叉到新对话**。
5. Antigravity 会在当前项目下立即创建一个全新对话并开始接续执行，同时插件页面会显示新对话 ID 与本地快照路径。

> **提示**：若从最左侧导航栏的全局入口打开，因全局视图不归属具体对话/项目，宿主不会提供 `ui/message` 创建新对话权限；界面会自动切换为 **生成并复制分叉提示词** 模式，并提示从对话右侧栏 `+` 打开以获得一键建新对话体验。

---

## 架构说明与二次开发

协议交互流程与模块拆分见 [docs/architecture.md](docs/architecture.md)。

如需修改前端面板 `ui/src/` 并重新打包：

```bash
cd ui
npm install
npm run typecheck
npm run build
```

运行全套单元测试与 MCP stdio 端到端测试：

```bash
python -m unittest discover -s tests -v
```

---

## 开源协议

[MIT](LICENSE)
