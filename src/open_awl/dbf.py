"""Pure-Python dBase IV (.DBF) table reader and .DBT 512-byte memo block reader."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
from typing import Any

DEFAULT_MEMO_BLOCK_SIZE = 512
_DBASE_EOF = 0x1A
_DELETED_FLAG = 0x2A  # '*'
_DBASE4_MEMO_MAGIC = b"\xff\xff\x08\x00"


def decode_text(raw: bytes) -> str:
    """Decode bytes gracefully using CP1252 with Latin-1 fallback."""
    cleaned = raw.rstrip(b"\x00 ")
    try:
        return cleaned.decode("cp1252")
    except UnicodeDecodeError:
        return cleaned.decode("latin-1", errors="replace")


@dataclass(frozen=True)
class DbfField:
    """Metadata for a single dBase IV column."""

    name: str
    field_type: str
    length: int
    decimals: int


@dataclass
class DbfTable:
    """Parsed dBase IV table containing field definitions and live records."""

    version: int
    fields: list[DbfField]
    records: list[dict[str, Any]]

    @property
    def field_names(self) -> list[str]:
        return [f.name for f in self.fields]


class DbtReader:
    """Reader for dBase IV .DBT memo files using 512-byte blocks."""

    def __init__(self, data: bytes, block_size: int = DEFAULT_MEMO_BLOCK_SIZE) -> None:
        self._data = data
        self._block_size = block_size
        if len(data) >= 22:
            header_block_size = struct.unpack_from("<H", data, 20)[0]
            if header_block_size >= 512 and header_block_size % 512 == 0:
                self._block_size = header_block_size

    @classmethod
    def from_path(cls, path: str | Path) -> "DbtReader":
        return cls(Path(path).read_bytes())

    @property
    def block_size(self) -> int:
        return self._block_size

    def read_raw(self, block_number: int) -> bytes:
        """Read raw binary payload from a memo block number (1-based)."""
        if block_number <= 0:
            return b""
        offset = block_number * self._block_size
        if offset >= len(self._data):
            return b""

        chunk = self._data[offset:]
        # dBase IV memo block header: 4-byte marker (0xFFFF0800) + 4-byte LE total length
        if len(chunk) >= 8 and chunk[:4] == _DBASE4_MEMO_MAGIC:
            total_len = struct.unpack_from("<I", chunk, 4)[0]
            if total_len >= 8:
                payload_end = min(total_len, len(chunk))
                return chunk[8:payload_end]
            return b""

        # Fallback: scan for dBase EOF marker (0x1A) or return the single block
        eof_pos = chunk.find(bytes([_DBASE_EOF]))
        if eof_pos != -1:
            return chunk[:eof_pos]
        return chunk[: self._block_size]

    def read_text(self, block_number: int) -> str:
        """Read and decode a text memo block."""
        return decode_text(self.read_raw(block_number))


def _parse_field_value(field: DbfField, raw: bytes) -> Any:
    ftype = field.field_type
    if ftype == "C":
        return decode_text(raw)
    if ftype == "M":
        # dBase IV memo pointer is stored as a 10-char ASCII block number (or 4-byte LE int in variants)
        text = decode_text(raw).strip()
        if text.isdigit():
            return int(text)
        if field.length == 4:
            return struct.unpack("<I", raw)[0]
        return 0
    if ftype in ("N", "F"):
        text = decode_text(raw).strip()
        if not text:
            return None
        try:
            if "." in text or ftype == "F" or field.decimals > 0:
                return float(text)
            return int(text)
        except ValueError:
            return text
    if ftype == "I" and len(raw) == 4:
        return struct.unpack("<i", raw)[0]
    if ftype == "B" and len(raw) == 8:
        return struct.unpack("<d", raw)[0]
    if ftype == "L":
        ch = decode_text(raw).strip().upper()
        if ch in ("T", "Y"):
            return True
        if ch in ("F", "N"):
            return False
        return None
    if ftype == "D":
        return decode_text(raw).strip()
    return decode_text(raw)


def parse_dbf_bytes(data: bytes) -> DbfTable:
    """Parse dBase IV table bytes into a DbfTable, skipping deleted ('*') records."""
    if len(data) < 32:
        raise ValueError("DBF data is too short to contain a valid 32-byte header")

    version = data[0]
    num_records = struct.unpack_from("<I", data, 4)[0]
    header_len = struct.unpack_from("<H", data, 8)[0]
    record_len = struct.unpack_from("<H", data, 10)[0]

    if header_len > len(data):
        raise ValueError(
            f"DBF header length ({header_len}) exceeds data length ({len(data)})"
        )

    fields: list[DbfField] = []
    pos = 32
    while pos < header_len:
        if data[pos] == 0x0D:
            break
        if pos + 32 > header_len:
            break
        raw_name = data[pos : pos + 11].split(b"\x00", 1)[0]
        name = decode_text(raw_name).strip()
        ftype = chr(data[pos + 11]).upper()
        length = data[pos + 16]
        decimals = data[pos + 17]
        fields.append(DbfField(name=name, field_type=ftype, length=length, decimals=decimals))
        pos += 32

    records: list[dict[str, Any]] = []
    if record_len <= 0:
        return DbfTable(version=version, fields=fields, records=records)

    rec_pos = header_len
    for _ in range(num_records):
        if rec_pos >= len(data):
            break
        if data[rec_pos] == _DBASE_EOF:
            break
        if rec_pos + record_len > len(data):
            break

        deletion_flag = data[rec_pos]
        if deletion_flag != _DELETED_FLAG:
            record: dict[str, Any] = {}
            offset = rec_pos + 1
            for field in fields:
                raw_val = data[offset : offset + field.length]
                record[field.name] = _parse_field_value(field, raw_val)
                offset += field.length
            records.append(record)

        rec_pos += record_len

    return DbfTable(version=version, fields=fields, records=records)


def read_dbf(path: str | Path) -> DbfTable:
    """Read and parse a dBase IV .DBF file from disk."""
    return parse_dbf_bytes(Path(path).read_bytes())
