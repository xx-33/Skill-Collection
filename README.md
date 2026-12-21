# Skill-Collection

个人通用 AI Agent Skills 集合仓库，采用标准 `skills/<skill-name>/SKILL.md` 单仓多目录结构，支持跨设备按需拉取单个 Skill 或按白名单批量管理，兼容 Antigravity、Claude Code、Codex、Cursor、Gemini CLI、CodeBuddy、WorkBuddy 等主流 Agent 工具。

---

## Skills 目录（共 10 个）

### 1. 设计、交互与演示（Visual & Presentation）

| Skill | 适用场景 | 配套资源 | 文档 |
| :--- | :--- | :--- | :--- |
| `product-ui-critique` | 只读 UI / 产品 / 设计方案深度评审：不乱改代码，从信息层级、对齐留白、配色对比、图标一致性、交互摩擦与功能减法 6 维度输出 P0/P1/P2 可落地评审清单 | — | [SKILL.md](./skills/product-ui-critique/SKILL.md) |
| `interactive-ui-preview` | 跨平台通用的「可交互 UI 原型先行」工作流：改业务代码前先渲染高保真、可直接点击互动的单文件 HTML 预览样图，确认后再 1:1 落代码 | — | [SKILL.md](./skills/interactive-ui-preview/SKILL.md) |
| `ppt-review-studio` | 端到端 PPT 制作与可视化逐页审阅闭环：高留白 PPTX 构建、真实渲染视觉自检、生成单文件可翻页/看演讲备注/逐页批注并一键复制结构化修改指令的 HTML 预览台 | `scripts/build_preview_studio.py` | [SKILL.md](./skills/ppt-review-studio/SKILL.md) |

### 2. 工程协作与 Git 安全（Engineering & Git）

| Skill | 适用场景 | 配套资源 | 文档 |
| :--- | :--- | :--- | :--- |
| `repo-onboarding-guide` | 陌生开源仓库与代码压缩包「10 分钟速通指南」：安装依赖前先只读核验本机系统/硬件/运行时门槛，输出核心架构、最小可跑通命令与二开文件地图 | — | [SKILL.md](./skills/repo-onboarding-guide/SKILL.md) |
| `safe-git-sync` | 双向安全 Git 同步闭环：拉取时保留本地环境配置（新增字段递归合并、锁定日志与凭据卡死避坑），提交与推送前自动拦截密钥/敏感文件（覆盖首次推送与未推送提交）/非匿名身份与误强推 | `scripts/pre_push_check.py` | [SKILL.md](./skills/safe-git-sync/SKILL.md) |
| `work-style-task-execution` | 个人工作风格与任务执行规范：结论先行分级汇报、API 并发与限流控制、工具选择避坑、四级敏感操作分级与长任务断点续传 | — | [SKILL.md](./skills/work-style-task-execution/SKILL.md) |

### 3. 多 Agent 协作与系统运维（Multi-Agent & Ops）

| Skill | 适用场景 | 配套资源 | 文档 |
| :--- | :--- | :--- | :--- |
| `cross-agent-handoff` | 跨 AI 工具无缝接力交接：只读定位并流式抽取 Codex / Claude Code / Antigravity / Gemini CLI / CodeBuddy / WorkBuddy / dsh 等本地会话，保留工具调用轨迹并自动脱敏，秒级生成交接简报续跑 | `scripts/extract_recent_sessions.py` | [SKILL.md](./skills/cross-agent-handoff/SKILL.md) |
| `llm-api-relay-doctor` | OpenAI / Anthropic 协议接口与第三方中转站低消耗体检：最小 Token 测通模型目录、延迟（自动兼容推理模型 `max_completion_tokens`）、流式 SSE、Tool Calling、思考链与识图能力，不落盘明文 Key | `scripts/probe_relay.py` | [SKILL.md](./skills/llm-api-relay-doctor/SKILL.md) |
| `windows-disk-audit-and-migrate` | Windows 磁盘体检、A/B/C/D 四级风险清理清单（覆盖自建根目录与全盘空间对账）与零丢数据大目录迁移（校验拷贝 + NTFS 软链 `mklink /J` + 回滚安全网） | `scripts/audit_disk_usage.py` | [SKILL.md](./skills/windows-disk-audit-and-migrate/SKILL.md) |

### 4. 特定工具专项（Tool-Specific）

> 以下 Skill 面向特定客户端架构，按需单独拉取即可，无需全局安装。

| Skill | 适用场景 | 配套资源 | 文档 |
| :--- | :--- | :--- | :--- |
| `dsh-session-bulk-delete` | 为 DeepSeek Harness（dsh，Electron + Cordis 架构）补齐真正磁盘删除与批量删除会话：Host 删除路由、右键菜单、侧栏多选管理面板、进度与失败汇总 | `references/implementation.md` | [SKILL.md](./skills/dsh-session-bulk-delete/SKILL.md) |

