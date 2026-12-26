"""Unified AWL + SCL tag cross-reference builder."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from .project import S7Project
from .symbols import SymbolTable, normalize_address

_READ_MNEMONICS = {"A", "AN", "O", "ON", "X", "XN", "L", "LC"}
_WRITE_MNEMONICS = {"=", "S", "R", "T", "SD", "SE", "SS", "SF", "SP", "CU", "CD"}
_CALL_MNEMONICS = {"CALL", "UC", "CC", "OPN"}

_SKIP_OPERAND_PREFIXES = ("#", "S5T#", "T#", "W#", "DW#", "B#", "L#", "P#", "AR", "DIX", "DI ", "LD ", "LW ", "LB ", "M0")

_SCL_TOKEN_RE = re.compile(
    r'"([^"]+)"|\b([IQMTCiqmtc]|[IQM][BWD]|[Pp][IQ][BWD])\s*(\d+(?:\.\d+)?)\b'
)
_SCL_CALL_RE = re.compile(r"\b((?:FC|FB)\s*\d+)\s*\(", re.IGNORECASE)
_SCL_COMMENT_BLOCK_RE = re.compile(r"\(\*.*?\*\)", re.DOTALL)
_SCL_COMMENT_LINE_RE = re.compile(r"//[^\r\n]*")
_SCL_STRING_RE = re.compile(r"'(?:\\'|[^'])*'")


@dataclass(frozen=True)
class XrefEntry:
    """A single tag/address reference in an AWL block or verbatim SCL source."""

    tag: str
    address: str
    block: str
    block_id: str
    network: str
    location: str
    access: str  # "READ" | "WRITE" | "CALL"
    mnemonic: str
    flagged: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag": self.tag,
            "address": self.address,
            "block": self.block,
            "blockId": self.block_id,
            "network": self.network,
            "location": self.location,
            "access": self.access,
            "mnemonic": self.mnemonic,
            "flagged": self.flagged,
        }


@dataclass
class XrefReport:
    """Unified cross-reference result with multi-write/duplicate-coil summary."""

    entries: list[XrefEntry] = field(default_factory=list)
    duplicate_write_tags: list[str] = field(default_factory=list)

    @property
    def read_count(self) -> int:
        return sum(1 for e in self.entries if e.access == "READ")

    @property
    def write_count(self) -> int:
        return sum(1 for e in self.entries if e.access == "WRITE")

    @property
    def call_count(self) -> int:
        return sum(1 for e in self.entries if e.access == "CALL")

    @property
    def unique_tags(self) -> int:
        return len({e.tag for e in self.entries})

    def summary_dict(self) -> dict[str, Any]:
        return {
            "total_references": len(self.entries),
            "unique_tags": self.unique_tags,
            "read_count": self.read_count,
            "write_count": self.write_count,
            "call_count": self.call_count,
            "duplicate_write_tags": self.duplicate_write_tags,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.summary_dict(),
            "entries": [e.to_dict() for e in self.entries],
        }

    def to_markdown(self) -> str:
        lines = [
            "# Tag Cross-Reference",
            "",
            f"- **Total references:** {len(self.entries)}",
            f"- **Unique tags:** {self.unique_tags}",
            f"- **READ / WRITE / CALL:** {self.read_count} / {self.write_count} / {self.call_count}",
        ]
        if self.duplicate_write_tags:
            lines.append(
                "- **Multi-write tags:** " + ", ".join(f"`{t}`" for t in self.duplicate_write_tags)
            )
        lines.extend(
            [
                "",
                "| Tag | Address | Block | Network | Location | Access | Mnemonic | Flagged |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for e in self.entries:
            flag_str = "YES" if e.flagged else "-"
            lines.append(
                f"| `{e.tag}` | `{e.address}` | {e.block} | {e.network} | `{e.location}` "
                f"| {e.access} | `{e.mnemonic}` | {flag_str} |"
            )
        return "\n".join(lines) + "\n"


def _strip_scl_comments_and_strings(text: str) -> str:
    """Replace comments and string literals with spaces while preserving line numbers."""
    def _blank_preserve_newlines(match: re.Match[str]) -> str:
        return "".join("\n" if ch == "\n" else " " for ch in match.group(0))

    cleaned = _SCL_COMMENT_BLOCK_RE.sub(_blank_preserve_newlines, text)
    cleaned = _SCL_STRING_RE.sub(_blank_preserve_newlines, cleaned)
    cleaned = _SCL_COMMENT_LINE_RE.sub(_blank_preserve_newlines, cleaned)
    return cleaned


def _resolve_tag_and_address(raw_operand: str, symbols: SymbolTable) -> tuple[str, str]:
    text = raw_operand.strip().strip('"')
    if not text:
        return ("", "")

    # Try address match first
    norm = normalize_address(text)
    entry = symbols.lookup_address(norm)
    if entry and entry.symbol:
        return (entry.symbol, entry.address)

    # Try symbol name match
    by_name = symbols.lookup_name(text)
    if by_name:
        return (by_name.symbol, by_name.address)

    return (norm, norm)


def _network_for_offset(offset: int, lengths: list[int]) -> int:
    if not lengths:
        return 1
    acc = 0
    for idx, nlen in enumerate(lengths, start=1):
        acc += nlen
        if offset < acc:
            return idx
    return len(lengths)


def build_xref(project: S7Project) -> XrefReport:
    """Build a unified READ/WRITE/CALL cross-reference across all AWL blocks and SCL sources."""
    entries: list[XrefEntry] = []
    symbols = project.symbols

    # 1. Scan decoded MC7/AWL blocks
    for blk in project.blocks:
        # 1a. Decoded S7-GRAPH transition conditions & step actions
        if blk.s7_graph is not None:
            block_id = f"blk-{blk.filename_stem}"
            g = blk.s7_graph
            for t in g.transitions:
                for line in t.condition_awl:
                    parts = line.strip().split(None, 1)
                    if len(parts) < 2:
                        continue
                    mnem, operand = parts[0].upper(), parts[1].strip()
                    if mnem not in _READ_MNEMONICS and mnem not in _WRITE_MNEMONICS:
                        continue
                    if operand.upper().startswith(("DIX", "DI ", "LD ", "LW ", "LB ", "G7S", "G7T", "#")):
                        continue
                    tag, addr = _resolve_tag_and_address(operand, symbols)
                    if not tag:
                        continue
                    access = "READ" if mnem in _READ_MNEMONICS else "WRITE"
                    entries.append(
                        XrefEntry(
                            tag=tag,
                            address=addr,
                            block=blk.label,
                            block_id=block_id,
                            network=f"T{t.index} ({t.name})",
                            location=f"T{t.index}",
                            access=access,
                            mnemonic=mnem,
                            flagged=False,
                        )
                    )
            for s in g.steps:
                for line in s.actions_awl:
                    parts = line.strip().split(None, 1)
                    if len(parts) < 2:
                        continue
                    mnem, operand = parts[0].upper(), parts[1].strip()
                    if mnem not in _READ_MNEMONICS and mnem not in _WRITE_MNEMONICS:
                        continue
                    if operand.upper().startswith(("DIX", "DI ", "LD ", "LW ", "LB ", "G7S", "G7T", "#")):
                        continue
                    tag, addr = _resolve_tag_and_address(operand, symbols)
                    if not tag:
                        continue
                    access = "READ" if mnem in _READ_MNEMONICS else "WRITE"
                    entries.append(
                        XrefEntry(
                            tag=tag,
                            address=addr,
                            block=blk.label,
                            block_id=block_id,
                            network=f"S{s.index} ({s.name})",
                            location=f"S{s.index}",
                            access=access,
                            mnemonic=mnem,
                            flagged=False,
                        )
                    )
            continue

        if not blk.disassembly:
            continue
        flagged = bool(blk.flags)
        block_id = f"blk-{blk.filename_stem}"
        for inst in blk.disassembly.instructions:
            if not inst.known or not inst.operand:
                continue
            mnem = inst.mnemonic.upper()
            if mnem in _READ_MNEMONICS:
                access = "READ"
            elif mnem in _WRITE_MNEMONICS:
                access = "WRITE"
            elif mnem in _CALL_MNEMONICS:
                access = "CALL"
            else:
                continue

            operand = inst.operand.strip()
            if operand[0:1].isdigit() or operand.startswith(("-", "+")):
                continue
            if operand.startswith(_SKIP_OPERAND_PREFIXES) and not operand.startswith(("DI ", "M ")):
                continue
            if mnem in ("JU", "JC", "JCN", "BLD"):
                continue

            tag, addr = _resolve_tag_and_address(operand, symbols)
            if not tag:
                continue
            net_idx = _network_for_offset(inst.offset, blk.network_lengths)
            entries.append(
                XrefEntry(
                    tag=tag,
                    address=addr,
                    block=blk.label,
                    block_id=block_id,
                    network=f"NW {net_idx}",
                    location=f"0x{inst.offset:04X}",
                    access=access,
                    mnemonic=mnem,
                    flagged=flagged,
                )
            )

    # 2. Scan verbatim .SCL sources (comment & string safe)
    for src_idx, src in enumerate(project.verbatim_sources):
        if src.extension.lower() != ".scl":
            continue
        block_id = f"src-{src_idx}"
        cleaned = _strip_scl_comments_and_strings(src.content)
        for line_no, line in enumerate(cleaned.splitlines(), start=1):
            if not line.strip():
                continue

            # Check FC/FB calls
            for call_match in _SCL_CALL_RE.finditer(line):
                tag, addr = _resolve_tag_and_address(call_match.group(1), symbols)
                if tag:
                    entries.append(
                        XrefEntry(
                            tag=tag,
                            address=addr,
                            block=src.filename,
                            block_id=block_id,
                            network="SCL",
                            location=f"L{line_no}",
                            access="CALL",
                            mnemonic="CALL",
                            flagged=False,
                        )
                    )

            # Split on ':=' to classify LHS as WRITE and RHS as READ
            if ":=" in line:
                lhs, rhs = line.split(":=", 1)
                segments = [("WRITE", lhs, ":="), ("READ", rhs, "EXPR")]
            else:
                segments = [("READ", line, "EXPR")]

            for access, seg, mnem in segments:
                for tok in _SCL_TOKEN_RE.finditer(seg):
                    if tok.group(1) is not None:
                        raw_ref = tok.group(1)
                    else:
                        raw_ref = f"{tok.group(2)}{tok.group(3)}"
                    tag, addr = _resolve_tag_and_address(raw_ref, symbols)
                    if tag:
                        entries.append(
                            XrefEntry(
                                tag=tag,
                                address=addr,
                                block=src.filename,
                                block_id=block_id,
                                network="SCL",
                                location=f"L{line_no}",
                                access=access,
                                mnemonic=mnem,
                                flagged=False,
                            )
                        )

    # Identify multi-write / duplicate-coil tags (in non-flagged user blocks)
    writes_by_tag: dict[str, int] = defaultdict(int)
    for e in entries:
        if e.access == "WRITE" and not e.flagged:
            writes_by_tag[e.tag] += 1
    duplicates = sorted(tag for tag, count in writes_by_tag.items() if count > 1)

    return XrefReport(entries=entries, duplicate_write_tags=duplicates)
