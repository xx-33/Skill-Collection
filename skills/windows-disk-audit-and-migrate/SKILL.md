---
name: windows-disk-audit-and-migrate
version: 1.4.1
description: >-
  安全的 Windows 磁盘空间审计、四级风险分类清理计划（A/B/C/D），以及通过校验拷贝 + NTFS
  目录联接（`mklink /J`）将大型应用/缓存/Agent 数据目录无损迁移出系统盘（C 盘）。适用于用户反馈
  C 盘空间不足、需要分级清理清单，或想把大体积应用/工具数据迁到其他盘且不破坏程序、不丢历史记录
  的场景。不适用于单个文件的常规删除或非 Windows 任务。
  Keywords: Windows C drive full, disk space cleanup audit, robocopy migrate folder, NTFS junction mklink.
---

# Windows 磁盘审计与安全目录迁移

严禁盲目删除用户系统盘上的任何文件。严格遵守以下流程：
**只读审计 → A/B/C/D 风险分级 → 明确确认 → 校验拷贝 + Junction 软链迁移 → 事后核验**。

## 安全铁律

1. **审计 100% 只读**：在触碰任何文件之前，先产出清晰的体积分布和风险分级表。
2. **绝不擅自删除个人文件**：`Desktop`、`Documents`、`Downloads`、`Pictures`、聊天记录和项目源码永远不自动删除。
3. **优先回收站或暂存归档，避免不可逆删除**：除非目标已明确验证为可重建缓存（A 类）。
4. **迁移前先停止对应进程**：在程序运行时移动活跃的 SQLite 数据库、Electron 配置目录或 IDE 存储目录，会导致状态损坏或历史静默丢失。

## 工作流

### 第 1 步：只读磁盘审计

运行配套的只读审计脚本 [audit_disk_usage.py](./scripts/audit_disk_usage.py)（`<SKILL_DIR>` 为当前 `SKILL.md` 所在目录），自动列出全部可用盘符剩余空间，并扫描当前用户目录、`AppData`（`Local`/`LocalLow`/`Roaming`）、目标盘全部顶层目录（含用户自建根目录、其他用户/Public 目录、系统目录及 `pagefile.sys` 等）以及与实际已用空间的对账差额（自动识别 NTFS 硬链接共享）：

```powershell
py "<SKILL_DIR>/scripts/audit_disk_usage.py" --drive C --top 20 --max-depth 8
# 可选参数：--drive D（审计副盘）、--skip-system（仅扫用户目录，更快）、--min-mb 200
```
*(若未安装 `py` 启动器则改用 `python3` / `python`；大目录提示 `depth-capped` 时可加大 `--max-depth`。小容量/虚拟盘会以 MB 显示避免误读为 `0.00 GB / 100.0%`，OneDrive 仅云端占位文件会被自动排除出本地占用。)*

### 第 2 步：输出 A / B / C / D 分级清理与迁移计划

严格将扫描结果归入四个层级，方便用户按字母或编号批准（例如“清理 A1–A3 并迁移 B1”）：

| 分级 | 安全等级 | 典型目标 | 处理方式 |
| :--- | :--- | :--- | :--- |
| **A（安全清理）** | 可重建缓存与临时文件 | `%TEMP%`、浏览器/Electron `Cache`/`Code Cache`/`GPUCache`、`pip`/`uv`/`npm`/`pnpm` 下载缓存、Windows 更新分发缓存 | 关闭对应程序后可安全清空 |
| **B（安全迁移）** | 需保留的大型应用/Agent 数据 | 大体积 `~/.codex`、`~/.codebuddy`、`~/.workbuddy`、`~/.gemini`、Docker/WSL vhdx、Android SDK/AVD、IDE 缓存、聊天媒体目录 | **不要删除**——校验拷贝 + NTFS Junction 迁至副盘（`D:`/`E:`） |
| **C（人工确认）** | 个人下载、安装包、旧备份 | `Downloads/*.exe`/`*.zip`、旧 `.bak` 目录、重复压缩包、回收站 | 列出精确路径与大小，由用户自行挑选 |
| **D（请勿触碰）** | 系统核心与活跃凭证/配置 | `C:\Windows\WinSxS`、`System32`、活跃 `.ssh`、凭证存储、未知 `AppData` 数据库 | 明确标记为禁止触碰 |

在请求批准前，必须为每一项标注**预计体积 / 可释放 GB**，并在清单末尾附带**汇总与对账表**，同时展示各分类小计与全盘视图：

