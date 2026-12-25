# open-awl Architecture

`open-awl` is a clean-room, zero-dependency Python 3.11+ toolkit for inspecting and rescuing offline Classic STEP 7 (`.s7p`) projects into TIA-Portal-importable `.awl` (STL) external sources, verbatim `.scl` sources, IEC/SimaticML tag tables, S7-GRAPH SFC diagrams, static analysis reports, semantic diffs, and interactive bilingual ISA-101 HTML dossiers.

All parsing, disassembly, analysis, and rendering run using only the Python standard library — both on the command line (`open-awl`) and 100% client-side in the browser via Pyodide WebAssembly on GitHub Pages.

## High-Level Pipeline

```mermaid
flowchart LR
    IN[".s7p dir / .zip archive"] --> VFS["_VirtualFs (project.py)"]
    VFS --> DBF["dbf.py<br/>.DBF & .DBT reader"]
    DBF --> SYM["symbols.py<br/>SYMLIST.DBF -> IEC tags"]
    DBF --> PRJ["project.py<br/>SUBBLK.DBF/DBT + s7asrcom/"]
    PRJ --> MC7["mc7.py<br/>MC7 disassembler"]
    PRJ --> IFACE["interface.py<br/>VAR_* / STRUCT & comments"]
    PRJ --> GRAPH["graph.py<br/>S7-GRAPH SFC reconstructor"]
    MC7 & IFACE & GRAPH & SYM --> OUT1["emitter.py<br/>awl/*.awl, tags_tia.xml, report"]
    MC7 & IFACE & GRAPH & SYM --> OUT2["xref.py<br/>Unified tag cross-reference"]
    MC7 & IFACE & GRAPH & SYM --> OUT3["diff.py<br/>Semantic diff"]
    MC7 & IFACE & GRAPH & SYM --> OUT4["linter.py<br/>OA001-OA006 + SARIF 2.1.0"]
    MC7 & IFACE & GRAPH & SYM --> OUT5["html_dossier.py<br/>Bilingual EN/ES ISA-101 HTML"]
    OUT1 & OUT2 & OUT3 & OUT4 & OUT5 --> UI["web_ui.py (open-awl ui)<br/>& scripts/build_pages.py (Pyodide)"]
```

## Module Breakdown (`src/open_awl/`)

