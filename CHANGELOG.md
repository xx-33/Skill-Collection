# Changelog

记录 `Skill-Collection` 中各 Skill 的版本演进与重要改动，方便多设备 `git pull` 后快速了解变更。

## 2026-12-21

### Added
- **跨工具本地一键挂载与仓库自保护**：
  - `scripts/sync_local.py`：零依赖将本仓通用 Skill 通过 NTFS Junction（Windows 免管理员）或软链（macOS/Linux）一键挂载到 Antigravity、Claude Code、Codex、CodeBuddy、WorkBuddy，默认备份旧拷贝不丢数据，并支持 `--sync-work-style-rule` 将 `work-style-task-execution` 同步至全局常驻规则文件
  - `scripts/setup_repo.py` 与 `.githooks/`：一键配置本仓匿名 Git 身份并启用 `pre-commit` / `pre-push` 自动安全门禁

### Changed
- **边界漏洞修复与多端体验升级**：
  - `safe-git-sync` (`1.2.0`)：`pre_push_check.py` 修复新仓库首次推送 / 新建无上游分支漏扫已提交内容的问题（回退 `HEAD --not --remotes`），补齐未推送提交的危险文件名扫描与 Committer（`%ce`）身份核验，放行 `.env.example`/`.sample`/`.template`，新增 `github_pat_`、`hf_` 与飞书/钉钉/企微/Slack Webhook 识别；文档补充 Windows PowerShell 等价命令与 `<SKILL_DIR>` 路径规范
  - `llm-api-relay-doctor` (`1.2.0`)：`probe_relay.py` 修复 `429` 限流信息含 `|` 导致 Markdown 表格错位的问题，新增 OpenAI 推理模型 `max_completion_tokens` 自动回退重试与标准 SDK `User-Agent`（防 WAF 误拦 `403`）
  - `windows-disk-audit-and-migrate` (`1.3.0`)：`audit_disk_usage.py` 补齐目标盘全部顶层自定义目录、`Users` 下其他账户/`Public` 目录及 `AppData\LocalLow` 扫描，修复审计非系统盘（`--drive D`）时混入 C 盘用户目录的对账错位，并区分 NTFS 硬链接共享差额
  - `ppt-review-studio` (`1.2.0`)：`build_preview_studio.py` 补齐 Windows UTF-8 终端输出保护、内联 `<script>` 的 `</script>` 注入转义，以及渲染图片数与 `.pptx` 页数不一致时的旧图残留告警
  - `cross-agent-handoff` (`1.2.0`)：`extract_recent_sessions.py` 新增 Assistant 工具调用轨迹极简摘要（`[tool: ...]`，防止额度耗尽未输出总结时丢失最后修改的文件与命令），扩展支持 `dsh` 与 `gemini-cli` 会话目录及新版 Token/Webhook 脱敏
  - `dsh-session-bulk-delete` (`1.0.2`)：修正 `references/implementation.md` 中 `ctx.inject?.(["contextMenus"], ...)` 服务名数组字面量
  - `.github/workflows/validate.yml`：新增 `README.md` 技能总数自动核对、仓库自身安全自检，以及 `probe_relay.py`（本地 Mock 服务 400 回退与 429 表格完整性）、`sync_local.py` 与首推未推送提交的回归测试
