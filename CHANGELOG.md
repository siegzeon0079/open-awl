# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.12.2] - 2026-12-30

### Security
- **Project Directory Access (`A9.3`):** Blocked symlink traversal in project directories and enforced a file-size cap.

### Fixed
- **Browser Inspector (`A9.4`):** Guarded `loadSeq`, cleaned up the MEMFS filesystem, improved error recovery, and reset the input after changes.

### Changed
- Added translated Early Development (0.x) notices to both READMEs and the Spanish AS-IS/no-warranty disclaimer.
- Synchronized package and README release versions to `0.12.2`.

## [0.12.1] - 2026-12-30

### Security
- **Security Hardening (`A9.1`):**
  - Added `validate_zip_member_path()` (rejecting `..` traversal, absolute paths, drive letters, and NUL bytes) inside `check_zip_limits()` in `src/open_awl/limits.py`.
  - Added `sanitize_csv_cell()` in `src/open_awl/limits.py` (prefixing formula-leading `=`, `+`, `-`, `@`, `\t`, `\r` string cells with `'`, while preserving pure negative numeric values) and applied it to all CSV writers in `src/open_awl/html_dossier.py`, `src/open_awl/symbols.py`, and `src/open_awl/st_export.py`.
  - Verified `.github/workflows/pages.yml` already uses the two-job `build` + `deploy` split with `concurrency: { group: pages, cancel-in-progress: false }`, and `scripts/build_pages.py` already includes `rel="noopener noreferrer"` on `target="_blank"`.
  - Added focused unit tests in `tests/test_security_hardening.py`.

### Added
- **Parallel Local Sample Runner (`scripts/test_samples.py`):** Added pure-stdlib `ProcessPoolExecutor` sample-archive runner with `-j`/`--workers` (`--workers 1` sequential mode) and `.s7p` parent-directory handling.

## [0.12.0] - 2026-12-28

### Added
- **Technical Guides (`A11.5`):** Added `docs/S7P_FORMAT.md` and `docs/AWL_PROGRAMMING_GUIDE.md` and linked them in `README.md` and `README.es.md`.

## [0.11.4] - 2026-12-27

### Security
- **Bounded archive decompression caps (`src/open_awl/limits.py`):** Added `MAX_DECOMPRESSED_BYTES` (128 MiB), `MAX_ZIP_TOTAL_BYTES` (256 MiB), `MAX_ZIP_MEMBERS` (10,000), `MAX_ZIP_DEPTH` (3), `check_zip_limits()`, `read_zip_member_bounded()`, and `decompress_zlib_bounded()`, wired into `_VirtualFs` in `src/open_awl/project.py` with a running total-bytes counter against spoofed ZIP headers.

## [0.11.3] - 2026-12-26

### Fixed
- **S7-GRAPH Loop-Back Rail & Label Gutter (`src/open_awl/graph.py`):** Precomputed per-column loop-back transition counts and reserved `loop_gutter = lane_offset + 8 + max_trans_w + 16` after `act_total_w + 30` in `col_w` so parallel-branch loop-back rails and `Txx: ...` labels stay strictly inside their own column without grazing neighboring branch step boxes.
- Added regression test `test_parallel_branches_loopback_gutter_clears_neighbor_branch` in `tests/test_graph.py`.

## [0.11.2] - 2026-12-26

### Fixed
- **Dynamic S7-GRAPH Parallel Branch Column Spacing (`src/open_awl/graph.py`):** Dynamically compute `box_w` and `col_w` from the widest step name, transition label, and attached action width so transition labels never collide with neighboring parallel-branch step boxes.
- **Standalone LAD/FBD SVG Header Title Clearance (`src/open_awl/logic_svg.py`):** Reserve right-badge clearance and cleanly ellipsize (`...`) long network titles in `_svg_open()` so 65+ character English titles never overlap the right-aligned `LAD`/`FBD` badge.
- Added regression tests in `tests/test_graph.py` and `tests/test_logic_svg.py`.

## [0.11.1] - 2026-12-26

### Fixed
- **Multi-Network LAD/FBD Card Clipping (`src/open_awl/html_dossier.py`):** Added `flex-shrink: 0;` to `.logic-card` so multi-network blocks (5+ networks such as `AnalogTankFBD_Demo` `FC 30` inside the flex-column `#logic-panel`) scroll cleanly instead of being vertically compressed and clipped by `overflow: hidden;`.
- Added a regression assertion in `tests/test_dossier_and_pages.py` verifying `.logic-card` includes `flex-shrink: 0;`.

## [0.11.0] - 2026-12-26

### Added
- **Expanded Built-In Instant Demo Library (`scripts/build_pages.py`):** Expanded the `DEMOS` dropdown from 3 to 5 clean-room MIT synthetic demos by adding:
  - **S7-300 Station (HW + Lint)** (`demos/s7300_station_demo.html`): Populates Section 3g Hardware (`6ES7 315-2EH14-0AB0`, `6GK7 343-1EX30-0XE0`, `6ES7 321-1BL00-0AA0`, `6ES7 322-1BL00-0AA0`, `6AV6 642-0AA11-0AX1`) and triggers multi-severity lint diagnostics (`OA001`–`OA005`).
  - **Analog Tank (FBD / Math)** (`demos/analog_tank_fbd_demo.html`): Showcases `SUB_R`, `MUL_R`, `ADD_R`, comparators, `TON` (`SD`), `CTU` (`CU`), DB scaling parameters, and clean LAD/FBD/ST/AWL rendering.
- Updated `tests/test_dossier_and_pages.py` to verify all 5 demo HTML files, `#demo-select` options, Hardware inventory entries, lint findings, and FBD/Math blocks.

## [0.10.0] - 2026-12-26

### Changed
- **Unified ISA-101 Outer Shell Dropdowns (`scripts/build_pages.py`):** Replaced the demo button strip and export button strip with two canonical `.shell-select` dropdowns (`#demo-select` left with muted uppercase `DEMOS` label, centered `flex: 1; min-width: 240px` dropzone, and reset-on-change `#export-select` right in `#2563EB` when enabled) with full Light/Dark and EN/ES parity.
- Synced `docs/design_guidelines.md` (Section 2 outer shell 3-part toolbar & `.shell-select` contract) byte-for-byte from `open-smc2`.

## [0.9.3] - 2026-12-26

