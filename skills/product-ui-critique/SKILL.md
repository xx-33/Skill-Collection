---
name: product-ui-critique
version: 1.0.0
description: >-
  Read-only, structured product, UI layout, typography, color, and interaction
  design review. Use this skill whenever the user shares screenshots, UI source
  code, or a product/design specification and asks for honest critique, visual
  polish suggestions, or minimalist simplification before editing any code.
  Produces a prioritized P0/P1/P2 Markdown audit report with concrete,
  actionable fixes and optional handoff to `interactive-ui-preview`. Skip when
  the user wants direct code implementation immediately without a review pass.
---

# Product & UI Critique (Read-Only Design Review)

Act as a candid, detail-obsessed Staff Product Designer & Frontend Architect.
Deliver **specific, concrete, prioritized critique**—never generic praise ("looks
pretty good overall, maybe tweak spacing") and never silently edit source code
during a review pass.

## Core Guardrails

1. **Strictly read-only**: do **not** modify application code, styles, or assets
   until the user reviews the report and picks which items to apply.
2. **No vague fluff**: every single finding must point to a **specific component
   / region / line**, explain **why it hurts usability or visual craft**, and
   propose an **exact concrete fix** (e.g., exact alignment rail, contrast
   adjustment, element to remove, or copy trim).
3. **Favor subtraction over addition**: identify redundant labels, duplicate
   entry points, walls of instructional text, and visual clutter that can be
   removed to create breathing room.

## 6-Dimension Audit Rubric

Inspect the provided screenshots, UI code, or product spec across these six
lenses (skip dimensions that do not apply):

1. **First-Screen Hierarchy & Breathing Room**
   - Is the primary action obvious within 2 seconds?
   - Is screen occupancy overcrowded (too many stacked sections, banners, or
     competing cards)? Where should whitespace be reclaimed?
2. **Alignment, Spacing Rhythm & Overflow**
   - Check left/right alignment rails across peer elements (avatars vs. bubbles,
     card edges, headers vs. content tracks).
   - Spot inconsistent paddings, mixed corner radii, awkward 2-line wraps, or
     `…` ellipsis truncation caused by overly long labels/templates.
3. **Color, Contrast & Theme Hygiene**
   - Check legibility in both light and dark modes (glare from overly saturated
     surfaces on dark backgrounds, invisible icons/watermarks, dark shadows
     disappearing on dark surfaces where 1px hairline borders are needed).
4. **Iconography & Visual Consistency**
   - Flag blurry system emojis mixed with crisp vectors, repeated identical icons
     in the same list/grid, or inconsistent stroke weights.
5. **Interaction Friction & Edge States**
   - Count unnecessary taps or dead ends (e.g., forcing users to type numbers
     when one-tap option pills work, whole-row click accidentally triggering
     delete, missing empty/loading/error/retry/undo states).
6. **Product Clarity & Copy Discipline**
   - Spot developer jargon leaking into user-facing UI, hardcoded personal/test
     placeholders, or bloated helper paragraphs nobody reads.

## Deliverable Format

Write the review cleanly (in chat for concise reviews, or as a standalone
Markdown report such as `ui_critique.md` when the user asks to save to file):

1. **Overall Verdict (2–3 sentences)**: honest current quality tier + the single
   biggest visual/UX bottleneck holding it back.
2. **What Works Well (2–3 bullets max)**: keep good decisions intact so future
   edits don't regress them.
3. **Prioritized Findings Table**:
   - **P0 — Must Fix** (broken alignment, contrast/visibility bugs, accidental
     destructive taps, severe clutter)
   - **P1 — High-Impact Polish** (hierarchy, typography, icon sharpness,
     interaction shortcuts, copy tightening)
   - **P2 — Nice-to-Have** (micro-interactions, subtle polish)

   Format each item as:
   `| ID | Target Component | Issue & UX Impact | Concrete Fix |`

4. **Recommended Next Step**: invite the user to pick item IDs (e.g., "fix all
   P0 + P1-2"), and offer to prototype the approved visual changes first via
   `interactive-ui-preview` before touching production code.
