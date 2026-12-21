# Skill-Collection

个人自用 AI Agent Skills 集合仓库，采用标准 `skills/<skill-name>/SKILL.md` 单仓多目录结构，支持跨设备整库软链挂载或按需单挑安装。

> 维护与提交准则（供协作者与 AI Agent 自动读取）统一位于 [AGENTS.md](./AGENTS.md)。**注意：本仓库禁止在 Claude 系列客户端或模型中使用。**

---

## Skills 目录（共 10 个）

### 1. 设计、交互与演示（Visual & Presentation）

| Skill | 适用场景 | 配套资源 | 文档 |
| :--- | :--- | :--- | :--- |
| `product-ui-critique` | 只读 UI / 产品 / 设计方案深度评审：从层级、对齐留白、配色对比、图标一致性、交互摩擦与功能减法 6 维度输出 P0/P1/P2 清单 | — | [SKILL.md](./skills/product-ui-critique/SKILL.md) |
| `interactive-ui-preview` | 跨平台「可交互 UI 原型先行」工作流：改业务代码前先渲染高保真、可点击的单文件 HTML 原型，确认后再 1:1 落代码 | — | [SKILL.md](./skills/interactive-ui-preview/SKILL.md) |
| `ppt-review-studio` | 端到端 PPT 制作与可视化逐页审阅闭环：高留白 PPTX 构建、真实渲染自检、生成单文件可翻页/看备注/逐页批注并一键复制修改指令的 HTML 预览台 | `scripts/build_preview_studio.py` | [SKILL.md](./skills/ppt-review-studio/SKILL.md) |

### 2. 工程协作与 Git 安全（Engineering & Git）

| Skill | 适用场景 | 配套资源 | 文档 |
| :--- | :--- | :--- | :--- |
| `repo-onboarding-guide` | 陌生开源仓库与代码压缩包「10 分钟速通指南」：解压/装依赖前先做安全与硬件/运行时预检，输出架构、最小运行命令与二开入口 | — | [SKILL.md](./skills/repo-onboarding-guide/SKILL.md) |
| `safe-git-sync` | 双向安全 Git 同步闭环：拉取保留本地配置（递归合并新增字段）；提交与推送前按 `staged`/`push` 模式拦截敏感文件（含中文路径）、密钥/DB URL、非匿名身份与误强推 | `scripts/pre_push_check.py` | [SKILL.md](./skills/safe-git-sync/SKILL.md) |
| `work-style-task-execution` | 个人工作风格与任务执行规范：结论先行分级汇报、API 限流控制、工具避坑、四级敏感操作分级与断点续传（建议配合 `--sync-work-style-rule` 作为全局常驻规则同步） | — | [SKILL.md](./skills/work-style-task-execution/SKILL.md) |

### 3. 多 Agent 协作与系统运维（Multi-Agent & Ops）

| Skill | 适用场景 | 配套资源 | 文档 |
| :--- | :--- | :--- | :--- |
| `cross-agent-handoff` | 跨 AI 工具无缝接力交接：只读抽取 Codex / Antigravity / Gemini CLI / CodeBuddy CLI / WorkBuddy 本地会话，保留工具轨迹并深度脱敏，秒级生成交接简报 | `scripts/extract_recent_sessions.py` | [SKILL.md](./skills/cross-agent-handoff/SKILL.md) |
| `llm-api-relay-doctor` | OpenAI / Anthropic 兼容协议接口与中转站低消耗体检：测通模型目录、延迟（自动兼容 `max_completion_tokens`）、流式 SSE、Tool Calling、思考链与识图，全链路抹除回显 Key | `scripts/probe_relay.py` | [SKILL.md](./skills/llm-api-relay-doctor/SKILL.md) |
| `windows-disk-audit-and-migrate` | Windows 磁盘体检（自动识别小容量虚拟盘、云端占位文件与权限受限目录）、A/B/C/D 四级风险清单与零丢数据目录迁移（`robocopy /XJ` + NTFS `mklink /J`） | `scripts/audit_disk_usage.py` | [SKILL.md](./skills/windows-disk-audit-and-migrate/SKILL.md) |

### 4. 特定工具专项（Tool-Specific）

> 面向特定客户端架构，按需单独拉取即可，默认不被 `sync_local.py` 挂载。

