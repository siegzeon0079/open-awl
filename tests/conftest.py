"""Shared synthetic in-memory builders for DBF, DBT, MC7, and .s7p .zip fixtures."""

from __future__ import annotations

import struct
import zipfile
from pathlib import Path
from typing import Any

import pytest


def build_dbf(
    fields: list[tuple[str, str, int, int]],
    rows: list[tuple[bool, dict[str, Any]]],
    encoding: str = "cp1252",
) -> bytes:
    """Build valid dBase IV (.DBF) bytes in memory.

    Each field is (name, type_char, length, decimals).
    Each row is (deleted_flag, {field_name: value}).
    """
    num_fields = len(fields)
    header_len = 32 + num_fields * 32 + 1
    record_len = 1 + sum(f[2] for f in fields)

    header = bytearray(32)
    header[0] = 0x03  # dBase IV without memo flag requirement for reader
    struct.pack_into("<I", header, 4, len(rows))
    struct.pack_into("<H", header, 8, header_len)
    struct.pack_into("<H", header, 10, record_len)

    field_descs = bytearray()
    for name, ftype, length, decimals in fields:
        desc = bytearray(32)
        name_bytes = name.encode("ascii")[:10]
        desc[: len(name_bytes)] = name_bytes
        desc[11] = ord(ftype)
        desc[16] = length
        desc[17] = decimals
        field_descs.extend(desc)

    out = bytearray()
    out.extend(header)
    out.extend(field_descs)
    out.append(0x0D)  # Header terminator

    for deleted, values in rows:
        out.append(0x2A if deleted else 0x20)
        for name, ftype, length, _decimals in fields:
            val = values.get(name, "")
            if ftype == "M":
                raw = str(int(val)).rjust(length, " ").encode("ascii")
            elif ftype in ("N", "F"):
                raw = ("" if val is None else str(val)).rjust(length, " ").encode("ascii")
            elif ftype == "L":
                raw = (b"T" if val else b"F").ljust(length, b" ")
            else:
                raw = str(val).encode(encoding, errors="replace").ljust(length, b" ")
            out.extend(raw[:length])

    out.append(0x1A)  # EOF
    return bytes(out)


def build_dbt(blocks: dict[int, bytes], block_size: int = 512) -> bytes:
    """Build valid dBase IV (.DBT) memo bytes using 512-byte blocks."""
    max_block = max(blocks.keys(), default=0)
    total_size = (max_block + 1) * block_size
    buf = bytearray(total_size)

    struct.pack_into("<I", buf, 0, max_block + 1)
    struct.pack_into("<H", buf, 20, block_size)

    for block_num, payload in blocks.items():
        offset = block_num * block_size
        # dBase IV memo block header: 0xFFFF0800 + 4-byte LE total length (header + payload)
        buf[offset : offset + 4] = b"\xff\xff\x08\x00"
        struct.pack_into("<I", buf, offset + 4, 8 + len(payload))
        buf[offset + 8 : offset + 8 + len(payload)] = payload

    return bytes(buf)


def sample_mc7_program() -> bytes:
    """Return synthetic MC7 bytecode using verified real STEP 7 V5.x opcodes."""
    parts = [
        bytes([0xC0, 0x00]),              # A I 0.0
        bytes([0xC1, 0x00]),              # A I 0.1
        bytes([0xD0, 0x80]),              # S Q 0.0
        bytes([0x30, 0x0C, 0x20, 0x05]),  # L S5T#5S (timebase 2 = 1s, BCD 005)
        bytes([0x1C, 0x01]),              # SD T 1
        bytes([0xF8, 0x01]),              # A T 1
        bytes([0x30, 0x03, 0x00, 0x0A]),  # L 10
        bytes([0x1B, 0x0C]),              # T MW 12
        bytes([0x65, 0x00]),              # BE
    ]
    return b"".join(parts)


@pytest.fixture()
def synthetic_s7p_zip(tmp_path: Path) -> Path:
    """Create a synthetic Classic STEP 7 project .zip archive."""
    symlist = build_dbf(
        fields=[
            ("_SKZ", "C", 24, 0),
            ("_OPIEC", "C", 16, 0),
            ("_DATATYP", "C", 10, 0),
            ("_COMMENT", "C", 32, 0),
        ],
        rows=[
            (False, {"_SKZ": "StartBtn", "_OPIEC": "E0.0", "_DATATYP": "BOOL", "_COMMENT": "Start button"}),
            (False, {"_SKZ": "MotorRun", "_OPIEC": "A0.0", "_DATATYP": "BOOL", "_COMMENT": "Main motor"}),
            (False, {"_SKZ": "MainCycle", "_OPIEC": "OB1", "_DATATYP": "OB", "_COMMENT": "Main OB"}),
            (True, {"_SKZ": "DeletedTag", "_OPIEC": "M99.0", "_DATATYP": "BOOL", "_COMMENT": "Should skip"}),
        ],
    )

    subblk = build_dbf(
        fields=[
            ("SUBBLKTYP", "N", 4, 0),
            ("BLKNUMBER", "N", 6, 0),
            ("TITLE", "C", 24, 0),
            ("LANG", "C", 10, 0),
            ("MC5CODE", "M", 10, 0),
        ],
        rows=[
            (False, {"SUBBLKTYP": 8, "BLKNUMBER": 1, "TITLE": "Main Cycle", "LANG": "STL", "MC5CODE": 1}),
            (False, {"SUBBLKTYP": 14, "BLKNUMBER": 10, "TITLE": "Seq Stepper", "LANG": "GRAPH", "MC5CODE": 2}),
        ],
    )

    dbt = build_dbt(
        {
            1: sample_mc7_program(),
            2: bytes([0x80, 0x00, 0x00, 0x01, 0x65, 0x00]),  # Includes 1 unknown opcode 0x0001
        }
    )

    scl_source = (
        "FUNCTION FC100 : VOID\n"
        "BEGIN\n"
        "  // Verbatim SCL source\n"
        "END_FUNCTION\n"
    )

    zip_path = tmp_path / "DemoPlant.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("DemoPlant.s7p/YDBs/SYMLIST.DBF", symlist)
        zf.writestr("DemoPlant.s7p/ombstx/offline/00000001/SUBBLK.DBF", subblk)
        zf.writestr("DemoPlant.s7p/ombstx/offline/00000001/SUBBLK.DBT", dbt)
        zf.writestr("DemoPlant.s7p/s7asrcom/00000001/calc.SCL", scl_source)
    return zip_path
