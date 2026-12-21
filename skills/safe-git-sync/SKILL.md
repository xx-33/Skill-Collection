---
name: safe-git-sync
version: 1.3.1
description: >-
  双向安全 Git 同步闭环：既涵盖安全拉取（远端修改或清空配置项时保留本地未提交的环境配置），
  也涵盖安全提交与推送（自动拦截泄露的密钥、本地配置文件、错误作者身份、错误远端/分支和误强推）。
  适用于 `git pull` 因本地配置冲突失败、需要将远端新增配置字段合并到本地，或向任何公开/共享
  Git 仓库提交推送前的场景。不适用于只读的 `git status`/`git log` 查看。
  Keywords: git pull preserve local config, pre-push secret scan, noreply git author check, force-push guard.
---

# 安全 Git 同步（安全拉取 + 安全提交与推送）

一套完整的双向 Git 仓库安全规范：
- **第一部分 — 安全拉取**：拉取远端更新时不丢失本地环境配置（接口地址、本地设置），避开锁定日志和凭据弹窗卡死坑位。
- **第二部分 — 安全提交与推送**：防止泄露密钥、误暂存本地配置/临时文件、在公开仓库暴露个人/工作邮箱，或误操作强制推送。

---

## 第一部分：安全拉取（保留本地环境配置）

当 `git pull` 报错（或预检显示）`Your local changes would be overwritten by merge` **且** `git log --oneline origin/<branch>..HEAD` 为空（本地无未推送提交；若存在未推送提交，立即停止并改用 commit/stash + rebase/merge）时使用本流程。

### 1.1 只读侦察
```bash
cd <repo>
git fetch origin
git log --oneline HEAD..origin/<branch>          # 落后远端的提交
git log --oneline origin/<branch>..HEAD          # 走 reset 流程时必须为空
git diff --name-status HEAD...origin/<branch>    # 远端改动的文件
git status --short                               # 本地未提交文件
git diff -- <config-file>                        # 本地改动
git diff HEAD...origin/<branch> -- <config-file> # 远端改动
```

对重叠文件分类处理：
- **本地环境配置**（`config.json`、`.env`、`application.yml`）→ 先备份。
- **日志 / 追踪文件 / 纯 CRLF 换行差异** → 可安全丢弃。
- **远端清空了值、无新增字段** → 拉取后直接恢复备份。
- **远端新增了非空字段/区块** → 使用递归合并（步骤 1.5），在保留本地值的同时纳入新字段。

### 1.2 带时间戳的校验备份
```bash
# Bash (Linux / macOS / Git Bash)
cp <config-file> "<config-file>.$(date +%Y%m%d).bak" && ls -la "<config-file>.$(date +%Y%m%d).bak"

# Windows PowerShell
$bak = "<config-file>.$(Get-Date -Format yyyyMMdd).bak"; Copy-Item <config-file> $bak -Force; Get-Item $bak
```

### 1.3 重置冲突的本地改动（先告知用户）
```bash
git checkout -- .
```
- **Windows 运行时日志文件被锁坑位**：如果运行中的进程锁定了受跟踪的日志文件（如 `logs/app.log`），导致 `git checkout -- .` / `reset --hard` 报 `unable to unlink old ...: Invalid argument`，将其排除：
  ```bash
  git checkout origin/<branch> -- . ':!logs/app.log'
  git update-ref HEAD origin/<branch>
  ```

### 1.4 拉取远端更新
```bash
git pull --ff-only
```
- **凭据助手弹窗卡死坑位**：在非交互式终端中禁用 GUI 凭据提示：
  ```bash
  # Bash
  GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never git fetch origin
  # Windows PowerShell
  $env:GIT_TERMINAL_PROMPT="0"; $env:GCM_INTERACTIVE="never"; git fetch origin
  ```
- **指定稳定截止日期**（可选）：
  ```bash
  TARGET=$(git rev-list -1 --before="YYYY-MM-DD 00:00 +0800" origin/<branch>)
  git checkout "$TARGET" -- .
  git update-ref HEAD "$TARGET"
  ```

### 1.5 恢复或递归合并本地配置
- 远端无新增字段：`cp "<config-file>.$(date +%Y%m%d).bak" <config-file>`。
- 远端新增了 JSON 字段/区块：
  ```python
  import json

  with open("<config-file>.<YYYYMMDD>.bak", encoding="utf-8") as f:
      local_cfg = json.load(f)
  with open("<config-file>", encoding="utf-8") as f:
      remote_cfg = json.load(f)

  added_top = [k for k in remote_cfg if k not in local_cfg]

  def merge_missing(dst, src):
      for k, v in src.items():
          if k not in dst:
              dst[k] = v
          elif isinstance(v, dict) and isinstance(dst.get(k), dict):
              merge_missing(dst[k], v)
      return dst

  with open("<config-file>", "w", encoding="utf-8") as f:
      json.dump(merge_missing(local_cfg, remote_cfg), f, ensure_ascii=False, indent=2)
  print("Added top-level keys:", added_top)
  ```
