# ISA-101 & IEC 61131-3 Companion Design Guidelines

Canonical visual, color, layout, and schematic standard shared across the clean-room industrial automation companion suite (`open-smc2`, `open-awl`, `open-zap`, `open-ab`, `open-loguito`, `open-cimu`, `open-codito`, and `smc2-3d-viewer`). Every web shell, offline HTML dossier, and SVG logic/HMI renderer must conform to this specification to prevent visual drift across releases and coding agents.

---

## 1. ISA-101 Color Palette & Typography

- **Default Theme:** ISA-101 **Light** (`data-theme="light"`), toggled via the top-right `Toggle Theme` button, persisted in `localStorage`, and pushed into the viewer `<iframe>` on every `load` event.
- **No Ad-Hoc Hexes:** UI components and SVGs must consume these exact CSS custom properties (with the Light hex as static SVG fallback for standalone `.svg` exports).
- **Font Stack:** `"Segoe UI", system-ui, -apple-system, Arial, sans-serif` (UI) and `ui-monospace, "Cascadia Code", Consolas, monospace` (tags, code, rung/network labels).

### Canonical CSS Custom Properties

| Token | Light (`:root`, `[data-theme="light"]`) | Dark (`[data-theme="dark"]`) | Usage |
| --- | --- | --- | --- |
| `--bg-canvas` | `#ECEEF2` | `#1C2026` | Outer page background, `12px` pane gutters, diagram outer frame |
| `--bg-surface` | `#F7F8FA` | `#252B33` | Top header, Row 2 utility bar, tab strip, shaded card/block headers |
| `--bg-elevated` | `#FFFFFF` | `#2D3540` | Main content panes, `BLOCK EXPLORER`, SVG diagram canvas, ST code body |
| `--ink-primary` | `#1E242B` | `#E2E6EC` | Headings, primary labels, tag names, active text |
| `--ink-secondary` | `#525D6B` | `#98A2B3` | Subtitles, metadata, secondary labels, static LD/FBD signal wires |
| `--border` | `#CFD5DE` | `#38414D` | `1px` dividers, card borders, input borders, block outlines |
| `--accent-active` | `#2563EB` | `#2563EB` | Active tab underline, primary `Download` button, coil modifiers, ST keywords |
| `--accent-active-bg` | `#DBEAFE` | `rgba(37, 99, 235, 0.24)` | Active demo pill fill, selected `BLOCK EXPLORER` row, mode badges |
| `--accent-error` | `#DC2626` | `#DC2626` | Error badges (`bg: #FEE2E2` light / `rgba(220, 38, 38, 0.22)` dark) |
| `--accent-warn` | `#D97706` | `#D97706` | Warning badges, ST numeric literals (`bg: #FEF3C7` / `rgba(217, 119, 6, 0.22)`) |
| `--accent-info` | `#0369A1` | `#0369A1` | Local-only privacy pill, resolution badges (`bg: #E0F2FE` / `rgba(3, 105, 161, 0.24)`) |

### ISA-101.01 Desktop Typography Scale (50–70 cm Viewing Distance)
ANSI/ISA-101.01 specifies 16–22 arcminutes visual angle, sans-serif mixed case, tabular/monospace numerals for code/values, and >= 4.5:1 contrast. Canonical desktop CSS scale (`"Segoe UI", system-ui, -apple-system, Arial, sans-serif`):
- **Body base:** `14px` (`line-height: 1.5`)
- **Sidebar nav links & table cells:** `13px` (`font-weight: 500` for nav links)
- **Header controls, segmented toggles, privacy pill, demo pills, export pills, KPI pills, footer floor:** `12px` (`11px` allowed ONLY for tracked uppercase KPI micro-labels with `letter-spacing: 0.04em`)
- **KPI values & Section `h2` headings:** `16px` (`font-weight: 700`)
- **Project / view `h1` title:** `20px` (`font-weight: 700`)
- **Monospace code (ST / AWL / SCL / XML):** `13px`

---

## 2. Companion Web Shell & Dossier Layout (`open-awl` Modern Reference)

`open-awl`, `open-smc2`, and `open-zap` all now share the canonical modern Block Explorer layout.

### Outer GitHub Pages Shell (`scripts/build_pages.py`)
1. **Top Header (`49px`, `--bg-surface`, `1px solid var(--border)` bottom):**
   - **Left:** Project brand name, `GitHub` link, and `--accent-info` local-only WebAssembly privacy pill.
   - **Right:** `Semantic Diff (2 Files)`, optional layout toggle (`Classic | Compact`), segmented `EN | ES` language toggle, `Toggle Theme`.
2. **Row 2 Utility Bar (full-bleed `--bg-surface`, `display: flex; align-items: center; gap: 12px; min-height: 44px; padding: 6px 14px;`):**
   - **Left — Demos Dropdown:** Compact muted uppercase label (`.shell-label`: `Demos`, `11px`, `700`, `uppercase`, `0.04em`, `var(--ink-secondary)`) + `<select id="demo-select" class="shell-select">` with a leading disabled placeholder (`Instant Demos…` / `Demos rápidos…`, `value=""`) followed by each companion's Instant Demos. Changing selection immediately loads that demo into the viewer iframe; dropping a user archive resets `demo-select.value = ""`.
   - **Center — File Drop Zone (`flex: 1; min-width: 240px;`):** Clean centered dashed dropzone (`Drop a ... archive here, or click to select`) with generous breathing room.
   - **Right — Export Dropdown:** Reset-on-change `<select id="export-select" class="shell-select shell-select-export">` with leading placeholder (`Export…` / `Exportar…`, `value=""`) followed by all export artifacts supported by that companion (`dossier.html`, `project.json`, `plcopen.xml`, `lint.sarif`, `sysmac_migration.zip` / `tia_migration.zip`, `export.zip`, etc.). Selecting an option immediately triggers the download and resets `select.value = ""` so the user can re-download any artifact anytime. Disabled/muted when no project artifacts are ready yet.
