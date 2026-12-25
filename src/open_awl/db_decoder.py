"""Clean-room STEP 7 V5.x Data Block (DB) initial & actual value decoder (A5.12.2).

Recursively computes S7 big-endian byte/bit offsets from ``VAR_INPUT``,
``VAR_OUTPUT``, ``VAR_IN_OUT``, ``VAR``, and nested ``STRUCT`` / ``ARRAY``
declarations, extracts declared ``:=`` initial values, and decodes compiled
actual values from ``block.raw_mc7``.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
import struct
from typing import Any

__all__ = [
    "DbField",
    "decode_db_layout",
]

_MAX_ARRAY_EXPAND = 256

_TOP_SECTIONS = frozenset({"VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT", "VAR"})
_END_SECTION_TOKENS = frozenset({"END_VAR", "END_VAR;"})

_DECL_RE = re.compile(
    r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*?)\s*(?://.*)?$"
)
_ARRAY_RE = re.compile(
    r"^ARRAY\s*\[\s*(-?\d+)\s*\.\.\s*(-?\d+)\s*\]\s*OF\s+(.+)$",
    re.IGNORECASE,
)
_STRING_RE = re.compile(r"^STRING(?:\s*\[\s*(\d+)\s*\])?$", re.IGNORECASE)
_TIME_BASES_MS: tuple[int, ...] = (10, 100, 1000, 10000)


@dataclass(frozen=True)
class DbField:
    """A single decoded Data Block variable (initial & actual value)."""

    address: str
    section: str
    name: str
    data_type: str
    byte_offset: int
    bit_offset: int | None
    initial_value: str
    actual_value: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "section": self.section,
            "name": self.name,
            "dataType": self.data_type,
            "byteOffset": self.byte_offset,
            "bitOffset": self.bit_offset,
            "initialValue": self.initial_value,
            "actualValue": self.actual_value,
        }


def _strip_comment_and_semi(line: str) -> str:
    return line.split("//", 1)[0].strip().rstrip(";").strip()


def _split_type_and_init(rhs: str) -> tuple[str, str]:
    clean = _strip_comment_and_semi(rhs)
    if ":=" in clean:
        t_part, init_part = clean.split(":=", 1)
        return t_part.strip(), init_part.strip().rstrip(";").strip()
    return clean, ""


def _extract_raw_interface_text(block: Any) -> str:
    raw = getattr(block, "raw_interface_text", "") or getattr(block, "raw_interface", "") or ""
    if raw:
        return str(raw)
    iface = getattr(block, "interface", None)
    if iface is not None:
        iface_raw = getattr(iface, "raw_text", "") or ""
        if iface_raw:
            return str(iface_raw)
        lines = iface.render_awl() if hasattr(iface, "render_awl") else []
        if lines:
            return "\n".join(lines)
    return ""


def _format_address(db_num: int, data_type: str, byte_offset: int, bit_offset: int | None) -> str:
    u = data_type.upper()
    if u == "BOOL" and bit_offset is not None:
        return f"DB{db_num}.DBX{byte_offset}.{bit_offset}"
    if u in ("BYTE", "CHAR"):
        return f"DB{db_num}.DBB{byte_offset}"
    if u in ("WORD", "INT", "S5TIME", "DATE"):
        return f"DB{db_num}.DBW{byte_offset}"
    if u in ("DWORD", "DINT", "REAL", "TIME", "TOD", "TIME_OF_DAY"):
        return f"DB{db_num}.DBD{byte_offset}"
    return f"DB{db_num}.DBB{byte_offset}"


def _decode_bcd_byte(b: int) -> int:
    hi = (b >> 4) & 0x0F
    lo = b & 0x0F
    if hi > 9 or lo > 9:
        return -1
    return hi * 10 + lo


def _decode_s5time(word_val: int) -> str:
    base_idx = (word_val >> 12) & 0x03
    d2 = (word_val >> 8) & 0x0F
    d1 = (word_val >> 4) & 0x0F
    d0 = word_val & 0x0F
    if d2 > 9 or d1 > 9 or d0 > 9:
        return f"W#16#{word_val:04X}"
    count = d2 * 100 + d1 * 10 + d0
    ms = count * _TIME_BASES_MS[base_idx]
    if ms == 0:
        return "S5T#0MS"
    if ms % 1000 == 0:
        return f"S5T#{ms // 1000}S"
    return f"S5T#{ms}MS"


def _decode_scalar_actual(buf: bytes, data_type: str, byte_offset: int, bit_offset: int | None) -> str:
    u = data_type.upper()
    if u == "BOOL":
        if byte_offset >= len(buf) or bit_offset is None:
            return ""
        return "TRUE" if ((buf[byte_offset] >> bit_offset) & 1) else "FALSE"
    if u == "BYTE":
        if byte_offset + 1 > len(buf):
            return ""
        return f"16#{buf[byte_offset]:02X}"
    if u == "CHAR":
        if byte_offset + 1 > len(buf):
            return ""
        b = buf[byte_offset]
        if 32 <= b < 127:
            return f"'{chr(b)}'"
        return f"16#{b:02X}"
    if u == "INT":
        if byte_offset + 2 > len(buf):
            return ""
        return str(struct.unpack_from(">h", buf, byte_offset)[0])
    if u == "WORD":
        if byte_offset + 2 > len(buf):
            return ""
        return f"16#{struct.unpack_from('>H', buf, byte_offset)[0]:04X}"
    if u == "S5TIME":
        if byte_offset + 2 > len(buf):
            return ""
        return _decode_s5time(struct.unpack_from(">H", buf, byte_offset)[0])
    if u == "DATE":
        if byte_offset + 2 > len(buf):
            return ""
        return f"D#{struct.unpack_from('>H', buf, byte_offset)[0]}"
    if u == "DINT":
        if byte_offset + 4 > len(buf):
            return ""
        return str(struct.unpack_from(">i", buf, byte_offset)[0])
    if u == "DWORD":
        if byte_offset + 4 > len(buf):
            return ""
        return f"16#{struct.unpack_from('>I', buf, byte_offset)[0]:08X}"
    if u == "REAL":
        if byte_offset + 4 > len(buf):
            return ""
        val = struct.unpack_from(">f", buf, byte_offset)[0]
        if math.isnan(val) or math.isinf(val):
            return str(val)
        return f"{val:.6g}"
    if u == "TIME":
        if byte_offset + 4 > len(buf):
            return ""
        ms = struct.unpack_from(">i", buf, byte_offset)[0]
        return f"T#{ms}ms"
    if u in ("TOD", "TIME_OF_DAY"):
        if byte_offset + 4 > len(buf):
            return ""
        ms = struct.unpack_from(">I", buf, byte_offset)[0]
        return f"TOD#{ms}ms"
    if u in ("DT", "DATE_AND_TIME"):
        if byte_offset + 8 > len(buf):
            return ""
        vals = [_decode_bcd_byte(buf[byte_offset + i]) for i in range(6)]
        if any(v < 0 for v in vals):
            return "16#" + buf[byte_offset : byte_offset + 8].hex().upper()
        yr = 1900 + vals[0] if vals[0] >= 90 else 2000 + vals[0]
        return f"{yr:04d}-{vals[1]:02d}-{vals[2]:02d}-{vals[3]:02d}:{vals[4]:02d}:{vals[5]:02d}"
    m = _STRING_RE.match(u)
    if m:
        max_len = int(m.group(1)) if m.group(1) else 254
        if byte_offset + 2 + max_len > len(buf):
            return ""
        cur_len = min(buf[byte_offset + 1], max_len)
        raw_str = buf[byte_offset + 2 : byte_offset + 2 + cur_len]
        try:
            text = raw_str.decode("utf-8")
        except UnicodeDecodeError:
            text = raw_str.decode("latin-1", errors="replace")
        return f"'{text}'"
    return ""


def _parse_struct_children(lines: list[str], start_idx: int) -> tuple[list[Any], int]:
    """Parse declarations inside STRUCT ... END_STRUCT into a nested AST."""
    items: list[Any] = []
    idx = start_idx
    n = len(lines)
    while idx < n:
        raw = lines[idx].strip()
        idx += 1
        if not raw:
            continue
        code = _strip_comment_and_semi(raw)
        if not code:
            continue
        upper = code.upper()
        if upper == "END_STRUCT" or upper in _END_SECTION_TOKENS:
            return items, idx
        if upper == "STRUCT":
            sub, idx = _parse_struct_children(lines, idx)
            items.append(("STRUCT", "", sub, ""))
            continue
        m = _DECL_RE.match(raw)
        if not m:
            continue
        name = m.group(1)
        rhs = m.group(2)
        type_str, init_val = _split_type_and_init(rhs)
        t_upper = type_str.upper()
        if t_upper == "STRUCT":
            sub, idx = _parse_struct_children(lines, idx)
            items.append(("STRUCT", name, sub, ""))
            continue
        am = _ARRAY_RE.match(type_str)
        if am:
            lo = int(am.group(1))
            hi = int(am.group(2))
            elem_t = am.group(3).strip()
            if elem_t.upper() == "STRUCT":
                sub, idx = _parse_struct_children(lines, idx)
                items.append(("ARRAY_STRUCT", name, (lo, hi, sub), init_val))
            else:
                items.append(("ARRAY", name, (lo, hi, elem_t), init_val))
            continue
        items.append(("SCALAR", name, type_str, init_val))
    return items, idx


def _parse_sections(raw_text: str) -> list[tuple[str, list[Any]]]:
    """Parse raw STEP 7 interface text into [(section_name, items), ...]."""
    cleaned = "".join(ch for ch in raw_text if ch in ("\r", "\n", "\t") or ord(ch) >= 32)
    lines = [ln.replace("\t", " ").strip() for ln in cleaned.splitlines()]
    sections: list[tuple[str, list[Any]]] = []
    idx = 0
    n = len(lines)
    while idx < n:
        code = _strip_comment_and_semi(lines[idx])
        idx += 1
        if not code:
            continue
        upper = code.upper()
        if upper in _TOP_SECTIONS:
            items: list[Any] = []
            while idx < n:
                sub_raw = lines[idx].strip()
                sub_code = _strip_comment_and_semi(sub_raw)
                sub_upper = sub_code.upper()
                if sub_upper in _TOP_SECTIONS:
                    break
                idx += 1
                if not sub_code:
                    continue
                if sub_upper in _END_SECTION_TOKENS:
                    break
                if sub_upper == "STRUCT":
                    sub_items, idx = _parse_struct_children(lines, idx)
                    items.append(("STRUCT", "", sub_items, ""))
                    continue
                m = _DECL_RE.match(sub_raw)
                if not m:
                    continue
                name = m.group(1)
                rhs = m.group(2)
                type_str, init_val = _split_type_and_init(rhs)
                if type_str.upper() == "STRUCT":
                    sub_items, idx = _parse_struct_children(lines, idx)
                    items.append(("STRUCT", name, sub_items, ""))
                    continue
                am = _ARRAY_RE.match(type_str)
                if am:
                    lo = int(am.group(1))
                    hi = int(am.group(2))
                    elem_t = am.group(3).strip()
                    if elem_t.upper() == "STRUCT":
                        sub_items, idx = _parse_struct_children(lines, idx)
                        items.append(("ARRAY_STRUCT", name, (lo, hi, sub_items), init_val))
                    else:
                        items.append(("ARRAY", name, (lo, hi, elem_t), init_val))
                    continue
                items.append(("SCALAR", name, type_str, init_val))
            if items:
                sections.append((upper, items))
        elif upper == "STRUCT":
            sub_items, idx = _parse_struct_children(lines, idx)
            if sub_items:
                sections.append(("STRUCT", sub_items))
    return sections


def _scalar_size_and_align(data_type: str) -> tuple[int | None, int]:
    u = data_type.strip().upper()
    if u == "BOOL":
        return 0, 1
    if u in ("BYTE", "CHAR"):
        return 1, 1
    if u in ("WORD", "INT", "S5TIME", "DATE"):
        return 2, 2
    if u in ("DWORD", "DINT", "REAL", "TIME", "TOD", "TIME_OF_DAY"):
        return 4, 2
    if u in ("DT", "DATE_AND_TIME"):
        return 8, 2
    m = _STRING_RE.match(u)
    if m:
        max_len = int(m.group(1)) if m.group(1) else 254
        return 2 + max_len, 2
    return None, 2


class _LayoutCursor:
    def __init__(self, db_num: int, raw_mc7: bytes) -> None:
        self.db_num = db_num
        self.raw_mc7 = raw_mc7
        self.byte_offset = 0
        self.bit_offset = 0
        self.fields: list[DbField] = []
        self.aborted = False

    def close_bits(self) -> None:
        if self.bit_offset > 0:
            self.byte_offset += 1
            self.bit_offset = 0

    def align_even(self) -> None:
        self.close_bits()
        if self.byte_offset & 1:
            self.byte_offset += 1

    def emit_scalar(self, section: str, name: str, data_type: str, init_val: str) -> None:
        if self.aborted:
            return
        sz, align = _scalar_size_and_align(data_type)
        if sz is None:
            # Unknown composite/UDT type — emit placeholder and stop exact offset tracking.
            self.align_even()
            self.fields.append(
                DbField(
                    address=_format_address(self.db_num, data_type, self.byte_offset, None),
                    section=section,
                    name=name,
                    data_type=data_type,
                    byte_offset=self.byte_offset,
                    bit_offset=None,
                    initial_value=init_val,
                    actual_value="",
                )
            )
            self.aborted = True
            return
        if sz == 0:  # BOOL
            bo = self.byte_offset
            bito = self.bit_offset
            actual = _decode_scalar_actual(self.raw_mc7, data_type, bo, bito)
            self.fields.append(
                DbField(
                    address=_format_address(self.db_num, data_type, bo, bito),
                    section=section,
                    name=name,
                    data_type=data_type.upper(),
                    byte_offset=bo,
                    bit_offset=bito,
                    initial_value=init_val,
                    actual_value=actual,
                )
            )
            self.bit_offset += 1
            if self.bit_offset >= 8:
                self.bit_offset = 0
                self.byte_offset += 1
            return

        if align >= 2:
            self.align_even()
        else:
            self.close_bits()
        bo = self.byte_offset
        actual = _decode_scalar_actual(self.raw_mc7, data_type, bo, None)
        self.fields.append(
            DbField(
                address=_format_address(self.db_num, data_type, bo, None),
                section=section,
                name=name,
                data_type=data_type.upper(),
                byte_offset=bo,
                bit_offset=None,
                initial_value=init_val,
                actual_value=actual,
            )
        )
        self.byte_offset += sz

    def emit_items(self, section: str, prefix: str, items: list[Any]) -> None:
        for kind, name, payload, init_val in items:
            if self.aborted:
                return
            full_name = f"{prefix}.{name}" if (prefix and name) else (name or prefix)
            if kind == "SCALAR":
                self.emit_scalar(section, full_name, payload, init_val)
            elif kind == "STRUCT":
                self.align_even()
                self.emit_items(section, full_name, payload)
                self.align_even()
            elif kind == "ARRAY":
                lo, hi, elem_t = payload
                count = hi - lo + 1
                self.align_even()
                if count <= 0:
                    continue
                if count > _MAX_ARRAY_EXPAND:
                    start_bo = self.byte_offset
                    self.fields.append(
                        DbField(
                            address=f"DB{self.db_num}.DBB{start_bo}",
                            section=section,
                            name=f"{full_name}[{lo}..{hi}]",
                            data_type=f"ARRAY[{lo}..{hi}] OF {elem_t.upper()}",
                            byte_offset=start_bo,
                            bit_offset=None,
                            initial_value=init_val,
                            actual_value=f"({count} elements)",
                        )
                    )
                    esz, _ = _scalar_size_and_align(elem_t)
                    if esz is None:
                        self.aborted = True
                    elif esz == 0:
                        self.byte_offset += (count + 7) // 8
                    else:
                        self.byte_offset += count * esz
                    self.align_even()
                    continue
                for idx_val in range(lo, hi + 1):
                    self.emit_scalar(section, f"{full_name}[{idx_val}]", elem_t, "")
                self.align_even()
            elif kind == "ARRAY_STRUCT":
                lo, hi, sub_items = payload
                count = hi - lo + 1
                self.align_even()
                if count <= 0:
                    continue
                if count > _MAX_ARRAY_EXPAND:
                    start_bo = self.byte_offset
                    self.fields.append(
                        DbField(
                            address=f"DB{self.db_num}.DBB{start_bo}",
                            section=section,
                            name=f"{full_name}[{lo}..{hi}]",
                            data_type=f"ARRAY[{lo}..{hi}] OF STRUCT",
                            byte_offset=start_bo,
                            bit_offset=None,
                            initial_value=init_val,
                            actual_value=f"({count} structs)",
                        )
                    )
                    self.aborted = True
                    continue
                for idx_val in range(lo, hi + 1):
                    self.align_even()
                    self.emit_items(section, f"{full_name}[{idx_val}]", sub_items)
                    self.align_even()


def decode_db_layout(block: Any, parent_fb: Any = None) -> list[DbField]:
    """Decode STEP 7 DB interface declarations and compiled ``raw_mc7`` actual values.

    Falls back to ``parent_fb``'s interface when an instance DB carries no own
    declaration text. Returns an empty list if no declarations are available.
    """
    raw_text = _extract_raw_interface_text(block)
    if not raw_text and parent_fb is not None:
        raw_text = _extract_raw_interface_text(parent_fb)
    if not raw_text:
        return []

    sections = _parse_sections(raw_text)
    if not sections:
        return []

    db_num = int(getattr(block, "block_number", 0) or 0)
    raw_mc7 = bytes(getattr(block, "raw_mc7", b"") or b"")
    cursor = _LayoutCursor(db_num=db_num, raw_mc7=raw_mc7)
    for sec_name, items in sections:
        cursor.align_even()
        cursor.emit_items(sec_name, "", items)
        cursor.align_even()
    return cursor.fields