### Fixed
- **Hardware Tab Count Label:** Removed duplicate manual `hwTabBtn.textContent` count concatenation in `applyLanguage()` and added `hardware` to `counts` and `keys` in `renderTabCounts()` in `src/open_awl/html_dossier.py` so the tab renders `Hardware (N)` once cleanly in both `EN` and `ES`.
- Added regression test `test_hardware_tab_count_not_duplicated` in `tests/test_hardware.py`.

## [0.9.2] - 2026-12-26

### Fixed
- **Hardware Extraction (Real Archives):** Extended `extract_project_hardware()` in `src/open_awl/hardware.py` to scan `hOmSave7/*.s7h` and `/sdb/*.pg` (case-insensitive), explicitly skip `.umf` / `s7hmetadata.umf` catalog files, and filter out wildcard mask MLFBs containing `"xx"` (case-insensitive) in `extract_hardware_from_bytes()`.
- Added unit tests in `tests/test_hardware.py` covering `1.s7h`, `00000089.PG`, `.umf` exclusion, and wildcard mask filtering.

## [0.9.1] - 2026-12-26

### Fixed
- **Pre-1.0 Stabilization & Ruff Hygiene:** Resolved all `ruff check src tests` findings (0 errors) with zero visual/SVG/parser behavior changes.
- **CLI `--version` Parity:** Added `src/open_awl/__main__.py` and `-V` / `--version` flag in `cli.py` (with unit tests).
- **Packaging Metadata:** Updated `pyproject.toml` classifier from `3 - Alpha` to `4 - Beta`.
- **README Refresh:** Removed stale `v0.5.x` / test-count callouts and updated feature summary to reflect `v0.9.x` capabilities.

## [0.9.0] - 2026-12-26

### Added
- **Hardware & Device Inventory (Section 3g):** Added pure-stdlib `src/open_awl/hardware.py` scanning `hOmSave7` dBase files and `SDB` System Data Blocks for Siemens MLFB order numbers (`6ES7`, `6GK7`, `6SL3`, `6AV6`, `6AV2`, `6ES5`, `1FK2`), classified into `CPU`, `I/O`, `CP`, `DRIVE`, `MOTOR`, `HMI`, or `DEVICE` badges.
- Added the **Hardware** tab (Classic tab bar + Compact sidebar) with flush Section 3g table card, filter input, `Download hardware.csv` button, EN/ES i18n, and source-only empty state.
- Added `tests/test_hardware.py` covering MLFB normalization, classification, deduplication, and HTML rendering.
- Synced `docs/design_guidelines.md` (added Section 3g) byte-for-byte from `open-smc2`.

## [0.8.1] - 2026-12-26

### Fixed
- **Dark-Mode Inline Table Badges (Section 3e):** Standardized `.badge`, `.badge.flag`/`.sev-warn`, `.badge.err`/`.sev-error`, and `.badge.info`/`.sev-info` to `11px` / `600` / `2px 7px` / `4px` radius with canonical Light & Dark ISA-101 Priority 1/2/3 and neutral tokens.
- Synced `docs/design_guidelines.md` (Section 3e badges, Section 3f export/migration panels, and Section 2/3 cleanup) byte-for-byte from `open-smc2`.

## [0.8.0] - 2026-12-26

### Changed
- **ISA-101.01 Data Tables Standardization (Section 3e):** Flush table cards (`padding: 0`) with `8px 12px` toolbar strip (`border-bottom: 1px solid var(--border)`), canonical `<th>` (`11px` / `700` / UPPERCASE / `0.04em` / `7px 10px` / `var(--bg-surface)`) and `<td>` (`13px` / `7px 10px`, no zebra striping, `#F7F8FA`/`#333C48` row hover), monospace on `Symbol`/`Address`/location columns, `#1D4ED8`/`#93C5FD` table links, `4px` radius Lint severity pills, `min-width: 260px` filter inputs, and hidden Bulk View Toggle on non-logic tabs.
- Synced `docs/design_guidelines.md` (added Section 3e) byte-for-byte from `open-smc2`.

## [0.7.0] - 2026-12-26

### Changed
- **Milestone Alignment & Strict SemVer 2.0.0:** Aligned `open-awl`, `open-zap`, and `open-smc2` at **`v0.7.0`** marking completion of the ISA-101.01 + IEC 61131-3:2013 (Ed. 3) graphical visualizer parity milestone (sharp `rx="0"` logic boxes & SFC steps, uppercase `EN`/`ENO`, attached Table 42 `[ Qualifier | Action ]` blocks, implicit downward flow, solid upward loop-back arrows, `2×` HiDPI `Copy PNG`, and `export.zip` SVG bundles), and adopted strict SemVer 2.0.0 going forward.

## [0.6.26] - 2026-12-26

### Changed
- **IEC 61131-3 Graphical Strictness (`A5.26`):** Updated all LAD/FBD logic boxes in `src/open_awl/logic_svg.py` to sharp square corners (`rx="0"`); updated `src/open_awl/graph.py` S7-GRAPH SFC diagrams to sharp `rx="0"` step rectangles, implicit downward flow without arrowheads, solid upward loop-back links routed clear of attached action blocks, and attached IEC Table 42 `[ Qualifier | Action ]` blocks to the right of each step (`col_w = 560`).

## [0.6.25] - 2026-12-26

### Changed
- **Visualizer Typography Parity (`A5.25`):** Standardized `.logic-copy-png` / `.graph-copy-png` (`12px`, `600`, `line-height: 1.2`, `padding: 5px 10px`, `4px` radius), `.logic-card-head` (`13px`, `line-height: 1.3`, `strong` `600`), removed `max-height: 460px` on `.graph-svg-wrap svg` for 1:1 SFC rendering, and updated `graph.py` SVG font stack/sizes (`11.5px` step/chain `600`/`700`, `10.5px` transition/action `500`).

## [0.6.24] - 2026-12-26

### Fixed
- **SVG Viewport Cropping, Card Padding & SFC Label Clearance (`A5.24`):** Updated `cropSvgHdr()` to crop the `height` attribute alongside `viewBox` (saving `~46px` of vertical letterboxing per rung/network) while preserving and restoring both `data-orig-viewbox` and `data-orig-height` inside `copySvgAsPng()`; tightened `#logic-view-panel` to `padding: 10px 12px; display: flex; flex-direction: column; gap: 10px;` and `.logic-card-head` to `padding: 6px 12px;` (`margin-bottom: 0` on `.logic-card`); routed `graph.py` SFC loop-back labels (`T3`/`T5`/`T7`) cleanly to `rail_x + 8` (`text-anchor="start"`) and offset alt-branch labels clear of adjacent step boxes.

