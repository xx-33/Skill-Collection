# Changelog

记录 `Skill-Collection` 中各 Skill 的版本演进与重要改动，方便多设备 `git pull` 后快速了解变更。

## 2026-12-21

### Added
- **本地与 CI 统一质检入口 + 挂载增强**：
  - `scripts/validate.py`：从 `.github/workflows/validate.yml` 抽出约 300 行内嵌 Python，本地与 CI 共用同一校验入口，支持 `--update-readme` 自动同步技能总数，并新增覆盖全部 P0/P1 修复的回归测试
  - `scripts/sync_local.py`：零依赖将本仓通用 Skill 通过 NTFS Junction（Windows 免管理员）或软链（macOS/Linux）一键挂载到 Antigravity、Claude Code、Codex、CodeBuddy、WorkBuddy；新增 `--prune` 清理指向本仓的失效死链、`--sync-work-style-rule` 自动跳过重复挂载 `work-style-task-execution`（防双重加载）、`--only` 拼错技能名报错提示
  - `scripts/setup_repo.py` 与 `.githooks/`：一键配置本仓匿名 Git 身份并启用 `pre-commit`（`--mode staged` 快速只扫暂存区）与 `pre-push`（`--mode push --refs-stdin --remote` 精确扫待推送分支/新远端）自动门禁

### Changed
- **全面审计修复（P0 安全/失效 Bug + P1 可用性 + 结构瘦身）**：
  - `safe-git-sync` (`1.3.0`)：`pre_push_check.py` 启用 `-c core.quotepath=false` 与 `-z` NUL 分隔彻底封堵中文/非 ASCII 敏感文件名绕过，改用 `%x1f` 分隔符修复作者名含 `|` 跳过身份校验，新增 `--mode {all,staged,push}`、`--remote`、`--refs-stdin`（修复推送非当前分支与第二新建远端漏扫），禁用外部 diff / `noprefix` 干扰，扩展 Stripe/GitLab/DB URL/Bearer/ENCRYPTED & DSA PEM/无引号 `.env` 赋值及 `credentials.json`/`.envrc` 等文件检测，修复同行占位 IP 掩盖真实内网 IP
  - `cross-agent-handoff` (`1.3.0`)：`extract_recent_sessions.py` 新增 Antigravity 真实 `USER_INPUT` / `PLANNER_RESPONSE` + `args` 工具调用解析（修复此前 0 轮输出），补齐 JSON 引号键名、`Bearer +/=`、`x-api-key`、`cookie`、DB URL、PEM 块与 Stripe/GitLab 密钥脱敏，改用 `Path.as_uri()` 修复 Windows `#` 路径 SQLite URI 失败，支持行首 UTF-8 BOM 与大文件末尾 `ai-title` 提取，未知 `--tool` 报错退出，并如实提示 `dsh` `.zstd` 与 CodeBuddy IDE `.json` 非 JSONL 存储
  - `llm-api-relay-doctor` (`1.3.0`)：`probe_relay.py` 新增 `scrub_key()` 抹除错误体与异常中的完整/URL 编码 Key 回显，改为 JSON 结构校验彻底消除 `tool_calls: []` 与 `reasoning_content: null` 误报，`GET /models` 返回 `401`/`429` 立即早停，保留能力探测 `400`/`422` 脱敏报错摘要，检查 SSE `Content-Type`，支持 `OPENAI_API_KEY`/`ANTHROPIC_API_KEY` 回退，全部失败时返回退出码 `2`（另提供 `--strict`）
  - `windows-disk-audit-and-migrate` (`1.4.0`)：`audit_disk_usage.py` 将 `<100MB` 虚拟/只读盘改为 MB 显示避免误读为 `0.00 GB / 100.0%`，排除 OneDrive 仅云端占位文件，单次遍历统计 `Windows\Temp` 与更新缓存，隔离 `Users` 兄弟账户异常，记录用户目录超大单文件，不存在盘符返回退出码 `1`；`SKILL.md` 的 `robocopy` 补上 `/XJ` 并增加 NTFS/空间预检、`/L` 干跑核对命令、回滚命令及 PowerShell 5.1 删除 `.pre-migrate-bak` Junction 警告
  - `ppt-review-studio` (`1.3.0`)：`build_preview_studio.py` 修复链式 `.replace()` 占位符冲突、缺失 `--pptx` 与缺失 Pillow 静默失败告警、RGBA 转 JPEG 透明背景变黑、清空批注无确认、`Alt+←`/输入框误触翻页与硬编码 16:9 比例限制，并补全引号转义
  - `dsh-session-bulk-delete` (`1.0.3`)：修复 `SKILL.md` 中 `window.__ModuleLoader__.load` 示例未声明 `exports`/`module` 导致的 `ReferenceError`；加固 `implementation.md` 的 `inject` 声明、`sameOrigin` 校验（限制 loopback + 缺 Origin 时校验自定义头）、`Array`/`Set` 兼容、先删目录再清理工作区记账防僵尸目录、超限请求体 `finish` 后销毁连接与仅在当前会话真正删除成功时重载页面
  - `interactive-ui-preview` (`1.2.0`)：明确无浏览器工具时如实标注仅做静态检查，避免口头宣称“零报错”
  - `repo-onboarding-guide` (`1.2.0`)：解压前先只读检查压缩包清单、解压体积与 `..` 路径穿越
  - `AGENTS.md` / `README.md`：维护准则与安全红线收口至 `AGENTS.md` 作为唯一真相源，精简 `README.md` 聚焦目录与安装，并与 `sync_local.py` 实际支持工具列表对齐
- **早期边界修复与文档中文化**（`2e43794` / `16e5714` / `69714d5` / `71b3681`）：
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
