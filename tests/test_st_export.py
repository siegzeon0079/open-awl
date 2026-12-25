"""Unit tests for IEC 61131-3 ST translator and Sysmac Studio exporter (A5.8.1)."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from open_awl import export_sysmac_bundle, render_network_st
from open_awl.logic_ast import parse_awl_networks
from open_awl.mc7 import DisassemblyResult, Instruction
from open_awl.project import CompiledBlock, S7Project
from open_awl.st_export import export_sysmac_variables_csv, render_block_st
from open_awl.symbols import SymbolEntry, SymbolTable


def test_st_boolean_expr_and_coils() -> None:
    awl = """
NETWORK
TITLE = Interlock Logic
      A      I 0.0
      AN     I 0.1
      O
      A(
      O      I 0.2
      O      I 0.3
      )
      NOT
      =      Q 0.0
      A      M 0.0
      S      Q 0.1
      A      M 0.1
      R      Q 0.2
"""
    nw = parse_awl_networks(awl)[0]
    st = render_network_st(nw)
    assert "(* Network 01 — Interlock Logic *)" in st
    assert "Q 0.0 := (I 0.0 AND NOT I 0.1) OR NOT (I 0.2 OR I 0.3);" in st
    assert "IF M 0.0 THEN" in st
    assert "    Q 0.1 := TRUE;" in st
    assert "IF M 0.1 THEN" in st
    assert "    Q 0.2 := FALSE;" in st
    assert "END_IF;" in st


def test_st_xor_expression() -> None:
    awl = """
NETWORK
TITLE = Parity Check
      X      I 0.0
      X      I 0.1
      =      Q 0.0
"""
    nw = parse_awl_networks(awl)[0]
    st = render_network_st(nw)
    assert "Q 0.0 := I 0.0 XOR I 0.1;" in st


def test_st_edge_contacts_fp_fn() -> None:
    awl = """
NETWORK
TITLE = Edges
      A      I 0.0
      FP     M 10.0
      =      Q 0.0
      A      I 0.1
      FN     M 10.1
      =      Q 0.1
"""
    nw = parse_awl_networks(awl)[0]
    st = render_network_st(nw)
    assert "R_TRIG_M_10_0(CLK := M 10.0);" in st
    assert "Q 0.0 := I 0.0 AND R_TRIG_M_10_0.Q;" in st
    assert "F_TRIG_M_10_1(CLK := M 10.1);" in st
    assert "Q 0.1 := I 0.1 AND F_TRIG_M_10_1.Q;" in st


def test_st_compare_box_int_dint_real() -> None:
    awl = """
NETWORK
TITLE = Comparators
      L      MW 10
      L      100
      ==I
      L      MD 20
      L      1000
      <>D
      L      "TempReal"
      L      50.5
      >=R
      =      Q 0.0
"""
    nw = parse_awl_networks(awl)[0]
    st = render_network_st(nw)
    assert "MW 10 = 100" in st
    assert "MD 20 <> 1000" in st
    assert "TempReal >= 50.5" in st
    assert "Q 0.0 :=" in st


def test_st_timer_box_variants_and_s5t_conversion() -> None:
    awl = """
NETWORK
TITLE = Timers
      A      I 0.0
      L      S5T#5S
      SD     T 1
      A      I 0.1
      L      S5T#2M30S
      SF     T 2
      A      I 0.2
      L      S5T#500MS
      SP     T 3
      A      I 0.3
      L      S5T#10S
      SS     T 4
"""
    nw = parse_awl_networks(awl)[0]
    st = render_network_st(nw)
    assert "TON_T_1(IN := I 0.0, PT := T#5S);" in st
    assert "TOF_T_2(IN := I 0.1, PT := T#2M30S);" in st
    assert "TP_T_3(IN := I 0.2, PT := T#500MS);" in st
    assert "TON_T_4(IN := I 0.3, PT := T#10S);" in st
    assert "S7 SS" in st


def test_st_counter_box_cu_cd_s() -> None:
    awl = """