## [0.6.23] - 2026-12-26

### Changed
- **ISA-101.01 Graphical Visualizer Parity (`A5.23`):** Standardized `logic_svg.py` and `html_dossier.py` `--svg-*` variables (Light `#FFFFFF` / Dark `#2D3540` canvas, `#FFFFFF` / `#252B33` box body, `#E2E8F0` / `#333C48` box header, `2.5px` rails, `11.5px` operand/title, `10.5px` pin/instance, `MIN_LAD_WIDTH = 960`, compact vertical rhythm, `<g class="svg-hdr">` cropped inline), replaced per-card `Copy SVG` + `Download SVG` with single `2×` HiDPI `Copy PNG` (`copySvgAsPng()`), updated `emitter.py` to export individual `svg/lad/*.svg` and `svg/fbd/*.svg`, and standardized `graph.py` SFC palette/loop routing to neutral slate with `#2563EB` reserved strictly for the Initial Step double border.

## [0.6.22] - 2026-12-26

### Changed
- **Canonical Viewer Pane Header Bar (`A5.22`):** Locked `.code-head` (`padding: 8px 14px; min-height: 44px; background: var(--surface-alt); border-bottom: 1px solid var(--border);`), UI sans-serif `#active-block-title` (`14px`, `700`), neutral-slate metadata pill (`11px`, `600`, `2px 7px`, `4px` radius), `.code-head .seg-btn` (`12px`, `600`, `4px 9px`), and Light/Dark `[data-theme="dark"] .code-head .btn.primary` / `.btn-primary` (`#2563EB` / `#FFFFFF`) in `src/open_awl/html_dossier.py`.

## [0.6.21] - 2026-12-26

### Changed
- **Canonical Text Code Visualizer & Syntax Palette (`A5.21`):** Aligned `pre.code` (`padding: 12px 14px; line-height: 1.5; font-size: 13px; font-family: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace;`), syntax token variables (`.hl-kw`, `.hl-cmt` `#6B7280`/`#8B949E`, `.hl-num` `#9A3412`/`#FDBA74`, `.hl-sym` `#116329`/`#7EE787`, `.hl-op` `#953800`/`#FFA657`), and `.code-head .btn` `Copy`/`Download` action buttons (`12px`, `600`, `padding: 5px 10px;`, `4px` radius) in `src/open_awl/html_dossier.py`.

## [0.6.20] - 2026-12-26

### Changed
- **Canonical Classic Tab Bar & Bulk View Toggle (`A5.20`):** Aligned `.tabs` (`padding: 0 14px;`), `.tab` (`font-family: inherit; font-size: 13px; font-weight: 600; line-height: 1.3; padding: 8px 12px; border-bottom: 2px solid transparent;`), `.tab.active` (Light `#1D4ED8`, Dark `#93C5FD`, `2px solid #2563EB`), and `.bulk-view-toggle .seg-btn` (`font-family: inherit; font-size: 12px; font-weight: 600; padding: 3px 8px;`, active `#2563EB` / `#FFFFFF`) in `src/open_awl/html_dossier.py`.

## [0.6.19] - 2026-12-26

### Changed
- **Canonical Workspace Outer Gutter (`A5.19b`):** Updated `main` padding from `14px 18px` to `12px` in `src/open_awl/html_dossier.py` so the Block Explorer left/top gutter matches `open-zap` and `open-smc2` pixel-for-pixel.

## [0.6.18] - 2026-12-26

### Changed
- **Canonical Block Explorer Rows, Hover, Active & Badges (`A5.19`):** Removed `border-bottom` dividers and `:last-child` rule from `.block-item`, locked `font-family: inherit; font-size: 13px; font-weight: 400; padding: 7px 10px; gap: 8px; border: 0; border-left: 3px solid transparent;`, added Light `#F7F8FA` / Dark `#333C48` hover states, active + active-hover states (`#DBEAFE`/`#1D4ED8` light, `rgba(37, 99, 235, 0.24)`/`#E2E6EC` dark), and scoped ISA-101 neutral-slate `.block-item .badge` styles (`11px`, `600`, Light `#F7F8FA`/`#525D6B`/`#CFD5DE`, Dark `#252B33`/`#CBD5E1`/`#38414D`) in `src/open_awl/html_dossier.py`.

## [0.6.17] - 2026-12-26

### Changed
- **Canonical Classic Block Explorer Geometry (`A5.18b`):** Updated `.workspace` to `grid-template-columns: 260px minmax(0, 1fr);`, `.sidebar, .codepane, .panel` `border-radius` to `6px`, `.sidebar-head` padding to `8px 12px`, and `.block-item` to `gap: 8px; padding: 7px 10px; border-bottom: 1px solid var(--border);` with `.block-item:last-child { border-bottom: 0; }` in `src/open_awl/html_dossier.py`.

## [0.6.16] - 2026-12-25

### Fixed
- **Block Explorer Dark Contrast, Header Padding & Unified Dark SVG Shades (`A5.18`):**
  - Updated Classic Block Explorer sidebar width to `260px`, styled `.sidebar-head` as uppercase `11px` tracked `BLOCK EXPLORER` / `EXPLORADOR DE BLOQUES` (`font-weight: 700; letter-spacing: 0.05em; color: var(--ink-secondary);`), and styled active rows with flush `border-left: 3px solid #2563EB;` (Light `#1D4ED8`, Dark `#E2E6EC` on `rgba(37, 99, 235, 0.24)`) in `src/open_awl/html_dossier.py`.
  - Tightened `header.topbar` padding from `12px 18px` to `8px 18px` matching `open-zap` `v0.6.15` and `open-smc2` `v0.5.6`.
  - Unified `[data-theme="dark"]` SVG variables to `--svg-hdr-bg: #252B33;` and `--svg-bg: #2D3540;` (replacing `#1C2026`).

## [0.6.15] - 2026-12-25

### Changed
- **Canonical Header Toggles, Pills, KPI Indicators & ISA-101.01 Typography (`A5.17`):**
  - Upgraded `EN / ES` in `scripts/build_pages.py` to a grouped 2-segment **`EN | ES`** toggle matching **`Classic | Compact`** (`#2563EB` / `#FFFFFF` active in Light & Dark modes, idle `var(--bg-elevated)` / `var(--ink-primary)`).
  - Aligned `.privacy-pill` (`12px`, `#E0F2FE`/`#0369A1`/`#7DD3FC` light, `#172554`/`#93C5FD`/`#1D4ED8` dark), `.demo-btn`, and `.export-btn` styling, and ensured `footer` has `max-width: 100%; overflow: hidden; text-overflow: ellipsis;`.
  - Applied the ISA-101.01 desktop typography scale (body `14px`/`1.5`, sidebar nav & tables `13px`, pills/controls `12px`, KPI values & `h2` `16px`, `h1` `20px`, monospace code `13px`) and uniform `26px` KPI/severity indicator pills (Dark `#FCA5A5`, `#FCD34D`, `#93C5FD`) in `src/open_awl/html_dossier.py`.

