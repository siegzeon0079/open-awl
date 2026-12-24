"""Parsers for STEP 7 V5.x block interfaces, instance DB links, and network metadata."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import struct

from .dbf import decode_text

_SECTION_HEADERS = (
    "VAR_INPUT",
    "VAR_OUTPUT",
    "VAR_IN_OUT",
    "VAR_TEMP",
    "VAR",
    "STRUCT",
)

_SECTION_ENDS = {
    "VAR_INPUT": "END_VAR",
    "VAR_OUTPUT": "END_VAR",
    "VAR_IN_OUT": "END_VAR",
    "VAR_TEMP": "END_VAR",
    "VAR": "END_VAR",
    "STRUCT": "END_STRUCT",
}

_PRINTABLE_COMMENT_RE = re.compile(rb"[A-Za-z0-9\xC0-\xFF][A-Za-z0-9\xC0-\xFF ,.;:_\-()/+#=*&%!?]{2,}")


@dataclass
class InterfaceSection:
    """A single AWL declaration section (e.g. VAR_INPUT ... END_VAR)."""

    kind: str
    declarations: list[str] = field(default_factory=list)

    def render_awl(self) -> list[str]:
        if not self.declarations:
            return []
        end_kw = _SECTION_ENDS.get(self.kind, "END_VAR")
        if self.kind == "STRUCT":
            return ["STRUCT", *[f"  {line}" for line in self.declarations], "END_STRUCT;"]
        return [self.kind, *[f"  {line}" for line in self.declarations], end_kw]


@dataclass
class BlockInterface:
    """Parsed declaration interface for an OB/FC/FB/DB block."""

    raw_text: str = ""
    sections: list[InterfaceSection] = field(default_factory=list)
    return_type: str = ""

    @property
    def is_empty(self) -> bool:
        return not any(s.declarations for s in self.sections)

    def render_awl(self) -> list[str]:
        lines: list[str] = []
        for section in self.sections:
            lines.extend(section.render_awl())
        return lines


def parse_interface_text(raw: bytes | str) -> BlockInterface:
    """Parse STEP 7 V5.x plain-text VAR_* / STRUCT interface declarations gracefully."""
    if isinstance(raw, bytes):
        text = decode_text(raw)
    else:
        text = raw

    # Strip NUL/control characters while preserving CR/LF/TAB
    text = "".join(ch for ch in text if ch in ("\r", "\n", "\t") or ord(ch) >= 32)
    text = text.strip()
    if not text:
        return BlockInterface()

    sections: list[InterfaceSection] = []
    current: InterfaceSection | None = None
    return_type = ""

    for raw_line in text.splitlines():
        line = raw_line.replace("\t", " ").strip()
        if not line:
            continue
        upper = line.upper()

        # Check end markers
        if upper in ("END_VAR", "END_VAR;", "END_STRUCT", "END_STRUCT;"):
            if current is not None:
                if current.declarations:
                    sections.append(current)
                current = None
            continue

        # Check section headers
        if upper in _SECTION_HEADERS:
            if current is not None and current.declarations:
                sections.append(current)
            current = InterfaceSection(kind=upper)
            continue

        if current is not None:
            current.declarations.append(line)
            if current.kind == "VAR_OUTPUT" and upper.startswith("RET_VAL"):
                parts = line.split(":", 1)
                if len(parts) == 2:
                    rtype = parts[1].split("//", 1)[0].strip().rstrip(";").strip()
                    if rtype:
                        return_type = rtype

    if current is not None and current.declarations:
        sections.append(current)

    return BlockInterface(raw_text=text, sections=sections, return_type=return_type)


def detect_instance_db_parent(ssb: bytes) -> int | None:
    """Detect parent FB number from a DB (SUBBLKTYP 00010) SSBPART header."""
    if len(ssb) >= 2 and ssb[0] == 0x0A:
        fb_num = ssb[1]
        if fb_num > 0:
            return fb_num
    return None


def parse_network_lengths(addinfo: bytes, mc5_len: int = 0) -> list[int]:
    """Parse network byte lengths from SUBBLK.DBF ADDINFO on OB/FC/FB blocks."""
    if len(addinfo) < 4:
        return []
    count = struct.unpack_from("<H", addinfo, 0)[0]
    if count == 0 or 2 + count * 2 > len(addinfo):
        return []
    lengths = [
        struct.unpack_from("<H", addinfo, 2 + i * 2)[0]
        for i in range(count)
    ]
    if any(n == 0 for n in lengths):
        return []
    if mc5_len > 0:
        total = sum(lengths)
        # In STEP 7 V5.x, network lengths sum to MC5LEN (or MC5LEN - 2 for trailing BE)
        if total > mc5_len:
            return []
    return lengths


def parse_network_comments(raw: bytes) -> list[str]:
    """Extract readable network title/comment strings from SUBBLKTYP 00017..00020."""
    if not raw:
        return []
    comments: list[str] = []
    for match in _PRINTABLE_COMMENT_RE.finditer(raw):
        chunk = match.group(0)
        text = decode_text(chunk).strip()
        # Filter out degenerate separator runs or tiny binary artifacts
        if len(text) < 3:
            continue
        if set(text) <= {"/", "-", "=", "_", " ", "."}:
            continue
        # Strip leading STEP 7 comment prefix markers like "(" if followed by text
        if text.startswith("(") and len(text) > 1 and text[1] != " ":
            text = text[1:].strip()
        if text:
            comments.append(text)
    return comments