| Module | Responsibility |
| --- | --- |
| `dbf.py` | Pure-Python dBase IV `.DBF` table parser and `.DBT` 512-byte memo block reader (`DbtReader`). Decodes text with CP1252 and Latin-1 fallback, skips deleted records (`*`), and supports both `0xFFFF0800` + length-prefixed dBase IV memo headers and `0x1A` EOF fallback. |
| `symbols.py` | Parses `SYMLIST.DBF` into `SymbolTable` with canonical IEC address normalization (e.g. German `E`/`A`/`Z` → `I`/`Q`/`C`, `EB`/`AB` → `IB`/`QB`, `PEW`/`PAW` → `PIW`/`PQW`, `FC1` → `FC 1`), CSV export (`symbols.csv`), and SimaticML PLC Tag Table export (`tags_tia.xml`). |
| `project.py` | Opens extracted `.s7p` directories and `.zip` archives through `_VirtualFs`. Discovers `SYMLIST.DBF`, `ombstx/offline/**/SUBBLK.DBF` (+ sibling `SUBBLK.DBT`), and verbatim `.SCL`/`.AWL` files under `s7asrcom/`. Splices interface, comment, and MC7 bytecode rows into `CompiledBlock` objects and computes user-code decode coverage. |
| `interface.py` | Parses plain-text STEP 7 V5.x `VAR_INPUT`/`VAR_OUTPUT`/`VAR_IN_OUT`/`VAR_TEMP`/`VAR`/`STRUCT` declarations (`parse_interface_text`), detects parent FB numbers for instance DBs (`detect_instance_db_parent`), and parses network lengths and comments. |
| `db_decoder.py` | Recursively decodes STEP 7 big-endian DB initial and actual values. Handles per-section even-byte alignment, nested `STRUCT`/`ARRAY`, scalar types (`BOOL`, `BYTE`, `CHAR`, `WORD`, `INT`, `DWORD`, `DINT`, `REAL`, `TIME`, `S5TIME`, `DATE`, `TOD`, `DT`, `STRING[n]`), and parent-FB interface fallback for instance DBs. |
| `mc7.py` | Clean-room MC7 bytecode disassembler (`disassemble`). Converts raw MC7 bytes into `Instruction` objects with symbolic operand substitution and per-block coverage tracking. |
| `graph.py` | Clean-room S7-GRAPH SFC reconstructor (`parse_s7_graph`). Extracts steps, transitions, loops, alternative branches, names/comments, decoded `JL` transition conditions, and step actions, and renders Markdown/Mermaid, JSON, per-block SVG, and combined `graph/graph_all.svg`. |
| `logic_ast.py` | Zero-dependency AWL-to-Logic-AST parser (`parse_awl_networks`) converting STEP 7 bit logic, nested parens, bare `O`, multi-rung coils, S5 timers (with optional `R`/`Q` pins and `LC` reads), counters (`CounterBox`), edge contacts (`EdgeContact`), comparators (`CompareBox`), and unconditional/EN-gated (`JNB _lbl ... _lbl: NOP 0`) `MoveBox`, `MathBox`, and `ConvertBox` into structured `ParsedNetwork` trees while honestly flagging STL-only networks (`is_graphical=False`). |
| `logic_svg.py` | Dual IEC 61131-3 SVG renderer (`render_lad_svg`, `render_fbd_svg`, `render_block_logic_svgs`) producing standalone light/dark LAD and rail-free FBD diagrams (including `CounterBox`, `EdgeContact`, `CompareBox`, `MoveBox`, `MathBox`, `ConvertBox`, and enhanced `TimerBox` with `EN`/`ENO`, `IN`/`OUT`, `IN1`/`IN2`/`OUT`, and `S`/`TV`/`R`/`Q` pins) using CSS custom properties with light fallbacks, straight LAD coil alignment on `Or` branches, explicit numeric dimensions, zero wire gaps, and multi-rung banding. |
| `st_export.py` | IEC 61131-3 Structured Text translator (`render_network_st`, `render_block_st`) and Sysmac Studio migration exporter (`export_sysmac_variables_csv`, `export_sysmac_bundle`), emitting clean ST with `S5T#` → `T#` conversion, native `MoveBox`/`MathBox`/`ConvertBox`/enhanced `TimerBox` translations (including `IF <en> THEN ... END_IF;` and `ENO` assignments), optional `db_values.csv` export, verbatim `s7asrcom/*.scl` source inclusion in combined ST and individual bundle copies, and honest commented STL fallbacks for non-graphical networks. |
| `plcopen.py` | Standard PLCopen TC6 XML (`tc6_0201`) exporter (`export_plcopen_xml`) generating `<fileHeader>`, `<contentHeader>`, `<pous>` with `<ST>` bodies via `render_block_st`, verbatim SCL sources as sanitized clean POU entries, and `<globalVars>` with S7-to-IEC type mappings. |
| `emitter.py` | Writes TIA-Portal-importable `.awl` files (`ORGANIZATION_BLOCK`, `FUNCTION`, `FUNCTION_BLOCK`, `DATA_BLOCK`), copies verbatim `sources/*`, exports `symbols.csv` and `tags_tia.xml`, emits `graph/*.svg` / `graph/*.md` / `graph/graph_all.svg`, and writes `migration_report.json` and `README_EXPORT.md`. |
| `xref.py` | Builds a unified `.awl` + verbatim `.scl` + S7-GRAPH tag cross-reference table (reads/writes) with Markdown and JSON export. |
| `diff.py` | Computes semantic diffs between two `S7Project` instances (added/removed/modified blocks, symbols, and instruction deltas) in Markdown or JSON. |
| `linter.py` | Runs six static PLC analysis rules (`OA001`–`OA006`) across non-flagged user blocks and verbatim `.scl` sources with Markdown, JSON, and SARIF 2.1.0 output. |
| `html_dossier.py` | Renders a standalone, offline, bilingual (`EN / ES`) ISA-101 HTML dossier (`dossier.html`) with global search, per-block **`LAD | FBD | ST | AWL`** toggle (with ISA-101 ST syntax highlighting and Copy/Download `.st` hooks), responsive dossier-level **`Default | All LAD | All FBD | All ST | All AWL`** bulk view switcher, dedicated **`Sysmac Migration`** (including verbatim SCL sources in `sysmac_program.st`, ST, variables CSV, and migration checklist sub-tabs) and **`PLCopen XML`** tabs, decoded DB **`Address | Name | Type | Initial | Actual`** / **`Dirección | Nombre | Tipo | Inicial | Actual`** values with actual-vs-initial difference highlighting, dark-mode SVG CSS overrides, S7-GRAPH SFC viewer, Block Explorer, Symbol Table, Tag Cross-Reference, and Static Lint tabs. It applies the unified bilingual Siemens/OMRON/PLCopen clean-room disclaimer and hides the inner dossier footer when embedded in the Pages iframe. |
| `web_ui.py` | Zero-dependency localhost HTTP server (`open-awl ui`) hosting the browser inspector UI using Python's stdlib `http.server`. |
| `cli.py` | Command-line entrypoint exposing `inspect`, `export`, `dossier`, `xref`, `ui`, `diff`, `lint`, `graph`, and `batch`. |