## [0.6.14] - 2026-12-25

### Fixed
- **Compact Mode `<main>` Selector & Dark Shell Polish (`A5.16b`):**
  - Fixed `[data-layout="compact"] > main` to `[data-layout="compact"] body > main` in `src/open_awl/html_dossier.py` so the Classic Block Explorer `<main>` is properly hidden in `Compact` mode.
  - Added dark-mode contrast override for `.privacy-pill` (`#93c5fd` text on `#172554` background with `#1d4ed8` border) in `scripts/build_pages.py`.
  - Hidden the redundant `.subbar-status` row in both `Classic` and `Compact` modes (`display: none;`) while preserving `#status` in the DOM.

## [0.6.13] - 2026-12-25

### Added
- **ISA-101 Compact Sidebar Layout Mode (`A5.16`):** Replicated the canonical secondary `Classic | Compact` layout mode from `docs/design_guidelines.md` (`open-smc2` `v0.5.5`):
  - Added bilingual `Classic | Compact` (`Clásico | Compacto`) toggle to `scripts/build_pages.py` with `localStorage` persistence (`open-awl-layout`), locked `100vh` shell (`overflow: hidden` + `min-height: 0` iframe), single-row `[data-layout="compact"] .subbar` (`flex-wrap: nowrap`), and immediate + `load` iframe sync via `postMessage({ lang, theme, layout }, "*")`.
  - Added `.compact-shell` / `.compact-sidebar` (`220px` left-rail navigation) / uncapped `.compact-main` (`max-width: none; width: 100%;`) / `.kpi-grid` overview / stacked full-width `.compact-section` cards (reusing ISA-101 tokens and `100%` LAD/FBD/ST/AWL renderers) to `src/open_awl/html_dossier.py`, hiding redundant chrome in `compact` mode and deduplicating the sidebar `#compact-theme-toggle` when embedded.

## [0.6.12] - 2026-12-25

### Changed
- **OpenPLC / Beremiz-Ready PLCopen TC6 XML Export (`A5.15`):** Updated `export_plcopen_xml()` in `open_awl.plcopen` to emit a valid `<configuration name="Config0"><resource name="Res0"><task name="MainTask" priority="0" interval="T#20ms"><pouInstance name="Inst0" typeName="..."/></task></resource></configuration>` entry point, normalize STEP 7 addresses in `<globalVars>` and inline `<ST>` bodies to strict IEC 61131-3 format (`%IX`/`%QX`/`%MX`/`%IB`/`%IW`/`%ID`/`%QB`/`%QW`/`%QD`/`%MB`/`%MW`/`%MD`), filter out block-table `SYMLIST` entries (`OB`/`FB`/`FC`/`DB`/`SFC`/`SFB`/`UDT`/`VAT`), sanitize `<pou name="...">` identifiers while preserving original labels in `<documentation>`, populate `<interface>` sections (`inputVars`/`outputVars`/`inOutVars`/`localVars`/`tempVars`) from `block.interface`, and export S7-GRAPH blocks as IEC 61131-3 `CASE _step OF ... END_CASE;` ST state machines.

## [0.6.11] - 2026-12-25

### Fixed
- **MC7 AND-before-OR Opcode Decode (`A5.13`):** Corrected standalone `0xFB00` to `O`, fixed 0x68xx accumulator/control opcode mappings, and ensured AND-before-OR branches render with explicit Structured Text grouping.

## [0.6.10] - 2026-12-25

### Added
- **Wide LAD Dossier Layout (`A5.12c`):** Added semantic LAD/FBD SVG classes and responsive dossier CSS so normal LAD networks fill their cards and ultra-wide LAD networks scroll horizontally.

## [0.6.9] - 2026-12-25

### Added
- **Shared LAD Widths in HTML Dossiers (`A5.12b`):** Wired block-level LAD width calculation into HTML dossiers and excluded extreme-width networks from stretching normal block rungs.

## [0.6.8] - 2026-12-25

### Added
- **Aligned LAD Block Rails (`A5.12`):** Added block-uniform LAD SVG sizing and right power-rail alignment for short and long networks, with wrapping support for the pages utility bar and synchronized canonical design guidelines.

## [0.6.7] - 2026-12-24

### Added
- **Verbatim `s7asrcom/*.scl` Export (`A5.13.1`):** Included `.scl` entries from `project.verbatim_sources` in combined Sysmac ST and individual bundle SCL copies, HTML dossier `sysmac_program.st`, and clean PLCopen TC6 XML POU entries with sanitized names and escaped XML content.
- **Bilingual Documentation Sync & Release (`A5.13.2`):** Synced architecture and bilingual README/TODO documentation for verbatim SCL export and updated test-count references to 90 passing tests.

## [0.6.6] - 2026-12-24

### Added
- **STEP 7 DB Initial/Actual Value Decoder (`A5.12.1`):** Added recursive big-endian DB decoding in `open_awl.db_decoder` with per-section even-byte alignment, nested `STRUCT`/`ARRAY`, scalar types (`BOOL`, `BYTE`, `CHAR`, `WORD`, `INT`, `DWORD`, `DINT`, `REAL`, `TIME`, `S5TIME`, `DATE`, `TOD`, `DT`, `STRING[n]`), and parent-FB interface fallback for instance DBs.
- **Bilingual DB Value Reporting (`A5.12.2`):** Added DB initial/actual tables to HTML dossiers using `Address | Name | Type | Initial | Actual` / `Dirección | Nombre | Tipo | Inicial | Actual`, with actual-vs-initial difference highlighting, plus optional `db_values.csv` export through `open_awl.st_export`.
- **Bilingual Documentation Sync & Release (`A5.12.3`):** Synced architecture and bilingual README/TODO documentation for the DB decoder and updated test-count references to 87 passing tests.

## [0.6.5] - 2026-12-24