NETWORK
TITLE = Counters
      A      I 0.0
      CU     C 1
      A      I 0.1
      CD     C 2
      A      I 0.2
      L      C#25
      S      C 3
"""
    nw = parse_awl_networks(awl)[0]
    st = render_network_st(nw)
    assert "CTU_C_1(CU := I 0.0, R := FALSE, PV := 0);" in st
    assert "CTD_C_2(CD := I 0.1, LD := FALSE, PV := 0);" in st
    assert "IF I 0.2 THEN" in st
    assert "    C 3.CV := 25;" in st


def test_st_non_graphical_stl_fallback() -> None:
    awl = """
NETWORK
TITLE = Pointer Logic
      LAR1   P#0.0
      T      MW 0
"""
    nw = parse_awl_networks(awl)[0]
    assert nw.is_graphical is False
    st = render_network_st(nw)
    assert "Non-graphical STL network — review manually" in st
    assert "LAR1   P#0.0" in st
    assert "(*" in st and "*)" in st


def test_sysmac_variables_csv_mapping() -> None:
    symbols = SymbolTable()
    for sym, addr, dtype, cmt in [
        ("Start_PB", "I 0.0", "BOOL", "Start button"),
        ("Speed_Raw", "IW 2", "INT", "Raw speed"),
        ("Cycle_Timer", "T 1", "S5TIME", "Phase duration"),
        ("Part_Timer", "T 2", "TIMER", "Legacy timer"),
        ("Part_Cnt", "C 1", "COUNTER", "Part counter"),
        ("Temp_Real", "MD 10", "REAL", "Temperature"),
    ]:
        symbols.add(SymbolEntry(symbol=sym, address=addr, data_type=dtype, comment=cmt))

    csv_text = export_sysmac_variables_csv(symbols)
    rows = list(csv.reader(io.StringIO(csv_text)))
    assert rows[0] == ["Name", "DataType", "AT", "Retain", "Comment"]
    by_name = {r[0]: r for r in rows[1:]}
    assert by_name["Start_PB"][1] == "BOOL"
    assert by_name["Speed_Raw"][1] == "INT"
    assert by_name["Cycle_Timer"][1] == "TIME"
    assert by_name["Part_Timer"][1] == "TIME"
    assert by_name["Part_Cnt"][1] == "UINT"
    assert by_name["Temp_Real"][1] == "REAL"


def test_render_block_st_and_export_sysmac_bundle(tmp_path: Path) -> None:
    symbols = SymbolTable()
    symbols.add(SymbolEntry(symbol="StartPB", address="I 0.0", data_type="BOOL"))
    symbols.add(SymbolEntry(symbol="MotorQ", address="Q 0.0", data_type="BOOL"))
    ins = [
        Instruction(offset=0, raw=b"\x80\x00", mnemonic="A", operand="I 0.0"),
        Instruction(offset=2, raw=b"\xA0\x00", mnemonic="=", operand="Q 0.0"),
        Instruction(offset=4, raw=b"\x65\x00", mnemonic="BE"),
    ]
    blk = CompiledBlock(
        block_type="FC",
        block_number=1,
        title="MotorCtrl",
        language="LAD",
        disassembly=DisassemblyResult(instructions=ins, decoded_count=3, unknown_count=0),
        network_lengths=[6],
    )
    st_text = render_block_st(blk, symbols)
    assert "Block: FC 1 — MotorCtrl" in st_text
    assert "MotorQ := StartPB;" in st_text

    proj = S7Project(name="SysmacDemo", source_path="synthetic://sysmac", symbols=symbols, blocks=[blk])
    res = export_sysmac_bundle(proj, tmp_path / "sysmac_out")
    assert res["variables_csv"].exists()
    assert len(res["st_files"]) == 1
    assert "MotorQ := StartPB;" in res["st_files"][0].read_text(encoding="utf-8")