3. **Viewer Frame:**
   - Full-bleed `100%` width, zero horizontal margin or border radius.
   - Always load dynamic/Pyodide HTML via **`Blob` URL (`URL.createObjectURL`)** — **never** `iframe.srcdoc` (prevents nested iframe Inception on `#anchor` navigation).

### Canonical Header Toggles & Pills (Zero-Drift Contract)
- **Privacy Pill (`.privacy-pill`):** `font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 4px; box-shadow: none;`
  - **Light:** `background: #E0F2FE; color: #0369A1; border: 1px solid #7DD3FC;`
  - **Dark:** `background: #172554; color: #93C5FD; border: 1px solid #1D4ED8;`
- **Header Segmented Toggles (`Classic | Compact` and `EN | ES`):**
  - Both `Classic | Compact` and `EN | ES` MUST be 2-segment grouped toggles (`display: inline-flex; border: 1px solid var(--border); border-radius: 4px; overflow: hidden;`).
  - **Idle segment:** `background: var(--bg-elevated); color: var(--ink-primary); font-size: 12px; font-weight: 600; padding: 4px 9px; border: 0;`
  - **Active segment (Light & Dark):** `background: #2563EB; color: #FFFFFF;` (identical solid ISA-101 primary accent across `Classic | Compact`, `EN | ES`, and `Default | All LAD | All FBD | All ST`).
- **Unified Outer Shell Dropdowns (`.shell-label`, `.shell-select`, `.shell-select-export`):**
  - `.shell-label`: `font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: var(--ink-secondary); white-space: nowrap;`
  - `.shell-select`: `height: 28px; padding: 0 26px 0 10px; font-family: inherit; font-size: 12px; font-weight: 600; border-radius: 4px; border: 1px solid var(--border); background-color: var(--bg-elevated); color: var(--ink-primary); cursor: pointer;` with `#2563EB` hover border, `2px solid #2563EB` `:focus-visible` ring, and `opacity: 0.45` when disabled.
  - `.shell-select-export:not(:disabled)`: solid ISA-101 primary `#2563EB` background with `#FFFFFF` text and white chevron (`option` rows reset to `background-color: var(--bg-elevated); color: var(--ink-primary);` for crisp Light & Dark readability).

### Inner Dossier (`html_dossier.py`)
- **Single-Row Dossier Header:** Solution/project title & controller metadata on the left, compact rectangular KPI pills in the center, global filter input on the right, using `padding: 8px 18px;` (`~67px` height) across all three PLC dossier apps.
- **Classic Tab Bar & Bulk View Toggle (`open-smc2`, `open-awl`, `open-zap`):**
  - Tab bar container: `padding: 0 14px;` (`35px` total height), `border-bottom: 1px solid var(--border);`.
  - Tab buttons: `font-family: inherit; font-size: 13px; font-weight: 600; line-height: 1.3; padding: 8px 12px; border-bottom: 2px solid transparent;` with a clean `:focus-visible` ring (no black browser focus outline on mouse click).
  - Active tab: Light `color: #1D4ED8; border-bottom: 2px solid #2563EB;` | Dark (`[data-theme="dark"]`): `color: #93C5FD; border-bottom: 2px solid #2563EB;`.
  - Right-aligned Bulk View Toggle (`Default | All LAD | All FBD | All ST [| All AWL]`, visible only on logic/POU tabs): idle `font-family: inherit; font-size: 12px; font-weight: 600; padding: 3px 8px; background: var(--bg-elevated); color: var(--ink-primary);` (`var(--surface)` / `var(--text)` in `open-awl`); active (Light & Dark) `background: #2563EB; color: #FFFFFF;`.
- **No Redundant Second Filter Bar:** Classic mode opens directly into the 2-pane `--bg-canvas` (`12px` gutter) workspace (`BLOCK EXPLORER` left + POU detail pane right) without duplicating the header filter.
- **Classic Block Explorer (`open-smc2`, `open-awl`, `open-zap`):**
  - Outer workspace gutter & split grid: `padding: 12px;` (`12px` left/top/right/bottom gutter matching across all 3 apps), `grid-template-columns: 260px minmax(0, 1fr);`, `gap: 12px;`.
  - Container: `border: 1px solid var(--border); border-radius: 6px; overflow: hidden;` (`#FFFFFF` Light / `#2D3540` Dark).
  - Title (`BLOCK EXPLORER` / `EXPLORADOR DE BLOQUES`): `11px`, `font-weight: 700`, `text-transform: uppercase`, `letter-spacing: 0.05em`, `padding: 8px 12px`, `border-bottom: 1px solid var(--border)` (`#525D6B` on `#F7F8FA` Light / `#98A2B3` on `#252B33` Dark). This is the ONLY horizontal divider inside the Block Explorer card.
  - Unselected rows: proportional UI sans-serif (`font-family: inherit`, no `.mono` on block names per ISA-101.01), `font-size: 13px`, `font-weight: 400`, `padding: 7px 10px`, `gap: 8px`, `border: 0; border-left: 3px solid transparent;` — **no `border-bottom` lines between unselected items** (`#1E242B` Light / `#E2E6EC` Dark).
  - Hover state: Light `#F7F8FA` | Dark `#333C48` (subtle 1-step luminance lift; `.active:hover` preserves the active blue fill).
  - Selected (`.active`) row only: flush `border-left: 3px solid #2563EB; font-weight: 600;` | Light: `color: #1D4ED8; background: #DBEAFE;` | Dark: `color: #E2E6EC; background: rgba(37, 99, 235, 0.24);`.
  - Block identifier badges (`LAD`, `FBD`, `SCL`, `ST`, `STL`, `FB`, `SFC`): uniform neutral ISA-101 slate (`font-family: inherit; font-size: 11px; font-weight: 600; letter-spacing: 0.03em; text-transform: uppercase; padding: 2px 6px; border-radius: 4px; border: 1px solid; white-space: nowrap; flex-shrink: 0;`):
    - Light idle: `#525D6B` on `#F7F8FA` (`#CFD5DE` border) | Light active: `#1D4ED8` on `#FFFFFF` (`#93C5FD` border).
    - Dark idle: `#CBD5E1` on `#252B33` (`#38414D` border) | Dark active: `#E2E6EC` on `rgba(37, 99, 235, 0.18)` (`#3B82F6` border).