## STEP 7 V5.x Storage Decoding

### dBase IV & `.DBT` Memo Blocks (`dbf.py`)

- `.DBF` records flagged with `*` (`0x2A`) are skipped automatically.
- Memo fields (`M`) store 10-character ASCII block numbers (or 4-byte little-endian ints in variants) pointing to 1-based blocks in the sibling `.DBT` file.
- `DbtReader` reads the block size from header offset `20` (defaulting to `512` bytes when absent or unaligned) and extracts payloads prefixed by the dBase IV memo magic `0xFFFF0800` + 4-byte little-endian total length, falling back to scanning for the `0x1A` EOF marker.

### `SUBBLK.DBF` Row Roles (`project.py`)

| `SUBBLKTYP` | Role |
| --- | --- |
| `00003` / `00004` / `00005` / `00006` | Companion interface declaration rows (`OB` / `FB` / `FC` / `DB` — e.g. `00004` for `FB` interfaces), sliced to `MC5LEN`. |
| `00008` / `00010` / `00012` / `00014` / `00016` | Compiled block rows (`OB` / `DB` / `FC` / `FB` / `SDB` — e.g. `00014` for `FB` MC7 bytecode), sliced to `MC5LEN` bytes so trailing memo padding is never disassembled. |
| `00017` / `00018` / `00019` / `00020` | Companion network comment/title and S7-GRAPH names/comments rows (`OB` / `FB` / `FC` / `DB` — e.g. `00018` for `FB` S7-GRAPH step/transition names & comments). |

### `BLKLANG` Mapping & `RUNTIME` Classification

- `BLKLANG` codes map as: `0`, `1` → `STL`; `2` → `LAD`; `3` → `FBD`; `4` → `SCL`; `5` → `DB`; `{6, 7, 70}` → `S7-GRAPH`.
- Blocks whose title, family, or comment contains `S7-GRAPH` / `S7GRAPH` are also flagged as `S7-GRAPH`.
- Siemens S7-GRAPH runtime library blocks — `FC 72` and `FC 73`, or `FC` blocks named `SFMULTI` / `SF72` / `SF73` in family `S7GRAPH` / `GRAPH7` — are classified as `RUNTIME` (`is_system_runtime = True`) and excluded from user-code MC7 coverage metrics (`S7Project.user_blocks`).