- 校验恢复后的配置文件能否正常解析，并提醒用户**绝不要暂存或提交**该本地环境配置文件。

---

## 第二部分：安全提交与推送（防泄密与身份守卫）

在**每一次** `git commit` 和 `git push` 之前执行此门禁——尤其是公开或团队共享仓库。

### 2.1 显式暂存（严禁盲目 `git add .`）
- 仅暂存明确要提交的目标文件（`git add <file1> <file2>`）。
- 确认本地环境配置（`.env`、`config.json`、`*.bak`）、日志、缓存（`__pycache__/`、`.DS_Store`、`Thumbs.db`）或大二进制文件未混入暂存区：
  ```bash
  git status --short
  ```
- 若误暂存了本地配置文件，立即取消暂存且不丢失本地修改：`git reset HEAD -- <config-file>`。

### 2.2 运行自动推送前审计脚本
运行配套的零依赖检查脚本 [pre_push_check.py](./scripts/pre_push_check.py)（`<SKILL_DIR>` 为当前 `SKILL.md` 所在目录；Windows 下优先使用 `py`，macOS/Linux 用 `python3`）：

```bash
py "<SKILL_DIR>/scripts/pre_push_check.py" --repo . --public
# 常用模式：--mode staged（pre-commit 快速只扫暂存区） / --mode push --remote origin --refs-stdin（pre-push 精确扫待推送分支）
```
（对于需要保留工作邮箱的私有/公司内网仓库，省略 `--public`。）

脚本会自动核验以下 4 项：
1. **远端、分支与待推送引用确认**：输出精确的 `origin` URL、模式（`all`/`staged`/`push`）与目标分支；通过 `--refs-stdin` 读取 Git `pre-push` hook 传入的 `<local_ref> <local_sha> <remote_ref> <remote_sha>`，即便当前不在待推送分支、或推向第二个新建远端（`--remote <name>`），也能准确扫描。
2. **作者与提交者（Author & Committer）身份检查**：使用 `\x1f` 分隔符读取提交记录（避免作者名含 `|` 跳过校验），同时检测生效的 Author 与 Committer 邮箱（含环境变量覆盖及未推送提交里的 `%ae`/`%ce`）；若公开仓库存在非 `noreply` 邮箱立即拦截。
3. **危险文件名检查（覆盖非 ASCII/中文路径）**：统一开启 `-c core.quotepath=false` 并用 `-z` 按 `\0` 解析文件名（防止中文敏感文件名因引号转义绕过），拦截 `.env` / `.env.*`（自动放行 `.env.example` / `.env.sample` / `.env.template` / `.env.dist`）、`.envrc`、`config.local.*`、`*.bak`、`*.pem`、`*.key`、`*.p8`、`*.p12`、`*.pfx`、`*.jks`、`*.keystore`、`*.ppk`、`*.kdbx`、`*.ovpn`、`*.tfstate*`、`*.tfvars`、`.npmrc`、`.pypirc`、`.netrc`、`*.sqlite*`、`*.db`、`id_{rsa,dsa,ecdsa,ed25519}*`、`credentials.{json,yml,yaml}`、`service-account*.json`、`google-services.json`、`secret(s).{json,yml,yaml}`、`__pycache__`、`.DS_Store`、`Thumbs.db`。
4. **密钥、数据库连接串、Webhook 与隐私正则扫描**：扫描暂存区差异及/或每一个待推送提交（禁用外部 diff 与 `noprefix` 干扰）中的 API Key（`sk-`、`sk_live_`/`rk_live_`、`ghp_`、`github_pat_`、`glpat-`、`hf_`、`xoxb-`、`npm_`、`pypi-`、`AIza`、`AKIA`、`AKID`、`LTAI`、JWT、`Authorization: Bearer ...`）、数据库带密码连接串、各类私钥 PEM 块（含 `DSA`/`ENCRYPTED`/`PGP`）、飞书/钉钉/企微/Slack Webhook URL、带引号硬编码赋值与无引号 `.env` 风格敏感赋值，以及内网 RFC1918 IP（逐个匹配过滤占位 IP，避免同行占位 IP 掩盖真实内网 IP）。公开文档里的占位示例可在行末加 `pre-push-ignore` 注释豁免。

### 2.3 提交、核验日志并安全推送
1. 使用清晰的提交信息（如 Conventional Commits `<type>(<scope>): <subject>`）。
2. 推送前务必核验实际提交作者和文件清单：
   ```bash
   git log -1 --stat --format=fuller
   ```
3. 默认不使用强制推送：
   ```bash
   git push origin <branch>
   ```
4. **强制推送门禁**：除非用户明确要求重写历史（例如清除误提交的敏感信息），否则绝不运行 `git push --force`。动手前必须先警告风险，共享分支优先用 `--force-with-lease`，事后核验远端状态。
