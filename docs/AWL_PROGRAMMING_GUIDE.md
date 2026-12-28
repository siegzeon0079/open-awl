# AWL / MC7 Programming & Analysis Guide (`open-awl`)

> **Clean-room notice:** All MC7 instruction families, emission formats, `tags_tia.xml` schema details, `xref` / `lint` rules, and view mappings below are verified strictly against `src/open_awl/`.

---

## 1. MC7 Bytecode Disassembler (`src/open_awl/mc7.py`)

`disassemble(bytecode)` decodes SIMATIC S7 MC7 bytecode into `DisassemblyResult` (`instructions`, `decoded_count`, `unknown_count`, `coverage`). Unmapped opcodes never crash disassembly — they emit:

```text
// UNKNOWN_MC7: <HEX>
```

Verified opcode groups in `mc7.py`:
- **2-byte fixed standalone (`_FIXED_2BYTE`):**
  - Block/flow & nesting: `NOP 0` (`0x0000`), `NOP 1` (`0xFFFF`), `BE` (`0x6500`), `BEU` (`0x6501`), `BEC` (`0x0500`), `A(` (`0xBA00`), `O(` (`0xB800`), `)` (`0xBF00`), `O` (`0xFB00`).
  - Status/registers: `CLR` (`0x681C`), `SET` (`0x681D`), `ITD` (`0x681E` / `0x6010`), `SAVE` (`0x682C`), `NOT` (`0x682D`), `PUSH` (`0x682E`), `TAR2` (`0xFB7C`), `LAR1 AR2` (`0xFE0B`), `TAK` (`0x7002`).
  - Integer math & compare: `+I` (`0x7900`), `-I` (`0x5900`), `MOD` (`0x6001`), `*I` (`0x6004`), `==I` (`0x2180`), `>=I` (`0x21A0`), `<=I` (`0x21C0`).
  - DINT compare: `>D` (`0x3920`), `<D` (`0x3940`), `<>D` (`0x3960`), `==D` (`0x3980`), `>=D` (`0x39A0`), `<=D` (`0x39C0`).
  - Real math/convert: `+R` (`0x6003`), `*R` (`0x6007`), `-R` (`0x600B`), `/R` (`0x600F`), `DTR` (`0x6011`).
- **4-byte local temp, parameter, and FB/DB addressing:** decoded with byte/bit/word offsets and formatted via `SymbolTable` when available.
- **4-byte relative jumps:** `JU`, `JC`, `JCN`, etc.
- **S5TIME literals:** 2-bit timebase multipliers decoded into `S5T#...` literals.

---

## 2. `OB` / `FC` / `FB` / `DB` Emission & `NETWORK` Structure (`src/open_awl/emitter.py`)

`render_block_awl(block, symbols)` emits TIA-Portal-importable AWL/STL:

| Block Type | Header Keyword | End Keyword |
| :--- | :--- | :--- |
| `OB` | `ORGANIZATION_BLOCK` | `END_ORGANIZATION_BLOCK` |
| `FC` | `FUNCTION <name> : <return_type>` (defaults to `VOID`) | `END_FUNCTION` |
| `FB` | `FUNCTION_BLOCK` | `END_FUNCTION_BLOCK` |
| `DB` | `DATA_BLOCK` | `END_DATA_BLOCK` |

- Metadata lines: `TITLE = ...`, optional `AUTHOR : ...`, `FAMILY : ...`, `VERSION : 0.1`.
- Flagged `S7-GRAPH` blocks include: `// FLAGGED: S7-GRAPH block — manual sequence review recommended in TIA Portal.`
- Instance `DB`s (where `block.parent_fb is not None`) emit their parent `FB` symbol/number inside the `DATA_BLOCK` body instead of a raw `STRUCT`.
- `_emit_networks()` partitions instructions across `NETWORK` blocks using `block.network_lengths` (from `ADDINFO`) and attaches `TITLE = ...` / comments from `block.network_comments`.

---

## 3. TIA Portal Tag Table Export (`tags_tia.xml`, `src/open_awl/symbols.py`)

`SymbolTable.export_tia_xml(path, table_name="OpenAWL_Tags")` writes SimaticML `V17` PLC Tag Table XML (`<Document><Engineering version="V17"><SW.Tags.PlcTagTable>`):