- **脚本与规范全面加固**：
  - `llm-api-relay-doctor` (`1.1.0`)：`probe_relay.py` 补齐 Anthropic 协议的 tools/thinking/vision 探测、重复 `/v1/v1` 归一化、`429` 限流响应头提取与早停、基础探活改为 `max_tokens=1`、新增 `--api-key-stdin` 与 UTF-8 输出
  - `windows-disk-audit-and-migrate` (`1.2.0`)：`audit_disk_usage.py` 输出全部盘符剩余空间，新增 `ProgramData`/`Windows`/`Program Files`/`$Recycle.Bin`/`pagefile.sys` 等系统目录扫描与已用空间对账、`--max-depth` 与深度截断提示
  - `cross-agent-handoff` (`1.1.0`)：`extract_recent_sessions.py` 补齐 CodeBuddy IDE `history/` 与 Codex `state_*.sqlite` 只读索引发现、扩展密钥脱敏正则、大文件（`> 2 MB`）快速预览及 UTF-8 输出
  - `safe-git-sync` (`1.1.0`)：`pre_push_check.py` 扩展敏感文件（`*.sqlite*`/`*.db`/`*.pfx`/`*.p8`/`config.local.*`）与密钥规则（Slack/npm/PyPI/腾讯云/阿里云），支持 `pre-push-ignore` 占位豁免、`origin/<branch>` 回退扫描与 UTF-8 输出
  - `repo-onboarding-guide` (`1.1.0`)：增加依赖安装前安全快检与 Windows `python` 占位别名避坑
  - `work-style-task-execution` (`1.1.0`)：工具表补充 Windows 下优先探测 `py`/`python3`/`uv`
  - `product-ui-critique` (`1.1.0`)：输出模板新增独立的“减法清单”小节
  - `ppt-review-studio` (`1.1.0`)：增加渲染前中文字体探测与正文最小字号/密度下限约束
  - `interactive-ui-preview` (`1.1.0`)：交付前增加 4 项快速自检（零 JS 报错/无外链/对比度/无横向溢出）
  - `dsh-session-bulk-delete` (`1.0.1`)：`package.json` 示例改为泛化占位版本 `0.1.0` 并外置注释保持 JSON 合法
- 全部 Skill 文档中文化（保留命令、路径、参数与代码标识不变，便于阅读）：`cross-agent-handoff` (`1.0.1`)、`interactive-ui-preview` (`1.0.1`)、`llm-api-relay-doctor` (`1.0.1`)、`ppt-review-studio` (`1.0.1`)、`product-ui-critique` (`1.0.1`)、`repo-onboarding-guide` (`1.0.1`)、`safe-git-sync` (`1.0.1`)、`work-style-task-execution` (`1.0.1`，补全 frontmatter 中文描述)、`windows-disk-audit-and-migrate` (`1.1.1`)
- `windows-disk-audit-and-migrate` (`1.1.0`)：要求 Step 2 清单末尾固定输出 A/B/C/D 各分类小计、全部类型总计（`A+B+C+D`）及与磁盘已用空间的对账说明

## 2026-12-10

### Added
- `interactive-ui-preview` (`1.0.0`)：跨平台通用的「可交互 UI 原型先行」工作流
- `product-ui-critique` (`1.0.0`)：只读 6 维度 UI/产品深度评审（P0/P1/P2 清单）
- `ppt-review-studio` (`1.0.0`)：高留白 PPTX 构建、真实渲染自检与单文件交互批注台（`scripts/build_preview_studio.py`）
- `repo-onboarding-guide` (`1.0.0`)：陌生仓库/压缩包零侵入速通与硬件/环境预检
- `safe-git-sync` (`1.0.0`)：双向安全 Git 同步与推送前防泄密/身份审计脚本（`scripts/pre_push_check.py`）
- `work-style-task-execution` (`1.0.0`)：结论先行、并发限流、四级风险门禁与断点续传执行规范
- `cross-agent-handoff` (`1.0.0`)：跨 AI 工具只读会话抽取与无缝接力简报（`scripts/extract_recent_sessions.py`）
- `llm-api-relay-doctor` (`1.0.0`)：OpenAI / Anthropic 接口与中转站低消耗能力体检（`scripts/probe_relay.py`）
- `windows-disk-audit-and-migrate` (`1.0.0`)：Windows 磁盘 A/B/C/D 分级审计与 NTFS 软链零丢迁移（`scripts/audit_disk_usage.py`）
- `dsh-session-bulk-delete` (`1.0.0`)：DeepSeek Harness 会话真删除与批量管理面板实现指南
- 仓库治理：新增 `AGENTS.md`、`CLAUDE.md`、`.gitignore`、`CC BY-NC-SA 4.0` 协议及 GitHub Actions 自动化格式+功能回归校验
