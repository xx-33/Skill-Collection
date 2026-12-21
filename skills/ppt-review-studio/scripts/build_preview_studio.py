#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build a standalone, zero-dependency interactive HTML PPT Preview & Annotation Studio.

Combines rendered slide images (PNG/JPG/WebP) with optional speaker notes and titles
extracted from a .pptx file into a single self-contained HTML file featuring:
  - Top slide strip with annotated-slide indicators + keyboard Left/Right navigation
  - Crisp 16:9 slide stage + Light/Dark studio theme toggle
  - Synchronized speaker notes panel below each slide
  - Per-slide annotation editor with localStorage persistence & quick tags
  - One-click structured revision prompt generator with clipboard copy + fallback box

Usage:
  python build_preview_studio.py \
    --slides-dir ./rendered_slides \
    --pptx ./deck.pptx \
    --output ./ppt_preview_studio.html \
    --title "Quarterly Review" \
    --subtitle "10 slides · ~5 min" \
    --accent "#2563EB"
"""

import argparse
import base64
import hashlib
import io
import json
import re
import sys
from pathlib import Path


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def safe_json_for_script(value) -> str:
    """Serialize JSON safely for inline HTML <script> embedding (prevents </script> breakouts)."""
    return (
        json.dumps(value, ensure_ascii=False)
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def natural_sort_key(path: Path):
    parts = re.split(r"(\d+)", path.stem.lower())
    return [int(p) if p.isdigit() else p for p in parts]


def validate_hex_color(value: str, default: str = "#2563EB") -> str:
    v = (value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        return v
    return default


def encode_image_data_uri(img_path: Path, max_width: int, quality: int) -> str:
    try:
        try:
            from PIL import Image  # type: ignore
        except ImportError:
            print(
                "[warn] Pillow not installed; embedding raw images without resizing/WebP compression (HTML may be large).",
                file=sys.stderr,
            )
            raise

        with Image.open(img_path) as im:
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGB")
            if max_width > 0 and im.width > max_width:
                new_h = max(1, int(round(im.height * (max_width / float(im.width)))))
                im = im.resize((max_width, new_h), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            try:
                im.save(buf, format="WEBP", quality=quality, method=4)
                mime = "image/webp"
            except Exception:
                buf = io.BytesIO()
                if im.mode == "RGBA":
                    bg = Image.new("RGB", im.size, (255, 255, 255))
                    bg.paste(im, mask=im.split()[3])
                    im = bg
                im.save(buf, format="JPEG", quality=quality, optimize=True)
                mime = "image/jpeg"
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:{mime};base64,{b64}"
    except ImportError:
        pass
    except Exception as exc:
        print(f"[warn] Pillow failed on '{img_path.name}' ({exc}); embedding original file.", file=sys.stderr)
    raw = img_path.read_bytes()
    ext = img_path.suffix.lower()
    mime = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }.get(ext, "image/png")
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def extract_pptx_metadata(pptx_path: Path):
    """Return list of dicts: [{'title': str, 'notes': [str, ...]}, ...] per slide."""
    meta = []
    if not pptx_path:
        return meta
    if not pptx_path.exists():
        print(
            f"[warn] --pptx file not found: '{pptx_path}'; skipping automatic title/notes extraction.",
            file=sys.stderr,
        )
        return meta
    try:
        from pptx import Presentation  # type: ignore
    except ImportError:
        print(
            "[warn] python-pptx not installed; skipping automatic title/notes extraction.",
            file=sys.stderr,
        )
        return meta

    prs = Presentation(str(pptx_path))
    for idx, slide in enumerate(prs.slides, start=1):
        title = ""
        try:
            if slide.shapes.title and slide.shapes.title.text:
                title = " ".join(slide.shapes.title.text.split())
        except Exception:
            pass
        if not title:
            for sh in slide.shapes:
                if getattr(sh, "has_text_frame", False) and sh.text_frame.text.strip():
                    first_line = sh.text_frame.text.strip().splitlines()[0].strip()
                    if 1 <= len(first_line) <= 36:
                        title = first_line
                        break
        if len(title) > 18:
            title = title[:17] + "…"
        if not title:
            title = f"第 {idx} 页"

        notes_lines = []
        try:
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                raw_notes = slide.notes_slide.notes_text_frame.text or ""
                notes_lines = [ln.strip() for ln in raw_notes.splitlines() if ln.strip()]
        except Exception:
            pass

        meta.append({"title": title, "notes": notes_lines})
    return meta


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__TITLE_ESC__ · PPT Preview Studio</title>
  <style>
    :root {
      --bg: #f6f8fa;
      --card: #ffffff;
      --surface: #f1f5f9;
      --border: #e2e8f0;
      --fg: #0f172a;
      --muted: #64748b;
      --accent: __ACCENT__;
      --accent-fg: #ffffff;
      --dot: #f59e0b;
      --success: #059669;
    }
    html.dark {
      --bg: #0f1115;
      --card: #171a21;
      --surface: #101318;
      --border: #272c36;
      --fg: #f1f5f9;
      --muted: #94a3b8;
      --accent: __ACCENT__;
      --accent-fg: #ffffff;
      --dot: #fbbf24;
      --success: #34d399;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 16px;
      background: var(--bg);
      color: var(--fg);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      font-size: 14px;
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }
    .wrap { max-width: 1180px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px; }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
    }
    .header {
      padding: 14px 16px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .title-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .badge {
      padding: 2px 8px;
      border-radius: 6px;
      font-size: 12px;
      font-weight: 600;
      background: var(--accent);
      color: var(--accent-fg);
    }
    .title { margin: 0; font-size: 16px; font-weight: 700; }
    .sub { margin: 4px 0 0; font-size: 12px; color: var(--muted); }
    kbd {
      padding: 1px 5px;
      border-radius: 4px;
      border: 1px solid var(--border);
      background: var(--surface);
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 11px;
    }
    .actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .pill-count {
      font-size: 12px;
      padding: 4px 10px;
      border-radius: 999px;
      border: 1px solid var(--border);
      color: var(--muted);
    }
    .btn {
      font-size: 12px;
      padding: 6px 12px;
      border-radius: 9px;
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--fg);
      cursor: pointer;
      transition: opacity 0.15s ease, border-color 0.15s ease;
    }
    .btn:hover { opacity: 0.88; }
    .btn-primary {
      background: var(--accent);
      border-color: var(--accent);
      color: var(--accent-fg);
      font-weight: 600;
    }
    .btn-muted { color: var(--muted); }
    .copy-box { padding: 12px 14px; display: none; flex-direction: column; gap: 8px; }
    .copy-box.open { display: flex; }
    .copy-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .copy-status { font-size: 12px; font-weight: 600; color: var(--success); }
    .strip {
      display: flex;
      align-items: center;
      gap: 6px;
      overflow-x: auto;
      padding-bottom: 4px;
    }
    .strip-btn {
      flex-shrink: 0;
      padding: 6px 10px;
      border-radius: 9px;
      font-size: 12px;
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--muted);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.15s ease;
    }
    .strip-btn:hover { color: var(--fg); }
    .strip-btn.active {
      background: var(--accent);
      border-color: var(--accent);
      color: var(--accent-fg);
      font-weight: 600;
    }
    .note-dot {
      width: 7px;
      height: 7px;
      border-radius: 999px;
      background: var(--dot);
      display: inline-block;
    }
    .main-grid {
      display: grid;
      grid-template-columns: minmax(0, 2fr) minmax(290px, 1fr);
      gap: 14px;
      align-items: start;
    }
    @media (max-width: 900px) {
      .main-grid { grid-template-columns: 1fr; }
    }
    .stage-col, .side-col { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
    .stage-frame {
      background: #ffffff;
      border-radius: 14px;
      border: 1px solid var(--border);
      overflow: hidden;
      display: flex;
      align-items: center;
      justify-content: center;
      min-height: 240px;
      max-height: 70vh;
    }
    .stage-frame img {
      width: 100%;
      height: auto;
      max-height: 70vh;
      object-fit: contain;
      user-select: none;
    }
    .nav-bar {
      padding: 10px 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      font-size: 12px;
    }
    .indicator { font-weight: 600; text-align: center; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .notes-card { padding: 14px 16px; display: flex; flex-direction: column; gap: 8px; }
    .section-title { font-size: 13px; font-weight: 700; display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .notes-body {
      padding: 11px 12px;
      border-radius: 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      font-size: 13px;
      line-height: 1.65;
      white-space: pre-wrap;
    }
    .editor-card, .list-card { padding: 14px; display: flex; flex-direction: column; gap: 10px; }
    .quick-tags { display: flex; flex-wrap: wrap; gap: 6px; }
    .tag-btn {
      padding: 4px 8px;
      border-radius: 7px;
      font-size: 12px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--muted);
      cursor: pointer;
    }
    .tag-btn:hover { color: var(--fg); border-color: var(--accent); }
    textarea {
      width: 100%;
      padding: 10px 11px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--fg);
      font-family: inherit;
      font-size: 13px;
      line-height: 1.55;
      resize: vertical;
      outline: none;
    }
    textarea:focus { border-color: var(--accent); }
    .editor-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .summary-list { display: flex; flex-direction: column; gap: 8px; }
    .summary-item {
      padding: 9px 10px;
      border-radius: 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      cursor: pointer;
      transition: border-color 0.15s ease;
    }
    .summary-item:hover { border-color: var(--accent); }
    .summary-item-title { font-size: 12px; font-weight: 700; }
    .summary-item-text {
      font-size: 12px;
      color: var(--muted);
      margin-top: 3px;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }
    .muted-xs { font-size: 12px; color: var(--muted); font-weight: 400; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card header">
      <div style="min-width:0;">
        <div class="title-row">
          <span class="badge">__SLIDE_COUNT__ 页预览</span>
          <h1 class="title">__TITLE_ESC__</h1>
        </div>
        <p class="sub">
          __SUBTITLE_ESC__ · 支持键盘 <kbd>←</kbd> <kbd>→</kbd> 翻页与逐页批注
        </p>
      </div>
      <div class="actions">
        <span id="noteCountBadge" class="pill-count">已批注 0 页</span>
        <button class="btn btn-primary" onclick="copyAllNotes()">一键复制全部修改指令</button>
        <button class="btn btn-muted" onclick="clearAllNotes()">清空批注</button>
        <button class="btn btn-muted" id="themeToggleBtn" onclick="toggleTheme()">深色界面</button>
      </div>
    </div>

    <div id="copyFeedbackBox" class="card copy-box">
      <div class="copy-head">
        <span id="copyStatusMsg" class="copy-status">已生成结构化修改指令（粘贴回聊天框即可批量修改）：</span>
        <button class="btn btn-muted" onclick="document.getElementById('copyFeedbackBox').classList.remove('open')">关闭</button>
      </div>
      <textarea id="copyFallbackText" readonly rows="4"></textarea>
    </div>

    <div id="slideStrip" class="strip"></div>

    <div class="main-grid">
      <div class="stage-col">
        <div class="stage-frame">
          <img id="slideImage" src="" alt="Slide Preview" />
        </div>

        <div class="card nav-bar">
          <button class="btn" id="btnPrev" onclick="prevSlide()">← 上一页</button>
          <div id="slideIndicator" class="indicator"></div>
          <button class="btn" id="btnNext" onclick="nextSlide()">下一页 →</button>
        </div>

        <div class="card notes-card">
          <div class="section-title">
            <span>🎙️ 本页演讲者备注（Speaker Notes）</span>
          </div>
          <div id="speakerNotesContainer" class="notes-body"></div>
        </div>
      </div>

      <div class="side-col">
        <div class="card editor-card">
          <div class="section-title">
            <span id="editorTitle">✏️ 第 1 页修改批注</span>
            <span class="muted-xs">自动保存</span>
          </div>

          <div class="quick-tags">
            <button class="tag-btn" onclick="appendQuickTag('版式调整：')">+ 调版式</button>
            <button class="tag-btn" onclick="appendQuickTag('修改措辞：')">+ 改措辞</button>
            <button class="tag-btn" onclick="appendQuickTag('精简文字：')">+ 精简文字</button>
            <button class="tag-btn" onclick="appendQuickTag('备注微调：')">+ 调备注</button>
            <button class="tag-btn" onclick="appendQuickTag('补充数据/细节：')">+ 补细节</button>
          </div>

          <textarea
            id="slideNoteInput"
            rows="6"
            placeholder="写下对当前页画面、文字、排版或演讲备注的修改意见……"
            oninput="onNoteInput(this.value)"
          ></textarea>

          <div class="editor-foot">
            <button class="btn btn-muted" onclick="clearCurrentNote()">清除本页</button>
            <button class="btn btn-primary" onclick="copyAllNotes()">生成并复制修改指令</button>
          </div>
        </div>

        <div class="card list-card">
          <div class="section-title">
            <span>📋 已填写的修改清单</span>
            <span class="muted-xs">点击可跳转</span>
          </div>
          <div id="allNotesList" class="summary-list"></div>
        </div>
      </div>
    </div>
  </div>

  <script>
    const DECK_TITLE = __DECK_TITLE_JSON__;
    const STORAGE_KEY = __STORAGE_KEY_JSON__;
    const SLIDES = __SLIDES_JSON__;

    let currentIdx = 0;
    let notesMap = {};
    try {
      notesMap = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}') || {};
    } catch (_) {
      notesMap = {};
    }

    function esc(str) {
      return String(str || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function saveNotesMap() {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(notesMap));
      } catch (_) {}
    }

    function syncThemeBtn() {
      const dark = document.documentElement.classList.contains('dark');
      document.getElementById('themeToggleBtn').textContent = dark ? '浅色界面' : '深色界面';
    }

    function toggleTheme() {
      document.documentElement.classList.toggle('dark');
      try {
        localStorage.setItem(STORAGE_KEY + '_theme', document.documentElement.classList.contains('dark') ? 'dark' : 'light');
      } catch (_) {}
      syncThemeBtn();
    }

    (function initTheme() {
      let saved = '';
      try { saved = localStorage.getItem(STORAGE_KEY + '_theme') || ''; } catch (_) {}
      const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
      if (saved === 'dark' || (!saved && prefersDark)) {
        document.documentElement.classList.add('dark');
      }
      syncThemeBtn();
    })();

    function renderStripAndSummary() {
      const strip = document.getElementById('slideStrip');
      strip.innerHTML = SLIDES.map((s, idx) => {
        const hasNote = Boolean((notesMap[s.num] || '').trim());
        const active = idx === currentIdx;
        return `
          <button onclick="goSlide(${idx})" class="strip-btn ${active ? 'active' : ''}">
            <span>P${s.num}</span>
            <span>${esc(s.shortTitle)}</span>
            ${hasNote ? '<span class="note-dot" title="已有批注"></span>' : ''}
          </button>
        `;
      }).join('');

      const noted = SLIDES.filter(s => (notesMap[s.num] || '').trim());
      document.getElementById('noteCountBadge').textContent = `已批注 ${noted.length} 页`;

      const listEl = document.getElementById('allNotesList');
      if (noted.length === 0) {
        listEl.innerHTML = '<div class="muted-xs">暂无批注，在上方输入框填写意见即可自动归集。</div>';
      } else {
        listEl.innerHTML = noted.map(s => `
          <div onclick="goSlide(${s.num - 1})" class="summary-item">
            <div class="summary-item-title">第 ${s.num} 页 · ${esc(s.shortTitle)}</div>
            <div class="summary-item-text">${esc(notesMap[s.num].trim())}</div>
          </div>
        `).join('');
      }
    }

    function renderCurrentSlide() {
      const s = SLIDES[currentIdx];
      document.getElementById('slideImage').src = s.img;
      document.getElementById('slideIndicator').textContent = `第 ${s.num} / ${SLIDES.length} 页 — ${s.shortTitle}`;
      const notesText = (s.notes && s.notes.length) ? s.notes.join('\\n') : '（本页暂无演讲者备注）';
      document.getElementById('speakerNotesContainer').textContent = notesText;
      document.getElementById('editorTitle').textContent = `✏️ 第 ${s.num} 页（${s.shortTitle}）修改批注`;
      document.getElementById('slideNoteInput').value = notesMap[s.num] || '';
      const btnPrev = document.getElementById('btnPrev');
      const btnNext = document.getElementById('btnNext');
      btnPrev.disabled = currentIdx === 0;
      btnNext.disabled = currentIdx === SLIDES.length - 1;
      btnPrev.style.opacity = currentIdx === 0 ? '0.45' : '1';
      btnNext.style.opacity = currentIdx === SLIDES.length - 1 ? '0.45' : '1';
      renderStripAndSummary();
    }

    function goSlide(idx) {
      if (idx < 0 || idx >= SLIDES.length) return;
      currentIdx = idx;
      renderCurrentSlide();
    }
    function prevSlide() { goSlide(currentIdx - 1); }
    function nextSlide() { goSlide(currentIdx + 1); }

    function onNoteInput(val) {
      const s = SLIDES[currentIdx];
      notesMap[s.num] = val;
      saveNotesMap();
      renderStripAndSummary();
    }

    function appendQuickTag(tagText) {
      const input = document.getElementById('slideNoteInput');
      const cur = input.value.trim();
      input.value = cur ? (cur + '\\n' + tagText) : tagText;
      input.focus();
      onNoteInput(input.value);
    }

    function clearCurrentNote() {
      const s = SLIDES[currentIdx];
      delete notesMap[s.num];
      saveNotesMap();
      renderCurrentSlide();
    }

    function clearAllNotes() {
      const hasAny = SLIDES.some(s => (notesMap[s.num] || '').trim());
      if (hasAny && !window.confirm('确定清空全部页面的修改批注吗？清空后无法撤销。')) {
        return;
      }
      notesMap = {};
      saveNotesMap();
      document.getElementById('copyFeedbackBox').classList.remove('open');
      renderCurrentSlide();
    }

    async function copyAllNotes() {
      const noted = SLIDES.filter(s => (notesMap[s.num] || '').trim());
      let prompt = '';
      if (noted.length === 0) {
        const s = SLIDES[currentIdx];
        prompt = `请帮我修改「${DECK_TITLE}」PPT 第 ${s.num} 页（${s.shortTitle}）：`;
      } else {
        prompt = `请按以下逐页批注修改「${DECK_TITLE}」PPT，并同步重新渲染并更新预览批注台：\\n` +
          noted.map(s => `- 第 ${s.num} 页（${s.shortTitle}）：${notesMap[s.num].trim().replace(/\\n+/g, '；')}`).join('\\n');
      }

      const box = document.getElementById('copyFeedbackBox');
      const ta = document.getElementById('copyFallbackText');
      const msg = document.getElementById('copyStatusMsg');
      box.classList.add('open');
      ta.value = prompt;

      let copied = false;
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(prompt);
          copied = true;
        }
      } catch (_) {}

      if (!copied) {
        try {
          ta.focus();
          ta.select();
          copied = document.execCommand('copy');
        } catch (_) {}
      }

      msg.textContent = copied
        ? '✅ 已复制到剪贴板！直接粘贴到聊天框发送即可按页批量修改 PPT：'
        : '已生成修改指令，请全选复制下方文本框内容发送：';
    }

    window.addEventListener('keydown', (e) => {
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      const ae = document.activeElement;
      if (ae && (ae.tagName === 'TEXTAREA' || ae.tagName === 'INPUT' || ae.tagName === 'SELECT' || ae.isContentEditable)) return;
      if (e.key === 'ArrowLeft') prevSlide();
      if (e.key === 'ArrowRight') nextSlide();
    });

    if (SLIDES.length > 0) {
      renderCurrentSlide();
    }
  </script>
</body>
</html>
"""


