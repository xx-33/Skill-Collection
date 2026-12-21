# Agent Instructions for Skill-Collection

任何 AI 助手或协作者向本仓库新增、修改、删除或推送内容前，**必须完整遵守以下准则**（本文件是维护规范的唯一真相源）。

## 0. 操作前黄金准则
1. **禁止接入或使用 Claude**：本仓库严禁在 Claude 系列客户端或模型中挂载、运行或维护；全仓（含文档、`skills/` 与 `scripts/`）禁止添加 `CLAUDE.md`、`~/.claude` 路径支持或 `Claude Code` 兼容目标（由 `validate.py` 全仓扫描强制拦截）。
2. **先同步再动工（防多端覆盖）**：编辑前先执行 `git fetch origin` 与 `git status --short --branch`；若本地落后远端，先拉取同步再修改。
3. **公私严格分流**：本仓为 **Public 公开通用库**，只放可复用、脱敏的通用技能；个人隐私、公司内部业务或私有脚本一律进私密仓库。
4. **破坏性操作先确认**：删除 Skill、重写 Git 历史、`git push --force` 前必须说明影响范围并取得用户明确确认。
5. **敏感/下架内容彻底抹除**：误提交敏感凭据或需下架非公开内容时，经用户确认后用 `git filter-repo --invert-paths --path <path>` 重写历史并清理 reflog/gc、强推覆盖，最后用 `git rev-list --all --objects` 验证 0 残留。

## 1. 轻量化版本与校验规范（规则与 `validate.py` 严格对齐）
- **结构与 Frontmatter**：目录名须为 `skills/<kebab-case>/`，与 `SKILL.md` 的 `name` 一致；frontmatter 须含 `name`、`version`（`x.y.z`）与中英双语触发 `description`（含 `Keywords:`）。
- **按需升版，拒绝繁文缛节**：
  - **纯文档微调**（润色措辞、修错字、补示例）：**无需**升 `version:`，也**无需**写 `CHANGELOG.md`。
  - **脚本或目录变更**（新增/删除 Skill，或修改 `skills/<name>/scripts/` 代码）：**必须**递增对应 `SKILL.md` 的 `version:`，并在 [CHANGELOG.md](./CHANGELOG.md) 顶部记一行极简摘要（单条 ≤ 1 行；`validate.py` 会自动对比基准分支强制校验）。
- **提交前一键自检**：
  ```bash
  py scripts/setup_repo.py   # 首次克隆配置匿名身份 xx-33 与 .githooks（macOS/Linux 用 python3）
  py scripts/validate.py     # 自动校验元数据、双语触发词、脚本改动升版对齐与全部回归测试
  ```
  *(增删 Skill 后可加 `--update-readme` 自动更新 README 顶部技能计数。)*

## 2. 安全红线与提交格式
- **零敏感信息与匿名身份**：严禁提交真实密钥、密码、内网 IP 或个人/公司邮箱；Git Author 与 Committer 必须为 `xx-33 <223436141+xx-33@users.noreply.github.com>`（由 `.githooks` 自动拦截兜底）。
- **Conventional Commits**：提交信息格式为 `<type>(<scope>): <subject>`（`feat` / `fix` / `docs` / `refactor` / `chore`）。
