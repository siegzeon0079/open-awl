# Classic STEP 7 (`.s7p` / `.zip`) Format Reference (`open-awl`)

> **Clean-room notice:** Every offset, field name, table code, constant, and decompression bound below is derived strictly from `src/open_awl/` (`dbf.py`, `symbols.py`, `mc7.py`, `interface.py`, `graph.py`, `hardware.py`, `db_decoder.py`, `project.py`, `limits.py`). `open-awl` is a read-only, pure-stdlib Python `>=3.11` offline inspector.

---

## 1. Decompression & Archive Safety Bounds (`src/open_awl/limits.py`)

| Symbol | Value / Behavior |
| :--- | :--- |
| `MAX_DECOMPRESSED_BYTES` | `128 * 1024 * 1024` (128 MiB per ZIP member or zlib stream) |
| `MAX_ZIP_TOTAL_BYTES` | `256 * 1024 * 1024` (256 MiB cumulative uncompressed bytes per archive) |
| `MAX_ZIP_MEMBERS` | `10_000` (non-directory members) |
| `MAX_ZIP_DEPTH` | `3` (maximum nested ZIP recursion depth) |
| `check_zip_limits(zf, ...)` | Validates non-directory member count against `max_members` and sum of declared `info.file_size` against `max_total_bytes` (called when opening `.zip` archives in `project.py`). |
| `read_zip_member_bounded(zf, member_or_info, *, max_bytes=MAX_DECOMPRESSED_BYTES)` | Reads `max_bytes + 1` bytes from `zf.open(...)`; raises `ValueError` on overflow. `project.py` also tracks running cumulative bytes against `MAX_ZIP_TOTAL_BYTES`. |
| `decompress_zlib_bounded(data, *, max_bytes=MAX_DECOMPRESSED_BYTES)` | Uses `zlib.decompressobj().decompress(data, max_length=max_bytes + 1)`; raises `ValueError` if `len(out) > max_bytes` or `decomp.unconsumed_tail` is non-empty. |

---

## 2. dBase IV Tables & Memo Files (`src/open_awl/dbf.py`)

Classic STEP 7 V5.x stores project metadata, symbols, and compiled block containers in dBase IV `.DBF` tables paired with `.DBT` memo files:

- **Header (first 32 bytes):**
  - Offset `0`: `version` (`u8`)
  - Offset `4`: `num_records` (`<I`)
  - Offset `8`: `header_len` (`<H`)
  - Offset `10`: `record_len` (`<H`)
- **Field descriptors (32 bytes each, starting at offset `32` until `0x0D` terminator or `header_len`):**
  - `+0..+10`: NUL-terminated field name (decoded via CP1252 with Latin-1 fallback)
  - `+11`: field type (`C`, `M`, `N`, `F`, `I`, `B`, `L`, `D`)
  - `+16`: `length` (`u8`)
  - `+17`: `decimals` (`u8`)
- **Records:**
  - Starts at `header_len`, stops at `0x1A` (`_DBASE_EOF`) or `num_records`.
  - Byte `0` of each record is the deletion flag; records starting with `0x2A` (`'*'`) are skipped.
  - Memo (`M`) fields store a 10-char ASCII 1-based block number (or 4-byte LE int in 4-byte variants).
- **`.DBT` memo files (`DbtReader`):**
  - Default block size `512` bytes (`DEFAULT_MEMO_BLOCK_SIZE = 512`), overridden if `<H` at offset `20` is a multiple of `512` (`>= 512`).
  - Block offset = `block_number * block_size`.
  - dBase IV memo block header: 4-byte magic `FF FF 08 00` (`_DBASE4_MEMO_MAGIC`) followed by `<I total_len` (payload is `chunk[8:total_len]`).
  - Fallback when magic is absent: scan for `0x1A` (`_DBASE_EOF`) or return the single block.

---

## 3. Symbol Table (`SYMLIST.DBF`, `src/open_awl/symbols.py`)

`parse_symlist_table()` accepts column aliases:
- **Symbol name:** `_SKZ`, `SYMBOL`, `NAME`, `SYMNAME`
- **Address:** `_OPIEC`, `_OP`, `ADDRESS`, `ADDR`, `OPERAND`
- **Data type:** `_DATATYP`, `DATATYPE`, `DATA_TYPE`, `TYPE`
- **Comment:** `_COMMENT`, `COMMENT`, `DESC`, `DESCRIPTION`

