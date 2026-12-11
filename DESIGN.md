# Design — Obsidian Monolith

Visual system for MECS **as implemented** in `mecs/ui/theme.qss` + `mecs/ui/widgets.py`
(2026-07-04 rework to the user-supplied "NEXUS CORE" reference). Screenshots of every
module live in `docs/previews/`.

## Theme

**Technical Brutalism × Minimalism — a dark, achromatic "forensic kernel."** The interface
strips away hue so the operator focuses on hierarchy, data, and logic. Cold, sharp,
high-contrast; reminiscent of premium hardware and command-line environments. Color strategy:
**drenched-void** — the surface *is* the color (near-black), and silver typography is the light.

## Color palette

Strictly achromatic. Depth comes from tonal layers, never shadows.

| Role | Value | Use |
|------|-------|-----|
| `void` | `#000000` | App canvas, top bar, rail, graph background |
| `surface-0` | `#050505` | Deepest panel (table headers) |
| `surface-1` | `#0a0a0a` | Panels, lists, tables, inputs |
| `surface-2` | `#111111` | Hover |
| `surface-3` | `#1a1a1a` | Active / selected row |
| `line` | `#222222` | Hairline borders (1px, everywhere) |
| `line-strong` | `#333333` | Emphasis borders, tooltip edge |
| `ink` | `#ffffff` | Headings, emphasis, active nav |
| `ink-2` | `#e2e8f0` / `#d4d4d4` | Silver — primary body/data text |
| `ink-3` | `#a3a3a3` | Secondary text |
| `ink-4` | `#666666` / `#555555` | Muted labels, captions, dim icons |
| `danger` | `#ff4444` | The **only** hue — destructive actions/alerts (on `#1a0808`) |

**Graph entity palette (the one data-color exception; never hue-alone — every node carries a
name label + the canvas legend):** person `#4da3ff` · organization `#2dd4bf` · place `#fbbf24` ·
money `#a78bfa` · event `#f472b6` · date dim. On the black void the categorical hues read as
*data*, not decoration — consistent with "the chrome is achromatic; the data carries color."
Edge weight uses a grayscale confidence ramp; the selected edge/endpoints render in white.

Contrast: silver body (`#d4d4d4`+) on `#0a0a0a` clears AA; headings pure white.

## Typography

**Monospace exclusively** — `"SF Mono", "JetBrains Mono", "Menlo", "Consolas", monospace` — to
reinforce the technical, terminal character and keep numeric data rhythmically aligned.
- **Labels & section headings** are UPPERCASE with letter-spacing (2px headings, 1px labels).
  Applied via the `heading()` helper and uppercased dynamic strings (`EVIDENCE · 2`).
- **Brand** `MECS ▪` at 15px / 700 / 5px tracking.
- Sizes: brand 15 · heading 12 · body 12 · label 11 · caption 10.
- QSS label roles: `h1` (uppercase section), `caption`, `mono`, `field`/`value` (spec rows),
  `legend`, `placeholder`.

## Shape

**Strictly sharp — 0px radius on everything.** Buttons, inputs, combos, lists, tables, tooltips,
cards, the rail — all perfect rectangles. This is the load-bearing rule of the brutalist look.

## Elevation

No shadows. "Higher" surfaces are lighter tonal steps (`#000` → `#0a0a0a` → `#1a1a1a`) bounded
by 1px `#222` hairlines. The active rail item is marked by a 2px white left border, not a stripe
of color.

## Components

- **Top bar (`#000`, 1px bottom line):** `MECS ▪` wordmark · case selector rendered as a bordered
  **ID chip** · `+ NEW CASE` / `DELETE CASE` (danger) actions · uppercase search field.
- **Module rail (`#000`, 1px right line):** uppercase labels, dim-slate icons; active = white
  text + white 2px left border + `#0d0d0d` block. Icons are achromatic (silver when active).
- **Buttons:** primary = **solid silver `#e2e8f0` with black text** (the light in the void);
  secondary = ghost with 1px `#222` border, silver text; danger = achromatic until hover, then
  the one red. Uppercase labels, sharp corners.
- **Inputs / combos:** `#0a0a0a` fill, 1px `#222` border that turns **silver on focus**, 0px radius.
- **Tables:** `#050505` uppercase micro headers, 1px `#1a1a1a` gridlines, `#1a1a1a` selection.
- **Knowledge graph:** native `QGraphicsView` on a pure-black dot-grid; typed entity node rings;
  grayscale confidence edges; white selection; `WHY THIS EDGE EXISTS` inspector styled as a
  kernel trace (`COMBINED_CONFIDENCE`, uppercase `RULE`/`EMBEDDING`/`CLASSIFIER`).
- **Empty states / status:** muted `#555` placeholder copy that teaches the affordance.

## Motion

Immediate and precise (Technical Brutalism favors fast, linear feedback). Page cross-fade
(~170ms), graph node-settle and cursor-anchored smooth zoom remain, all gated by
`motion_enabled()` (off under the headless/offscreen platform; reduced-motion switch).

## Anti-patterns (banned)

Rounded corners · any decorative hue in the chrome · gradient text · glassmorphism · drop shadows
· mixed-case section labels · azure/charcoal (the prior theme, fully replaced).