### Added
- **Unconditional & EN-Gated `MoveBox`, `MathBox`, `ConvertBox` & Enhanced `TimerBox` (`A5.11.1`):** Extended `open_awl.logic_ast` to parse unconditional and STEP 7 `JNB _lbl ... _lbl: NOP 0` (plus optional `SET; SAVE; CLR; _lbl: A BR; = <eno>`) EN-gated `MOVE` (`L`/`LC` + `T`), math (`+I/-I/*I//I/+D/-D/*D//D/+R/-R/*R//R/MOD`), convert (`ITD/DTR/RND/TRUNC/BTI/ITB/BTD/DTB/INVI/INVD/NEGI/NEGD/NEGR/ABS`), and enhanced S5 `TimerBox` (`reset`/`q_out`), while keeping jump/pointer STL honestly non-graphical. Updated `open_awl.logic_svg` to render all four box types with `EN`/`ENO`, `IN`/`OUT`, `IN1`/`IN2`/`OUT`, and `S`/`TV`/`R`/`Q` pins in both LAD and FBD light/dark SVGs.
- **Native IEC 61131-3 ST & PLCopen TC6 XML Export for New Boxes (`A5.11.2`):** Updated `open_awl.st_export` to emit idiomatic ST (with `IF <en> THEN ... END_IF;` and `ENO` assignments when EN-gated) for `MoveBox`, `MathBox`, `ConvertBox`, and enhanced `TimerBox` (`R`/`Q`), removing the `TODO (A5.11.2)` placeholder and flowing directly into `open_awl.plcopen` TC6 XML export.

## [0.6.4] - 2026-12-24

### Added
- **Dedicated `Sysmac Migration` & `PLCopen XML` Dossier Tabs + `sysmac_migration.zip` (`A5.9.3`):** Added top-level bilingual **`Sysmac Migration`** / **`Migración Sysmac`** (sub-tabs for `sysmac_program.st`, `variables.csv`, and `migration_checklist.md` with Copy/Download) and **`PLCopen XML`** (scrollable `plcopen.xml` preview with Copy/Download) tabs to `open_awl.html_dossier`, plus a `#dl-sysmac-zip` (`sysmac_migration.zip`) download button in `scripts/build_pages.py`.

### Changed
- **Bilingual Siemens/OMRON/PLCopen Disclaimer Footer & Iframe Dedup (`A5.9.4`):** Unified the clean-room trademark disclaimer across the GitHub Pages shell and standalone dossiers, including bilingual Siemens AG, OMRON Corporation / Sysmac Studio, and PLCopen wording, and hid the inner dossier `<footer>` when embedded in the Pages iframe.

## [0.6.3] - 2026-12-24

### Fixed
- **Dark-Mode LAD/FBD SVGs, Straight Coil Rail Alignment & Bulk Toggle Wrap (`A5.7.4`):** Converted light-theme SVG rules in `open_awl.logic_svg` to CSS custom properties with light fallbacks and added `[data-theme="dark"]` SVG overrides in `open_awl.html_dossier`; aligned the first LAD output pin directly with `cond_py` in `render_lad_svg()` so `Or`-branch rungs run straight into coils with zero downward jog; and enabled responsive wrapping and compact padding on `.bulk-view-toggle` so `All AWL` never clips on narrow viewports.

### Added
- **Bilingual Docs, Clean-Room Screenshots & Release (`A5.9.2`):** Refreshed `docs/assets/isa101_web_ui.png` and `docs/assets/isa101_dossier.png` from the clean-room `TrafficLight_Demo` showcasing the 4-way `LAD | FBD | ST | AWL` toggle, 5-way `Default | All LAD | All FBD | All ST | All AWL` bulk switcher, and `plcopen.xml` toolbar button; synced `README.md`, `README.es.md`, and `docs/ARCHITECTURE.md`; and cut `v0.6.3`.
- **PLCopen TC6 XML Exporter, CLI Flag & Pages Download (`A5.9.1`):** Added `open_awl.plcopen` (`export_plcopen_xml`) emitting valid `tc6_0201` XML with `<fileHeader>`, `<contentHeader>`, `<pous>` ST bodies (via `render_block_st`, including STL fallbacks), and `<globalVars>` S7-to-IEC type mappings; added `--plcopen <path>` to `open-awl export` and a `plcopen.xml` download button to the Pyodide Pages toolbar.
- **4-Way `LAD | FBD | ST | AWL` Switcher & Sysmac CLI Export (`A5.8.2`):** Wired pre-rendered IEC 61131-3 ST (`render_block_st` / `render_network_st`) into `open_awl.html_dossier`, upgraded per-block toggle to **`LAD | FBD | ST | AWL`** and `.bulk-view-toggle` to **`Default | All LAD | All FBD | All ST | All AWL`** (`Por defecto | Todo LAD | Todo FBD | Todo ST | Todo AWL`) with syntax highlighting and dynamic `.st` Copy/Download hooks, and added `--sysmac-dir` / `--export-sysmac` to `open-awl export`.
- **IEC 61131-3 ST Translator & Sysmac Variable CSV Exporter (`A5.8.1`):** Added `open_awl.st_export` (`render_network_st`, `render_block_st`, `export_sysmac_variables_csv`, `export_sysmac_bundle`) converting parsed graphical AST nodes (`Contact`, `EdgeContact`, `CompareBox`, `And`/`Or`/`Xor`/`Not`, `Coil`, `TimerBox` with `S5T#` → `T#`, `CounterBox`) into clean IEC 61131-3 Structured Text with honest commented STL fallbacks, plus Sysmac Studio-compatible UTF-8 variable CSV export and unit tests.

## [0.6.2] - 2026-12-24

### Added
- **Counter, Edge Contact & Comparator AST Nodes (`A5.7.1`):** Extended `open_awl.logic_ast` with frozen `CounterBox` (`CU`/`CD`, `L C#...` + `S`), `EdgeContact` (`FP`/`FN`), and `CompareBox` (`==I`, `<>I`, `>I`, `<I`, `>=I`, `<=I`, plus `D`/`R` variants) while keeping unsupported STL instructions honestly flagged as non-graphical.
- **LAD/FBD SVG Rendering for Counters, Edge Contacts & Comparators (`A5.7.2`):** Updated `render_lad_svg()` and `render_fbd_svg()` in `open_awl.logic_svg` to render `EdgeContact` (`| P |` / `| N |` in LAD, compact `P`/`N` block in FBD), `CompareBox` (row-0 inline comparator with `IN1`/`IN2` operands in LAD, `in_x_offset`-aligned comparator box in FBD), and `CounterBox` (`CU`/`CD`/`S` header, `counter` label, optional `PV` preset pin with `in_x_offset` in FBD) across light and dark themes, preserving zero wire gaps and numeric `width`/`height`/`viewBox`.
- **Dossier Bulk View Switcher & Demo Iframe Cache-Busting (`A5.7.3`):** Added the bilingual **`Default | All LAD | All FBD | All AWL`** `.bulk-view-toggle` segmented control to `open_awl.html_dossier` (with per-block overrides and honest STL fallback), appended `?v=<hash>` cache-busting query strings to instant demo URLs and `<iframe id="viewer">` in `scripts/build_pages.py`, recaptured clean-room `docs/assets/isa101_web_ui.png` and `docs/assets/isa101_dossier.png` screenshots, and synced bilingual docs.

