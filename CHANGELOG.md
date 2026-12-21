# Changelog

仅记录新增/删除 Skill 或 `scripts/` 核心行为变更（纯文档微调不单独记账）。

## 2026-12-21
- **轻量化治理与跨平台收口**：移除 Claude 配置文件与全部兼容目标并明确禁用条款；`validate.py` 对齐“仅改脚本必升版+记日志”自动核验；全量 Skill 补齐英文 `Keywords:`；修复 `sync_local.py` / `extract_recent_sessions.py` 在大小写敏感文件系统上的 `normcase` 处理与移动仓库后的 `--prune` 死链清理。
- **核心脚本加固**：
  - `safe-git-sync` (`1.3.1`)：支持 `--mode staged|push`、`--refs-stdin` 多远端与 `-z` 中文路径防绕过，收紧无引号 `.env` 正则避免误伤 `_HEADER`/`_URL`/`_PATH` 等常规配置名。
  - `cross-agent-handoff` (`1.3.1`)：原生解析 Antigravity 会话与工具调用轨迹，列表默认过滤无用户轮次的内部 subagent 日志，增强全格式密钥脱敏。
  - `llm-api-relay-doctor` (`1.3.1`)：改用真实 JSON 结构校验工具/思考链能力、全链路抹除错误体回显 Key、自动兼容推理模型 `max_completion_tokens` 与 `/models` 401 回退测活。
  - `windows-disk-audit-and-migrate` (`1.4.1`)：支持全盘顶层目录对账、排除云端占位文件、小容量虚拟盘 MB 显示，并区分 `Windows\Temp` 非管理员权限拒绝状态。
  - `ppt-review-studio` (`1.3.0`)：单次占位符替换、内联 `</script>` 转义、透明 PNG 白底合成与清空批注二次确认。
  - `dsh-session-bulk-delete` (`1.0.3`)：先删磁盘目录再清工作区记账防僵尸目录，补充 loopback + 自定义头同源校验。
- **仓库工具链**：新增 `scripts/sync_local.py`（免管理员 Junction 多工具一键挂载与常驻规则去重同步）、`scripts/setup_repo.py`（`.githooks` 自动门禁）与 `scripts/validate.py`（本地/CI 同源回归测试）。

## 2026-12-10
- **初始发布（`1.0.0`）**：上线 `interactive-ui-preview`、`product-ui-critique`、`ppt-review-studio`、`repo-onboarding-guide`、`safe-git-sync`、`work-style-task-execution`、`cross-agent-handoff`、`llm-api-relay-doctor`、`windows-disk-audit-and-migrate`、`dsh-session-bulk-delete` 共 10 个 Skill 及基础 CI 校验。
