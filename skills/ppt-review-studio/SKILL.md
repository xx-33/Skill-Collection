---
name: ppt-review-studio
version: 1.3.0
description: >-
  端到端 PPT 制作、真实渲染自检与逐页交互批注审阅工作流。适用于用户需要新建、重做、精修或
  迭代 PowerPoint（.pptx）演示文稿的场景——尤其是需要视觉核验、演讲备注与结构化反馈闭环的
  多页 PPT。使用 `python-pptx` 构建高留白幻灯片，渲染真实页面图片自检，并生成单文件可交互
  HTML 预览与批注台，支持翻页、查看演讲备注、逐页批注并一键复制结构化修改指令。不适用于
  无需视觉审阅的单处文字微调。
  Keywords: PowerPoint deck, pptx generation, python-pptx, slide rendering review, speaker notes annotation.
---

# PPT 审阅工作室（构建 → 渲染 → 视觉自检 → 交互批注）

把 PPT 生成从“盲写代码”升级为**可视化、可点击、闭环迭代**的审阅流：先生成干净的 `.pptx`，再把每一页渲染成真实图片并亲自视觉自检，最后交付一个单文件可交互 HTML **预览与批注台**，方便用户逐页批注快速迭代。

## 工作流

### 第 1 步：对齐目标与叙事结构

写生成脚本前，先确认关键要素（若用户已给出充足素材，可合理推断默认值）：
- **受众与时长**：目标页数与大致演讲时长
- **基于模板还是从零构建**：若用户提供 `.pptx` 模板，先检查其画布比例、母版/版式、配色与字体
- **视觉识别**：选定 1 个主品牌强调色 + 中性色阶层级（避免彩虹配色）
- **演讲备注**：是否需要为每页写入同步的演讲备注（`notes_slide`）

### 第 2 步：构建高留白 PPTX（`python-pptx`）

编写干净、可复现的生成脚本（如 scratch/工作目录下的 `build_deck.py`），遵守以下排版规范：

- **留白与易扫读**：每页保持充足边距；优先使用简短要点、结构化卡片、时间线或对比栏，避免大段密文字。
- **同色系层级**：从单一主强调色派生 2–3 个明暗阶，搭配清爽中性灰（标题 `#222222`、正文 `#4B5563`、浅卡片 `#F7F8FA`、细边框 `#E5E7EB`）。
- **中文字体规范**：生成前先探测本机实际可用中文字体（Windows 常用 `Microsoft YaHei` / `Noto Sans SC`，Linux 确认已装中文字体再回退）。在 `python-pptx` 中渲染中日韩文字时，同时显式设置 `run.font.name` 与 XML 东亚字体节点（`<a:ea typeface="..."/>`），防止 PowerPoint / LibreOffice 静默回退到难看的默认衬线体。
- **字号与密度下限**：正文默认不小于 `14pt`、备注/脚注不小于 `10–11pt`，单页正文要点控制在易扫读范围内（避免堆成 word 文档）；内容装不下时优先拆页而不是硬缩字号。
- **干净图形与列表**：自定义卡片/徽章布局时移除多余默认项目符号（`<a:buNone/>`），并关闭沉重的默认阴影（`shape.shadow.inherit = False`）。
- **同步演讲备注**：将简洁自然的口语化讲稿写入每页 `notes_slide.notes_text_frame`，确保画面与口播一致。

### 第 3 步：渲染真实页面图片并视觉自检

严禁交付未经渲染检查的 `.pptx`。使用本机最佳渲染器将每页导出为图片（`slide_01.png`、`slide_02.png`…）：

1. **已安装 Microsoft PowerPoint 的 Windows**：直接通过 PowerPoint COM 自动化导出（`Presentation.SaveAs(..., ppSaveAsPNG)` 或 `Slide.Export(...)`），确保 100% 原生字体与排版还原。
2. **跨平台 LibreOffice（`soffice`）**：
   ```bash
   soffice --headless --convert-to pdf deck.pptx --outdir ./render_tmp
   ```
   再用 `pdftoppm -png -r 150` 或 Python 的 `pypdfium2` / `PyMuPDF` 将 PDF 页面栅格化为 PNG。

**强制视觉自检**：给用户看之前先亲自查看渲染图，排查并修复：
- 文字裁切、溢出卡片边界，或不合理的换行
- 形状重叠、边距过挤、分栏未对齐
- 对比度不足，或同类卡片间字号不一致

### 第 4 步：打包可交互 HTML 预览与批注台

运行配套脚本 [build_preview_studio.py](./scripts/build_preview_studio.py)（`<SKILL_DIR>` 为当前 `SKILL.md` 所在目录；Windows 下优先用 `py`，macOS/Linux 用 `python3`），生成独立的单文件 HTML 审阅台（图片张数与 `.pptx` 页数不一致、`--pptx` 路径不存在或缺少 Pillow 压缩时都会给出告警）：

```bash
py "<SKILL_DIR>/scripts/build_preview_studio.py" \
  --slides-dir ./rendered_slides \
  --pptx ./output_deck.pptx \
  --output ./ppt_preview_studio.html \
  --title "演示文稿标题" \
  --subtitle "12 页 · 约 5 分钟" \
  --accent "#2563EB"
```

生成的 HTML 审阅台具备以下能力：
- **零依赖单 HTML 文件**：内嵌压缩后的 WebP/PNG 页面图与演讲备注；任何浏览器或 IDE 预览窗格打开即用，内置浅/深色主题切换。
- **高效导航**：顶部缩略条带“已批注”圆点提示，支持上/下一页按钮及键盘 `←` / `→` 快捷键。
- **同步演讲备注**：在每页预览下方直接展示对应的 `notes_slide` 讲稿。
- **逐页持久化批注**：按页自动保存至 `localStorage`，内置快捷标签（`+ 调版式`、`+ 改措辞`、`+ 精简文字`、`+ 调备注`、`+ 补数据`），并汇总所有已批注页支持点击跳转。
- **一键复制结构化修改指令**：自动生成带页码索引的修改清单并复制到剪贴板，用户粘贴回对话即可批量修改。

### 第 5 步：闭环批量迭代

收到用户粘贴回来的逐页批注后：
1. 在 `.pptx` 生成脚本中一次性改完所有被标注页面（版式、文案、视觉或演讲备注）。
2. 重新构建 `.pptx`、重新渲染页面图，并逐页复核改动页面。
3. 重新运行 `build_preview_studio.py` 刷新 HTML 审阅台（开启新一轮评审时可复用 `--title` 或递增 `--storage-key`），同时交付新版 `.pptx` 和新版预览台链接。

## 脚本参数参考

完整命令行参数（`--slides-dir`、`--pptx`、`--output`、`--title`、`--subtitle`、`--accent`、`--max-width`、`--quality`、`--storage-key`）见 [scripts/build_preview_studio.py](./scripts/build_preview_studio.py)。