`normalize_address()` maps German/alternate STEP 7 prefixes to canonical IEC prefixes (`_PREFIX_MAP`):
- Inputs: `E`→`I`, `EB`→`IB`, `EW`→`IW`, `ED`→`ID`, `PEB`→`PIB`, `PEW`→`PIW`, `PED`→`PID`
- Outputs: `A`→`Q`, `AB`→`QB`, `AW`→`QW`, `AD`→`QD`, `PAB`→`PQB`, `PAW`→`PQW`, `PAD`→`PQD`
- Counters: `Z`→`C`
- Memory / Timers / Blocks: `M`, `MB`, `MW`, `MD`, `T`, `C`, `DB`, `FB`, `FC`, `OB`, `SFB`, `SFC`, `UDT`, `VAT`

---

## 4. Block Container (`SUBBLK.DBF` / `SUBBLK.DBT`, `src/open_awl/project.py`)

Located under `ombstx/offline/`. Relevant columns read by `project.py`:

| Column | Purpose |
| :--- | :--- |
| `SUBBLKTYP` (aliases: `BLKTYPE`, `BLOCKTYPE`, `TYPE`) | Block / sub-block type code |
| `BLKLANG` (aliases: `LANG`, `LANGCODE`, `LANGUAGE`) | Source language code |
| `MC5LEN` | Compiled MC7/MC5 bytecode length |
| `SSBPART` | Memo pointer to interface/header/DB-parent/S7-GRAPH binary payload |
| `ADDINFO` | Memo pointer to network byte-length table |

### `SUBBLKTYP` Mappings (`project.py`)
- **Executable / Data / System blocks (`_SUBBLK_TYPE_CODES`):** `8` → `OB`, `10` → `DB`, `12` → `FC`, `14` → `FB`, `16` → `SDB`
- **Interface declarations (`_INTERFACE_TYPE_MAP`):** `3` → `OB`, `4` → `FB`, `5` → `FC`, `6` → `DB`
- **Network titles/comments (`_COMMENT_TYPE_MAP`):** `17` → `OB`, `18` → `FB`, `19` → `FC`, `20` → `DB`

### `BLKLANG` Mappings (`_BLKLANG_NAMES`)
- `0`, `1` → `STL`
- `2` → `LAD`
- `3` → `FBD`
- `4` → `SCL`
- `5` → `DB`
- `6`, `7`, `70` → `S7-GRAPH` (`_GRAPH_LANG_CODES`)

### Interface, Instance DB & Network Metadata (`src/open_awl/interface.py`)
- `parse_interface_text()`: parses plain-text `VAR_INPUT`, `VAR_OUTPUT`, `VAR_IN_OUT`, `VAR_TEMP`, `VAR`, and `STRUCT` declarations (extracts `RET_VAL` return type on `FC` blocks).
- `detect_instance_db_parent(ssb)`: for `DB` (`SUBBLKTYP = 10`), if `len(ssb) >= 2 and ssb[0] == 0x0A`, byte `ssb[1]` (`> 0`) identifies the parent `FB` number.
- `parse_network_lengths(addinfo, mc5_len)`: `ADDINFO` starts with `<H count` followed by `count` `<H` byte lengths (in STEP 7 V5.x, network lengths sum to `MC5LEN` or `MC5LEN - 2` for trailing `BE`).
- `parse_network_comments(raw)`: extracts readable network title/comment strings from `SUBBLKTYP` `17..20`.

---

## 5. Verbatim Sources (`s7asrcom/`)

`project.py` scans for any member whose normalized path contains `s7asrcom/` and ends with `.scl` or `.awl`. These are stored verbatim in `S7Project.verbatim_sources` (`VerbatimSource`) and scanned directly by `xref.py` and `linter.py` (`OA005`, `OA006`).

---

## 6. `S7-GRAPH` Flagging & SFC Reconstruction (`src/open_awl/graph.py`)

- Blocks with `BLKLANG` in `{6, 7, 70}` (`_GRAPH_LANG_CODES`) are flagged (`is_s7_graph = True`) and excluded from `S7Project.user_blocks` so lint rules `OA001`–`OA004` do not emit false positives on compiler-generated sequence logic.
- `parse_s7_graph()` reconstructs `S7GraphSequence` (topology, step/transition names, AWL conditions/actions, and Markdown/Mermaid/SVG views) from `SUBBLKTYP=00004`, `00018` (`MC5CODE` + `SSBPART`), and `00014` payloads.

---

## 7. Hardware & DB Value Decoding
- **Hardware (`src/open_awl/hardware.py`):** pure-stdlib STEP 7 Classic hardware/MLFB extraction and classification into `HardwareDevice`.
- **DB values (`src/open_awl/db_decoder.py`):** clean-room STEP 7 V5.x Data Block initial and actual value decoder paired with `VAR`/`STRUCT` interface declarations.
