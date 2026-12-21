# Changelog

记录 `Skill-Collection` 中各 Skill 的版本演进与重要改动，方便多设备 `git pull` 后快速了解变更。

## 2026-12-21

### Changed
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
