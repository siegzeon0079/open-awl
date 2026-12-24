"""Tests for open_awl.mc7."""

from __future__ import annotations

from open_awl.mc7 import disassemble, format_s5time
from open_awl.symbols import SymbolEntry, SymbolTable

from conftest import sample_mc7_program


def test_disassemble_core_instructions() -> None:
    result = disassemble(sample_mc7_program())
    lines = result.to_awl_lines()
    assert lines == [
        "A      I 0.0",
        "A      I 0.1",
        "=      Q 0.0",
        "L      S5T#5S",
        "SD     T 1",
        "L      MW 10",
        "L      W#16#000A",
        "+I",
        "T      MW 12",
        "BE",
    ]
    assert result.decoded_count == 10
    assert result.unknown_count == 0
    assert result.coverage == 1.0


def test_disassemble_with_symbol_substitution_and_unknown_opcode() -> None:
    symtab = SymbolTable()
    symtab.add(SymbolEntry(symbol="StartBtn", address="I 0.0", data_type="BOOL"))

    bytecode = bytes([0x80, 0x00, 0xD9, 0xFE, 0x65, 0x00])
    result = disassemble(bytecode)
    lines = result.to_awl_lines(symtab)

    assert lines[0] == 'A      "StartBtn"'
    assert lines[1] == "// UNKNOWN_MC7: D9FE"
    assert lines[2] == "BE"
    assert result.decoded_count == 2
    assert result.unknown_count == 1


def test_s5time_and_control_flow() -> None:
    assert format_s5time(0x2005) == "S5T#5S"
    assert format_s5time(0x0025) == "S5T#250MS"
    bytecode = bytes([
        0xFB, 0x10, 0x00, 0x05,  # CALL FC 5
        0xFB, 0x00, 0x00, 0x02,  # JU M000A
        0x00, 0x00,              # NOP 0
        0x65, 0x00,              # BE
    ])
    result = disassemble(bytecode)
    assert result.to_awl_lines() == [
        "CALL   FC 5",
        "JU     M000A",
        "NOP    0",
        "BE",
    ]


def test_real_s7_mc7_opcodes_and_local_temps() -> None:
    bytecode = bytes([
        0x68, 0x1D,                          # SET
        0x30, 0x03, 0x00, 0x01,              # L 1
        0x7E, 0x66, 0x00, 0x02,              # T LW 2
        0x7E, 0x62, 0x00, 0x02,              # L LW 2
        0x59, 0x00,                          # -I
        0x60, 0x01,                          # MOD
        0x70, 0x02,                          # TAK
        0x21, 0x80,                          # ==I
        0xFF, 0xB8, 0x00, 0x04,              # JCN M001E
        0x38, 0x01, 0x40, 0x00, 0x00, 0x00,  # L 2
        0x60, 0x07,                          # *R
        0x30, 0x0C, 0x20, 0x05,              # L S5T#5S
        0x1C, 0x01,                          # SD T 1
        0xF8, 0x01,                          # A T 1
        0xFB, 0xC2, 0x00, 0x02,              # L P#W 2
        0xFB, 0xC6, 0x00, 0x04,              # T P#W 4
        0x3D, 0x01,                          # CALL FC 1
        0x10, 0x03,                          # BLD 3
        0x41, 0x60, 0x00, 0x14,              # = L 20.0
        0x68, 0x1C,                          # SAVE
        0xFF, 0xFF,                          # NOP 1
    ])
    result = disassemble(bytecode)
    assert result.unknown_count == 0
    assert result.to_awl_lines() == [
        "SET",
        "L      1",
        "T      LW 2",
        "L      LW 2",
        "-I",
        "MOD",
        "TAK",
        "==I",
        "JCN    M001E",
        "L      2",
        "*R",
        "L      S5T#5S",
        "SD     T 1",
        "A      T 1",
        "L      P#W 2",
        "T      P#W 4",
        "CALL   FC 1",
        "BLD    3",
        "=      L 20.0",
        "SAVE",
        "NOP    1",
    ]