---

## 快速使用（支持本机多工具一键软链或单挑安装）

### 方式 0：整库克隆 + 跨 AI 工具一键软链挂载（多工具日常最省心）

在一台设备上克隆一次后，运行内置零依赖脚本 [scripts/sync_local.py](./scripts/sync_local.py)，即可通过无需管理员权限的 NTFS 目录联接（Windows `mklink /J`）或软链（macOS / Linux）挂载到本机已安装的 Antigravity、Claude Code、Codex、CodeBuddy、WorkBuddy，后续只需在仓库内 `git pull` 一次即可全机同步：

```bash
git clone https://github.com/xx-33/Skill-Collection.git
cd Skill-Collection

# 1) 只读预览将挂载到本机哪些 AI 工具（不改任何文件；Windows 用 py，macOS/Linux 用 python3）
py scripts/sync_local.py --dry-run

# 2) 一键备份旧拷贝并切换为软链挂载，同时将执行纪律同步到全局常驻规则（GEMINI.md / CLAUDE.md / AGENTS.md）
py scripts/sync_local.py --replace-copies --sync-work-style-rule
```

### 方式 1：使用 `skills` CLI 单挑安装（推荐）

```bash
# 只安装某一个 Skill
npx skills add xx-33/Skill-Collection --skill interactive-ui-preview

# 交互式勾选想要安装的 Skill
npx skills add xx-33/Skill-Collection
```

### 方式 2：Git 稀疏检出（只下载单个子目录）

```bash
git clone --filter=blob:none --sparse https://github.com/xx-33/Skill-Collection.git
cd Skill-Collection
git sparse-checkout set skills/interactive-ui-preview
```

### 方式 3：整库克隆 + Antigravity `skills.json` 白名单按需启用

把仓库克隆到本地固定路径后，在全局 `~/.gemini/config/skills.json` 或项目 `.agents/skills.json` 中按需声明 `include_only`：

```json
{
  "entries": [
    {
      "path": "~/Skill-Collection/skills",
      "include_only": ["interactive-ui-preview", "safe-git-sync"]
    }
  ]
}
```

后续更新只需在本地仓库目录执行 `git pull`。

---

## 目录规范

新增 Skill 时请遵守统一结构：

```text
Skill-Collection/
├── .github/workflows/validate.yml  # 自动质检：校验 frontmatter、脚本语法、目录计数与功能回归
├── .githooks/                      # 本地 Git pre-commit / pre-push 自动防泄密与匿名身份门禁
├── scripts/
│   ├── sync_local.py               # 跨 AI 工具一键软链挂载与全局常驻规则同步脚本
│   └── setup_repo.py               # 一键配置本仓匿名 Git 身份并启用 .githooks
├── AGENTS.md                       # 供主流 AI Agent 进仓自动读取的强制准则入口
├── CHANGELOG.md                    # Skill 版本与重要改动记录（多机 pull 一眼看变化）
├── CLAUDE.md                       # 指向 @AGENTS.md，兼容原生 Claude Code
├── LICENSE                         # CC BY-NC-SA 4.0 协议（个人免费使用，禁止商用）
├── .gitattributes
├── .gitignore
├── README.md
└── skills/
    └── <skill-name>/
        ├── SKILL.md                # 必需：包含 YAML frontmatter (name, version, description) 与执行步骤
        ├── references/             # 可选：较长的参考手册（按需渐进加载）
        └── scripts/                # 可选：配套辅助脚本
```

---

## 操作前必读准则与提交维护规范（供所有 AI 助手与协作者遵循）

任何 AI 助手或协作者向本仓库新增、修改、删除或推送内容前，**必须先完整遵守以下准则**：

### 0. 操作前黄金准则（动手前必看）
1. **先同步再动工（防多端/多 AI 覆盖）**：本仓库会被多个 AI 工具与多台设备共同维护。修改任何文件前，必须先执行 `git fetch origin` 与 `git status --short --branch`；若本地落后远端，先拉取同步再编辑，严禁基于陈旧本地副本覆盖他人/其他 AI 的最新提交。
2. **公私仓库严格分流**：本仓库为 **Public 公开通用库**，只收纳可复用、脱敏、合规的通用工作流或通用工具技能；涉及个人隐私、公司内部业务、特定私有脚本或不宜公开的内容，一律放进私密仓库，严禁混入本仓。
3. **破坏性操作先确认**：删除 Skill、重写 Git 历史、`git push --force` 均属于高风险操作，动手前必须向用户说明影响范围并取得明确确认。
4. **配套脚本先自检再提交**：凡在 `scripts/` 中新增或修改脚本，提交前必须完成语法校验（如 `python -m py_compile` / `node --check`）与 `--help` 冒烟测试，并清理 `__pycache__/` 等缓存文件。
5. **敏感/下架内容「彻底抹除」原则**：若某文件或 Skill 因包含敏感信息、误提交凭据或不宜公开而需要从本公开库移除，**绝不能只做一次普通 `git rm` 提交就结束**（普通删除仍会完整保留在旧 commit 历史中，任何人都能浏览并复原）。经用户确认后，必须执行历史重写将其从整个 Git 历史中彻底清除：
   - 当仓库已有较多有价值的正常提交历史时，**优先使用 `git filter-repo --invert-paths --path <path>`**（或交互式 `git rebase`）精准切除目标路径，完整保留其他提交记录，不要无脑压平整个仓库历史；仅在全新初期仓库才可采用孤儿分支重建单次初始提交。
   - 重写后执行本地清理（`git reflog expire --expire=now --all && git gc --prune=now --aggressive`），强推覆盖远端（`git push --force`），再用 `git rev-list --all --objects` 与 `git log --all --stat -- <path>` 验证 **0 残留**。

