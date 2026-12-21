# Agent Instructions for Skill-Collection

任何 AI 助手或协作者向本仓库新增、修改、删除或推送内容前，**必须完整遵守以下准则**（本文件是维护规范的唯一真相源；`CLAUDE.md` 通过 `@AGENTS.md` 引用此处）。

## 0. 操作前黄金准则
1. **先同步再动工（防多端/多 AI 覆盖）**：修改任何文件前，先执行 `git fetch origin` 与 `git status --short --branch`；若本地落后远端，先拉取同步再编辑，严禁基于陈旧副本覆盖最新提交。
2. **公私仓库严格分流**：本仓库为 **Public 公开通用库**，只收纳可复用、脱敏、合规的通用工作流或工具技能；个人隐私、公司内部业务、私有脚本一律放进私密仓库，严禁混入本仓。
3. **破坏性操作先确认**：删除 Skill、重写 Git 历史、`git push --force` 均属高风险操作，动手前必须说明影响范围并取得用户明确确认。
4. **本地一键全量质检**：凡新增/修改 Skill 或脚本，提交前必须运行：
   ```bash
   py scripts/validate.py            # Windows（macOS/Linux 用 python3）
   # 若增删 Skill，可先跑 py scripts/validate.py --update-readme 自动同步 README 顶部数量
   ```
5. **敏感/下架内容「彻底抹除」原则**：误提交敏感信息或需下架非公开 Skill 时，绝不能只做普通 `git rm`。经用户确认后使用 `git filter-repo --invert-paths --path <path>`（或交互式 `git rebase`）切除目标路径，清理本地 reflog/gc，强推覆盖远端，并用 `git rev-list --all --objects` 与 `git log --all --stat -- <path>` 验证 **0 残留**。

## 1. 命名与结构要求
- **目录与名称一致**：位于 `skills/<skill-name>/`，采用**小写英文 + 连字符**（kebab-case），与 `SKILL.md` 顶部 YAML frontmatter 的 `name` 完全一致。
- **必需 Frontmatter**：包含 `name`、`version`（语义化版本号 `x.y.z`）与 `description`（写清**做什么**、**何时触发**、**何时跳过**）。
- **保持通用与精炼**：新 Skill 须具备可复现步骤或实用脚本；特定工具专项归入 README「特定工具专项」分组；长参考资料拆至 `references/`。

## 2. 提交前同步清单
1. 递增对应 `SKILL.md` 的 `version:`，并在 [CHANGELOG.md](./CHANGELOG.md) 追加简短变更记录。
2. 更新 [README.md](./README.md) 对应分类表格（新增/更新/移除项），并运行 `py scripts/validate.py --update-readme` 同步总数。
3. 确认未引入临时文件、构建产物、系统垃圾（`.DS_Store`、`Thumbs.db`、`__pycache__/`）。
4. 首次克隆后先运行 `py scripts/setup_repo.py` 配置局部匿名 Git 身份与 `.githooks`。

## 3. Git Commit Message 规范（Conventional Commits）
统一格式 `<type>(<scope>): <subject>`：

| Type | 含义 | 示例 |
| :--- | :--- | :--- |
| `feat` | 新增 Skill 或核心能力 | `feat(safe-git-sync): support pre-push stdin refs` |
| `fix` | 修复指令歧义、脚本缺陷或失效链接 | `fix(probe-relay): scrub echoed API key from errors` |
| `docs` | 仅更新文档、README、AGENTS.md | `docs(readme): streamline install instructions` |
| `refactor` | 重构结构或拆出脚本/references | `refactor(ci): extract scripts/validate.py` |
| `chore` | 仓库维护、配置调整或清理冗余 | `chore: remove deprecated skill` |

## 4. 安全与脱敏红线
- **严禁提交敏感信息**：API Key、Token、密码、真实姓名/手机号/邮箱/住址、内网域名/IP 与专有数据。
- **严禁暴露真实 Git Author / Committer**：运行 `py scripts/setup_repo.py` 启用 `xx-33 <223436141+xx-33@users.noreply.github.com>` 与 `.githooks`（`pre-commit` 快速只扫暂存区，`pre-push` 精确读取 stdin refs 扫待推送提交）。
- 示例占位符统一泛化（`your-username`、`example-project`、`https://api.example.com`）。
- 推送前核验 `git status`、`git diff`、`git log -1 --format=fuller` 并确认 `py scripts/validate.py` 通过。
