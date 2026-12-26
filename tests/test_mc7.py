"""Tests for open_awl.mc7."""

from __future__ import annotations

from conftest import sample_mc7_program

from open_awl.logic_ast import And, Or, parse_awl_networks
from open_awl.logic_ast import Not as NotNode
from open_awl.mc7 import disassemble, format_s5time
from open_awl.st_export import render_network_st
from open_awl.symbols import SymbolEntry, SymbolTable


def test_disassemble_core_instructions() -> None:
    result = disassemble(sample_mc7_program())
    lines = result.to_awl_lines()
    assert lines == [
        "A      I 0.0",
        "A      I 0.1",
        "S      Q 0.0",
        "L      S5T#5S",
        "SD     T 1",
        "A      T 1",
        "L      10",
        "T      MW 12",
        "BE",
    ]
    assert result.decoded_count == 9
    assert result.unknown_count == 0
    assert result.coverage == 1.0


def test_disassemble_with_symbol_substitution_and_unknown_opcode() -> None:
    symtab = SymbolTable()
    symtab.add(SymbolEntry(symbol="StartBtn", address="I 0.0", data_type="BOOL"))

    bytecode = bytes([0xC0, 0x00, 0x00, 0x01, 0x65, 0x00])
    result = disassemble(bytecode)
    lines = result.to_awl_lines(symtab)

    assert lines[0] == 'A      "StartBtn"'
    assert lines[1] == "// UNKNOWN_MC7: 0001"
    assert lines[2] == "BE"
    assert result.decoded_count == 2
    assert result.unknown_count == 1


def test_s5time_and_control_flow() -> None:
    assert format_s5time(0x2005) == "S5T#5S"
    assert format_s5time(0x0025) == "S5T#250MS"
    bytecode = bytes([
        0x3D, 0x05,              # CALL FC 5 (standalone)
        0x00, 0x00,              # NOP 0
        0x70, 0x0B, 0x00, 0x02,  # JU M000A
        0x65, 0x00,              # BE
    ])
    result = disassemble(bytecode)
    assert result.to_awl_lines() == [
        "CALL   FC 5",
        "NOP    0",
        "JU     M000A",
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
        0x68, 0x1C,                          # CLR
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
        "CLR",
        "NOP    1",
    ]


def test_fb_db_math_counters_and_extended_bits() -> None:
    bytecode = bytes([
        0xFB, 0x7C,              # TAR2
        0xFB, 0x79, 0x00, 0x01,  # OPN DI 1
        0xFE, 0x6F, 0x00, 0x14,  # TAR2 LD 20
        0xFE, 0x0B,              # LAR1 AR2
        0x75, 0x01,              # UC FB 1
        0xFE, 0x6B, 0x00, 0x14,  # LAR2 LD 20
        0x41, 0x50, 0x00, 0x00,  # = DIX 0.0
        0x00, 0x50, 0x00, 0x02,  # A DIX 2.0
        0x79, 0x58, 0x00, 0x20,  # A DIX 32.0
        0x79, 0xD8, 0x00, 0x20,  # = DIX 32.0
        0x42, 0x01,              # L MB 1
        0xFF, 0xF8, 0x00, 0x02,  # JC M002A
        0x6C, 0x01,              # CU C 1
        0x7C, 0x01,              # CD C 1
        0xC8, 0x02,              # O I 2.0
        0xEA, 0x03,              # ON I 3.2
        0x60, 0x10,              # ITD
        0x60, 0x11,              # DTR
        0x60, 0x13,              # SQRT
        0x68, 0x2E,                          # PUSH
        0x68, 0x2C,                          # SAVE
        0x00, 0x14, 0x02, 0x5D,  # A I 605.4
        0x60, 0x04,              # *I
        0x13, 0x16,              # T MW 22
        0x12, 0x16,              # L MW 22
    ])
    result = disassemble(bytecode)
    assert result.unknown_count == 0
    assert result.to_awl_lines() == [
        "TAR2",
        "OPN    DI 1",
        "TAR2   LD 20",
        "LAR1   AR2",
        "UC     FB 1",
        "LAR2   LD 20",
        "=      DIX 0.0",
        "A      DIX 2.0",
        "A      DIX 32.0",
        "=      DIX 32.0",
        "L      MB 1",
        "JC     M002A",
        "CU     C 1",
        "CD     C 1",
        "O      I 2.0",
        "ON     I 3.2",
        "ITD",
        "DTR",
        "SQRT",
        "PUSH",
        "SAVE",
        "A      I 605.4",
        "*I",
        "T      MW 22",
        "L      MW 22",
    ]