- **POU Header (`.pou-head`):** POU name, kind/language badges on the left; per-POU segmented `LAD | FBD` switcher and metadata right-aligned on the **same header row** (no extra standalone `[LAD] [FBD]` row above `Rung 0`).
- **Rung & Screen Card Headers:** Shaded `--bg-surface` strip with title/comment left, mode/dimension badges + single neutral outline `Copy PNG` button (`2×` HiDPI; full SVG files bundled in `export.zip` per Section 3d) right (EN/ES synced).
- **ST Source Cards (`.st-card`):** Open directly in the detail pane (never collapsed inside `<details>`) with stdlib syntax highlighting (`.st-kw`, `.st-cmt`, `.st-num`) and `Copy` (outline) + `Download .st` (primary `#2563EB`) buttons.

### Canonical Dossier KPI & ISA-101 Severity Indicator Pills
- **Identical Geometry Across All Companion Apps** (`Networks`, `Blocks`, `POUs`, `SCL Blocks`, `Symbols`, `Rungs`, `Globals`, `UDT`, `Axis`, `MC7`, `Errors`, `Warnings`, `Info`):
  - `display: inline-flex; align-items: center; gap: 4px; height: 26px; padding: 0 10px; font-size: 12px; font-weight: 600; border-radius: 4px; border: 1px solid; white-space: nowrap; font-variant-numeric: tabular-nums;`
- **Standardized Light & Dark ISA-101 Palette (High-Contrast Text on Both Themes):**
  - **Neutral KPI:** Light `bg: #FFFFFF; border: #CFD5DE; color: #1E242B;` | Dark `bg: #2D3540; border: #38414D; color: #E2E6EC;`
  - **Error (`! N Errors`, ISA-101 Priority 1):** Light `bg: #FEE2E2; border: #DC2626; color: #B91C1C;` | Dark `bg: rgba(220, 38, 38, 0.22); border: #EF4444; color: #FCA5A5;`
  - **Warning (`▲ N Warnings`, ISA-101 Priority 2):** Light `bg: #FEF3C7; border: #D97706; color: #B45309;` | Dark `bg: rgba(217, 119, 6, 0.22); border: #F59E0B; color: #FCD34D;`
  - **Info (`◆ N Info`, ISA-101 Priority 3):** Light `bg: #E0F2FE; border: #0369A1; color: #0369A1;` | Dark `bg: rgba(3, 105, 161, 0.24); border: #38BDF8; color: #93C5FD;`

### Compact Sidebar Layout Specification (Optional Secondary Mode)
- **Grid & Selector:** `grid-template-columns: 220px minmax(0, 1fr);`. When `data-layout` is set on `<html>`, hide Classic `<main>` via `[data-layout="compact"] body > main { display: none; }` (never `[data-layout="compact"] > main`).
- **Layout Toggle & State Sync:** Top-right `Classic | Compact` pill sets `data-layout="classic" | "compact"` on the outer document, persists to `localStorage`, and mirrors `document.documentElement.dataset.layout` into the `#viewer` iframe on every `load` event.
- **Shared Locked `100vh` Outer Shell:** Both `Classic` and `Compact` lock `body` to `height: 100vh; overflow: hidden;` with `flex-shrink: 0` on `<header>` (`49px`), `.toolbar-bar`, and `<footer>` (`27px`), keeping all vertical scrolling inside `#viewer` (`flex: 1; width: 100%; min-height: 0; border: 0;`) so scrolling never hides the top header.
- **Single-Row Utility Bar (`min-height: 44px`):** `[data-layout="compact"] .toolbar-bar` / `.subbar` uses the identical 3-part horizontal flex layout (`display: flex; align-items: center; justify-content: space-between; flex-wrap: nowrap; gap: 12px;`) with left `#demo-select`, center `#dropzone` (`flex: 1; min-width: 240px; white-space: nowrap; text-overflow: ellipsis;` and `.dropzone-sub { display: none; }`), right `#export-select`, and `.status { display: none; }`.
- **Inner Dossier Left-Rail Sidebar:** `--bg-surface` vertical section rail (`1px solid var(--border)` right) with compact brand/subtitle header and anchor links (`Overview`, `POUs (N)`, `Global Variables`, `Data Types`, `Cross-Reference`, `Lint`, `PLCopen XML`, `Migration`, `Hardware & Motion`, `Tasks`, `HMI`, `3D Scene`).
- **Embedded Theme-Toggle Deduplication:** Hide the sidebar's `#theme-toggle` button when embedded (`window.parent && window.parent !== window`), keeping it visible in standalone offline `.html` exports.
- **Uncapped Wide-Screen Main Pane (`.main`):** `padding: 20px 24px 40px; max-width: none; width: 100%;` so Ladder/ST/table cards fill 100% of wide screens (`1368px`–`2560px`) with zero wasted right-side margin.
- **Overview KPI Grid (`.kpi-grid`):** `display: grid; grid-template-columns: repeat(auto-fill, minmax(175px, 1fr)); gap: 10px; margin-bottom: 22px;` using `--bg-elevated` `.kpi-card` tiles (`11px` uppercase `--ink-secondary` label + `16px` bold value).
- **Section & POU Cards:** Full-width `--bg-elevated` `.section` cards (`1px solid var(--border)`, `border-radius: 5px`, `padding: 16px 18px`) with inline kind-filter pills + search input and stacked `.pou-card` items reusing the exact same ISA-101 tokens and IEC 61131-3 `100%` edge-to-edge LAD/FBD/ST renderer as `Classic`.

