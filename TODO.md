# TODO

## Wave 1 — `open-awl` `v0.6.2` (`A5.7.1 -> A5.7.2 -> A5.7.3`)
- [x] **A5.7.1** — Extend `src/open_awl/logic_ast.py` with AST nodes for `CounterBox` (`CU`/`CD` + `R`/`S`/`L C#...`), `EdgeContact` (`FP`/`FN`), and `CompareBox` (`==I`, `<>I`, `>I`, `<I`, `>=I`, `<=I`, and `D`/`R` variants) while keeping unsupported STL instructions honest (`is_graphical=False`), plus unit tests in `tests/test_logic_ast.py`.
- [x] **A5.7.2** — Render `CounterBox`, `EdgeContact` (`P`/`N`), and `CompareBox` cleanly in both `render_lad_svg()` and `render_fbd_svg()` in `src/open_awl/logic_svg.py` (preserving zero wire gaps, straight 1-to-1 alignment, numeric `width`/`height`, and light/dark themes), plus unit tests in `tests/test_logic_svg.py`.
- [x] **A5.7.3** — Mirror the dossier-level `Default | All LAD | All FBD | All AWL` toolbar switcher in `src/open_awl/html_dossier.py`, sync bilingual docs (`README.md`, `README.es.md`, `docs/ARCHITECTURE.md`, `CHANGELOG.md`), verify `pytest` and `build_pages.py`, and cut annotated tag `v0.6.2`.

## Wave 2 — IEC 61131-3 ST & Sysmac Migration (`A5.8.1 -> A5.8.2 -> A5.9.1 -> A5.9.2`)
- [x] **A5.8.1** — Add `src/open_awl/st_export.py` (`render_network_st`, `render_block_st`, `export_sysmac_variables_csv`, `export_sysmac_bundle`) converting graphical AST nodes into IEC 61131-3 ST with honest commented STL fallbacks and Sysmac variable CSV export, plus unit tests in `tests/test_st_export.py`.
- [x] **A5.8.2** — Wire the `ST` view tab and download hooks into `src/open_awl/html_dossier.py` and `scripts/build_pages.py`.
- [x] **A5.9.1** — Add CLI `open-awl st` / Sysmac bundle export subcommand and tests.
- [x] **A5.9.2** — Bilingual docs sync, screenshots, and release cut.
- [x] **A5.9.3** — Add dedicated `Sysmac Migration` and `PLCopen XML` top-level dossier tabs (with `sysmac_program.st`, `variables.csv`, `migration_checklist.md`, and `plcopen.xml` Copy/Download) plus `sysmac_migration.zip` Pages download button.

## Wave 3 — Move/Math/Convert/Timer Boxes & `v0.6.5` (`A5.11.1 -> A5.11.2`)
- [x] **A5.11.1** — Parse and render unconditional and EN-gated (`JNB _lbl ... _lbl: NOP 0`) `MoveBox`, `MathBox`, `ConvertBox`, and enhanced `TimerBox` (`R`/`Q` pins) in `logic_ast.py` and `logic_svg.py` (LAD & FBD).
- [x] **A5.11.2** — Complete native IEC 61131-3 ST and PLCopen TC6 XML export for `MoveBox`, `MathBox`, `ConvertBox`, and enhanced `TimerBox`, sync bilingual docs, and cut annotated tag `v0.6.5`.

## Wave 4 — STEP 7 DB Decoder & `v0.6.6` (`A5.12.1 -> A5.12.2 -> A5.12.3`)
- [x] **A5.12.1** — Add recursive STEP 7 big-endian DB initial/actual value decoding in `db_decoder.py`, including per-section even-byte alignment, nested `STRUCT`/`ARRAY`, supported scalar types, and parent-FB interface fallback.
- [x] **A5.12.2** — Add the bilingual DB value table to HTML dossiers with actual-vs-initial difference highlighting and optional `db_values.csv` export.
- [x] **A5.12.3** — Sync bilingual documentation, changelog, test-count references (`87`), and cut annotated tag `v0.6.6`.

## Wave 5 — Verbatim SCL Export & `v0.6.7` (`A5.13.1 -> A5.13.2`)
- [x] **A5.13.1** — Include verbatim `s7asrcom/*.scl` sources in Sysmac combined ST and bundle SCL copies, HTML dossier `sysmac_program.st`, and sanitized PLCopen TC6 XML POU bodies.
- [x] **A5.13.2** — Sync bilingual documentation, changelog, test-count references (`90`), and cut annotated tag `v0.6.7`.

