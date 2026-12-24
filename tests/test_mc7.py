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