| 汇总行 | 含义 | 说明 |
| :--- | :--- | :--- |
| **A 总计** | 安全清理小计 | 删除后可立即释放的空间 |
| **B 总计** | 安全迁移小计 | 数据保留在目标盘；仅在验证无误并删除 `.pre-migrate-bak` 后才真正释放 `C:` 空间 |
| **C 总计** | 人工确认小计 | 仅为上限参考，由用户按需勾选 |
| **D 总计** | 禁止触碰小计 | 系统/核心/活跃数据占用（明确标出受系统保护或未扫描的路径） |
| **全部类型总计（A+B+C+D）** | 全分类总计 | 与磁盘实际**已用空间（Used GB）**对账，并注明未覆盖或未归类的差额 |

同时针对推荐执行组合标明**目标磁盘预计剩余空间（操作前 → 操作后）**，避免将总计误读为“全部可删除”。

### 第 3 步：零丢数据目录迁移（NTFS Junction 方案）

将大体积工具/应用目录从 `C:\Users\<user>\<dir>` 迁至 `<TARGET_DRIVE>\<dest>\<dir>`（例如 `D:\MigratedData\<dir>`）时：

0. **前置检查（目标盘空间与文件系统）**：
   - 确认目标盘剩余空间大于源目录体积（预留至少 20% 缓冲）。
   - 确认目标盘为 **NTFS**（`Get-Volume -DriveLetter D | Select-Object FileSystem`）；`exFAT` / `FAT32` **不支持** `mklink /J`。
   - **特殊目录避坑**：
     - 不要把 `.ssh`、凭证库或强 ACL 目录（如 `AppData\Local\Packages`）直接用 `/COPY:DAT` 搬运（会丢失 NTFS ACL 权限）；
     - WSL / Docker 的 `ext4.vhdx` 优先用官方迁移命令（`wsl --export/--import` 或 Docker Desktop 设置页）；
     - 避免对 OneDrive 同步目录或 Windows 已知文件夹（桌面/文档/下载）手工建 Junction（请用系统“位置”页签迁移）。
1. **彻底关闭对应程序**，并确认无残留进程占用文件锁（`Get-Process` / 任务管理器）。
2. **带校验拷贝**（严禁直接跨盘 `Move-Item`，也**务必加上 `/XJ`** 防止穿透目录内部已有的 Junction/软链导致体积暴涨或死循环）：
   ```powershell
   robocopy "C:\Users\<user>\<dir>" "D:\MigratedData\<dir>" /E /XJ /COPY:DAT /DCOPY:DAT /R:2 /W:2 /MT:8 /NFL /NDL
   ```
   确认 `robocopy` 退出码 `< 8`（0–7 表示正常/成功；`>= 8` 表示拷贝出错，**立即中止**）。
3. **核对源目录与目标目录的文件数量及总字节数**（排除内部联接）：
   ```powershell
   robocopy "C:\Users\<user>\<dir>" "D:\MigratedData\<dir>" /E /XJ /L /NJH /NFL /NDL
   ```
   确认摘要行中 `Files` 与 `Bytes` 两侧一致且 `Failed` 为 `0`、`Mismatch` 为 `0`。
4. **将原目录改名作为回滚安全网**（先不要删！）：
   ```powershell
   Rename-Item "C:\Users\<user>\<dir>" "<dir>.pre-migrate-bak"
   ```
5. **创建 NTFS 目录联接**（普通用户目录下通常无需管理员 UAC）：
   ```powershell
   cmd /c mklink /J "C:\Users\<user>\<dir>" "D:\MigratedData\<dir>"
   ```
6. **验证程序正常启动**且能看到全部历史记录与设置。
   - **若验证失败需立即回滚**（先关闭程序）：
     ```powershell
     cmd /c rmdir "C:\Users\<user>\<dir>"   # 仅移除联接本身，不删目标盘数据
     Rename-Item "C:\Users\<user>\<dir>.pre-migrate-bak" "<dir>"
     ```
7. **仅在用户确认一切正常后**，才删除 `.pre-migrate-bak` 目录以释放 C 盘空间：
   - **PowerShell 5.1 重要警告**：若 `.pre-migrate-bak` 内部含有 Junction/符号链接，PS 5.1 的 `Remove-Item -Recurse` 有穿透误删目标数据的历史风险；删除前先检查内部联接（`dir /AL /S "C:\Users\<user>\<dir>.pre-migrate-bak"`），确认安全后再用 `cmd /c rmdir /s /q` 清理。

### 第 4 步：最终空间核验

汇报系统盘操作前/后的剩余空间、已创建的 Junction 映射清单，以及任何尚未清理的 `.pre-migrate-bak` 回滚备份目录。
