"""Classic STEP 7 (.s7p) project loader for directories and .zip archives."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import zipfile
from typing import Any

from .dbf import DbtReader, decode_text, parse_dbf_bytes
from .mc7 import DisassemblyResult, disassemble
from .symbols import SymbolTable, parse_symlist_bytes

# Common STEP 7 SUBBLKTYP numeric mappings (clean-room subset)
_SUBBLK_TYPE_CODES: dict[int, str] = {
    8: "OB",
    10: "DB",
    12: "FC",
    14: "FB",
    16: "SDB",
}

_VALID_BLOCK_TYPES = {"OB", "FC", "FB", "DB"}

_GRAPH_LANG_CODES = {6, 7, 70}

_BLKLANG_NAMES: dict[int, str] = {
    1: "STL",
    2: "LAD",
    3: "FBD",
    4: "SCL",
    5: "DB",
    6: "S7-GRAPH",
    7: "S7-GRAPH",
    70: "S7-GRAPH",
}


@dataclass
class CompiledBlock:
    """Extracted compiled block (OB/FC/FB/DB) from SUBBLK.DBF/DBT."""

    block_type: str
    block_number: int
    title: str = ""
    author: str = ""
    family: str = ""
    comment: str = ""
    language: str = "STL"
    is_s7_graph: bool = False
    flags: list[str] = field(default_factory=list)
    raw_mc7: bytes = b""
    disassembly: DisassemblyResult | None = None

    @property
    def label(self) -> str:
        return f"{self.block_type} {self.block_number}"

    @property
    def filename_stem(self) -> str:
        return f"{self.block_type}_{self.block_number}"

    @property
    def decoded_count(self) -> int:
        return self.disassembly.decoded_count if self.disassembly else 0

    @property
    def unknown_count(self) -> int:
        return self.disassembly.unknown_count if self.disassembly else 0

    @property
    def coverage(self) -> float:
        return self.disassembly.coverage if self.disassembly else 1.0


@dataclass
class VerbatimSource:
    """A verbatim .SCL or .AWL source file found under s7asrcom/."""

    filename: str
    relative_path: str
    content: str
    extension: str


@dataclass
class S7Project:
    """In-memory representation of a Classic STEP 7 project."""

    name: str
    source_path: str
    symbols: SymbolTable = field(default_factory=SymbolTable)
    blocks: list[CompiledBlock] = field(default_factory=list)
    verbatim_sources: list[VerbatimSource] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def decoded_instructions(self) -> int:
        return sum(b.decoded_count for b in self.blocks)

    @property
    def unknown_instructions(self) -> int:
        return sum(b.unknown_count for b in self.blocks)

    @property
    def total_instructions(self) -> int:
        return self.decoded_instructions + self.unknown_instructions

    @property
    def decode_coverage(self) -> float:
        total = self.total_instructions
        if total == 0:
            return 1.0
        return self.decoded_instructions / total

    @property
    def flagged_blocks(self) -> list[CompiledBlock]:
        return [b for b in self.blocks if b.flags]

    @property
    def user_blocks(self) -> list[CompiledBlock]:
        """Executable/data blocks excluding flagged S7-GRAPH and runtime blocks (e.g. FC 72)."""
        return [
            b
            for b in self.blocks
            if not b.is_s7_graph
            and not b.flags
            and not (b.block_type == "FC" and b.block_number == 72)
        ]

    @property
    def user_decoded_instructions(self) -> int:
        return sum(b.decoded_count for b in self.user_blocks)

    @property
    def user_unknown_instructions(self) -> int:
        return sum(b.unknown_count for b in self.user_blocks)

    @property
    def user_code_coverage(self) -> float:
        total = self.user_decoded_instructions + self.user_unknown_instructions
        if total == 0:
            return 1.0
        return self.user_decoded_instructions / total


def _pick(record: dict[str, Any], candidates: tuple[str, ...]) -> Any:
    upper = {k.upper(): v for k, v in record.items()}
    for name in candidates:
        if name in upper and upper[name] is not None:
            return upper[name]
    return None


def _normalize_block_type(raw_val: Any) -> str:
    if raw_val is None:
        return ""
    if isinstance(raw_val, (int, float)):
        return _SUBBLK_TYPE_CODES.get(int(raw_val), "")
    text = str(raw_val).strip().upper()
    if text.isdigit():
        return _SUBBLK_TYPE_CODES.get(int(text), "")
    if text in _VALID_BLOCK_TYPES:
        return text
    for bt in ("OB", "FC", "FB", "DB"):
        if text.startswith(bt):
            return bt
    return text


def _detect_language(raw_lang: Any, title: str, family: str, comment: str) -> tuple[str, bool]:
    """Return (language_label, is_s7_graph)."""
    combined = f"{title} {family} {comment}".upper()
    if "S7-GRAPH" in combined or "S7GRAPH" in combined:
        return ("S7-GRAPH", True)

    if isinstance(raw_lang, (int, float)):
        code = int(raw_lang)
        if code in _GRAPH_LANG_CODES:
            return ("S7-GRAPH", True)
        if code in _BLKLANG_NAMES:
            return (_BLKLANG_NAMES[code], False)

    if raw_lang is not None:
        lang_str = str(raw_lang).strip().upper()
        if lang_str.isdigit():
            code = int(lang_str)
            if code in _GRAPH_LANG_CODES:
                return ("S7-GRAPH", True)
            if code in _BLKLANG_NAMES:
                return (_BLKLANG_NAMES[code], False)
        if "GRAPH" in lang_str:
            return ("S7-GRAPH", True)
        if lang_str:
            return (lang_str, False)

    return ("STL", False)


class _VirtualFs:
    """Thin abstraction over either a filesystem directory or a zip archive."""

    def __init__(self, path: Path) -> None:
        self.root = path
        self._zf: zipfile.ZipFile | None = None
        self._entries: dict[str, str] = {}  # normalized posix lowercase -> real key

        if path.is_file() and path.suffix.lower() == ".zip":
            self._zf = zipfile.ZipFile(path, "r")
            for info in self._zf.infolist():
                if not info.is_dir():
                    norm = info.filename.replace("\\", "/").lstrip("/").lower()
                    self._entries[norm] = info.filename
        elif path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file():
                    rel = child.relative_to(path).as_posix()
                    self._entries[rel.lower()] = rel
        else:
            raise FileNotFoundError(f"Project path is neither a directory nor a .zip archive: {path}")

    def close(self) -> None:
        if self._zf is not None:
            self._zf.close()
            self._zf = None

    def __enter__(self) -> "_VirtualFs":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def iter_paths(self) -> list[tuple[str, str]]:
        return list(self._entries.items())

    def read_bytes(self, key: str) -> bytes:
        if self._zf is not None:
            return self._zf.read(key)
        return (self.root / key).read_bytes()

    def find_sibling(self, norm_path: str, filename_lower: str) -> str | None:
        parent = norm_path.rsplit("/", 1)[0] if "/" in norm_path else ""
        target = f"{parent}/{filename_lower}" if parent else filename_lower
        return self._entries.get(target)


def _derive_project_name(path: Path) -> str:
    if path.is_file():
        return path.stem
    return path.name


def load_project(path: str | Path) -> S7Project:
    """Open an extracted .s7p directory or .zip archive and extract metadata, symbols, blocks, and sources."""
    project_path = Path(path)
    project = S7Project(name=_derive_project_name(project_path), source_path=str(project_path))

    with _VirtualFs(project_path) as vfs:
        all_paths = vfs.iter_paths()

        # 1. Discover and parse SYMLIST.DBF
        symlist_keys = [
            real for norm, real in all_paths if norm.endswith("/symlist.dbf") or norm == "symlist.dbf"
        ]
        for key in symlist_keys:
            try:
                parsed = parse_symlist_bytes(vfs.read_bytes(key))
                for entry in parsed.entries:
                    project.symbols.add(entry)
            except Exception as exc:
                project.warnings.append(f"Failed to parse {key}: {exc}")

        # 2. Discover and parse SUBBLK.DBF (+ optional SUBBLK.DBT) under ombstx/offline/
        subblk_pairs = [
            (norm, real)
            for norm, real in all_paths
            if ("ombstx/offline/" in norm and norm.endswith("/subblk.dbf"))
            or norm == "ombstx/offline/subblk.dbf"
        ]
        for norm, real in subblk_pairs:
            try:
                table = parse_dbf_bytes(vfs.read_bytes(real))
            except Exception as exc:
                project.warnings.append(f"Failed to parse {real}: {exc}")
                continue

            dbt_key = vfs.find_sibling(norm, "subblk.dbt")
            dbt: DbtReader | None = None
            if dbt_key is not None:
                try:
                    dbt = DbtReader(vfs.read_bytes(dbt_key))
                except Exception as exc:
                    project.warnings.append(f"Failed to read {dbt_key}: {exc}")

            for rec in table.records:
                btype = _normalize_block_type(
                    _pick(rec, ("SUBBLKTYP", "BLKTYPE", "BLOCKTYPE", "TYPE"))
                )
                if btype not in _VALID_BLOCK_TYPES:
                    continue

                raw_num = _pick(rec, ("BLKNUMBER", "BLKNUM", "NUMBER", "NUM"))
                try:
                    bnum = int(raw_num) if raw_num is not None else 0
                except (ValueError, TypeError):
                    bnum = 0

                title = str(_pick(rec, ("TITLE", "NAME", "BLKNAME", "BLOCKNAME")) or "").strip()
                author = str(_pick(rec, ("AUTHOR", "USERNAME")) or "").strip()
                family = str(_pick(rec, ("FAMILY", "BLOCKFNAME")) or "").strip()
                comment = str(_pick(rec, ("COMMENT", "DESC")) or "").strip()
                raw_lang = _pick(rec, ("BLKLANG", "LANG", "LANGCODE", "LANGUAGE"))
                language, is_graph = _detect_language(raw_lang, title, family, comment)

                flags: list[str] = []
                if is_graph:
                    flags.append("S7-GRAPH")

                raw_mc7 = b""
                memo_ptr = _pick(rec, ("MC5CODE", "CODE", "BLKDATA", "MC7", "MEMOPTR"))
                if dbt is not None and isinstance(memo_ptr, int) and memo_ptr > 0:
                    raw_mc7 = dbt.read_raw(memo_ptr)

                raw_mc5len = _pick(rec, ("MC5LEN",))
                if raw_mc5len is not None:
                    try:
                        mc5len = int(raw_mc5len)
                        if mc5len > 0 and len(raw_mc7) > mc5len:
                            raw_mc7 = raw_mc7[:mc5len]
                    except (ValueError, TypeError):
                        pass

                disasm: DisassemblyResult | None = None
                if btype in ("OB", "FC", "FB") and raw_mc7:
                    disasm = disassemble(raw_mc7)

                project.blocks.append(
                    CompiledBlock(
                        block_type=btype,
                        block_number=bnum,
                        title=title,
                        author=author,
                        family=family,
                        comment=comment,
                        language=language,
                        is_s7_graph=is_graph,
                        flags=flags,
                        raw_mc7=raw_mc7,
                        disassembly=disasm,
                    )
                )

        # 3. Discover verbatim .SCL / .AWL sources under s7asrcom/
        for norm, real in all_paths:
            if "s7asrcom/" in norm and (norm.endswith(".scl") or norm.endswith(".awl")):
                ext = ".scl" if norm.endswith(".scl") else ".awl"
                filename = real.replace("\\", "/").rsplit("/", 1)[-1]
                try:
                    content = decode_text(vfs.read_bytes(real))
                except Exception as exc:
                    project.warnings.append(f"Failed to read source {real}: {exc}")
                    continue
                project.verbatim_sources.append(
                    VerbatimSource(
                        filename=filename,
                        relative_path=real.replace("\\", "/"),
                        content=content,
                        extension=ext,
                    )
                )

    project.blocks.sort(key=lambda b: (b.block_type, b.block_number))
    return project