## [0.6.1] - 2026-12-24

### Fixed
- **FBD SVG Wire Continuity & Alignment (`A5.5`):** Closed the leaf-contact stub gap and `TimerBox` `TV`-label offset gap (`_FbdTree.in_x_offset`) in `open_awl.logic_svg`, vertically aligned single-output rungs to eliminate unnecessary Z-jogs, and centered the timer `S` pin label.

## [0.6.0] - 2026-12-24

### Added
- **Shared AWL-to-Logic-AST Parser (`A5.1`):** Added `open_awl.logic_ast` (`parse_awl_networks`) converting STEP 7 bit logic (`A`, `AN`, `O`, `ON`, `X`, `XN`, `NOT`, bare `O`, nested parens), multi-rung chained coils (`=`, `S`, `R`), and S5 timers (`L S5T#...` + `SD`/`SE`/`SF`/`SS`/`SP`) into structured AST nodes while flagging STL-only instructions honestly.
- **Dual IEC LAD & FBD SVG Renderers (`A5.2`):** Added `open_awl.logic_svg` (`render_lad_svg`, `render_fbd_svg`, `render_block_logic_svgs`) emitting standalone light/dark IEC 61131-3 SVGs with explicit numeric dimensions, dynamic operand margins, and multi-rung banding.
- **Toggleable `LAD | FBD | AWL` Viewer in HTML Dossier (`A5.3`):** Attached `logicNetworks` / `hasGraphicalLogic` / `defaultView` to non-`DB`/non-`S7-GRAPH` blocks in `open_awl.html_dossier`, added a bilingual segmented **`LAD | FBD | AWL`** toggle with per-network **Copy SVG** / **Download SVG** controls and honest `STL-only` fallbacks, and synced bilingual docs. Verified across 23 real STEP 7 V5.x projects (88/88 LAD networks parsed cleanly with 0 SVG errors and 0 unknown MC7 opcodes).

### Fixed
- **Standalone S7-GRAPH SVG Dimensions (`A4.5.1`):** Emitted explicit numeric `width` and `height` attributes alongside `style="max-width:100%;height:auto;..."` on both per-block and combined (`graph_all.svg`) S7-GRAPH SVGs in `open_awl.graph`.

## [0.5.2] - 2026-12-24

### Added
- **Architecture, Contributing, Security & Issue Templates (`A4.5`):**
  - Added `docs/ARCHITECTURE.md`, `CONTRIBUTING.md`, `SECURITY.md`, `.github/ISSUE_TEMPLATE/bug_report.md`, and `.github/ISSUE_TEMPLATE/feature_request.md`, and linked them from `README.md` and `README.es.md`.

### Changed
- **Bilingual README & Badge Sync (`A4.4.1`):**
  - Fixed the CI workflow badge URL in `README.md` and `README.es.md`, added sibling badges (`Pages`, `License: MIT`, `Python >=3.11`, `Dependencies: Zero`, `Live Web App`), and updated Supported Inputs & Outputs (`tags_tia.xml`, `dossier.html`), Features (`v0.5.1` pipeline), and Current Limitations.

## [0.5.1] - 2026-12-24

### Changed
- **Dossier Header, Inline KPI Pills, Underline Tabs & Pages Toolbar Parity (`A4.3.3`)**:
  - Replaced the 6-card KPI grid in `html_dossier.py` with `open-zap`'s single-row header (`open-awl ISA-101 Dossier · STEP 7 V5.x`, inline `.kpi` pills including color-coded `sev-error`/`sev-warn`/`sev-info` lint badges, and `#global-search`) and crisp bottom-border underline `.tab` strip with live `(count)` labels.
  - Aligned `scripts/build_pages.py` with `open-zap`: added the initial/live status line (`Showing instant demo: Traffic Light` / `Mostrando demo instantánea: Semáforo`), unified the four download buttons as neutral outline `.btn` controls (`dossier.html`, `graph_all.svg`, `lint.sarif`, `export.zip`), and standardized the WebAssembly privacy badge wording.

### Added
- **S7-GRAPH Prologue & Immediate Opcodes (`A4.3.7`)**: Decoded 2-byte `0x28xx` (`L <u8>`), 4-byte `0x3007` (`L W#16#<hex>`), and 6-byte `0xFE03` (`LAR1 P#...`) MC7 opcodes in `open_awl.mc7`.
- **6-Byte IEC TIME Load & 32-Bit DINT Comparisons (`A4.3.5`)**: Decoded `0x3809` (`L T#<ms>ms`) and `0x3920`–`0x39C0` (`>D`, `<D`, `<>D`, `==D`, `>=D`, `<=D`) in `open_awl.mc7`.
- **Instance-DB Load/Transfer Opcodes (`A4.3.4`)**: Decoded 4-byte `L`/`T` `DIB`/`DIW`/`DID` MC7 opcodes (`0x7E51`–`0x7E53`, `0x7E55`–`0x7E57`) in `open_awl.mc7`.
- **Unified ISA-101 GUI, Combined `graph_all.svg` & 2-File Semantic Diff (`A4.3`)**:
  - Unified `html_dossier.py`, `web_ui.py`, and `scripts/build_pages.py` on the ISA-101 Light/Dark token palette (`#ECEEF2` / `#1C2026`), standardized `EN / ES` toggle, and compact `#global-search` header filter.
  - Added top-level bilingual **S7-GRAPH SFC / Secuencias S7-GRAPH** tab in `html_dossier.py` (auto-selected when all executable blocks are S7-GRAPH) with Copy/Download SVG and open-by-default Steps & Transitions tables.
  - Added `render_graph_sheet_svg()` in `open_awl.graph` and `graph/graph_all.svg` emission in `export_project()`.
  - Added `POST /api/diff`, `GET /api/download/{dossier.html,lint.sarif,graph_all.svg}`, and collapsible **Semantic Diff (2 Files)** panels + `Download HTML` / `GRAPH SVG` / `SARIF` / `Export ZIP` toolbars in both `web_ui.py` and the GitHub Pages Pyodide shell.

