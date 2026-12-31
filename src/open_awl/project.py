"""Classic STEP 7 (.s7p) project loader for directories and .zip archives."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

from .dbf import DbtReader, decode_text, parse_dbf_bytes
from .graph import S7GraphSequence, parse_s7_graph
from .hardware import HardwareDevice, extract_project_hardware
from .interface import (
    BlockInterface,
    detect_instance_db_parent,
    parse_interface_text,
    parse_network_comments,
    parse_network_lengths,
)
from .limits import (
    MAX_DECOMPRESSED_BYTES,
    MAX_ZIP_TOTAL_BYTES,
    check_zip_limits,
    read_zip_member_bounded,
)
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

# Interface declaration SUBBLKTYP -> owning block type
_INTERFACE_TYPE_MAP: dict[int, str] = {
    3: "OB",
    4: "FB",
    5: "FC",
    6: "DB",
}

# Network comment/title SUBBLKTYP -> owning block type
_COMMENT_TYPE_MAP: dict[int, str] = {
    17: "OB",
    18: "FB",
    19: "FC",
    20: "DB",
}

_VALID_BLOCK_TYPES = {"OB", "FC", "FB", "DB"}

_GRAPH_LANG_CODES = {6, 7, 70}

_BLKLANG_NAMES: dict[int, str] = {
    0: "STL",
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
    is_system_runtime: bool = False
    flags: list[str] = field(default_factory=list)
    raw_mc7: bytes = b""
    disassembly: DisassemblyResult | None = None
    interface: BlockInterface | None = None
    parent_fb: int | None = None
    network_lengths: list[int] = field(default_factory=list)
    network_comments: list[str] = field(default_factory=list)
    raw_interface_text: str = ""
    raw_graph_names: bytes = b""
    raw_graph_ssb: bytes = b""
    s7_graph: S7GraphSequence | None = None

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
    hardware: list[HardwareDevice] = field(default_factory=list)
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
            and not b.is_system_runtime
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


def _is_system_runtime_block(block_type: str, block_number: int, title: str, family: str) -> bool:
    """Return True for standard Siemens S7-GRAPH runtime library blocks (e.g. FC 72 / SFMULTI, FC 73)."""
    if block_type != "FC":
        return False
    if block_number in {72, 73}:
        return True
    return title.strip().upper() in {"SFMULTI", "SF72", "SF73"} and family.strip().upper() in {"S7GRAPH", "GRAPH7"}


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
        self.root = path.resolve() if path.is_dir() else path
        self._zf: zipfile.ZipFile | None = None
        self._entries: dict[str, str] = {}  # normalized posix lowercase -> real key
        self._total_read = 0

        if path.is_file() and path.suffix.lower() == ".zip":
            self._zf = zipfile.ZipFile(path, "r")
            try:
                check_zip_limits(self._zf)
            except Exception:
                self._zf.close()
                self._zf = None
                raise
            for info in self._zf.infolist():
                if not info.is_dir():
                    norm = info.filename.replace("\\", "/").lstrip("/").lower()
                    self._entries[norm] = info.filename
        elif path.is_dir():
            root_resolved = path.resolve()
            for child in sorted(path.rglob("*")):
                if child.is_symlink():
                    continue
                resolved = child.resolve()
                if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
                    continue
                if resolved.stat().st_size > MAX_DECOMPRESSED_BYTES:
                    continue
                rel = child.relative_to(path).as_posix()
                self._entries[rel.lower()] = rel
        else:
            raise FileNotFoundError(f"Project path is neither a directory nor a .zip archive: {path}")

    def close(self) -> None:
        if self._zf is not None:
            self._zf.close()
            self._zf = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def iter_paths(self) -> list[tuple[str, str]]:
        return list(self._entries.items())

    def read_bytes(self, key: str) -> bytes:
        if self._zf is not None:
            remaining = MAX_ZIP_TOTAL_BYTES - self._total_read
            if remaining < 0:
                raise ValueError(
                    f"ZIP archive exceeds maximum total decompressed size ({MAX_ZIP_TOTAL_BYTES} bytes)"
                )
            data = read_zip_member_bounded(self._zf, key)
            self._total_read += len(data)
            if self._total_read > MAX_ZIP_TOTAL_BYTES:
                raise ValueError(
                    f"ZIP archive exceeds maximum total decompressed size ({MAX_ZIP_TOTAL_BYTES} bytes)"
                )
            return data
        path = self.root / key
        if path.is_symlink():
            raise ValueError(f"Project file is a symlink and cannot be read: {path}")
        resolved = path.resolve()
        if not resolved.is_relative_to(self.root):
            raise ValueError(f"Project file escapes project root: {path}")
        if resolved.stat().st_size > MAX_DECOMPRESSED_BYTES:
            raise ValueError(
                f"Project file exceeds maximum size ({MAX_DECOMPRESSED_BYTES} bytes): {path}"
            )
        return resolved.read_bytes()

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
            except Exception as exc:  # noqa: BLE001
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
            except Exception as exc:  # noqa: BLE001
                project.warnings.append(f"Failed to parse {real}: {exc}")
                continue

            dbt_key = vfs.find_sibling(norm, "subblk.dbt")
            dbt: DbtReader | None = None
            if dbt_key is not None:
                try:
                    dbt = DbtReader(vfs.read_bytes(dbt_key))
                except Exception as exc:  # noqa: BLE001
                    project.warnings.append(f"Failed to read {dbt_key}: {exc}")

            interfaces_by_key: dict[tuple[str, int], BlockInterface] = {}
            raw_interfaces_by_key: dict[tuple[str, int], str] = {}
            comments_by_key: dict[tuple[str, int], list[str]] = {}
            raw_comment_mc5_by_key: dict[tuple[str, int], bytes] = {}
            raw_comment_ssb_by_key: dict[tuple[str, int], bytes] = {}

            for rec in table.records:
                raw_st = _pick(rec, ("SUBBLKTYP", "BLKTYPE", "BLOCKTYPE", "TYPE"))
                raw_num = _pick(rec, ("BLKNUMBER", "BLKNUM", "NUMBER", "NUM"))
                try:
                    bnum = int(raw_num) if raw_num is not None else 0
                except (ValueError, TypeError):
                    bnum = 0

                st_code: int | None = None
                if isinstance(raw_st, (int, float)):
                    st_code = int(raw_st)
                elif raw_st is not None and str(raw_st).strip().isdigit():
                    st_code = int(str(raw_st).strip())

                # Companion interface declaration rows (00003..00006)
                if st_code in _INTERFACE_TYPE_MAP and dbt is not None:
                    owner_type = _INTERFACE_TYPE_MAP[st_code]
                    memo_ptr = _pick(rec, ("MC5CODE", "CODE", "BLKDATA", "MC7", "MEMOPTR"))
                    if isinstance(memo_ptr, int) and memo_ptr > 0:
                        raw_iface = dbt.read_raw(memo_ptr)
                        raw_mc5len = _pick(rec, ("MC5LEN",))
                        if raw_mc5len is not None:
                            try:
                                ilen = int(raw_mc5len)
                                if ilen > 0 and len(raw_iface) > ilen:
                                    raw_iface = raw_iface[:ilen]
                            except (ValueError, TypeError):
                                pass
                        parsed_iface = parse_interface_text(raw_iface)
                        if not parsed_iface.is_empty:
                            interfaces_by_key[(owner_type, bnum)] = parsed_iface
                        raw_interfaces_by_key[(owner_type, bnum)] = decode_text(raw_iface)
                    continue

                # Companion network comment/title rows (00017..00020)
                if st_code in _COMMENT_TYPE_MAP and dbt is not None:
                    owner_type = _COMMENT_TYPE_MAP[st_code]
                    memo_ptr = _pick(rec, ("MC5CODE", "CODE", "BLKDATA", "MC7", "MEMOPTR"))
                    if isinstance(memo_ptr, int) and memo_ptr > 0:
                        raw_cmt = dbt.read_raw(memo_ptr)
                        raw_mc5len = _pick(rec, ("MC5LEN",))
                        if raw_mc5len is not None:
                            try:
                                clen = int(raw_mc5len)
                                if clen > 0 and len(raw_cmt) > clen:
                                    raw_cmt = raw_cmt[:clen]
                            except (ValueError, TypeError):
                                pass
                        parsed_cmts = parse_network_comments(raw_cmt)
                        if parsed_cmts:
                            comments_by_key[(owner_type, bnum)] = parsed_cmts
                        raw_comment_mc5_by_key[(owner_type, bnum)] = raw_cmt
                        ssb_ptr = _pick(rec, ("SSBPART",))
                        if isinstance(ssb_ptr, int) and ssb_ptr > 0:
                            raw_cssb = dbt.read_raw(ssb_ptr)
                            raw_ssblen = _pick(rec, ("SSBLEN",))
                            if raw_ssblen is not None:
                                try:
                                    slen = int(raw_ssblen)
                                    if slen > 0 and len(raw_cssb) > slen:
                                        raw_cssb = raw_cssb[:slen]
                                except (ValueError, TypeError):
                                    pass
                            raw_comment_ssb_by_key[(owner_type, bnum)] = raw_cssb
                    continue

                btype = _normalize_block_type(raw_st)
                if btype not in _VALID_BLOCK_TYPES:
                    continue

                title = str(_pick(rec, ("TITLE", "NAME", "BLKNAME", "BLOCKNAME")) or "").strip()
                author = str(_pick(rec, ("AUTHOR", "USERNAME")) or "").strip()
                family = str(_pick(rec, ("FAMILY", "BLOCKFNAME")) or "").strip()
                comment = str(_pick(rec, ("COMMENT", "DESC")) or "").strip()
                raw_lang = _pick(rec, ("BLKLANG", "LANG", "LANGCODE", "LANGUAGE"))
                is_runtime = _is_system_runtime_block(btype, bnum, title, family)
                if is_runtime:
                    language, is_graph = "RUNTIME", False
                    flags = ["SYSTEM-RUNTIME"]
                else:
                    language, is_graph = _detect_language(raw_lang, title, family, comment)
                    flags = ["S7-GRAPH"] if is_graph else []

                raw_mc7 = b""
                memo_ptr = _pick(rec, ("MC5CODE", "CODE", "BLKDATA", "MC7", "MEMOPTR"))
                if dbt is not None and isinstance(memo_ptr, int) and memo_ptr > 0:
                    raw_mc7 = dbt.read_raw(memo_ptr)

                mc5len_val = 0
                raw_mc5len = _pick(rec, ("MC5LEN",))
                if raw_mc5len is not None:
                    try:
                        mc5len_val = int(raw_mc5len)
                        if mc5len_val > 0 and len(raw_mc7) > mc5len_val:
                            raw_mc7 = raw_mc7[:mc5len_val]
                    except (ValueError, TypeError):
                        pass

                parent_fb: int | None = None
                if btype == "DB" and dbt is not None:
                    ssb_ptr = _pick(rec, ("SSBPART",))
                    if isinstance(ssb_ptr, int) and ssb_ptr > 0:
                        raw_ssb = dbt.read_raw(ssb_ptr)
                        parent_fb = detect_instance_db_parent(raw_ssb)

                net_lengths: list[int] = []
                if btype in ("OB", "FC", "FB") and dbt is not None:
                    add_ptr = _pick(rec, ("ADDINFO",))
                    if isinstance(add_ptr, int) and add_ptr > 0:
                        raw_add = dbt.read_raw(add_ptr)
                        raw_addlen = _pick(rec, ("ADDLEN",))
                        if raw_addlen is not None:
                            try:
                                alen = int(raw_addlen)
                                if alen > 0 and len(raw_add) > alen:
                                    raw_add = raw_add[:alen]
                            except (ValueError, TypeError):
                                pass
                        net_lengths = parse_network_lengths(raw_add, mc5_len=len(raw_mc7))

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
                        is_system_runtime=is_runtime,
                        flags=flags,
                        raw_mc7=raw_mc7,
                        disassembly=disasm,
                        parent_fb=parent_fb,
                        network_lengths=net_lengths,
                    )
                )

            # Attach parsed interfaces, network comments, and S7-GRAPH sequences
            for blk in project.blocks:
                key = (blk.block_type, blk.block_number)
                if blk.interface is None and key in interfaces_by_key:
                    blk.interface = interfaces_by_key[key]
                if not blk.network_comments and key in comments_by_key:
                    blk.network_comments = comments_by_key[key]
                if blk.is_s7_graph:
                    if not blk.raw_interface_text and key in raw_interfaces_by_key:
                        blk.raw_interface_text = raw_interfaces_by_key[key]
                    if not blk.raw_graph_names and key in raw_comment_mc5_by_key:
                        blk.raw_graph_names = raw_comment_mc5_by_key[key]
                    if not blk.raw_graph_ssb and key in raw_comment_ssb_by_key:
                        blk.raw_graph_ssb = raw_comment_ssb_by_key[key]
                    if blk.raw_interface_text and blk.s7_graph is None:
                        blk.s7_graph = parse_s7_graph(
                            blk.raw_interface_text,
                            names_mc5=blk.raw_graph_names,
                            names_ssb=blk.raw_graph_ssb,
                            raw_mc7=blk.raw_mc7,
                            symbols=project.symbols,
                            block_label=blk.label,
                        )

        # 3. Discover verbatim .SCL / .AWL sources under s7asrcom/
        for norm, real in all_paths:
            if "s7asrcom/" in norm and norm.endswith((".scl", ".awl")):
                ext = ".scl" if norm.endswith(".scl") else ".awl"
                filename = real.replace("\\", "/").rsplit("/", 1)[-1]
                try:
                    content = decode_text(vfs.read_bytes(real))
                except Exception as exc:  # noqa: BLE001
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

        # 4. Extract hardware / MLFB inventory from hOmSave7 DBFs and SDB files
        project.hardware = extract_project_hardware(vfs, all_paths)

    project.blocks.sort(key=lambda b: (b.block_type, b.block_number))
    return project