---

## 3. IEC 61131-3 LD & FBD SVG Representation Rules (Hard Contract)

All graphical PLC logic renderers (`ladder_svg.py`, `logic_svg.py`, `svg_renderer.py`) must adhere strictly to **IEC 61131-3**:

1. **Uniform Signal Wire Color:**
   - Every static offline signal wire in both LD and FBD uses **one consistent neutral wire color** (`var(--svg-wire, #525D6B)` light / `#98A2B3` dark). Never mix grey and blue wire segments on the same rung.
2. **Baked-In SVG Schematic Header Banner & Dark Canvas:**
   - Every emitted LD/FBD SVG includes a self-contained `44px` shaded header strip (`#E8EDF3` light / `#252B33` dark, `1px` `#CBD5E1` / `#38414D` bottom divider) with `Rung N — <comment>` left and a solid `#2563EB` `LAD` or `FBD` pill right, so `Copy PNG` / `export.zip` SVGs match `open-awl` 1:1.
   - Dark SVG canvas body fill: `#2D3540` (paired with the `#252B33` header strip).
3. **Zero-Gap Contacts, Power Rails & Coils (IEC 61131-3 LD):**
   - Enforce a consistent minimum LAD canvas width (`MIN_LAD_WIDTH >= 760`, growing only when a rung exceeds it) so all right power rails align vertically down the page.
   - Connect horizontal LD power wires **flush** to the left and right vertical contact bars (`24px` tall, `2px` `--ink-primary`) with **zero whitespace gap**.
   - Right-align trailing output coils near the right power rail with a clean horizontal power bus connecting from the preceding contact or box.
   - Render coils using **curved SVG `<path>` arcs** `(` and `)` connected **flush** to the outer arc midpoints (zero gap) — **never** literal text parentheses `( )` or `(R)`. Place optional modifiers (`S`, `R`, `/`, `P`, `N`) centered inside the arcs in `#2563EB` (dark `#60A5FA`).
4. **LD & FBD Function / Function Block Boxes (ISA-101 Neutral Slate):**
   - Crisp `1.5px` neutral ISA-101 slate border with a shaded header band containing the block/function type name (no legacy teal/cyan). For Function Block instances, place the instance name centered **above** the box.
   - **Light:** `.fn-box` `#FFFFFF` (`1.5px` `#525D6B`), `.fn-hdr` `#E2E8F0` (`#525D6B`), `.fn-def, .fn-title, .rung-title` `#1E242B`.
   - **Dark:** `.fn-box` `#252B33` (`1.5px` `#98A2B3`), `.fn-hdr` `#333C48` (`#98A2B3`), `.fn-def, .fn-title, .rung-title` `#E2E6EC`.
   - **Pin Alignment (Critical):** Horizontal power/signal wires MUST align vertically with the **`EN` (left) and `ENO` (right) pin row** (and any formal parameter pins). **Never** attach a wire to the header divider line.
   - Apply the same IEC 61131-3 shaded-header + `EN`/`ENO` pin box structure in both LD and FBD (never downgrade an FBD block to a bare rounded pill).
5. **FBD Gates & Negation (IEC 61131-3 FBD):**
   - **No redundant 1-input `&` or `>=1` gates.** A single contact or signal feeds the target block/output directly via a wire.
   - Negated inputs use an **IEC inversion bubble (`<circle>`)** tangent to the target input pin — never a `"NOT "` text prefix.
6. **FBD Output Assignment Boxes (`=`, `S`, `R`, `/=`, `P`, `N`):**
   - Render as **single-body rectangular boxes** (`1.5px #525D6B` border, no empty top header strip) with the operator (`=`, `S`, `R`, `/=`, `P`, `N`) centered inside and the target tag name centered cleanly **above** the box.
   - Connect the incoming signal wire (and optional inversion bubble `<circle>`) to the **vertical midpoint** of the box's left edge.
7. **XML Validity:**
   - Every emitted SVG must parse cleanly via `xml.etree.ElementTree.fromstring()` and carry explicit numeric `width`, `height`, and `viewBox` attributes.
