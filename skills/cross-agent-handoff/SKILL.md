---
name: cross-agent-handoff
version: 1.3.1
description: >-
  跨 AI 编程工具（Codex、Antigravity、Gemini CLI、CodeBuddy、WorkBuddy、Cursor 等）的只读会话发现、
  上下文抽取与结构化任务交接。适用于用户要求读取另一个 AI 工具的近期对话并接力未完成任务、诊断上一个
  Agent 哪里做错了，或在切换模型/耗尽额度前生成精简交接简报的场景。不适用于无外部会话历史参与的同会话任务。
  Keywords: session handoff, resume chat transcript, cross-agent context transfer, jsonl session digest.
---

# 跨 Agent 任务交接（无缝多工具接力）

当用户触发额度上限、遇到卡死的 Agent 或打算切到其他工具里更强的模型时，严禁把几 MB 的原始会话日志直接塞进上下文窗口。标准做法是：**定位会话 → 流式抽取 → 核验真实工作区状态 → 生成精简交接简报 → 干净续跑**。

## 核心护栏

1. **对外部会话存储严格只读**：交接期间绝不修改、修复或删除其他 Agent 的数据库、JSONL 日志或状态文件。
2. **禁止把原始日志倾倒进上下文**：会话 JSONL 通常包含数 MB 的工具 stdout、文件快照和 base64 图片，必须先用本地脚本流式过滤抽取。
3. **自动脱敏密钥**：汇总前先遮蔽所有匹配常见密钥前缀的 API Key、Token 或凭证。
4. **信磁盘不信嘴**：读完上一个 Agent **声称**完成了什么之后，动手前必须先核验真实工作区文件（`git status`、`git diff`、文件时间戳）。

## 工作流

### 第 1 步：定位目标工具的近期会话

检查常见用户主目录路径，**并解析符号链接 / Windows Junction**（用户常把 `.codex`、`.codebuddy`、`.workbuddy` 或 `.gemini` 等大目录迁到副盘）：

| 工具 | 常见本地会话位置 |
| :--- | :--- |
| **Codex (OpenAI)** | `~/.codex/sessions/**/*.jsonl`、`~/.codex/archived_sessions/`、`~/.codex/state_*.sqlite`（`threads` 表） |
| **Antigravity** | `~/.gemini/antigravity/brain/<uuid>/.system_generated/logs/transcript.jsonl`（原生解析 `USER_INPUT` / `PLANNER_RESPONSE` + `tool_calls`，默认跳过无用户轮次的内部 subagent 日志） |
| **Gemini CLI** | `~/.gemini/tmp/**/*.jsonl` |
| **CodeBuddy (CLI / IDE)** | `~/.codebuddy/projects/**/*.jsonl`；IDE 目录 `%LOCALAPPDATA%/CodeBuddyExtension/Data/*/CodeBuddyIDE/*/history/` 为专有 `.json` 格式（脚本会如实提示文件数，不做盲猜解析） |
| **WorkBuddy** | `~/.workbuddy/projects/**/*.jsonl` |
| **DeepSeek Harness (dsh)** | `~/.dsh/sessions/`（或 `$DSH_HOME/sessions/`）；注：部分版本为 `.zstd` 压缩会话，零依赖脚本仅提示数量不直接解压，需 `zstandard` 或 dsh 导出 |
| **通用 / 已迁移目录** | 跟随 Junction 目标路径（`os.path.realpath`），或通过 `--extra-dir` 传入迁移后的数据根目录（注：Cursor 等专有 SQLite 格式需按实际库表单独只读查看） |

运行配套的只读辅助脚本 [extract_recent_sessions.py](./scripts/extract_recent_sessions.py)（以下 `<SKILL_DIR>` 指当前 `SKILL.md` 所在目录；Windows 下优先用 `py`，macOS/Linux 用 `python3`）列出近期会话并抽取含工具调用轨迹（`[tool: ...]`）的脱敏摘要：

```bash
# 1) 列出检测到的工具中最近的 10 个会话（可加 --tool 筛选，未知工具名会直接报错提示）
py "<SKILL_DIR>/scripts/extract_recent_sessions.py" --list --tool codex --limit 10

# 2) 抽取指定会话文件的干净脱敏摘要（最近 20 轮，自动保留最后修改的文件/命令轨迹）
py "<SKILL_DIR>/scripts/extract_recent_sessions.py" --file "/path/to/session.jsonl" --max-turns 20
```

### 第 2 步：还原真相（对话 + 工作区交叉核验）

只提取高信噪比轮次（用户目标、关键决策、助手最终结论、报错堆栈、改动文件路径），然后立刻对照真实工作区核验：
- 运行 `git status --short` / `git diff --stat`（非 Git 仓库则查看文件修改时间）。
- 标出所有“上一个 Agent 声称已修好或测试通过，但磁盘文件不符或存在回归”的不一致点。

### 第 3 步：动手前先输出精简交接简报

写代码前先给出 5 段式精简交接简报（不超过 10–20 行）：
1. **原始目标**：用户真正想达成的事。
2. **已完成且已核验**：磁盘确认存在且正常工作的改动。
3. **损坏 / 未完成 / 回归点**：上一个 Agent 留下的确切问题位置。
4. **当前约束**：用户偏好、环境怪癖，以及不能碰的文件。
5. **下一步动作**：现在立刻要执行的第一个具体操作。

若用户已明确指令“接手并直接完成”，输出简报后立即进入执行；若用户要求先查看/评估，则暂停等待确认。

### 第 4 步：对外交接（离开当前会话前）

当用户要求为其他工具或队友准备交接文档时，输出一份干净的 Markdown 文件（如 scratch/工作区下的 `HANDOFF.md`），包含相同的 5 个部分外加精确的构建/测试命令和文件绝对路径，并脱敏所有密钥。
