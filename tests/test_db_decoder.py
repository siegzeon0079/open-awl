"""Synthetic clean-room unit tests for STEP 7 DB decoder (A5.12.2)."""

from __future__ import annotations

import struct
from pathlib import Path

from open_awl.db_decoder import decode_db_layout
from open_awl.html_dossier import render_html_dossier
from open_awl.project import CompiledBlock, S7Project
from open_awl.st_export import export_sysmac_bundle
from open_awl.symbols import SymbolTable


def test_per_section_even_byte_alignment_bools() -> None:
    """VAR_INPUT (8 BOOLs) + VAR_OUTPUT (2 BOOLs) + VAR (4 BOOLs) -> 2 + 2 + 2 = 6 bytes."""
    raw_iface = """
VAR_INPUT
  I0 : BOOL;
  I1 : BOOL;
  I2 : BOOL;
  I3 : BOOL;
  I4 : BOOL;
  I5 : BOOL;
  I6 : BOOL;
  I7 : BOOL;
END_VAR
VAR_OUTPUT
  Q0 : BOOL;
  Q1 : BOOL;
END_VAR
VAR
  S0 : BOOL;
  S1 : BOOL;
  S2 : BOOL;
  S3 : BOOL;
END_VAR
"""
    raw_mc7 = bytes([0x81, 0x00, 0x02, 0x00, 0x0A, 0x00])
    blk = CompiledBlock(
        block_type="DB",
        block_number=10,
        title="Inst",
        language="DB",
        raw_interface_text=raw_iface,
        raw_mc7=raw_mc7,
        parent_fb=1,
    )
    fields = decode_db_layout(blk)
    assert len(fields) == 14
    by_name = {f.name: f for f in fields}

    assert by_name["I0"].address == "DB10.DBX0.0"
    assert by_name["I0"].actual_value == "TRUE"
    assert by_name["I7"].address == "DB10.DBX0.7"
    assert by_name["I7"].actual_value == "TRUE"

    assert by_name["Q0"].address == "DB10.DBX2.0"
    assert by_name["Q0"].actual_value == "FALSE"
    assert by_name["Q1"].address == "DB10.DBX2.1"
    assert by_name["Q1"].actual_value == "TRUE"

    assert by_name["S0"].address == "DB10.DBX4.0"
    assert by_name["S1"].actual_value == "TRUE"
    assert by_name["S3"].actual_value == "TRUE"


def test_core_s7_big_endian_scalars() -> None:
    """Verify BOOL, BYTE, CHAR, WORD, INT, DWORD, DINT, REAL, TIME, S5TIME, STRING[10]."""
    raw_iface = """
VAR
  Flag : BOOL := FALSE;
  RawB : BYTE := 16#01;
  Ch : CHAR := 'A';
  WVal : WORD := 16#0001;
  IVal : INT := 10;
  DWVal : DWORD;
  DIVal : DINT;
  RVal : REAL := 1.0;
  TVal : TIME := T#1S;
  S5Val : S5TIME := S5T#500MS;
  StrVal : STRING[10] := 'INIT';
END_VAR
"""
    buf = bytearray()
    buf.append(0x01)                      # 0: Flag (BOOL)
    buf.append(0xAB)                      # 1: RawB (BYTE)
    buf.append(ord("Z"))                  # 2: Ch (CHAR)
    buf.append(0x00)                      # 3: pad to even byte
    buf += struct.pack(">H", 0xCAFE)      # 4..5: WVal (WORD)
    buf += struct.pack(">h", -42)         # 6..7: IVal (INT)
    buf += struct.pack(">I", 0xDEADBEEF)  # 8..11: DWVal (DWORD)
    buf += struct.pack(">i", -123456)     # 12..15: DIVal (DINT)
    buf += struct.pack(">f", 3.25)        # 16..19: RVal (REAL)
    buf += struct.pack(">i", 2500)        # 20..23: TVal (TIME)
    buf += struct.pack(">H", 0x2005)      # 24..25: S5Val (S5TIME: 5 * 1000ms = 5S)
    buf += bytes([10, 5]) + b"HELLO\x00\x00\x00\x00\x00"  # 26..37: STRING[10]

    blk = CompiledBlock(
        block_type="DB",
        block_number=2,
        title="Scalars",
        language="DB",
        raw_interface_text=raw_iface,
        raw_mc7=bytes(buf),
    )
    by_name = {f.name: f for f in decode_db_layout(blk)}

    assert by_name["Flag"].actual_value == "TRUE"
    assert by_name["Flag"].initial_value == "FALSE"
    assert by_name["RawB"].actual_value == "16#AB"
    assert by_name["Ch"].actual_value == "'Z'"
    assert by_name["WVal"].actual_value == "16#CAFE"
    assert by_name["IVal"].actual_value == "-42"
    assert by_name["IVal"].initial_value == "10"
    assert by_name["DWVal"].actual_value == "16#DEADBEEF"
    assert by_name["DIVal"].actual_value == "-123456"
    assert by_name["RVal"].actual_value == "3.25"
    assert by_name["TVal"].actual_value == "T#2500ms"
    assert by_name["S5Val"].actual_value == "S5T#5S"
    assert by_name["StrVal"].actual_value == "'HELLO'"
    assert by_name["StrVal"].initial_value == "'INIT'"