8. **Wide-Monitor Responsive LAD Layout:**
   - Normal LAD SVGs (`width <= 1600px`) carry `class="logic-svg lad-svg"` (or `.ladder-lad`) and fill `100%` of the card wrapper (`width: 100%; height: auto; display: block;`) so the right power rail and `LAD` badge align flush under `Download SVG` on `1280px`, `1440px`, `1920px`, and `2560px` monitors with zero right-side gap.
   - Ultra-wide outlier LAD SVGs (`width > 1600px`) carry `wide-svg` (`width: auto; min-width: 100%; max-width: none; height: auto;`) so they scroll horizontally inside `.logic-svg-wrap` / `.rung-body` (`overflow-x: auto`) at readable 1:1 scale instead of shrinking into micro-text.
   - Compact FBD SVGs (`fbd-svg`) keep `max-width: 100%; height: auto;` so they do not scale into oversized fonts on wide screens.

---

## 3b. ISA-101.01 Text Code Visualizer & Syntax Palette (`ST` / `SCL` / `AWL` / `STL`)

All three PLC dossier apps (`open-awl`, `open-zap`, `open-smc2`, `open-ab`, `open-loguito`, `open-cimu`, `open-codito`) share one locked specification for text code wells, action buttons, disclosure links, and syntax highlighting:

- **Code Well (`<pre>`):**
  - Light: `background: #F1F3F6; color: #1E242B;`
  - Dark (`[data-theme="dark"]`): `background: #161A20; color: #E2E6EC;`
  - Typography & box: `font-family: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace; font-size: 13px; line-height: 1.5; padding: 12px 14px;`
- **Code Action Buttons (`Copy` / `Download`):**
  - `font-family: inherit; font-size: 12px; font-weight: 600; padding: 5px 10px; border-radius: 4px;`
  - `Copy`: Light `#1E242B` on `#FFFFFF` (`1px solid #CFD5DE`) | Dark `#E2E6EC` on `#2D3540` (`1px solid #38414D`).
  - `Download`: Light & Dark `#FFFFFF` on `#2563EB` (`1px solid #2563EB`).
  - **Plain-Text Guarantee:** `Copy` and `Download` must always read raw HTML-unescaped source text (`textContent` or hidden `<textarea>`), never HTML `<span>` markup.
- **Disclosure Summary Links (`.disclosure summary`):**
  - Light: `color: #1D4ED8; font-weight: 600;` | Dark: `color: #93C5FD; font-weight: 600;`.
- **Syntax Highlighting Tokens (Light on `#F1F3F6` / Dark on `#161A20`):**
  - Never use alarm red (`#DC2626` / `#EF4444`) in code syntax tokens.
  - Keywords (`.hl-kw` / `.st-kw`): `#0550AE` (`600`) / `#79C0FF` (`600`)
  - Comments (`.hl-cmt` / `.st-cmt`): `#6B7280` (`italic`) / `#8B949E` (`italic`)
  - Numbers & Booleans (`TRUE`/`FALSE`/`T#...`, `.hl-num` / `.st-num`): `#9A3412` / `#FDBA74`
  - Strings & Quoted Symbols (`.hl-str` / `.hl-sym` / `.st-str`): `#116329` / `#7EE787`
  - Operators & Mnemonics (`.hl-op` / `.st-op`): `#953800` / `#FFA657`
  - Network Band (`NETWORK` in AWL, `.hl-net`): `#0B5394` on `#E8F1F8` / `#79C0FF` on `#1D2D3E`

---

## 3c. ISA-101.01 Viewer Pane Header Bar

All three PLC dossier apps (`open-awl`, `open-zap`, `open-smc2`) share one locked specification for the right-hand Programming Visualizer header bar:

- **Outer Pane Container (Classic):** `background: var(--bg-elevated); border: 1px solid var(--border); border-radius: 6px; overflow: hidden; padding: 0;` so the header bar sits flush edge-to-edge at the top.
- **Header Bar (`.code-head` / `.nw-head` & `.code-toolbar` / `[data-layout="classic"] .pou-head`):**
  - `display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; padding: 8px 14px; min-height: 44px; background: var(--bg-surface); border-bottom: 1px solid var(--border);` (Light `#F7F8FA` / `#CFD5DE`; Dark `#252B33` / `#38414D`).
- **Left Side (Block Title + Metadata Pill):**
  - **Block Title:** UI sans-serif (`font-family: inherit`, no `.mono`), `font-size: 14px; font-weight: 700; color: var(--ink-primary);` (`#1E242B` Light / `#E2E6EC` Dark).
  - **Metadata Pill:** Uniform neutral ISA-101 slate (`font-family: inherit; font-size: 11px; font-weight: 600; padding: 2px 7px; border-radius: 4px; border: 1px solid var(--border); background: var(--bg-elevated); color: var(--ink-secondary);`).
- **Right Side (Per-Block View Toggle + Copy + Download):**
  - **Per-Block View Toggle (`LAD | FBD | ST [| AWL]`):** `font-family: inherit; font-size: 12px; font-weight: 600; padding: 4px 9px;` (idle `var(--ink-primary)` on `var(--bg-elevated)`, active `#FFFFFF` on `#2563EB` in Light & Dark).
  - **`Copy` button:** `font-family: inherit; font-size: 12px; font-weight: 600; padding: 5px 10px; border-radius: 4px;` | Light `#1E242B` on `#FFFFFF` (`1px solid #CFD5DE`) | Dark `#E2E6EC` on `#2D3540` (`1px solid #38414D`).
  - **`Download` primary button (Light & Dark):** Always include `[data-theme="dark"]` specificity so `background: #2563EB; border-color: #2563EB; color: #FFFFFF;` is never overridden to gray in Dark mode.

---

## 3d. ISA-101.01 Graphical Palette, `MIN_LAD_WIDTH`, SFC / GRAPH, `Copy PNG` & `export.zip`

