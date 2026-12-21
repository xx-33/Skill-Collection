---
name: repo-onboarding-guide
version: 1.2.0
description: >-
  面向陌生 GitHub 仓库、压缩包（.zip/.tar.gz）或交接代码库的零侵入侦察与通俗上手指南。
  适用于用户丢来一个不熟悉的仓库或压缩包，询问它是做什么的、本机能不能跑、怎么最快跑起来，
  或从哪里开始二开改代码的场景。在安装依赖前先核验真实硬件/系统/运行时门槛，输出精炼架构图、
  最小可跑通命令和二开修改入口。不适用于用户已熟悉的仓库或直接修 Bug 的任务。
  Keywords: codebase walkthrough, unfamiliar repo onboarding, zip archive audit, hardware feasibility precheck.
---

# 陌生仓库上手指南（10 分钟代码库速通）

当用户把一个不熟悉的开源仓库或 `.zip`/`.tar.gz` 交付包丢进工作区时，**严禁**机械翻译 README 凑字数，也**严禁**在确认本机是否跑得动之前盲目安装大体积依赖（`pip`/`npm`/`conda`）。

## 核心护栏

1. **只读优先**：在修改环境或装依赖之前，先检查目录结构、清单文件、入口文件与系统要求。
2. **用现实约束核验本机**：提前查清操作系统、CPU/内存、GPU/显存（ML/视觉/3D 项目）、已装运行时（Python/Node/JDK/Go）以及必需的外部 API Key 或服务。
3. **跳过噪音目录**：绝不递归遍历 `node_modules/`、`.git/`、`dist/`、`build/`、`.venv/` 或大体积二进制资源目录。

## 侦察流程

### 第 1 步：安全解包与有界目录扫描
- 若收到压缩包（`.zip`、`.tar.gz`），**解压前先只读检查**内部文件清单、解压后总体积与路径（防 zip bomb、防 `..` 或绝对路径穿越，以及防炸开铺满当前目录）；确认安全后再解压到独立的同级子目录。
- 仅列出顶层 2–3 级目录及关键清单文件（`README*`、`package.json`、`pyproject.toml`、`requirements.txt`、`Cargo.toml`、`go.mod`、`Dockerfile`、`docker-compose*.yml`、`.env.example`、`Makefile`）。

### 第 2 步：阅读架构与核心入口
只读高杠杆文件（通常 3–6 个）：
- README / 文档（了解声称的能力边界）
- 依赖清单与脚本（确认真实技术栈和构建/启动命令）
- 主入口文件（`main.py`、`app.py`、`src/index.*`、`server.*`、`AndroidManifest.xml` 等）
- 示例配置（`.env.example`、`config.example.*`）

把**真实代码行为**与 README 宣传交叉核验（标记死脚本、硬编码路径或过时说明）。

### 第 3 步：本机可行性与风险预检
将项目要求与本机实际情况对比：
- **运行时版本**：例如要求 Python 3.10–3.11（3.13 会报错）、Node 20+、特定 CUDA 版本，或 Windows 上遇到仅限 Linux 的 shell 命令。
- **硬件门槛**：例如本地 LLM/扩散模型权重需要 12–24 GB 显存而本机只有 4–8 GB——立即明确指出并给出可行替代方案（量化模型、CPU 回退或云端 API）。
- **外部前置条件**：API Key、数据库服务、Docker 守护进程、浏览器驱动或付费接口。
- **安装前安全快检**：执行 `npm install` / `pip install` 或运行陌生脚本前，快速扫一眼 `package.json` 的 `postinstall`/`preinstall`、`setup.py` 或一键安装脚本是否有可疑命令；Windows 下若 `python` 指向 Microsoft Store 占位别名，优先探测 `py`、`python3` 或 `uv`。

## 输出格式（精简通俗）

按 5 个简短区块输出可快速扫读的上手卡片：

1. **一句话定位**：这个项目到底做什么、给谁用。
2. **本机能不能跑？（可行性结论）**：`可直接跑` / `需配环境` / `硬件或系统卡点`，把阻断项和注意事项写在最前面。
3. **核心架构与数据流**：3–5 条要点（或紧凑 ASCII/Mermaid 图）说清输入如何变成输出。
4. **最小首次运行命令**：适配用户当前操作系统/Shell 的可直接复制命令，直达首个可运行结果（优先隔离虚拟环境/局部安装，不污染全局环境）。
5. **二开修改地图**：一张紧凑表格列出用户真正需要关注的 4–8 个核心文件：
   `| 想改什么 | 看这里 | 备注 |`

结尾询问用户是否继续创建隔离环境并跑通最小示例。