| Skill | 适用场景 | 配套资源 | 文档 |
| :--- | :--- | :--- | :--- |
| `dsh-session-bulk-delete` | 为 DeepSeek Harness（dsh，Electron + Cordis）补齐真正磁盘删除与批量删除会话：Host 删除路由、右键菜单、侧栏多选管理面板、进度与失败汇总 | `references/implementation.md` | [SKILL.md](./skills/dsh-session-bulk-delete/SKILL.md) |

---

## 快速使用

### 方式 0：整库克隆 + 一键软链挂载（多工具日常推荐）

零依赖脚本 [scripts/sync_local.py](./scripts/sync_local.py) 通过免管理员 NTFS Junction（Windows）或软链（macOS/Linux），将本仓通用 Skill 挂载到本机已安装的 **Antigravity、Codex、CodeBuddy、WorkBuddy**。后续只需 `git pull` 一次即可全机同步：

```bash
git clone https://github.com/xx-33/Skill-Collection.git
cd Skill-Collection

# 1) 只读预览（Windows 用 py，macOS/Linux 用 python3）
py scripts/sync_local.py --dry-run

# 2) 备份旧拷贝并切换为软链、清理失效死链，同时将执行纪律同步至全局常驻规则（自动避免双重加载）
py scripts/sync_local.py --replace-copies --sync-work-style-rule --prune
```

> **提示**：NTFS Junction 记录的是绝对路径；如果以后移动了仓库目录，重新执行一次 `sync_local.py --prune` 即可刷新挂载并清理旧路径死链。

### 方式 1：使用 `skills` CLI 单挑安装（Cursor / Gemini CLI 等通用）

```bash
# 只安装某一个 Skill
npx skills add xx-33/Skill-Collection --skill interactive-ui-preview

# 交互式勾选
npx skills add xx-33/Skill-Collection
```

<details>
<summary>其他安装方式（Git 稀疏检出 / Antigravity <code>skills.json</code> 白名单）</summary>

**Git 稀疏检出：**
```bash
git clone --filter=blob:none --sparse https://github.com/xx-33/Skill-Collection.git
cd Skill-Collection
git sparse-checkout set skills/interactive-ui-preview
```

**Antigravity `skills.json` 白名单：**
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
</details>

---

## 目录结构

```text
Skill-Collection/
├── .github/workflows/validate.yml  # CI 调用 scripts/validate.py 执行全量校验
├── .githooks/                      # 本地 pre-commit（staged）/ pre-push（refs stdin）防泄密门禁
├── scripts/
│   ├── setup_repo.py               # 一键配置本仓匿名 Git 身份并启用 .githooks
│   ├── sync_local.py               # 跨工具一键软链挂载、死链清理与全局规则同步
│   └── validate.py                 # 本地与 CI 共用的元数据、语法、版本对齐与回归测试入口
├── AGENTS.md                       # 维护准则与安全红线（唯一真相源）
├── CHANGELOG.md                    # 重大脚本与能力变更极简日志
├── LICENSE                         # CC BY-NC-SA 4.0 协议
├── .gitattributes
├── .gitignore
├── README.md
└── skills/
    └── <skill-name>/
        ├── SKILL.md                # 必需：YAML frontmatter (name, version, description) + 步骤
        ├── references/             # 可选：较长参考资料
        └── scripts/                # 可选：零依赖辅助脚本
```

---

## 本地自检

```bash
py scripts/setup_repo.py          # 首次克隆后配置匿名身份与 githooks
py scripts/validate.py            # 元数据 + 语法 + 版本对齐 + 全部回归测试
```

---

## 开源协议

本仓库文档与配套脚本基于 [CC BY-NC-SA 4.0](./LICENSE)（署名-非商业性使用-相同方式共享 4.0 国际）发布，协议意图说明如下：
1. **允许个人与日常开发自用**：欢迎个人学习、开发者在个人或工作设备上日常自用以及保留署名的免费分享；
2. **禁止商业售卖与付费分发**：未经作者书面许可，禁止将本仓库文档或脚本打包倒卖、纳入付费课程/付费社群，或作为商业产品/服务对外售卖；
3. 所有脚本与规范均按“现状（AS-IS）”提供，使用前请自行核对风险。

## 作者使用声明（工具限制）

> 独立于上述开源许可条款，作者明确声明：本仓库不为 Claude 生态提供任何适配或支持，拒绝并禁止在 Claude 系列客户端或模型中读取、挂载、运行或维护本仓库内容。
