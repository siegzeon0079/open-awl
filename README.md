English | [Español](README.es.md)

# open-awl

> **Early Development (0.x):** This project is in early development; features and interfaces may change.

[![CI](https://github.com/siegzeon0079/open-awl/actions/workflows/ci.yml/badge.svg)](https://github.com/siegzeon0079/open-awl/actions/workflows/ci.yml)
[![Pages](https://github.com/siegzeon0079/open-awl/actions/workflows/pages.yml/badge.svg)](https://github.com/siegzeon0079/open-awl/actions/workflows/pages.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python >=3.11](https://img.shields.io/badge/Python-%3E%3D3.11-blue.svg)](pyproject.toml)
[![Dependencies: Zero](https://img.shields.io/badge/Dependencies-Zero-brightgreen.svg)](pyproject.toml)
[![Live Web App](https://img.shields.io/badge/Live_Web_App-GitHub_Pages-2ea44f.svg)](https://siegzeon0079.github.io/open-awl/)

Clean-room, zero-dependency Python 3.11+ tool for inspecting and rescuing offline Classic STEP 7 (`.s7p`) projects into TIA-Portal-importable `.awl` (STL), verbatim `.scl`, CSV/XML tag tables, and interactive bilingual HTML dossiers.

**Live Browser Inspector (100% client-side, Pyodide WASM):** https://siegzeon0079.github.io/open-awl/

> **Non-Affiliation Notice:** `open-awl` is an independent clean-room open-source project and is not affiliated with or endorsed by Siemens AG, OMRON Corporation, or PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio, and PLCopen are trademarks of their respective owners.

![open-awl Client-Side Browser Inspector (Pyodide WASM)](docs/assets/isa101_web_ui.png)
*Client-side Pyodide WASM inspector shell (`open-awl ui` / GitHub Pages) running synthetic clean-room STEP 7 demos.*

![open-awl ISA-101 Bilingual HTML Dossier](docs/assets/isa101_dossier.png)
*Self-contained ISA-101 HTML dossier with global search, top-level S7-GRAPH SFC tab, Block Explorer, Symbol Table (`SYMLIST`), Tag Cross-Reference, and Static Lint tabs.*

![open-awl Clean-Room S7-GRAPH SFC Viewer](docs/assets/isa101_s7graph_sfc.png)
*Clean-room S7-GRAPH Sequential Function Chart (SFC) reconstructed directly from STEP 7 V5.x `SUBBLK.DBF` topology, names, and `JL` jump tables.*

## Supported Inputs & Outputs

- **Inputs:**
  - Extracted `.s7p` project directories
  - `.zip` archives containing a `.s7p` project
- **Outputs:**
  - `awl/*.awl` — TIA-Portal-importable External Source files (`ORGANIZATION_BLOCK`, `FUNCTION`, `FUNCTION_BLOCK`, `DATA_BLOCK`) with symbolic operand substitution
  - `sources/*` — verbatim `.SCL` / `.AWL` source files recovered from `s7asrcom/`
  - `symbols.csv` — normalized IEC tag table exported from `SYMLIST.DBF`
  - `tags_tia.xml` — SimaticML PLC Tag Table importable into TIA Portal
  - `plcopen.xml` — PLCopen TC6 XML (`tc6_0201`) project export with IEC 61131-3 ST bodies and `<globalVars>` (via `--plcopen` or Pages toolbar download)
  - `variables.csv` & `st/*.st` — Sysmac Studio-compatible UTF-8 variable CSV and IEC 61131-3 Structured Text files (via `--sysmac-dir`)
  - `graph/*.svg`, `graph/*.md`, `graph/graph_all.svg` — per-block and combined clean-room S7-GRAPH SFC diagrams
  - `dossier.html` — standalone bilingual (`EN / ES`) ISA-101 HTML dossier (when `--html` or `open-awl dossier` is used)
  - `migration_report.json` & `README_EXPORT.md` — per-block decode coverage and flagged-block summary

## Features

- **Zero runtime dependencies** — uses only the Python 3.11+ standard library.
- **dBase IV & Memo reader (`open_awl.dbf`)** — pure-Python `.DBF` parser and `.DBT` 512-byte memo block reader with graceful CP1252/Latin-1 decoding and automatic skipping of deleted records (`*`).
- **Symbol Table (`open_awl.symbols`)** — parses `SYMLIST.DBF` into canonical IEC addresses (`I 0.0`, `Q 0.0`, `M 0.0`, `T 0`, `C 0`, `FC 1`, `FB 1`, `DB 1`, etc.) with CSV export.
- **Clean-room MC7 disassembler (`open_awl.mc7`)** — decodes core bit logic, timers/counters, load/transfer, local temps/parameters, integer/real math and comparisons, control flow, and calls, with safe `// UNKNOWN_MC7: <hex>` fallback and per-block coverage tracking.
- **Project loader (`open_awl.project`)** — discovers `SYMLIST.DBF`, `SUBBLK.DBF`/`.DBT` under `ombstx/offline/`, and verbatim `.SCL`/`.AWL` sources under `s7asrcom/`, slices bytecode to `MC5LEN`, and flags `S7-GRAPH` blocks for clean-room SFC reconstruction.
- **Clean-room S7-GRAPH SFC Reconstructor (`open_awl.graph`)** — reconstructs Sequential Function Charts (steps, transitions, branches, loops, names/comments, and decoded `JL` transition conditions + step actions) with stripped `DIX` boilerplate summaries, combined `graph/graph_all.svg`, and `RUNTIME` classification for Siemens library blocks (`FC 72` / `FC 73` `SFMULTI`).
- **Unified Tag Cross-Reference (`open_awl.xref`)** — correlates `.awl`, verbatim `.scl`, and S7-GRAPH tag reads/writes into a unified cross-reference table (Markdown or JSON).
- **Semantic Diff & Static PLC Linter (`open_awl.diff`, `open_awl.linter`)** — computes block-level semantic diffs between two projects and runs six static analysis rules (`OA001`–`OA006`) with Markdown, JSON, and SARIF 2.1.0 export.
- **STEP 7 DB Initial/Actual Value Decoder (`open_awl.db_decoder`)** — recursively decodes big-endian DB layouts with per-section even-byte alignment, nested `STRUCT`/`ARRAY`, scalar types (`BOOL`, `BYTE`, `CHAR`, `WORD`, `INT`, `DWORD`, `DINT`, `REAL`, `TIME`, `S5TIME`, `DATE`, `TOD`, `DT`, `STRING[n]`), and parent-FB interface fallback for instance DBs.
- **Verbatim SCL Source Export (`open_awl.st_export`, `open_awl.plcopen`)** — includes verbatim `s7asrcom/*.scl` sources in combined Sysmac ST, individual bundle SCL copies, HTML dossier `sysmac_program.st`, and PLCopen TC6 XML POU bodies with clean source headers and sanitized POU names.
- **IEC 61131-3 ST, Sysmac & PLCopen TC6 XML Export (`open_awl.st_export`, `open_awl.plcopen`)** — translates parsed graphical networks into IEC 61131-3 Structured Text (`render_network_st`, `render_block_st`, honest commented STL fallback for non-graphical networks), exports Sysmac Studio variable CSV + `.st` bundles (`--sysmac-dir`), and emits valid PLCopen TC6 XML (`tc6_0201`) via `--plcopen` and the Pages `plcopen.xml` button.
- **Bilingual HTML Dossier & Browser Inspectors (`open_awl.html_dossier`, `open_awl.web_ui`)** — generates standalone `EN / ES` ISA-101.01 HTML dossiers with toggleable **`Classic | Compact`** layout modes (Block Explorer or `220px` left-rail Compact Sidebar with `.kpi-grid` and stacked full-width cards), standardized Section 3e data tables and Dark-mode inline badges, a **Hardware** tab (Section 3g / IEC 62714 AutomationML hierarchy) with MLFB classification (`CPU`, `I/O`, `CP`, `DRIVE`, `MOTOR`, `HMI`, `DEVICE`) and `hardware.csv` export, per-block **`LAD | FBD | ST | AWL`**, responsive dossier-level **`Default | All LAD | All FBD | All ST | All AWL`** views, dedicated **`Sysmac Migration`** (ST, variables CSV, and migration checklist sub-tabs) and **`PLCopen XML`** tabs, decoded DB tables with **`Address | Name | Type | Initial | Actual`** headers (and Spanish equivalents) highlighting actual-vs-initial differences, and optional `db_values.csv` export. Includes dark-mode-aware IEC 61131-3:2013 (Ed. 3) LAD/FBD/SFC SVG rendering (sharp `rx="0"` logic boxes & SFC steps, uppercase `EN`/`ENO`, attached Table 42 `[ Qualifier | Action ]` blocks), single-action `Copy PNG` (`2×` HiDPI), and `export.zip` full SVG bundles. Powers the zero-dependency localhost inspector (`open-awl ui`) and the unified `v0.10.0` outer GitHub Pages Pyodide WASM shell (`Demos` dropdown, centered drop zone, reset-on-change `Export` dropdown, 2-file Semantic Diff, and 5 built-in clean-room synthetic instant demos: **`Traffic Light`**, **`Conveyor FB`**, **`S7-GRAPH Sequencer`**, **`S7-300 Station (HW + Lint)`**, and **`Analog Tank (FBD / Math)`**). Adheres to strict SemVer 2.0.0 versioning and provides CLI `--version` / `-V` parity.

## Installation

```bash
pip install -e ".[dev]"
```

## CLI Usage

```bash
# Print version and exit
python3 -m open_awl --version

# Inspect a single .s7p directory or .zip archive
open-awl inspect path/to/project.zip

# Export a single project to .awl, .scl, symbols.csv, tags_tia.xml, and report (optional --html, --sysmac-dir, --plcopen)
open-awl export path/to/project.zip -o out/project --html --sysmac-dir out/sysmac --plcopen out/plcopen.xml

# Render a standalone bilingual EN/ES ISA-101 HTML dossier
open-awl dossier path/to/project.zip -o out/dossier.html --lang en

# Build a unified AWL+SCL tag cross-reference (Markdown or JSON)
open-awl xref path/to/project.zip --format md -o out/xref.md

# Launch the local browser inspector UI (zero external dependencies)
open-awl ui --port 8765

# Compute a semantic diff between two projects (Markdown or JSON)
open-awl diff old_project.zip new_project.zip --format md -o out/diff.md

# Run the static PLC linter (Markdown, JSON, or SARIF 2.1.0)
open-awl lint path/to/project.zip --format sarif -o out/lint.sarif --fail-on-error

# Reconstruct an S7-GRAPH Sequential Function Chart (Markdown+Mermaid, JSON, or SVG)
open-awl graph path/to/project.zip --block FB1 --format svg -o out/fb1.svg

# Batch-convert a folder of .zip archives and .s7p directories
open-awl batch path/to/projects -o out/batch
```

## Static PLC Linter

`open-awl lint` executes six clean-room static analysis checks across non-flagged user blocks and verbatim `.scl` sources, with optional SARIF 2.1.0 export:

| Rule | Name | Severity | Description |
| --- | --- | --- | --- |
| `OA001` | `DuplicateCoilWrite` | `ERROR` | Same physical/memory bit or symbol written by multiple `=` coil instructions. |
| `OA002` | `SetResetImbalance` | `WARNING` | Bit written with `S` (Set) without a matching `R` (Reset), or vice versa. |
| `OA003` | `DuplicateFbInstanceDb` | `WARNING` | Same instance DB (`DBn`) reused across multiple `CALL FBx, DBy` call sites. |
| `OA004` | `UnresolvedMc7Opcode` | `INFO` | Undecoded MC7 instruction in a non-flagged user block. |
| `OA005` | `SclCaseMissingElse` | `WARNING` | Verbatim `.scl` `CASE ... OF` statement missing an `ELSE` branch. |
| `OA006` | `SclUnboundedLoop` | `WARNING` | Verbatim `.scl` `WHILE TRUE` or `REPEAT ... UNTIL FALSE` loop without `EXIT` or `RETURN`. |

## Current Limitations

- **S7-GRAPH blocks:** `S7-GRAPH` sequence blocks (`BLKLANG` in `{6, 7, 70}`) are reconstructed into clean-room SFC diagrams (steps, transitions, branches, loops, names/comments, and decoded `JL` transition conditions + step actions); only Siemens runtime blocks such as `FC 72` are excluded from user-code MC7 coverage metrics.
- **MC7 coverage:** Decodes core bit logic, timers/counters, instance-DB `L`/`T DIB`/`DIW`/`DID`, `LAR1 P#`, `L T#<ms>ms`, and 32-bit `DINT` comparisons; uncommon or unmapped MC7 opcodes emit safe `// UNKNOWN_MC7: <hex>` comments so disassembly never crashes.
- **Data blocks (`DB`):** Interfaces are recursively decoded for initial/actual values and bilingual dossier/CSV reporting; emitted AWL remains a structural `DATA_BLOCK` stub rather than a full UDT reconstruction.

## Running Tests

- Parallel local sample corpus testing: `python scripts/test_samples.py` (with `-j`/`--workers`; `Samples/` is local-only and gitignored).

```bash
pytest
```

- **Current release:** `v0.12.2` (strict SemVer 2.0.0, pure Python 3.11+ stdlib).

## Disclaimers & Notices

### Trademark & Non-Affiliation Disclaimer

`open-awl` is an independent, clean-room open-source project and is **not affiliated with, endorsed by, or sponsored by Siemens AG, OMRON Corporation, or PLCopen**.

Siemens, SIMATIC, STEP 7, TIA Portal, and SINAMICS are trademarks of Siemens AG. OMRON and Sysmac Studio are trademarks of OMRON Corporation. PLCopen is a trademark of PLCopen.

### Engineering & Industrial Safety Disclaimer

`open-awl` is a read-only offline inspection, documentation, linting, and migration-assistance tool provided **"as is"** under the [MIT License](LICENSE). It is **not safety-rated**; all PLC logic, tag mappings, and hardware parameters must be verified in official vendor engineering software before commissioning on live industrial machinery.

### Clean-Room & Privacy Notice

`open-awl` is MIT clean-room software with zero telemetry, zero external Python runtime dependencies, and no vendor binaries or proprietary archives committed. In the GitHub Pages web app, all archive parsing runs 100% client-side in your browser via WebAssembly (Pyodide).

### AI-Assisted Development

`open-awl` was designed, implemented, tested, and documented with the assistance of AI-assisted software engineering tools under human direction, review, and verification.

## Documentation & Contributing

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — pipeline architecture, `.DBF`/`.DBT`, `SUBBLKTYP`, MC7 opcode families, and S7-GRAPH SFC reconstruction.
- [docs/S7P_FORMAT.md](docs/S7P_FORMAT.md) — clean-room dBase IV `.DBF`/`.DBT`, `SYMLIST.DBF`, `SUBBLK.DBF`, `s7asrcom/`, `S7-GRAPH`, and `limits.py` reference.
- [docs/AWL_PROGRAMMING_GUIDE.md](docs/AWL_PROGRAMMING_GUIDE.md) — MC7 opcode families, `OB`/`FC`/`FB`/`DB` emission, `tags_tia.xml`, `xref`, `OA001`–`OA006` lint, and view mappings.
- [CONTRIBUTING.md](CONTRIBUTING.md) — local setup, verification checks, and clean-room / privacy rules.
- [SECURITY.md](SECURITY.md) — offline threat model and private vulnerability reporting.

## Sibling Ecosystem

| Repository | Target Platform | Formats |
| :--- | :--- | :--- |
| **[open-smc2](https://github.com/siegzeon0079/open-smc2)** | Omron Sysmac Studio | `.smc2` |
| **[open-awl](https://github.com/siegzeon0079/open-awl)** | **Siemens STEP 7 (Classic)** | **`.s7p`, `.zip`** |
| **[open-zap](https://github.com/siegzeon0079/open-zap)** | Siemens TIA Portal | `.zap*`, `.ap*` |
| **[open-ab](https://github.com/siegzeon0079/open-ab)** | Rockwell / Allen-Bradley (Studio 5000, RSLogix 500, CCW, PanelView, PowerFlex) | `.ACD`, `.L5X`, `.L5K`, `.RSS`, `.ccwarc`, `.apa`, `.csf`, `.iuux` |
| **[open-loguito](https://github.com/siegzeon0079/open-loguito)** | Siemens LOGO!Soft Comfort | `.lsc`, `.lld`, `.lma`, `.lnp`, `.mnp`, `.zip` |

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

MIT — see [LICENSE](LICENSE).