def test_instance_db_load_transfer_opcodes() -> None:
    bytecode = bytes([
        0x7E, 0x51, 0x00, 0x04,  # L DIB 4
        0x7E, 0x52, 0x00, 0x0A,  # L DIW 10
        0x7E, 0x53, 0x01, 0x00,  # L DID 256
        0x7E, 0x55, 0x00, 0x06,  # T DIB 6
        0x7E, 0x56, 0x00, 0x0C,  # T DIW 12
        0x7E, 0x57, 0x02, 0x00,  # T DID 512
    ])
    result = disassemble(bytecode)
    assert result.unknown_count == 0
    assert result.to_awl_lines() == [
        "L      DIB 4",
        "L      DIW 10",
        "L      DID 256",
        "T      DIB 6",
        "T      DIW 12",
        "T      DID 512",
    ]


def test_standalone_or_and_accumulator_control_opcodes() -> None:
    bytecode = bytes([
        0x83, 0x03,              # A M 3.3
        0xE7, 0x3B,              # AN I 59.7
        0x82, 0x28,              # A M 40.2
        0xFB, 0x00,              # O
        0x83, 0x03,              # A M 3.3
        0xC7, 0x3B,              # A I 59.7
        0x99, 0xBB,              # = M 187.1
        0x68, 0x1C,              # CLR
        0x68, 0x2C,              # SAVE
        0x68, 0x2D,              # NOT
        0x68, 0x2E,              # PUSH
    ])
    result = disassemble(bytecode)
    lines = result.to_awl_lines()
    assert lines[3] == "O"
    assert lines[7:] == ["CLR", "SAVE", "NOT", "PUSH"]

    awl = "NETWORK\n" + "\n".join(f"      {line}" for line in lines[:7])
    network = parse_awl_networks(awl)[0]
    condition = network.rungs[0].condition
    assert isinstance(condition, Or)
    assert all(isinstance(branch, And) for branch in condition.children)
    assert not any(isinstance(node, NotNode) for node in condition.children)

    st = render_network_st(network)
    assert "(M 3.3 AND NOT I 59.7 AND M 40.2) OR (M 3.3 AND I 59.7)" in st


def test_iec_time_load_and_dint_comparisons() -> None:
    bytecode = bytes([
        0x38, 0x09, 0x00, 0x00, 0x0B, 0xB8,  # L T#3000ms (must not mis-step into 0x0BB8)
        0x39, 0x20,                          # >D
        0x39, 0x40,                          # <D
        0x39, 0x60,                          # <>D
        0x39, 0x80,                          # ==D
        0x39, 0xA0,                          # >=D
        0x39, 0xC0,                          # <=D
    ])
    result = disassemble(bytecode)
    assert result.unknown_count == 0
    assert result.to_awl_lines() == [
        "L      T#3000ms",
        ">D",
        "<D",
        "<>D",
        "==D",
        ">=D",
        "<=D",
    ]


def test_s7graph_prologue_opcodes() -> None:
    bytecode = bytes([
        0x28, 0x00,                          # L 0
        0x28, 0x2A,                          # L 42
        0xFE, 0x03, 0x00, 0x00, 0x45, 0x70,  # LAR1 P#2222.0
        0xFE, 0x03, 0x83, 0x00, 0x00, 0x50,  # LAR1 P#M 10.0
        0x30, 0x07, 0x0A, 0xB0,              # L W#16#0AB0
    ])
    result = disassemble(bytecode)
    assert result.unknown_count == 0
    assert result.to_awl_lines() == [
        "L      0",
        "L      42",
        "LAR1   P#2222.0",
        "LAR1   P#M 10.0",
        "L      W#16#0AB0",
    ]