def test_nested_struct_and_arrays() -> None:
    """Nested STRUCT, ARRAY[1..3] OF INT, and ARRAY[0..1] OF STRUCT decode cleanly."""
    raw_iface = """
VAR
  Header : STRUCT
    Ready : BOOL;
    Code : INT;
  END_STRUCT;
  Counts : ARRAY[1..3] OF INT;
  Items : ARRAY[0..1] OF STRUCT
    Active : BOOL;
    Speed : INT;
  END_STRUCT;
END_VAR
"""
    buf = bytearray()
    buf += bytes([0x01, 0x00]) + struct.pack(">h", 7)          # Header (0..3)
    buf += struct.pack(">hhh", 11, 22, 33)                      # Counts (4..9)
    buf += bytes([0x01, 0x00]) + struct.pack(">h", 100)         # Items[0] (10..13)
    buf += bytes([0x00, 0x00]) + struct.pack(">h", 250)         # Items[1] (14..17)

    blk = CompiledBlock(
        block_type="DB",
        block_number=3,
        title="Nested",
        language="DB",
        raw_interface_text=raw_iface,
        raw_mc7=bytes(buf),
    )
    by_name = {f.name: f for f in decode_db_layout(blk)}

    assert by_name["Header.Ready"].actual_value == "TRUE"
    assert by_name["Header.Code"].actual_value == "7"
    assert by_name["Counts[1]"].actual_value == "11"
    assert by_name["Counts[2]"].actual_value == "22"
    assert by_name["Counts[3]"].actual_value == "33"
    assert by_name["Items[0].Active"].actual_value == "TRUE"
    assert by_name["Items[0].Speed"].actual_value == "100"
    assert by_name["Items[1].Active"].actual_value == "FALSE"
    assert by_name["Items[1].Speed"].actual_value == "250"


def test_instance_db_fallback_to_parent_fb_interface() -> None:
    """When an instance DB has no own interface text, fall back to parent_fb."""
    fb1 = CompiledBlock(
        block_type="FB",
        block_number=1,
        title="Motor",
        language="LAD",
        raw_interface_text="VAR_INPUT\n  Start : BOOL;\nEND_VAR\nVAR\n  Speed : INT := 50;\nEND_VAR\n",
    )
    db5 = CompiledBlock(
        block_type="DB",
        block_number=5,
        title="MotorInst",
        language="DB",
        parent_fb=1,
        raw_interface_text="",
        raw_mc7=bytes([0x01, 0x00]) + struct.pack(">h", 75),
    )
    by_name = {f.name: f for f in decode_db_layout(db5, parent_fb=fb1)}
    assert by_name["Start"].actual_value == "TRUE"
    assert by_name["Speed"].initial_value == "50"
    assert by_name["Speed"].actual_value == "75"


def test_html_dossier_and_sysmac_db_values_csv(tmp_path: Path) -> None:
    """HTML dossier embeds dbFields + EN/ES headers; export_sysmac_bundle emits db_values.csv."""
    db1 = CompiledBlock(
        block_type="DB",
        block_number=1,
        title="Params",
        language="DB",
        raw_interface_text="VAR\n  Setpoint : INT := 100;\nEND_VAR\n",
        raw_mc7=struct.pack(">h", 125),
    )
    proj = S7Project(name="DbDemo", source_path="demo.s7p", symbols=SymbolTable(), blocks=[db1])

    html_en = render_html_dossier(proj, lang="en")
    assert "dbFields" in html_en
    assert "DB1.DBW0" in html_en
    assert "Setpoint" in html_en
    assert "Address" in html_en and "Initial" in html_en and "Actual" in html_en

    html_es = render_html_dossier(proj, lang="es")
    assert "Dirección" in html_es and "Inicial" in html_es and "Actual" in html_es

    res = export_sysmac_bundle(proj, tmp_path / "sysmac")
    db_csv = res["db_values_csv"]
    assert db_csv is not None and db_csv.exists()
    text = db_csv.read_text(encoding="utf-8")
    assert "Block,Address,Section,Name,Type,Initial,Actual" in text
    assert "DB 1,DB1.DBW0,VAR,Setpoint,INT,100,125" in text