def html_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(
        description="Bundle rendered PPT slide images and optional .pptx speaker notes into an interactive HTML review studio."
    )
    parser.add_argument("--slides-dir", required=True, help="Directory containing rendered slide images (PNG/JPG/WebP)")
    parser.add_argument("--pptx", default="", help="Optional .pptx file path to extract slide titles and speaker notes")
    parser.add_argument("--output", required=True, help="Output standalone HTML file path")
    parser.add_argument("--title", default="", help="Presentation title shown in the studio header")
    parser.add_argument("--subtitle", default="", help="Optional subtitle (e.g. '12 slides · ~5 min')")
    parser.add_argument("--accent", default="#2563EB", help="Accent hex color (default: #2563EB)")
    parser.add_argument("--max-width", type=int, default=1280, help="Max slide image width in px (default: 1280)")
    parser.add_argument("--quality", type=int, default=82, help="Image compression quality 1-100 (default: 82)")
    parser.add_argument("--storage-key", default="", help="Optional custom localStorage key for annotations")
    args = parser.parse_args()

    slides_dir = Path(args.slides_dir)
    if not slides_dir.is_dir():
        print(f"[error] slides-dir does not exist or is not a directory: {slides_dir}", file=sys.stderr)
        sys.exit(1)

    images = sorted(
        [p for p in slides_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS],
        key=natural_sort_key,
    )
    if not images:
        print(f"[error] no slide images found in {slides_dir}", file=sys.stderr)
        sys.exit(1)

    pptx_path = Path(args.pptx) if args.pptx else None
    meta = extract_pptx_metadata(pptx_path) if pptx_path else []
    if meta and len(images) != len(meta):
        print(
            f"[warn] slide image count ({len(images)}) != PPTX slide count ({len(meta)}); "
            f"check '{slides_dir}' for leftover rendered images.",
            file=sys.stderr,
        )

    out_path = Path(args.output)
    title = args.title.strip() or (pptx_path.stem if pptx_path else "PPT Preview & Review Studio")
    subtitle = args.subtitle.strip() or f"共 {len(images)} 页"
    accent = validate_hex_color(args.accent)
    key_seed = f"{title}|{out_path.stem}"
    storage_key = args.storage_key.strip() or (
        "ppt_review_studio_" + hashlib.sha1(key_seed.encode("utf-8")).hexdigest()[:10]
    )

    slides_payload = []
    for idx, img_path in enumerate(images, start=1):
        m = meta[idx - 1] if idx - 1 < len(meta) else {}
        short_title = m.get("title") or f"第 {idx} 页"
        notes = m.get("notes") or []
        slides_payload.append(
            {
                "num": idx,
                "shortTitle": short_title,
                "img": encode_image_data_uri(img_path, args.max_width, args.quality),
                "notes": notes,
            }
        )

    # Single-pass replacement prevents placeholder tokens inside --title/--subtitle from colliding.
    replacements = {
        "__TITLE_ESC__": html_escape(title),
        "__SUBTITLE_ESC__": html_escape(subtitle),
        "__SLIDE_COUNT__": str(len(slides_payload)),
        "__ACCENT__": accent,
        "__DECK_TITLE_JSON__": safe_json_for_script(title),
        "__STORAGE_KEY_JSON__": safe_json_for_script(storage_key),
        "__SLIDES_JSON__": safe_json_for_script(slides_payload),
    }
    pattern = re.compile("|".join(re.escape(k) for k in replacements))
    html = pattern.sub(lambda m: replacements[m.group(0)], HTML_TEMPLATE)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    print(f"Generated interactive PPT preview studio: {out_path} ({len(slides_payload)} slides, {out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
