---
name: ppt-review-studio
version: 1.0.0
description: >-
  End-to-end presentation creation, real slide rendering, and interactive
  slide-by-slide review workflow. Use this skill whenever the user wants to
  create, redesign, polish, or iterate on a PowerPoint (.pptx) deck—especially
  multi-slide decks needing visual verification, speaker notes, and structured
  feedback loops. Generates clean python-pptx slides, renders real slide images
  for visual self-audit, and bundles a standalone interactive HTML Preview &
  Annotation Studio so the user can flip through slides, inspect speaker notes,
  annotate per slide, and copy structured revision prompts in one click. Skip
  for trivial single-text-replacement edits where no visual review is needed.
---

# PPT Review Studio (Build → Render → Visual Audit → Interactive Review)

Turn slide-deck creation from blind code generation into a **visual, clickable,
closed-loop review workflow**: build a clean `.pptx`, render every slide to
real images, audit the rendered pixels yourself, and hand the user a standalone
interactive HTML **Preview & Annotation Studio** for rapid slide-by-slide
iteration.

## Workflow

### Step 1: Align Scope & Narrative Structure

Before writing deck-generation code, clarify or confirm the essentials (infer
sensible defaults when the user provides rich source material):
- **Audience & duration**: target slide count and approximate speaking time
- **Source template vs. scratch**: inspect any user-provided `.pptx` template
  first (slide size, master/layouts, color palette, typography)
- **Visual identity**: pick one primary brand accent color + neutral surface
  hierarchy (avoid rainbow palettes)
- **Speaker notes**: whether each slide should include synchronized presenter
  notes (`notes_slide`)

### Step 2: Build High-Whitespace PPTX (`python-pptx`)

Write a clean, reproducible generator script (e.g., `build_deck.py` in a
scratch/working directory) following strict slide-craft rules:

- **Whitespace & scannability**: keep every slide clean with generous margins;
  prefer short scannable points, structured cards, timelines, or comparison
  columns over dense paragraphs.
- **Tonal visual hierarchy**: derive 2–3 tints/shades from one primary accent
  color plus crisp neutral grays (`#222222` title, `#4B5563` body, `#F7F8FA`
  subtle card, `#E5E7EB` hairline border).
- **CJK font hygiene**: when rendering Chinese/Japanese/Korean text in
  `python-pptx`, explicitly set both `run.font.name` and the XML East Asian
  typeface element (`<a:ea typeface="..."/>`) so PowerPoint/LibreOffice never
  silently falls back to ugly default serif fonts.
- **Clean shapes & lists**: strip unwanted default bullets (`<a:buNone/>`) when
  using custom card/badge layouts, and disable heavy default drop shadows
  (`shape.shadow.inherit = False`).
- **Synchronized speaker notes**: write concise, natural presenter notes into
  each slide's `notes_slide.notes_text_frame` so the deck and verbal script
  stay aligned.

### Step 3: Render Real Slide Images & Self-Audit

Never deliver an uninspected `.pptx`. Render every slide to an image file
(`slide_01.png`, `slide_02.png`, ...) using the best available local renderer:

1. **Windows with Microsoft PowerPoint installed**: export slides directly via
   PowerPoint COM automation (`Presentation.SaveAs(..., ppSaveAsPNG)` or
   `Slide.Export(...)`) for 100% native font and layout fidelity.
2. **Cross-platform with LibreOffice (`soffice`)**:
   ```bash
   soffice --headless --convert-to pdf deck.pptx --outdir ./render_tmp
   ```
   Then rasterize PDF pages to PNG (`pdftoppm -png -r 150` or Python
   `pypdfium2` / `PyMuPDF`).

**Mandatory visual self-audit**: inspect the rendered slide images yourself
before showing the user. Check and fix:
- Text clipping, overflow outside cards, or unintended awkward line wraps
- Overlapping shapes, cramped margins, or misaligned columns
- Low contrast text or inconsistent font sizes across peer cards

### Step 4: Bundle the Interactive HTML Preview & Annotation Studio

Run the bundled helper script [build_preview_studio.py](./scripts/build_preview_studio.py)
to generate a single, self-contained HTML review studio:

```bash
python scripts/build_preview_studio.py \
  --slides-dir ./rendered_slides \
  --pptx ./output_deck.pptx \
  --output ./ppt_preview_studio.html \
  --title "Deck Title" \
  --subtitle "12 slides · ~5 min" \
  --accent "#2563EB"
```

What the generated HTML studio gives the user:
- **Zero-dependency single HTML file**: embeds compressed WebP/PNG slide images
  and speaker notes inline; opens cleanly in any browser or IDE preview pane
  with built-in Light/Dark UI toggle.
- **Fast navigation**: top slide strip with annotated-slide dot indicators,
  previous/next buttons, and keyboard `←` / `→` shortcuts.
- **Synchronized Speaker Notes**: displays the exact `notes_slide` script below
  each slide preview.
- **Per-slide persistent annotation editor**: auto-saves feedback per slide in
  `localStorage`, includes one-click quick tags (`+ 调版式`, `+ 改措辞`,
  `+ 精简文字`, `+ 调备注`, `+ 补数据`), and lists all annotated slides with
  click-to-jump navigation.
- **One-click structured revision prompt**: generates a clean, slide-indexed
  change list and copies it to the clipboard so the user simply pastes it back
  into the chat for batch edits.

### Step 5: Closed-Loop Batch Iteration

When the user pastes their slide-by-slide annotations back:
1. Update the `.pptx` generator script for every noted slide (layout, copy,
   visuals, or speaker notes) in a single pass.
2. Re-build the `.pptx`, re-render slide images, and visually re-verify every
   modified slide.
3. Re-run `build_preview_studio.py` to refresh the HTML review studio (use a
   matching `--title` or bump `--storage-key` when starting a fresh review
   round) and deliver both the updated `.pptx` and refreshed studio link.

## Script Reference

See [scripts/build_preview_studio.py](./scripts/build_preview_studio.py) for
all supported CLI flags (`--slides-dir`, `--pptx`, `--output`, `--title`,
`--subtitle`, `--accent`, `--max-width`, `--quality`, `--storage-key`).