### 1. 命名与结构要求
- **目录与名称一致**：目录名必须位于 `skills/<skill-name>/`，采用**小写英文 + 连字符**（kebab-case，例如 `interactive-ui-preview`），且与 `SKILL.md` 顶部 YAML frontmatter 中的 `name` 字段完全一致。
- **必需 Frontmatter**：每个 `SKILL.md` 必须以规范的 YAML frontmatter 开头，包含 `name`、`version`（语义化版本号，如 `1.0.0`）与 `description`（`description` 需清晰说明**做什么**、**何时触发**、**何时跳过**，便于 Agent 准确按需加载）。
- **保持通用与精炼**：新 Skill 须具备明确可复现的步骤或实用脚本（宁缺毋滥，不塞两三句常识水货）；特定工具专项归入「特定工具专项」分组；超长参考资料拆分至 `references/` 子目录，保持主 `SKILL.md` 简洁。

### 2. 同步更新清单
每次改动 Skill 后，**提交前必须同步完成**：
1. 递增对应 `SKILL.md` 的 `version:`，并在 [CHANGELOG.md](./CHANGELOG.md) 追加一条简短变更记录。
2. 更新本文件顶部对应分类的 **Skills 目录** 表格（新增行 / 更新说明 / 移除已删除项），确保相对链接有效并同步顶部总数量。
3. 检查未引入多余的临时文件、构建产物、系统垃圾文件（如 `.DS_Store`、`Thumbs.db`、`__pycache__/`）或无关修改。

### 3. Git Commit Message 规范（Conventional Commits）
提交信息统一使用英文前缀 + 清晰摘要，格式为 `<type>(<scope>): <subject>`：

| Type | 含义 | 示例 |
| :--- | :--- | :--- |
| `feat` | 新增 Skill 或为现有 Skill 增加核心能力 | `feat(interactive-ui-preview): add responsive breakpoint toggle rule` |
| `fix` | 修复 Skill 指令歧义、脚本缺陷或失效链接 | `fix(skills): correct YAML frontmatter formatting` |
| `docs` | 仅更新 `README.md`、`AGENTS.md`、说明文档或示例 | `docs(readme): update skill index and install commands` |
| `refactor` | 重构 Skill 结构或拆分 `references/`（不改变核心行为） | `refactor(ui-preview): extract template checklist to references` |
| `chore` | 仓库维护、配置调整或清理冗余文件 | `chore: remove deprecated experimental skill` |

### 4. 安全与脱敏红线（严格禁止）
- **严禁提交任何敏感信息**：包括但不限于 API Key、Token、密码、个人真实手机号/邮箱/家庭住址、公司内网域名/IP 与专有业务数据。
- **严禁暴露真实身份作为 Git Author / Committer**：首次克隆后先运行 `py scripts/setup_repo.py`（macOS/Linux 用 `python3 scripts/setup_repo.py`），自动设置本仓库局部匿名提交身份（`xx-33 <223436141+xx-33@users.noreply.github.com>`）并启用 `.githooks` 自动门禁，禁止使用个人真实姓名或公司邮箱。
- 示例与占位符统一使用泛化名称（如 `your-username`、`example-project`、`https://api.example.com`）。
- 推送前必须执行 `git status`、`git diff`、`git log -1 --format=fuller`，并运行 `py skills/safe-git-sync/scripts/pre_push_check.py --repo . --public`（或 `python3`）确认 `PASS` 后再 `git push`。

---

## 开源协议

本仓库全部内容基于 [CC BY-NC-SA 4.0](./LICENSE)（署名-非商业性使用-相同方式共享 4.0 国际）协议发布：
- 欢迎个人学习、日常使用与署名分享；
- **未经作者书面许可，禁止用于任何商业用途或付费打包倒卖**；
- 仓库内所有脚本与规范均按“现状（AS-IS）”提供，使用前请自行核对风险。