## Wave 6 — LAD Layout & MC7 Opcode Corrections (`v0.6.8`–`v0.6.11`)
- [x] **A5.12 (`v0.6.8`)** — Mirrored `docs/design_guidelines.md` and fixed `1280×800` Row 2 toolbar overflow.
- [x] **A5.12b (`v0.6.9`)** — Added shared `compute_block_lad_width(..., outlier_cap=1400)` right-rail alignment across `logic_svg.py` and `html_dossier.py`.
- [x] **A5.12c (`v0.6.10`)** — Added edge-to-edge `100%` LAD card fill on `1920px+` monitors (`lad-svg`) and readable horizontal scroll for `> 1600px` outlier networks (`wide-svg`).
- [x] **A5.13 (`v0.6.11`)** — Corrected MC7 `_FIXED_2BYTE` opcodes (`0xFB00 -> O`, `0x681C -> CLR`, `0x682C -> SAVE`, `0x682D -> NOT`, `0x682E -> PUSH`) and AND-before-OR ST grouping (`94 passed`).
- [x] **A5.15 (`v0.6.12`)** — Made `export_plcopen_xml()` cleanly importable into OpenPLC Editor / Beremiz (`Config0`/`Res0`/`MainTask`/`pouInstance`, IEC 61131-3 address & identifier sanitization, block-table filtering, `<interface>` population, S7-GRAPH `CASE _step OF` ST export, `95 passed`).
- [x] **A5.16 (`v0.6.13`)** — Added canonical ISA-101 `Classic | Compact` sidebar layout mode (`open-awl-layout` persistence, locked `100vh` single-row Pages bar, `220px` left rail, uncapped `.compact-main`, `.kpi-grid`, stacked full-width block/table cards, `96 passed`).
- [x] **A5.16b (`v0.6.14`)** — Fixed `[data-layout="compact"] body > main` selector, improved dark-mode `.privacy-pill` contrast, and hid redundant `.subbar-status` bar in both modes (`96 passed`).
- [x] **A5.17 (`v0.6.15`)** — Aligned segmented `Classic | Compact` & `EN | ES` toggles (`#2563EB`/`#FFFFFF`), `.privacy-pill`/`.demo-btn`/`.export-btn` pills, `footer` overflow clipping, ISA-101.01 desktop typography scale, and uniform `26px` Light/Dark KPI severity indicators with `open-zap` `v0.6.14` (`96 passed`).
- [x] **A5.18 (`v0.6.16`)** — Aligned `260px` Block Explorer (`BLOCK EXPLORER` uppercase header, `3px solid #2563EB`, Dark active `#E2E6EC`), tightened `header.topbar` padding to `8px 18px`, and unified Dark SVG `--svg-hdr-bg: #252B33` / `--svg-bg: #2D3540`.
- [x] **A5.18b (`v0.6.17`)** — Locked Classic Block Explorer to `260px minmax(0, 1fr)`, `6px` card radius, `8px 12px` header, `7px 10px` rows with `border-bottom: 1px solid var(--border)` dividers (`.block-item:last-child { border-bottom: 0; }`).
- [x] **A5.19 (`v0.6.18`)** — Removed unselected `.block-item` dividers, locked hover (`#F7F8FA` / `#333C48`), active + active-hover, and scoped ISA-101 neutral-slate `.block-item .badge` styles (`11px`, `600`, `#CBD5E1` dark).
- [x] **A5.19b (`v0.6.19`)** — Aligned `main` workspace outer padding from `14px 18px` to `12px` to match `open-zap` and `open-smc2`.
- [x] **A5.20 (`v0.6.20`)** — Aligned Classic Tab Bar and Bulk View Toggle to ISA-101.01 spec.
- [x] **A5.21 (`v0.6.21`)** — Aligned `pre.code` well (`12px 14px`), syntax token palette (`.hl-cmt` `#6B7280`/`#8B949E`, `.hl-num` `#9A3412`/`#FDBA74`), and `.code-head .btn` `Copy`/`Download` buttons (`12px`, `5px 10px`).
- [x] **A5.22 (`v0.6.22`)** — Locked Viewer Pane Header Bar (`.code-head` `44px`, `8px 14px`, `14px` `700` title, `11px` `600` metadata pill, `4px 9px` `.seg-btn`, Light/Dark `#2563EB` Download button).
- [x] **A5.23 (`v0.6.23`)** — ISA-101.01 Graphical Visualizer parity (`logic_svg.py`, `graph.py`, `MIN_LAD_WIDTH=960`, `<g class="svg-hdr">` inline crop, single `Copy PNG`, individual `svg/lad/*.svg` & `svg/fbd/*.svg` export in `emitter.py`).
- [x] **A5.24 (`v0.6.24`)** — Tightened SVG viewport cropping (`height` attr + `data-orig-viewbox`/`data-orig-height` restore in `copySvgAsPng`), `#logic-view-panel` (`10px 12px`, `gap: 10px`), `.logic-card-head` (`6px 12px`), and `graph.py` SFC loop-back/alt-branch label clearance.
- [x] **A5.25 (`v0.6.25`)** — Standardized `Copy PNG` (`12px`/`600`/`5px 10px`), `.logic-card-head` (`13px`), removed `.graph-svg-wrap svg` `max-height: 460px`, and unified `graph.py` SFC font scale (`11.5px`/`10.5px`).
- [x] **A5.26 (`v0.6.26`)** — IEC 61131-3 strictness: sharp `rx="0"` LAD/FBD boxes and SFC steps, downward links without arrowheads, solid upward loop-back arrows, and attached Table 42 `[ Qualifier | Action ]` SFC blocks (`col_w = 560`).
- [x] **Milestone `v0.7.0`** — Aligned with `open-zap` and `open-smc2` at `v0.7.0` (ISA-101.01 + IEC 61131-3 parity milestone; strict SemVer 2.0.0 adopted).
- [x] **Milestone `v0.8.0`** — Standardized Data Tables to ISA-101.01 Section 3e (flush cards, `8px 12px` toolbar, `11px` UPPERCASE `<th>`, `7px 10px` cells, monospace `Symbol`, `4px` Lint pills, `min-width: 260px` search, Bulk View Toggle hidden on non-logic tabs); synced `docs/design_guidelines.md`.
- [x] **Patch `v0.8.1`** — Fixed Dark-mode inline table Severity/Class badge contrast (ISA-101 Priority 1/2/3 + neutral); synced `docs/design_guidelines.md` (Sections 3e/3f).
- [x] **Milestone `v0.9.0`** — Implemented Section 3g Hardware & Device Inventory (`hardware.py` MLFB extraction from `hOmSave7`/SDBs, **Hardware** tab, `hardware.csv` export, EN/ES empty state, unit tests); synced `docs/design_guidelines.md`.
- [x] **Patch `v0.9.1`** — Pre-1.0 stabilization pass: 0 ruff errors, `__main__.py` + `-V`/`--version` CLI parity + test, `Development Status :: 4 - Beta`, refreshed `README.md`.
- [x] **Patch `v0.9.2`** — Fixed real-archive hardware extraction (`hOmSave7/*.s7h`, `sdb/*.pg`, skip `.umf`/`s7hmetadata.umf`, filter `"xx"` wildcard MLFB masks) with unit tests.
- [x] **Patch `v0.9.3`** — Fixed doubled `Hardware (N) (0)` tab count label in `html_dossier.py` (`renderTabCounts` + `applyLanguage`) with regression test.
- [x] **Milestone `v0.10.0`** — Replaced Pages demo/export button strips with unified ISA-101 `#demo-select` & `#export-select` dropdowns (`.shell-select`) and synced `docs/design_guidelines.md`.
- [x] **Milestone `v0.11.0`** — Expanded built-in instant demo library from 3 to 5 clean-room MIT synthetic demos (`S7-300 Station (HW + Lint)` and `Analog Tank (FBD / Math)`) with full EN/ES labels and test coverage.
- [x] **Patch `v0.11.1`** — Added `flex-shrink: 0;` to `.logic-card` in `html_dossier.py` to prevent vertical clipping of multi-network LAD/FBD cards (`AnalogTankFBD_Demo` `FC 30`), with regression test.
- [x] **Patch `v0.11.2`** — Dynamic S7-GRAPH parallel-branch column spacing (`graph.py`) and standalone LAD/FBD SVG header title clearance/ellipsizing (`logic_svg.py`), with regression tests.
- [x] **Patch `v0.11.3`** — Reserved loop-back rail and transition label gutter in S7-GRAPH `col_w` (`graph.py`) so loop-back labels clear neighboring parallel branches, with regression test.
- [x] **A5.20 (`v0.6.20`)** — Locked Classic Tab Bar (`.tabs` / `.tab` / `.tab.active`) and `.bulk-view-toggle .seg-btn` to the canonical ISA-101.01 spec matching `open-zap` `v0.6.20` and `open-smc2` `v0.5.10`.
