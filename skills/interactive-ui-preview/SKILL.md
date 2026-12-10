---
name: interactive-ui-preview
version: 1.0.0
description: >-
  Prototype-first UI rendering and interaction workflow across any platform
  (Web, Android, iOS, Desktop, Mini-Program). Use this skill whenever a task
  involves creating a new screen/page, redesigning layout or visual hierarchy,
  comparing UI alternatives (A/B options), refactoring interactive components
  (modals, sheets, cards, forms, navigation), or when the user asks to preview
  a visual design before touching production code. Skip for tiny copy edits,
  minor single-line style tweaks, pure backend logic, or when the user
  explicitly requests direct code changes without a preview.
---

# Interactive UI Preview (Prototype First, Code Second)

Before modifying production source code or running slow build/compile/deploy
cycles for non-trivial UI work, render a **high-fidelity, directly clickable
interactive HTML prototype** so the user can inspect real visual layout and
test real interactions first. Only translate the design into target-platform
code after the user reviews and approves the preview.

## When to Trigger vs. Skip

- **Trigger automatically** for:
  - New screens, pages, dashboards, or multi-step flows
  - Noticeable layout, spacing, alignment, theme, or visual hierarchy changes
  - Design trade-offs where comparing 2–3 options side-by-side clarifies decisions
  - Complex interactive components (bottom sheets, modals, popovers, collapsible
    sections, multi-state cards, filters, forms, drawers)
  - Any request containing "先看看效果", "先出样图", "先不改代码", "mock", or
    "preview first"
- **Skip** for:
  - Small text/copy fixes, single-property tweaks, or obvious bug fixes with no
    layout ambiguity
  - Pure backend/data/logic changes
  - Explicit user instruction to edit code directly without a preview

## Workflow

### Step 1: Freeze Production Code & Extract Real Context

Do **not** edit application source files, build scripts, or packages yet.

First, read the relevant existing UI files in the workspace (if modifying an
existing product) to capture real design constraints:
- **Target form factor & chrome**: mobile portrait viewport, desktop/responsive
  web canvas, embedded widget, or overlay dialog
- **Actual visual language**: existing palette, typography scale, border radii,
  elevation/border style, icon style, and spacing rhythm
- **Real content & edge cases**: realistic copy lengths, truncation boundaries,
  badge/tag density, and actual states the component must handle

Never produce a generic gray wireframe when real project context is available;
match the product's real look and feel as closely as possible.

### Step 2: Build a Self-Contained Interactive HTML Prototype

Generate a single, standalone `.html` preview file (place it in the agent's
artifact directory when available, or a temporary preview path outside
committed source trees so the working tree stays clean).

#### Rendering & Packaging Rules
- **Zero-build, self-contained**: All CSS and JavaScript live inline in the
  single HTML file so it opens and runs instantaneously with no bundler.
- **No fragile external assets**: Use crisp inline `<svg>` for all icons,
  avatars, and illustrations; avoid external image URLs that may break or fail
  offline/under CSP.
- **Authentic container framing**:
  - **Mobile UI (Android / iOS / Flutter / Mini-Program)**: render inside clean
    phone-proportioned frames (`~330–375px` wide) with realistic status bar,
    navigation header, safe-area bottom bar, and scrollable body.
  - **Web / Desktop UI**: render in a responsive container with realistic header,
    sidebar/grid proportions, and optional viewport width switcher when helpful.
  - **Dialogs / Sheets / Popovers**: render over a dimmed realistic parent screen
    so layering, contrast, and spatial balance are evaluated in context.

#### Interactive Mechanics (Tailor Strictly to the Task)
Make the prototype **genuinely clickable and alive** — never a static poster.
Wire up only the interactions that actually matter to the current design task:
- **Design alternatives**: side-by-side panels or a top segmented switcher
  (e.g., Option A vs. Option B) when comparing layouts or visual directions.
- **Real component interactions**: clicking triggers opens the actual modal,
  bottom sheet, dropdown, detail card, or context menu; clicking tabs, chips,
  accordions, pagination/shuffle buttons, or toggles updates the view live.
- **Relevant state simulation**: add compact controls to inspect states that
  affect layout decisions (e.g., empty / populated / loading / error / long-text
  truncation / theme or density variants) — omit irrelevant controls to keep
  the review focused.
- **Multi-screen flow when needed**: if a change spans 2–3 closely connected
  views (e.g., main screen + detail view + settings drawer), place them side by
  side on desktop (stacking cleanly on narrow screens) with shared interactive
  state.

### Step 3: Review & Rapid Iteration

Present the preview clearly to the user:
1. Provide a clickable link (or rendered view) to the HTML prototype.
2. Call out **which interactive elements can be clicked/toggled** inside the
   prototype.
3. Ask 1–3 concrete, high-signal decision questions (e.g., layout preference,
   density, hierarchy, or interaction detail) instead of vague "how does this
   look?".
4. If the user requests visual or interaction adjustments, update the HTML
   prototype first (seconds per turn) until the user confirms the direction.

### Step 4: 1:1 Implementation Handoff

Once the user approves the prototype:
- Translate the finalized visual hierarchy, spacing proportions, color tokens,
  icon geometry, and interaction states **faithfully into the project's actual
  stack** (React, Vue, SwiftUI, Jetpack Compose, Android Views, Flutter, CSS,
  etc.).
- Verify edge cases surfaced during prototyping (text overflow, alignment
  rails, contrast, modal/sheet layering, responsive behavior) in the real
  implementation.
- Build, test, or package only after the implementation matches the approved
  prototype.
