# open-awl

Clean-room, zero-dependency Python 3.11+ tool for inspecting and rescuing offline Classic STEP 7 (`.s7p`) projects into TIA-Portal-importable `.awl` (STL), verbatim `.scl`, and CSV tag-table files.

> **Non-Affiliation Notice:** `open-awl` is an independent, clean-room open-source project and is **not** affiliated with, sponsored by, or endorsed by Siemens AG. Siemens, SIMATIC, STEP 7, S7-300, S7-400, S7-GRAPH, and TIA Portal are trademarks or registered trademarks of Siemens AG.

## Features

- **Zero runtime dependencies** — uses only the Python 3.11+ standard library.
- **dBase IV & Memo reader (`open_awl.dbf`)** — pure-Python `.DBF` table parser and `.DBT` 512-byte memo block reader with graceful CP1252/Latin-1 decoding and automatic skipping of deleted records (`*`).
- **Symbol Table (`open_awl.symbols`)** — parses `SYMLIST.DBF` into canonical addresses (`I 0.0`, `Q 0.0`, `M 0.0`, `T 0`, `C 0`, `FC 1`, `FB 1`, `DB 1`, etc.) with CSV tag-table export.
- **Clean-room MC7 disassembler (`open_awl.mc7`)** — decodes core bit logic, timers/counters, load/transfer, integer/real math and comparisons, control flow, and calls, with safe `// UNKNOWN_MC7: <hex>` fallback for unmapped opcodes and per-block coverage tracking.
- **Project loader (`open_awl.project`)** — opens extracted `.s7p` directories or `.zip` archives, discovers `SYMLIST.DBF`, `SUBBLK.DBF`/`SUBBLK.DBT` under `ombstx/offline/`, and verbatim `.SCL`/`.AWL` sources under `s7asrcom/`. Extracts `OB`, `FC`, `FB`, and `DB` blocks and flags S7-GRAPH blocks in metadata.
- **TIA-importable exporter (`open_awl.emitter`)** — emits `.awl` files with symbolic operand substitution, copies verbatim `.scl` sources, exports `symbols.csv`, and writes `migration_report.json` and `README_EXPORT.md`.
- **CLI (`open-awl`)** — `inspect`, `export`, and `batch` subcommands.

## Installation

```bash
pip install -e ".[dev]"
```

## Usage

```bash
# Inspect a single .s7p directory or .zip archive
open-awl inspect path/to/project.zip

# Export a single project to .awl, .scl, symbols.csv, and migration report
open-awl export path/to/project.zip -o out/project

# Batch-convert a folder of .zip archives and .s7p directories
open-awl batch path/to/projects -o out/batch
```

## Running Tests

```bash
pytest
```

## License

MIT — see [LICENSE](LICENSE).
