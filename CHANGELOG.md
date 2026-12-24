# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
  - Expanded verified S7 MC7 opcodes (`3003`, `300C`, `3801`, `3803`, `7E61..7E67`, `FBC2`/`FBC3`/`FBC6`/`FBC7`, `5900`, `6001`, `6003`/`6007`/`600B`/`600F`, `2180`/`21A0`/`21C0`, `3120`/`3160`, `7002`, `700B`, `FFB8`, `3Dxx`, `10xx`, `4160`, `1Cxx`, `F8xx`, `681C`, `681D`, `FFFF`).

[0.1.0]: https://github.com/open-awl/open-awl/releases/tag/v0.1.0