- **Design Precedence Rule:** **IEC 61131-3:2013 (Ed. 3) governs symbol geometry and schematic structure; ISA-101.01 governs color, contrast, typography (`11.5px`/`10.5px` monospace), and layout padding.**
- **Canonical `--svg-*` Palette (Light / Dark):**
  - Canvas `--svg-bg`: `#FFFFFF` / `#2D3540`
  - Box body `--svg-box`: `#FFFFFF` / `#252B33` (uniform neutral slate for BOTH FB and FN boxes)
  - Box header `--svg-box-hdr`: `#E2E8F0` / `#333C48`
  - Box stroke `--svg-box-stroke`: `#525D6B` / `#98A2B3`
  - Power rails `--svg-rail` (`2.5px`): `#1E242B` / `#CBD5E1`
  - Signal wires `--svg-wire` (`1.6px`): `#525D6B` / `#98A2B3`
  - Contacts / Coils `--svg-sym` (`2px`): `#1E242B` / `#E2E6EC`
  - Modifiers (`S`, `R`, `/`, `P`, `N`) `--svg-sym-accent`: `#2563EB` / `#60A5FA` (never alarm red)
  - Operand / Tag labels `--svg-var-lbl`: `#1E242B` / `#E2E6EC`
  - Pin labels `--svg-pin-lbl`: `#525D6B` / `#98A2B3`
  - FB instance names `--svg-inst-lbl`: `#525D6B` / `#93C5FD` (`font-weight: 600`)
- **Typography & Geometry:**
  - Font stack: `ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace`.
  - Sizes: Operand/Tag `11.5px` (`600`), Box/Gate title `11.5px` (`700`), Pin `10.5px` (`500`), Instance `10.5px` (`600`), Modifier `12px` (`700`).
  - `MIN_LAD_WIDTH = 960` across all three renderers (`logic_svg.py`, `svg_renderer.py`, `ladder_svg.py`).
  - Rail margins: single-network LAD uses `24px` left/right power rail margin (`left_rail_x = 24.0`, `right_rail_x = svg_w - 24.0` after computing `svg_w = max(natural_w, 960.0)`) so trailing coils sit flush near the right rail with zero dead space.
  - Compact vertical rhythm (`14px`–`18px` top / `12px`–`14px` bottom padding, `56px` base row height).
  - Outer visualizer card rhythm: multi-rung/network container (`#logic-view-panel` / `.rung-list`) uses `padding: 10px 12px; gap: 10px;`; sub-card header (`.logic-card-head` / `.rung-header` / `.rung-title`) uses `padding: 6px 12px; font-size: 13px; line-height: 1.3;` (`font-weight: 600` for label, `font-weight: 400` in `--ink-secondary` for optional comment).
  - Wrapper CSS (`.logic-svg-wrap`, `.nw-svg-wrap`, `.rung-svg-wrap`): `padding: 8px 10px; overflow-x: auto; background: var(--bg-elevated);` (no extra inner SVG border).
  - Duplicate `44px` banner wrapped in `<g class="svg-hdr">...</g>`, hidden & cropped inline by updating BOTH `viewBox` (`0 44 W H-44`) AND `height` (`H-44`) so `width: 100%; height: auto;` has zero vertical letterboxing; store and restore `data-orig-viewbox` and `data-orig-height` inside `copySvgAsPng()` so exported SVGs and `2×` PNGs retain the full `44px` header.
- **Single `Copy PNG` Button on Graphical Cards:**
  - Replace per-card `Copy SVG` + `Download SVG` with a single `Copy PNG` (`Copiar PNG` in ES) outline `.btn` (`font-family: inherit; font-size: 12px; font-weight: 600; line-height: 1.2; padding: 5px 10px; border-radius: 4px;` — never `.btn-sm`) using zero-dependency `2×` HiDPI canvas rasterization (`copySvgAsPng()`) with resolved `var(--svg-*)` colors and explicit `#FFFFFF`/`#2D3540` canvas fill.
  - Keep `Copy` + `Download` (primary `#2563EB`) on text-code views (`ST`, `SCL`, `AWL`, `PLCopen XML`). On `open-zap` network cards, show `Copy PNG` for `LAD`/`FBD` and `Copy` + `Download` for `ST`.
- **Full SVG Bundle in `export.zip`:**
  - All three apps include individual `svg/lad/*.svg` and `svg/fbd/*.svg` (plus `svg/graph/*.svg` / `svg/hmi/*.svg` where present) in their offline export bundles (`bundle.py`, `emitter.py`, `scripts/build_pages.py`).
- **SFC / GRAPH Parity (IEC 61131-3 Table 40 & 42):**
  - Sharp square corners (`rx="0"`) on all FB/FN/FBD/output logic boxes and SFC step rectangles.
  - Uppercase `EN` / `ENO` pin labels on all FB/FN boxes (case-insensitive normalization in `svg_renderer.py`).
  - Neutral-slate normal steps (`#525D6B` / `#98A2B3`), `#2563EB` reserved strictly for the Initial Step double border, neutral-slate transition bars/wires (no green action text or amber loop-backs).
  - **Directed links:** No arrowheads on top-to-bottom downward links (implicit flow per IEC 61131-3). Keep arrowheads **only** on upward loop-back links, rendered as **solid** neutral-slate lines (no `stroke-dasharray`), routed cleanly outside attached action blocks.
  - **Attached Action Blocks (Table 42):** Render step actions as attached split rectangles to the right of each step (`[ Qualifier | Action ]`, `26px` qualifier cell `10.5px`/`600`, action name cell `10.5px`/`500`, linked horizontally from step right midpoint; stack up to 3, `+N more` compactly when `>3`).
  - Unified monospace font stack (`ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace`) rendered at 1:1 scale (no `max-height: 460px` clamp on `.graph-svg-wrap svg`): step names & chain headers `11.5px` (`600` normal / `700` initial step), transition labels & action/badge text `10.5px` (`500`).