- Exports tags whose canonical address starts with `I `, `IB `, `IW `, `ID `, `Q `, `QB `, `QW `, `QD `, `M `, `MB `, `MW `, `MD `, `T `, `C `, `PI`, or `PQ`.
- Each `<SW.Tags.PlcTag>` emits `DataTypeName` (defaults to `"Bool"`), `LogicalAddress` (`%` + whitespace-stripped address), `Name`, and optional `<MultilingualText>` `Comment` (`Culture = en-US`).
- `export_csv()` exports all symbols with columns `Name,Data Type,Logical Address,Comment`.

---

## 4. Cross-Reference (`src/open_awl/xref.py`)

`build_xref(project)` produces an `XrefReport` (`READ`, `WRITE`, `CALL`, plus `duplicate_write_tags` across non-flagged blocks):

- **MC7 / AWL blocks:**
  - `READ`: `A`, `AN`, `O`, `ON`, `X`, `XN`, `L`, `LC`
  - `WRITE`: `=`, `S`, `R`, `T`, `SD`, `SE`, `SS`, `SF`, `SP`, `CU`, `CD`
  - `CALL`: `CALL`, `UC`, `CC`, `OPN`
  - Skips numeric literals and prefixes `#`, `S5T#`, `T#`, `W#`, `DW#`, `B#`, `L#`, `P#`, `AR`, `DIX`, `LD `, `LW `, `LB `, `M0` (keeps `DI ` and `M `).
- **`S7-GRAPH` blocks:** scans reconstructed transition conditions (`T<n>`) and step actions (`S<n>`).
- **Verbatim `.scl` sources:** strips `(* ... *)`, `// ...`, and `'...'` literals while preserving line numbers; detects `FC`/`FB` calls (`CALL`), classifies LHS of `:=` as `WRITE`, and RHS / standalone expressions as `READ`.

---

## 5. Static Linter Rules (`OA001`–`OA006`, `src/open_awl/linter.py`)

`lint_project(project)` scans non-flagged `project.user_blocks` (skipping `S7-GRAPH` and runtime `FC 72`) plus verbatim `.scl` sources, and supports Markdown and SARIF 2.1.0 export (`format_lint_sarif()`, with relative sanitized URIs):

| Rule | Severity | Description |
| :--- | :--- | :--- |
| `OA001` | `ERROR` | Duplicate `=` coil write to the same bit or symbol across non-flagged blocks. |
| `OA002` | `WARNING` | Unpaired Set (`S`) or Reset (`R`) instruction on a bit operand. |
| `OA003` | `WARNING` | Same instance `DB` reused across multiple `CALL FBx, DBy` sites. |
| `OA004` | `INFO` | Undecoded MC7 opcode in a non-flagged user block. |
| `OA005` | `WARNING` | Verbatim `.scl` `CASE ... OF` statement missing an `ELSE` branch. |
| `OA006` | `WARNING` | Verbatim `.scl` `WHILE TRUE` or `REPEAT ... UNTIL FALSE` loop without `EXIT` or `RETURN`. |

---

## 6. View & Export Mappings

| View / Export | Module | Behavior |
| :--- | :--- | :--- |
| **AWL / IL** | `emitter.py`, `mc7.py` | Native disassembled STL/AWL text with symbol substitution and `NETWORK` titles/comments. |
| **LAD (KOP) & FBD (FUP)** | `logic_ast.py`, `logic_svg.py` | Shared zero-dependency AWL-to-Logic-AST parser rendered to dual IEC 61131-3 LAD and FBD SVGs. |
| **ST (Structured Text)** | `st_export.py` | Clean-room IEC 61131-3 ST translator and Sysmac Studio exporter. |
| **SFC (S7-GRAPH)** | `graph.py` | Reconstructed S7-GRAPH topology, step/transition tables, Markdown, Mermaid, and SVG sheets. |
| **PLCopen TC6 XML** | `plcopen.py` | PLCopen TC6 XML (`v2.01`) exporter. |
| **HTML Dossier** | `html_dossier.py` | Self-contained bilingual EN/ES ISA-101 interactive HTML dossier. |
| **Semantic Diff** | `diff.py` | Diffs two Classic STEP 7 (`.s7p`) projects (blocks, symbols, verbatim `s7asrcom/` sources). |