## MC7 Disassembler (`mc7.py`)

`disassemble()` walks MC7 bytecode sequentially and decodes verified clean-room opcode families, including:

- **Bit logic & RLO:** `A`, `AN`, `O`, `ON`, `=`, `S`, `R`, `A(`, `O(`, `)`, `NOT`, `SET`, `CLR`, `SAVE`, `NOP 0`/`1`.
- **Timers & counters:** `S5T#` loading and timer/counter instructions (`SD`, `SE`, `SF`, `SI`, `SS`, `R`, `FR`, `CU`, `CD`, etc.).
- **Load / transfer & instance DB addressing:** `L` / `T` across `I`/`Q`/`M`/`L`/`DB`/`DI` areas, including instance-DB `DIB`/`DIW`/`DID` operands.
- **Literals & pointers:** `L T#<ms>ms`, `L W#16#...`, and `LAR1 P#...`.
- **Control flow & jump tables:** `BE`, `BEU`, `BEC`, `JU`, `JC`, `JCN`, `CALL`, and `JL` jump tables.
- **16-bit / 32-bit math & comparisons:** integer (`+I`, `-I`, `MOD`, `ITD`, comparisons), double-integer (`DINT`), and floating-point (`NEGR`, real math/comparisons).
- **Safe fallback:** Any unrecognized or unmapped opcode sequence emits `// UNKNOWN_MC7: <HEX>` and increments `unknown_count`, guaranteeing disassembly never crashes.

## Clean-Room S7-GRAPH SFC Reconstructor (`graph.py`)

For blocks flagged with `is_s7_graph = True`:

1. **Topology extraction:** Parses `VAR` array initializers (`ARRAY [0..N] OF BYTE := ...`) and scalar counters (`S_CNT`, `T_CNT`, `SQ_CNT`) from the block's interface declaration (`00004`) to recover initial steps, predecessors, successors, loops, and alternative branches.
2. **Names & comments:** Scans the companion `00018` row's raw bytes for step/transition name and comment records.
3. **Transition & action logic:** Disassembles `JL` jump-table dispatch blocks in the MC7 bytecode to isolate each transition's condition AWL and each step's action AWL.
4. **Boilerplate stripping:** Strips compiler-generated `NOP`/`SAVE`/`BE`/`BEU` instructions and internal `DIX` status-bit boilerplate (`= / A / AN / O / ON / S / R DIX x.y`) so step/transition summaries remain human-readable.
5. **Rendering:** Emits ISA-101 SVG diagrams per block (`graph/<block>.svg`), Markdown + Mermaid summaries (`graph/<block>.md`), and a combined overview sheet (`graph/graph_all.svg`).

## Client-Side Pyodide WASM Deployment (`scripts/build_pages.py`)

- `scripts/build_pages.py --out _site` bundles `src/open_awl/` into a versioned zip archive (`open_awl.zip?v=<sha256>`) for cache-busted loading inside Pyodide WebAssembly on GitHub Pages.
- Pre-rendered clean-room synthetic demos (e.g., Traffic Light, Conveyor FB, S7-GRAPH sequence) are generated directly from code with zero proprietary sample data.
- In the browser, user `.zip` / `.s7p` files are processed strictly in memory — enabling inspection, 2-file Semantic Diff, and direct client-side downloads (`dossier.html`, `graph_all.svg`, `lint.sarif`, `plcopen.xml`, `sysmac_migration.zip`, `export.zip`) with zero server uploads. The Pages toolbar exposes `#dl-sysmac-zip` for the Sysmac bundle, and standalone dossiers expose the corresponding bilingual `Sysmac Migration` and `PLCopen XML` tabs.
- Pages and standalone dossiers share the bilingual Siemens/OMRON/PLCopen clean-room trademark disclaimer; dossier embedding adds the `in-iframe` HTML class and suppresses the inner `<footer>` to avoid duplication.
- The measured test suite currently contains 90 passing tests.