---

## 3e. ISA-101.01 Data Tables Standard

- **Flush Table Cards:** Data-table `.card` / `.panel` containers use `padding: 0; overflow: hidden;` so tables sit edge-to-edge against the card border. Filter, search, and export controls live inside a top toolbar strip (`padding: 8px 12px`, `background: var(--bg-surface)`, `border-bottom: 1px solid var(--border)`), matching the Viewer Pane Header Bar (Section 3c).
- **Column Headers (`<th>`):**
  - `font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; padding: 7px 10px;`
  - `background: var(--bg-surface);` (Light `#F7F8FA` / Dark `#252B33` — never `#2D3540`), `color: var(--ink-secondary); border-bottom: 1px solid var(--border);`
- **Data Cells (`<td>`):**
  - `font-size: 13px; font-weight: 400; padding: 7px 10px; border-bottom: 1px solid var(--border);`
  - **No zebra striping.** Subtle hover highlight on `tbody tr:hover td`: `#F7F8FA` (Light) / `#333C48` (Dark).
- **Monospace & Numeric Alignment:**
  - Use `var(--font-mono)` (`ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace`) on symbol names, addresses, and locations.
  - Use `font-variant-numeric: tabular-nums;` on numeric/count columns (`td.num, th.num`).
- **Clickable Table Links:** `#1D4ED8` in Light mode, `#93C5FD` in Dark mode (e.g., cross-reference jumps, symbol links, lint jumps).
- **Filter Pills & Toolbar Controls:**
  - Square-ish compact styling: `border-radius: 4px; font-size: 12px; font-weight: 600; padding: 4px 10px;` (never `border-radius: 999px` on table/lint severity pills).
  - Table filter/search inputs must have `min-width: 260px` so placeholder text never clips.
- **Classic Mode Header Hygiene:**
  - In `[data-layout="classic"]`, hide redundant tab-level `<h2>` headings inside data-table tabs (keep visible in `[data-layout="compact"]`).
  - Hide logic-only controls such as the Bulk View Toggle (`Default | All LAD | All FBD | All ST | All AWL`) on non-logic tabs (`Symbol Table`, `Cross-Reference`, `Lint`, `Sysmac Migration`, `PLCopen XML`).
- **Inline Table Severity & Class Badges (`.badge`, `.sev-*`, `.badge-*`, `.flag`):**
  - Base geometry: `display: inline-flex; align-items: center; gap: 4px; font-size: 11px; font-weight: 600; line-height: 1.3; padding: 2px 7px; border-radius: 4px; border: 1px solid; white-space: nowrap;`
  - **Priority 1 (Error / Action):** Light `bg: #FEE2E2; border: #DC2626; color: #B91C1C;` | Dark `bg: rgba(220, 38, 38, 0.22); border: #EF4444; color: #FCA5A5;`
  - **Priority 2 (Warning / `write_only`):** Light `bg: #FEF3C7; border: #D97706; color: #B45309;` | Dark `bg: rgba(217, 119, 6, 0.22); border: #F59E0B; color: #FCD34D;`
  - **Priority 3 (Info / `read_only`):** Light `bg: #E0F2FE; border: #0369A1; color: #0369A1;` | Dark `bg: rgba(3, 105, 161, 0.24); border: #38BDF8; color: #93C5FD;`
  - **Neutral (`internal`, `CALL`, `READ`, `WRITE`, format badges):** Light `bg: #F7F8FA; border: #CFD5DE; color: #525D6B;` | Dark `bg: #252B33; border: #38414D; color: #CBD5E1;`

---

## 3f. Export & Migration Code Panels (`PLCopen XML` & `Sysmac / TIA Migration`)

- **Flush Code Card Header:** Shaded `--bg-surface` toolbar strip (`padding: 8px 14px`, `min-height: 44px`, `border-bottom: 1px solid var(--border)`):
  - **Left:** bold monospace filename (e.g. `plcopen.xml`, `sysmac_program.st`) + neutral slate format badge (`TC6 XML (tc6_0201)`, `Sysmac Studio`).
  - **Right:** neutral outline `Copy` button + primary `#2563EB` `Download` button (Light & Dark, matching Section 3c).
- **Code Pane:** `13px` monospace (`ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace`), `#F1F3F6` Light / `#161A20` Dark background.
- **Active File Selector:** File switcher buttons (`sysmac_program.st`, `variables.csv`, `migration_checklist.md`) use solid `#2563EB` background and `#FFFFFF` text for the active state in both Light and Dark themes.
- **Classic Mode Hygiene:** Hide redundant tab-level `<h2>` headings inside `[data-layout="classic"] #plcopen` so the tab opens flush into the `plcopen.xml` card (keep visible in `[data-layout="compact"]`).

---

## 3g. ISA-101.01 Hardware, Motion & Device Inventory Standard

Aligns device/station presentation across `open-awl`, `open-zap`, and `open-smc2` using **ISA-101.01** visual hierarchy and the **IEC 62714 (AutomationML)** conceptual asset hierarchy (Station/Device → Modules/Drives/Axes → HMI).