### Fixed
- **Pages Pyodide Cache-Busting (`A4.3.6`)**: Added an 8-char SHA-256 `?v=<hash>` query parameter and `{ cache: "no-store" }` to `fetch("open_awl.zip")` in `scripts/build_pages.py` so GitHub Pages always loads the latest `open_awl` bundle.
- **Clean S7-GRAPH SFC Summaries & Block Header Pills (`A4.3.2`)**:
  - Stripped internal S7-GRAPH `DIX` scratch-bit / step-guard boilerplate (`(?:=|A|AN|O|ON|S|R)\s+DIX\s+\d+\.\d+` for transitions, `(?:A|AN)\s+DIX\s+\d+\.\d+` for steps, plus `NOP`/`SAVE`/`BE`) from `condition_summary` and `actions_summary` in `open_awl.graph` while keeping raw `condition_awl` and `actions_awl` intact.
  - Updated `html_dossier.py` Block Explorer header pills to show `S7-GRAPH · <steps>S · <transitions>T · <chains> chains/cadenas` for S7-GRAPH blocks and `RUNTIME · Siemens Library/Biblioteca Siemens` for system runtime blocks.
- **S7-GRAPH System Runtime Block Classification & Pages Upload Filename (`A4.3.1`)**:
  - Classified Siemens S7-GRAPH runtime library blocks (`FC 72` / `FC 73`, `SFMULTI` / `SF72` / `SF73` with `S7GRAPH` / `GRAPH7` family) as `is_system_runtime = True`, `language = "RUNTIME"`, `is_s7_graph = False`, and flag `"SYSTEM-RUNTIME"` in `open_awl.project`, keeping them excluded from `user_code_coverage_pct` and the `Flagged S7-GRAPH` KPI.
  - Added a neutral `RUNTIME` badge, bilingual informational banner, and collapsed `<details>` toggle for raw MC7 disassembly in `html_dossier.py`.
  - Preserved the real uploaded `.zip` filename (`Path(UPLOADED_FILENAME).stem`) in `scripts/build_pages.py` for both single-project inspection and 2-file Semantic Diff.
- **Default `BLKLANG = 0` Mapping (`A4.2.1`)**: Mapped `BLKLANG = 0` (`"00000"`) to `STL` so blocks with an unset/default language code display `STL` instead of raw `"00000"` badges.

## [0.5.0] - 2026-12-23

### Added
- **Clean-Room S7-GRAPH SFC Reconstructor (`A4.1`)**:
  - New `open_awl.graph` (`parse_s7_graph`, `S7GraphSequence`, `GraphStep`, `GraphTransition`, `GraphChain`) reconstructing steps, transitions, chains, alternative branches (`ATAB`), loop-backs (`LSTT`), names/comments (`SUBBLKTYP=00018`), and AWL transition conditions + step actions from `0x7009` (`JL`) jump tables.
  - Added `0x7009` (`JL`) opcode decoding in `open_awl.mc7`.
  - Added `open-awl graph <path> [--block FB1] [--format md|json|svg] [-o <out>]`, `graph/<block>.md` + `graph/<block>.svg` export artifacts, compact `s7_graph` counts in `migration_report.json`, and embedded zero-CDN ISA-101 SVG SFC viewer inside `html_dossier.py`.
- **S7-GRAPH Cross-Reference, Pages Demo & Screenshot (`A4.2`)**:
  - Updated `open_awl.xref.build_xref()` to index decoded S7-GRAPH transition conditions and step actions (skipping `DIX 394.0` / `G7S` internals).
  - Added synthetic 2-chain `s7graph_sequencer_demo.html` to `scripts/build_pages.py` and `docs/assets/isa101_s7graph_sfc.png` to `README.md` / `README.es.md`.

## [0.4.0] - 2026-12-23

### Added
- **Semantic Project Diff (`A3.2`)**:
  - New `open_awl.diff` (`diff_projects`, `format_diff_markdown`) comparing `SYMLIST` symbols, compiled `OB`/`FB`/`FC`/`DB` blocks (interface, instance-DB parent, and normalized AWL unified diffs), and verbatim `.scl`/`.awl` sources.
  - Added `open-awl diff <old_path> <new_path> [--format md|json] [-o <out>]`.
- **Static PLC Linter & SARIF 2.1.0 (`A3.2`)**:
  - New `open_awl.linter` (`LINT_RULES`, `lint_project`, `summarize_lint`, `format_lint_markdown`, `format_lint_sarif`) implementing rules `OA001`–`OA006` (duplicate coil writes, set/reset imbalance, reused FB instance DB, unresolved MC7 opcode in user blocks, SCL `CASE` missing `ELSE`, and unbounded SCL loops).
  - Added `open-awl lint <path> [--format md|json|sarif] [-o <out>] [--fail-on-error]`, compact `lint` summary in `migration_report.json`, and bilingual **Lint / Diagnóstico** tab in `render_html_dossier()`.
- **Unified Tag Cross-Reference (`A3.1`)**:
  - New `open_awl.xref.build_xref()` scanning decoded `.awl` instructions and verbatim `.scl` sources (comment/string-safe) into `READ` / `WRITE` / `CALL` references with multi-write/duplicate-coil detection.
  - Added `open-awl xref <path> [--format md|json] [-o <out>]` CLI command and compact `xref` summary counts in `migration_report.json`.
  - Embedded bilingual **Cross-Reference / Referencias Cruzadas** tab inside `render_html_dossier()` with tag/access filtering, multi-write badges, and clickable jump links to the Block Explorer.
- **Localhost Browser Inspector (`open-awl ui`)**:
  - Added zero-dependency `open_awl.web_ui` (`http.server`) supporting `.zip` uploads, local `.s7p` path inspection, live iframe `EN | ES` + Light/Dark sync, and one-click export bundle (`.zip`) download.
- **Documentation & Visuals (`A3.3`)**:
  - Added clean-room `1440×900` ISA-101 screenshots (`docs/assets/isa101_web_ui.png`, `docs/assets/isa101_dossier.png`) to `README.md` and `README.es.md`.

## [0.3.0] - 2026-12-23