- **Single Flush Card Container:** Wrap all hardware sub-tables inside a single `.card` / `.panel` / `.section` (`padding: 0; overflow: hidden;`) with **no nested padded bullet-list cards**.
- **Top Toolbar Strip:** `padding: 8px 12px; background: var(--bg-surface); border-bottom: 1px solid var(--border);` containing a filter input (`min-width: 260px`) and a primary `#2563EB` `Download hardware.csv` button when ≥ 1 hardware item is present.
- **Full-Width Sub-Section Header Bands:** `font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; padding: 8px 12px; background: var(--bg-surface); color: var(--ink-secondary); border-bottom: 1px solid var(--border);` (`border-top: 1px solid var(--border)` on subsequent bands).
- **Canonical Sub-Section Order** (omit optional sub-sections when empty):
  1. **`DEVICES & MODULES`** (always shown): `NAME / STATION` (mono), `MODEL / MLFB` (mono), `CATEGORY` (Section 3e neutral slate badge: `CPU`, `I/O`, `DRIVE`, `MOTOR`, `CP`, `HMI`, `DEVICE`), `RACK / SLOT / ADDRESS` (mono, `tabular-nums`, `-` when unavailable), `FIRMWARE / DETAILS`.
  2. **`DRIVES, AXES & TECHNOLOGY OBJECTS`** (when present): `NAME` (mono), `TYPE / MODEL` (mono), `BUS / ADDRESS` (mono, `tabular-nums`), `DETAILS / PARAMETERS` (or `CATEGORY` badge `SERVO` / `AXIS` where structured).
  3. **`HMI INVENTORY`** (when present): `NAME / SCREEN` (mono), `TYPE` (neutral badge), `DETAILS`.
- **Table & Badge Rules:** Strictly follow Section 3e (`11px` uppercase `<th>`, `13px` `<td>`, `7px 10px` padding, no zebra striping, subtle row hover, neutral slate `CATEGORY` badges).
- **Classic Mode Hygiene:** Hide redundant tab-level `<h2>` headings inside `[data-layout="classic"]`; keep visible in `[data-layout="compact"]`.
- **Empty / Source-Only State:** Show a single muted row (`var(--ink-secondary)`) explaining that hardware inventory requires a full project archive (`.s7p`/`.zip`, `.zap`/`.ap`, or `.smc2`), bilingual EN/ES.

---

## 4. HMI Screen Wireframe SVG Rules (`hmi_svg.py`)

- **Geometric Shapes:** Render `Triangle` / `Arrow` controls as `<polygon>`, `Ellipse` / `Circle` as `<ellipse>`, and `Line` as `<line>` with `<title>` hover tooltips only — never stamp truncated names like `"Tria..."` inside shapes.
- **Grouping Frames:** Suppress centered text labels on uncaptioned `Rectangle` and `Container` controls (`not ctrl.text`) so generic frame names (`Rectangle0`..`RectangleN`) never collide with child controls (retain `<title>` tooltip).
- **Readable Captions:** Use adaptive font sizing (`11.0px` standard, `9.5px` compact when `height < 30`) with clipped 2-line `<tspan>` word wrapping on controls tall enough (`height >= 34`), strictly bounded by a per-control `<clipPath>`.
- **Screen Card Header:** Display screen name, `W × H` badge, control count badge, `Copy SVG` (outline), and `Download SVG` (primary `#2563EB`).

---

## 5. Footer, Legal Disclaimer & Cache Busting

- **Single Slim Pages Footer:** `font-size: 10.5px; line-height: 1.3; padding: 6px 14px; white-space: nowrap; max-width: 100%; overflow: hidden; text-overflow: ellipsis;` (wrapping gracefully only below `1100px`), sitting cleanly on a single ~`27px` line at `1440px` and maintaining `0px` horizontal overflow in Spanish (`ES`) builds at `1368×768`.
  - **Left:** Bilingual EN/ES clean-room MIT & trademark non-affiliation disclaimer.
  - **Right:** Companion links (`open-zap · open-awl · smc2-3d-viewer` / siblings).
- **No Double Footer:** Inner dossier `.footer` auto-hides when embedded (`window.parent && window.parent !== window`), while remaining visible in standalone offline exported `.html` dossiers.
- **Cache Busting (Mandatory):** `scripts/build_pages.py` must compute a short SHA-256 build hash of the Python bundle `.zip` and inject `?v=<hash>` with `{ cache: 'no-store' }` on the bundle `fetch(...)` and `?v=<hash>` on all EN/ES `demos/*.html` loads.

---

## 6. Pre-Coding & Visual Verification Gate

1. **Read-Only Sibling Reference:** Agents may inspect sibling repos (`open-awl`, `open-zap`, `open-smc2`) to verify exact CSS/SVG conventions, with **zero edits** outside the active target repository.
2. **Automated Checks:** `ruff check`, `python -m compileall` (Python 3.11+ compatibility — no backslashes inside f-string `{...}`), `pytest`, `build_pages.py --out _site`, and `node --check` on embedded scripts.
3. **Visual Audit (`1440×900` Headless Chromium):** Verify Light, Dark, and Spanish (`ES`) renders across LAD, FBD, ST, HMI, and Footer with zero JS runtime errors and zero horizontal overflow before tagging a release.
4. **Versioning Policy (SemVer 2.0.0):** Starting from the aligned **`v0.7.0`** milestone (`open-smc2`, `open-zap`, `open-awl`), all three siblings follow strict [SemVer 2.0.0](https://semver.org/spec/v2.0.0.html) (`MAJOR.MINOR.PATCH`).