### Added
- **Bilingual EN/ES ISA-101 HTML Dossier (`A3.0`)**:
  - New `open_awl.html_dossier.render_html_dossier()` generating a single self-contained HTML dossier (zero external CDN assets) with ISA-101 light/dark toggle, `EN | ES` toggle, embedded iframe `postMessage` sync (`open-awl-ready`), KPI summary bar, searchable `SYMLIST` with CSV/TIA XML download, block explorer, STL/SCL syntax highlighting, and per-block Copy/Download.
  - Added `open-awl dossier <path> -o <out.html> [--lang en|es]` CLI command and optional `--html` flag on `open-awl export`.
- **100% Client-Side GitHub Pages Pyodide Inspector**:
  - Added `scripts/build_pages.py` generating `_site/index.html`, `_site/open_awl.zip`, and synthetic clean-room demo dossiers (`demos/traffic_light_demo.html`, `demos/conveyor_fb_demo.html`).
  - Added `.github/workflows/pages.yml` deploying `_site/` to GitHub Pages on pushes to `main`.

## [0.2.0] - 2026-12-23

### Added
- **Block interfaces & `DATA_BLOCK` emission (`A2.0`)**:
  - New `open_awl.interface` module parsing STEP 7 V5.x `VAR_INPUT` / `VAR_OUTPUT` / `VAR_IN_OUT` / `VAR` / `VAR_TEMP` / `STRUCT` declarations from `SUBBLKTYP` `00003` (`OB`), `00004` (`FB`), `00005` (`FC`), and `00006` (`DB`).
  - Instance `DB` parent `FB` detection from `SUBBLKTYP=00010` `SSBPART` headers (`0x0A <parent_fb>`), emitting TIA-importable instance and shared `DATA_BLOCK` `.awl` sources.
- **`NETWORK` boundaries & comments**:
  - Parses `ADDINFO` network byte lengths and `SUBBLKTYP` `00017`–`00020` comment/title rows to split disassembled MC7 into separate `NETWORK` sections with `TITLE = ...`.
- **TIA Portal PLC Tag Table XML export**:
  - Added `SymbolTable.export_tia_xml()` emitting `tags_tia.xml` (`SW.Tags.PlcTagTable` / `SW.Tags.PlcTag`) alongside `symbols.csv`.
  - Added `interfaces_extracted`, `instance_db_count`, `shared_db_count`, and `tia_tag_table_xml` fields to `migration_report.json`.

## [0.1.1] - 2026-12-23

### Added
- **Expanded MC7 opcode coverage (`A1.2`)**:
  - Added FB/instance-DB call & address-register ops (`TAR2`, `OPN DI`, `LAR1 AR2`, `UC FB`, `LAR2 LD`, `TAR2 LD`, `= DIX`, `A DIX`).
  - Added `CALL FC` (`0x3D`) + `JU` (`0x700B`) parameter-descriptor block skipping so `CALL` pointer tables are consumed cleanly without mis-stepping.
  - Added real math, conversion, and comparison ops (`*I`, `ITD`, `DTR`, `RND`, `SQRT`, `LN`, `ABS`, `ATAN`, `NEGR`, `>=R`, `==R`, `<=R`, `CLR`), `L MB`, `L MW` / `T MW` (`0x12`/`0x13`), extended `A I` (`0x0010..0x0017`), `JC` (`0xFFF8`), `CU C` / `CD C`, `SP T`, and `O` / `ON` I/Q bit ops (`0xC8..0xCF`, `0xE8..0xEF`), achieving 100.0% user-code decode coverage across all 22 sample projects.

## [0.1.0] - 2026-12-23

### Added
- **Clean-room package & CLI (`A0.0`)**:
  - Pure-Python dBase IV `.DBF` parser and 512-byte `.DBT` memo reader (`open_awl.dbf`) with CP1252/Latin-1 decoding and deleted-record (`*`) skipping.
  - Symbol table parser (`open_awl.symbols`) for `SYMLIST.DBF` with German/IEC address normalization (`E`/`A`/`Z` → `I`/`Q`/`C`) and CSV tag-table export (`symbols.csv`).
  - Clean-room MC7 bytecode disassembler (`open_awl.mc7`) with bit logic, timers/counters, load/transfer, math/comparisons, control flow/calls, symbolic operand substitution, coverage tracking, and `// UNKNOWN_MC7: <hex>` fallback.
  - Project loader (`open_awl.project`) supporting extracted `.s7p` directories and `.zip` archives, `ombstx/offline/.../SUBBLK.DBF`/`.DBT`, and `s7asrcom/` verbatim `.SCL`/`.AWL` sources.
  - TIA-Portal-importable `.awl` emitter (`open_awl.emitter`) generating `awl/*.awl`, `sources/*`, `symbols.csv`, `migration_report.json`, and `README_EXPORT.md`.
  - `open-awl` CLI (`open_awl.cli`) with `inspect`, `export`, and `batch` subcommands.
  - Synthetic unit test suite (`tests/`) and GitHub Actions CI workflow (`.github/workflows/ci.yml`) for Python 3.11 and 3.12.
- **STEP 7 V5.x schema & MC7 hardening (`A1.0`)**:
  - `BLKLANG` field and numeric language-code mapping (`1`=STL, `2`=LAD, `3`=FBD, `4`=SCL, `5`=DB, `6`=S7-GRAPH) for accurate `S7-GRAPH` flagging.
  - `BLOCKNAME`, `BLOCKFNAME`, and `USERNAME` metadata fallbacks in `SUBBLK.DBF`.
  - Strict `MC5LEN` slicing of `.DBT` memo payloads to exclude trailing block padding.
- **Verified MC7 bit-logic, jump & user-code coverage (`A1.1`)**:
  - Replaced placeholder bit-logic opcodes with verified real STEP 7 V5.x MC7 encodings for `M`/`I`/`Q`/`L`/`DIX` bit operations (`A`, `AN`, `O`, `ON`, `=`, `S`, `R`), timer ops (`SD T`, `SE T`, `A T`), `T MB`/`T MW`, `NOT` (`FB00`), and 4-byte extended/local bit instructions (`0x416x`, `0x006x`/`0x00Ex`, `0x795x`/`0x79Dx`, `0xFB80..0xFB9F`).
  - Added `total_coverage_pct` and `user_code_coverage_pct` (excluding flagged `S7-GRAPH` and standard `S7-GRAPH` runtime blocks such as `FC 72`) to `migration_report.json`, `README_EXPORT.md`, and `batch_summary.json`.
  - Added bilingual documentation ([README.md](README.md) & [README.es.md](README.es.md)).

[0.1.0]: https://github.com/open-awl/open-awl/releases/tag/v0.1.0
