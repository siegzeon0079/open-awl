"""Tests for clean-room S7-GRAPH SFC reconstruction, JL opcode, CLI, emitter, and dossier SVG."""

from __future__ import annotations

import json
import struct
from pathlib import Path

from open_awl.cli import main as cli_main
from open_awl.emitter import export_project
from open_awl.graph import parse_s7_graph
from open_awl.html_dossier import render_html_dossier
from open_awl.mc7 import disassemble
from open_awl.project import CompiledBlock, S7Project
from open_awl.symbols import SymbolEntry, SymbolTable


def _build_name_rec(name: str, num: int) -> bytes:
    payload = f"( {name} {num:04d}".encode("cp1252")
    return b"\x06\x07\x00\x08\x00\x06\x00\x00" + bytes([0x00, len(payload), 0x00, 0x01, 0x00, 0x80]) + payload


def _build_comment_rec(name: str, comment: str) -> bytes:
    body = f"{name}@{comment}".encode("cp1252")
    return b"\x07\x00" + bytes([len(body)]) + b"\x00\x06\x00" + body


def _build_prueba_style_mc7() -> bytes:
    """Build synthetic MC5CODE with two 0x7009 JL tables and JU rel*2 targets."""
    buf = bytearray()
    # Transition JL table (T_CNT + 1 = 6 entries) at offset 0x0000
    t_jl_pos = len(buf)
    buf += struct.pack(">HH", 0x7009, 6)
    t_entries_pos = [len(buf) + i * 4 for i in range(6)]
    buf += b"\x00" * (6 * 4)

    # Step JL table (S_CNT + 1 = 5 entries)
    buf += struct.pack(">HH", 0x7009, 5)
    s_entries_pos = [len(buf) + i * 4 for i in range(5)]
    buf += b"\x00" * (5 * 4)

    # Exit BE
    exit_pos = len(buf)
    buf += bytes([0x65, 0x00])

    # Transition segments (1..5): A I0.0..I0.4; = DIX 394.0; A DIX 394.0; BE
    t_targets = [exit_pos]
    for idx in range(5):
        t_targets.append(len(buf))
        buf += bytes([0xC0 + idx, 0x00])           # A I 0.<idx>
        buf += bytes([0x41, 0x50, 0x01, 0x8A])     # = DIX 394.0 (boilerplate)
        buf += bytes([0x00, 0x50, 0x01, 0x8A])     # A DIX 394.0 (boilerplate)
        buf += bytes([0x65, 0x00])                 # BE

    # Step segments (1..4)
    s_targets = [exit_pos]
    for idx in range(4):
        s_targets.append(len(buf))
        if idx == 0:
            buf += bytes([0x68, 0x1C, 0x65, 0x00])  # SAVE; BE (no action)
        else:
            buf += bytes([0xD0, 0x80 + idx - 1, 0x65, 0x00])  # S Q (idx-1).0; BE

    # Patch JU (0x700B rel_i16 where target = e_pos + rel*2)
    for e_pos, tgt in zip(t_entries_pos, t_targets):
        struct.pack_into(">Hh", buf, e_pos, 0x700B, (tgt - e_pos) // 2)
    for e_pos, tgt in zip(s_entries_pos, s_targets):
        struct.pack_into(">Hh", buf, e_pos, 0x700B, (tgt - e_pos) // 2)

    assert t_jl_pos == 0
    return bytes(buf)


def test_jl_opcode_disassembly() -> None:
    raw = bytes([0x70, 0x09, 0x00, 0x06, 0x65, 0x00])
    dis = disassemble(raw)
    assert dis.unknown_count == 0
    assert dis.decoded_count == 2
    assert dis.instructions[0].mnemonic == "JL"
    assert dis.instructions[0].operand == "6"


def test_parse_s7_graph_single_chain_alt_and_loop() -> None:
    symbols = SymbolTable()
    symbols.add(SymbolEntry(symbol="StartPB", address="I 0.0", data_type="BOOL"))
    symbols.add(SymbolEntry(symbol="LampA", address="Q 0.0", data_type="BOOL"))

    iface = """
VAR
  SINI : ARRAY  [0 .. 2 ] OF BYTE  := B#16#2, B#16#1;
  LSTT : ARRAY  [0 .. 5 ] OF BYTE  := B#16#0, B#16#0, B#16#0, B#16#1, B#16#0, B#16#1;
  ATAB : ARRAY  [0 .. 5 ] OF BYTE  := B#16#0, B#16#4, B#16#2, B#16#3, B#16#1, B#16#5;
  PSTT : ARRAY  [0 .. 5 ] OF BYTE  := B#16#0, B#16#1, B#16#2, B#16#3, B#16#1, B#16#4;
  NSTT : ARRAY  [0 .. 5 ] OF BYTE  := B#16#1, B#16#2, B#16#3, B#16#1, B#16#4, B#16#1;
  PTTS : ARRAY  [0 .. 4 ] OF BYTE  := B#16#0, B#16#0, B#16#1, B#16#2, B#16#4;
  NTTS : ARRAY  [0 .. 4 ] OF BYTE  := B#16#0, B#16#1, B#16#2, B#16#3, B#16#5;
  T_CNT : BYTE  := B#16#5;
  S_CNT : BYTE  := B#16#4;
  SQ_CNT : BYTE  := B#16#1;
END_VAR
"""
    names_mc5 = b"".join([
        _build_name_rec("G7T_0", 0),
        _build_name_rec("Trans1", 1),
        _build_name_rec("Trans2", 2),
        _build_name_rec("Trans3", 3),
        _build_name_rec("Trans4", 4),
        _build_name_rec("Trans5", 5),
        _build_name_rec("G7S_0", 0),
        _build_comment_rec("Idle", "Initial step"),
        _build_name_rec("Idle", 1),
        _build_comment_rec("MoveR", "Move right"),
        _build_name_rec("MoveR", 2),
        _build_comment_rec("MoveL", "Move left"),
        _build_name_rec("MoveL", 3),
        _build_name_rec("Step4", 4),
    ])
    names_ssb = b"\x03\x11\x00S7GRAPH V4 FB\x00Demo Sequence\x00"
    raw_mc7 = _build_prueba_style_mc7()

    seq = parse_s7_graph(
        iface,
        names_mc5=names_mc5,
        names_ssb=names_ssb,
        raw_mc7=raw_mc7,
        symbols=symbols,
        block_label="FB 1",
    )
    assert seq is not None
    assert seq.title == "Demo Sequence"
    assert seq.step_count == 4
    assert seq.transition_count == 5
    assert seq.initial_steps == [1]
    assert seq.steps[0].name == "Idle"
    assert seq.steps[0].comment == "Initial step"
    assert seq.steps[0].is_initial is True
    assert seq.steps[1].name == "MoveR"
    assert '"LampA"' in " ".join(seq.steps[1].actions_summary)

    # Transition 1 condition has StartPB substituted and DIX 394.0 boilerplate stripped
    t1 = seq.transitions[0]
    assert t1.name == "Trans1"
    assert '"StartPB"' in t1.condition_summary
    assert "394.0" not in t1.condition_summary
    assert t1.is_alt_branch is True
    assert t1.alt_partner == 4

    # Transition 3 & 5 are loops
    assert seq.transitions[2].is_loop is True
    assert seq.transitions[4].is_loop is True

    # Renderers
    d = seq.to_dict()
    assert len(d["steps"]) == 4
    assert len(d["transitions"]) == 5
    md = seq.to_markdown()
    assert "```mermaid" in md
    assert "flowchart TD" in md
    svg = seq.to_svg()
    assert "<svg" in svg
    assert "Idle" in svg


def test_parse_s7_graph_multi_chain_and_graceful_none() -> None:
    assert parse_s7_graph("VAR x : INT; END_VAR") is None

    iface = """
VAR
  SINI : ARRAY [0 .. 3] OF BYTE := B#16#3, B#16#1, B#16#3;
  PSTT : ARRAY [0 .. 4] OF BYTE := B#16#0, B#16#1, B#16#2, B#16#3, B#16#4;
  NSTT : ARRAY [0 .. 4] OF BYTE := B#16#0, B#16#2, B#16#1, B#16#4, B#16#3;
  LSTT : ARRAY [0 .. 4] OF BYTE := B#16#0, B#16#0, B#16#1, B#16#0, B#16#3;
  T_CNT : BYTE := B#16#4;
  S_CNT : BYTE := B#16#4;
  SQ_CNT : BYTE := B#16#2;
END_VAR
"""
    seq = parse_s7_graph(iface, block_label="FB 2")
    assert seq is not None
    assert len(seq.chains) == 2
    assert seq.chains[0].step_indices == [1, 2]
    assert seq.chains[1].step_indices == [3, 4]
    assert seq.steps[0].name == "S1"
    assert seq.transitions[0].name == "T1"


def test_emitter_and_dossier_s7_graph(tmp_path: Path) -> None:
    iface = """
VAR
  SINI : ARRAY [0 .. 2] OF BYTE := B#16#2, B#16#1;
  PSTT : ARRAY [0 .. 2] OF BYTE := B#16#0, B#16#1, B#16#2;
  NSTT : ARRAY [0 .. 2] OF BYTE := B#16#0, B#16#2, B#16#1;
  LSTT : ARRAY [0 .. 2] OF BYTE := B#16#0, B#16#0, B#16#1;
  T_CNT : BYTE := B#16#2;
  S_CNT : BYTE := B#16#2;
  SQ_CNT : BYTE := B#16#1;
END_VAR
"""
    seq = parse_s7_graph(iface, block_label="FB 1")
    blk = CompiledBlock(
        block_type="FB",
        block_number=1,
        title="Seq",
        language="S7-GRAPH",
        is_s7_graph=True,
        flags=["S7-GRAPH"],
        s7_graph=seq,
    )
    proj = S7Project(name="GraphDemo", source_path="synthetic://g", blocks=[blk])

    summary = export_project(proj, tmp_path / "exp")
    assert (tmp_path / "exp" / "graph" / "FB_1.md").exists()
    assert (tmp_path / "exp" / "graph" / "FB_1.svg").exists()
    report = json.loads(summary.report_json.read_text(encoding="utf-8"))
    assert report["blocks"][0]["s7_graph"]["steps"] == 2
    assert report["blocks"][0]["s7_graph"]["transitions"] == 2

    html = render_html_dossier(proj, lang="en")
    assert "graph-panel" in html
    assert "Steps & Transitions Table (S7-GRAPH)" in html
    assert "Tabla de Pasos y Transiciones (S7-GRAPH)" in html
    assert "<svg" in html


def test_cli_graph_no_graph_returns_nonzero(synthetic_s7p_zip: Path) -> None:
    assert cli_main(["graph", str(synthetic_s7p_zip)]) == 1


def test_xref_includes_decoded_s7_graph_tags() -> None:
    from open_awl.xref import build_xref

    symbols = SymbolTable()
    symbols.add(SymbolEntry(symbol="StartPB", address="I 0.0", data_type="BOOL"))
    symbols.add(SymbolEntry(symbol="LampA", address="Q 0.0", data_type="BOOL"))

    iface = """
VAR
  SINI : ARRAY [0 .. 2] OF BYTE := B#16#2, B#16#1;
  PSTT : ARRAY [0 .. 5] OF BYTE := B#16#0, B#16#1, B#16#2, B#16#3, B#16#1, B#16#4;
  NSTT : ARRAY [0 .. 5] OF BYTE := B#16#1, B#16#2, B#16#3, B#16#1, B#16#4, B#16#1;
  LSTT : ARRAY [0 .. 5] OF BYTE := B#16#0, B#16#0, B#16#0, B#16#1, B#16#0, B#16#1;
  T_CNT : BYTE := B#16#5;
  S_CNT : BYTE := B#16#4;
  SQ_CNT : BYTE := B#16#1;
END_VAR
"""
    names_mc5 = b"".join([
        _build_name_rec("G7T_0", 0),
        _build_name_rec("Trans1", 1),
        _build_name_rec("G7S_0", 0),
        _build_name_rec("Idle", 1),
        _build_name_rec("MoveR", 2),
    ])
    seq = parse_s7_graph(
        iface,
        names_mc5=names_mc5,
        raw_mc7=_build_prueba_style_mc7(),
        symbols=symbols,
        block_label="FB 1",
    )
    blk = CompiledBlock(
        block_type="FB",
        block_number=1,
        language="S7-GRAPH",
        is_s7_graph=True,
        flags=["S7-GRAPH"],
        s7_graph=seq,
    )
    proj = S7Project(name="GraphXref", source_path="synthetic://gx", symbols=symbols, blocks=[blk])
    xref = build_xref(proj)
    assert any(e.tag == "StartPB" and e.access == "READ" and e.network == "T1 (Trans1)" for e in xref.entries)
    assert any(e.tag == "LampA" and e.access == "WRITE" and e.network == "S2 (MoveR)" for e in xref.entries)
    assert not any("394.0" in e.address for e in xref.entries)


def test_render_graph_sheet_svg_and_export_graph_all(tmp_path: Path) -> None:
    from open_awl.graph import render_graph_sheet_svg

    empty_proj = S7Project(name="Empty", source_path="synthetic://empty")
    assert "No S7-GRAPH blocks found" in render_graph_sheet_svg(empty_proj)

    symbols = SymbolTable()
    iface = """
VAR
  SINI : ARRAY [0 .. 2] OF BYTE := B#16#2, B#16#1;
  PSTT : ARRAY [0 .. 5] OF BYTE := B#16#0, B#16#1, B#16#2, B#16#3, B#16#1, B#16#4;
  NSTT : ARRAY [0 .. 5] OF BYTE := B#16#1, B#16#2, B#16#3, B#16#1, B#16#4, B#16#1;
  LSTT : ARRAY [0 .. 5] OF BYTE := B#16#0, B#16#0, B#16#0, B#16#1, B#16#0, B#16#1;
  T_CNT : BYTE := B#16#5;
  S_CNT : BYTE := B#16#4;
  SQ_CNT : BYTE := B#16#1;
END_VAR
"""
    seq1 = parse_s7_graph(iface, raw_mc7=_build_prueba_style_mc7(), symbols=symbols, block_label="FB 1")
    seq2 = parse_s7_graph(iface, raw_mc7=_build_prueba_style_mc7(), symbols=symbols, block_label="FB 2")
    fb1 = CompiledBlock(block_type="FB", block_number=1, title="SeqA", language="S7-GRAPH", is_s7_graph=True, flags=["S7-GRAPH"], s7_graph=seq1)
    fb2 = CompiledBlock(block_type="FB", block_number=2, title="SeqB", language="S7-GRAPH", is_s7_graph=True, flags=["S7-GRAPH"], s7_graph=seq2)
    proj = S7Project(name="SheetDemo", source_path="synthetic://sheet", symbols=symbols, blocks=[fb1, fb2])

    sheet = render_graph_sheet_svg(proj)
    assert sheet.startswith("<svg ")
    assert "FB 1 — SeqA" in sheet
    assert "FB 2 — SeqB" in sheet

    export_project(proj, tmp_path / "out")
    assert (tmp_path / "out" / "graph" / f"{fb1.filename_stem}.svg").exists()
    assert (tmp_path / "out" / "graph" / f"{fb2.filename_stem}.svg").exists()
    assert (tmp_path / "out" / "graph" / "graph_all.svg").exists()
    assert "FB 1 — SeqA" in (tmp_path / "out" / "graph" / "graph_all.svg").read_text(encoding="utf-8")


def test_strip_internal_dix_boilerplate_and_dossier_pills() -> None:
    symbols = SymbolTable()
    symbols.add(SymbolEntry(symbol="Sensor_Mordazas_Ret_e1", address="I 0.0", data_type="BOOL"))

    # Build MC7 with arbitrary DIX 2294.0 (byte=2294 -> 0x08F6, bit=0) and DIX 747.0 (byte=747 -> 0x02EB, bit=0)
    buf = bytearray()
    buf += struct.pack(">HH", 0x7009, 2)  # 1 transition + exit
    t_epos = [len(buf) + i * 4 for i in range(2)]
    buf += b"\x00" * (2 * 4)
    buf += struct.pack(">HH", 0x7009, 2)  # 1 step + exit
    s_epos = [len(buf) + i * 4 for i in range(2)]
    buf += b"\x00" * (2 * 4)
    exit_pos = len(buf)
    buf += bytes([0x65, 0x00])

    t1_pos = len(buf)
    buf += bytes([0xC0, 0x00])                          # A I 0.0 -> A "Sensor_Mordazas_Ret_e1"
    buf += bytes([0x41, 0x50, 0x08, 0xF6])              # = DIX 2294.0
    buf += bytes([0x00, 0x50, 0x08, 0xF6])              # A DIX 2294.0
    buf += bytes([0x65, 0x00])                          # BE

    s1_pos = len(buf)
    buf += bytes([0x00, 0x50, 0x02, 0xEB])              # A DIX 747.0
    buf += bytes([0x91, 0x80])                          # S M 128.1
    buf += bytes([0x00, 0x50, 0x02, 0xEB])              # A DIX 747.0
    buf += bytes([0x20, 0x05])                          # L 5
    buf += bytes([0x0B, 0xB8])                          # T MB 184
    buf += bytes([0x65, 0x00])                          # BE

    for e_pos, tgt in zip(t_epos, [exit_pos, t1_pos]):
        struct.pack_into(">Hh", buf, e_pos, 0x700B, (tgt - e_pos) // 2)
    for e_pos, tgt in zip(s_epos, [exit_pos, s1_pos]):
        struct.pack_into(">Hh", buf, e_pos, 0x700B, (tgt - e_pos) // 2)

    iface = """
VAR
  SINI : ARRAY [0 .. 1] OF BYTE := B#16#1;
  PSTT : ARRAY [0 .. 1] OF BYTE := B#16#0, B#16#1;
  NSTT : ARRAY [0 .. 1] OF BYTE := B#16#1, B#16#1;
  T_CNT : BYTE := B#16#1;
  S_CNT : BYTE := B#16#1;
  SQ_CNT : BYTE := B#16#1;
END_VAR
"""
    seq = parse_s7_graph(iface, raw_mc7=bytes(buf), symbols=symbols, block_label="FB 1")
    t1 = seq.transitions[0]
    assert t1.condition_summary == 'A "Sensor_Mordazas_Ret_e1"'
    assert any("DIX 2294.0" in line for line in t1.condition_awl)

    s1 = seq.steps[0]
    assert "S M 128.1" in s1.actions_summary
    assert "T MB 184" in s1.actions_summary
    assert not any("DIX 747.0" in a for a in s1.actions_summary)
    assert any("DIX 747.0" in line for line in s1.actions_awl)

    fb1 = CompiledBlock(block_type="FB", block_number=1, title="Seq", language="S7-GRAPH", is_s7_graph=True, flags=["S7-GRAPH"], s7_graph=seq)
    fc72 = CompiledBlock(block_type="FC", block_number=72, title="SFMULTI", language="RUNTIME", is_system_runtime=True, flags=["SYSTEM-RUNTIME"])
    proj = S7Project(name="PillDemo", source_path="synthetic://pill", symbols=symbols, blocks=[fb1, fc72])
    dossier = render_html_dossier(proj, lang="en")
    assert "S7-GRAPH · " in dossier
    assert "Siemens Library" in dossier
    assert "Biblioteca Siemens" in dossier
    assert "chains" in dossier
    assert "cadenas" in dossier


def test_s7_graph_svgs_emit_explicit_numeric_width_and_height() -> None:
    import xml.etree.ElementTree as ET

    from open_awl.graph import render_graph_sheet_svg

    symbols = SymbolTable()
    iface = """
VAR
  SINI : ARRAY [0 .. 2] OF BYTE := B#16#2, B#16#1;
  PSTT : ARRAY [0 .. 5] OF BYTE := B#16#0, B#16#1, B#16#2, B#16#3, B#16#1, B#16#4;
  NSTT : ARRAY [0 .. 5] OF BYTE := B#16#1, B#16#2, B#16#3, B#16#1, B#16#4, B#16#1;
  LSTT : ARRAY [0 .. 5] OF BYTE := B#16#0, B#16#0, B#16#0, B#16#1, B#16#0, B#16#1;
  T_CNT : BYTE := B#16#5;
  S_CNT : BYTE := B#16#4;
  SQ_CNT : BYTE := B#16#1;
END_VAR
"""
    seq = parse_s7_graph(iface, raw_mc7=_build_prueba_style_mc7(), symbols=symbols, block_label="FB 1")
    per_block_svg = seq.to_svg()
    assert 'width="100%"' not in per_block_svg
    root_block = ET.fromstring(per_block_svg)
    vb_block = root_block.attrib["viewBox"].split()
    assert root_block.attrib["width"].isdigit()
    assert root_block.attrib["height"].isdigit()
    assert root_block.attrib["width"] == vb_block[2]
    assert root_block.attrib["height"] == vb_block[3]

    fb1 = CompiledBlock(block_type="FB", block_number=1, title="SeqA", language="S7-GRAPH", is_s7_graph=True, flags=["S7-GRAPH"], s7_graph=seq)
    proj = S7Project(name="NumDemo", source_path="synthetic://num", symbols=symbols, blocks=[fb1])
    sheet_svg = render_graph_sheet_svg(proj)
    assert 'width="100%"' not in sheet_svg
    root_sheet = ET.fromstring(sheet_svg)
    vb_sheet = root_sheet.attrib["viewBox"].split()
    assert root_sheet.attrib["width"].isdigit()
    assert root_sheet.attrib["height"].isdigit()
    assert root_sheet.attrib["width"] == vb_sheet[2]
    assert root_sheet.attrib["height"] == vb_sheet[3]


def test_parallel_branches_wide_labels_do_not_overlap() -> None:
    import xml.etree.ElementTree as ET

    from open_awl.graph import GraphChain, GraphStep, GraphTransition, S7GraphSequence

    seq = S7GraphSequence(
        block_label="FB 5",
        title="WideParallelSeq",
        steps=[
            GraphStep(index=1, number=1, name="Init_Station_Ready", is_initial=True),
            GraphStep(index=2, number=2, name="Clamp_Workpiece_01"),
            GraphStep(index=32, number=32, name="Step65"),
            GraphStep(index=33, number=33, name="Release_Part_Lane2"),
        ],
        transitions=[
            GraphTransition(index=1, number=1, name="StartOK", pred_step=1, next_step=2, condition_summary="A I 12.0 AND I 12.3"),
            GraphTransition(index=25, number=25, name="AltCond", pred_step=1, next_step=32, is_alt_branch=True, condition_summary="A I 12.1"),
            GraphTransition(index=26, number=26, name="DoneCond", pred_step=32, next_step=33, condition_summary="A I 14.5 AND M 20.1"),
        ],
        chains=[
            GraphChain(index=1, initial_step=1, step_indices=[1, 2], transition_indices=[1]),
            GraphChain(index=2, initial_step=32, step_indices=[32, 33], transition_indices=[26]),
        ],
    )
    svg = seq.to_svg()
    root = ET.fromstring(svg)

    step_rects = [
        el for el in root.iter()
        if el.tag.endswith("}rect") and float(el.attrib.get("height", "0")) == 44.0
    ]
    chain1_right = max(float(r.attrib["x"]) + float(r.attrib["width"]) for r in step_rects if float(r.attrib["x"]) < 300)
    chain2_left = min(float(r.attrib["x"]) for r in step_rects if float(r.attrib["x"]) >= 300)
    assert chain2_left - chain1_right >= 180

    t25 = next(el for el in root.iter() if el.tag.endswith("}text") and el.text and el.text.startswith("T25:"))
    s32 = next(el for el in root.iter() if el.tag.endswith("}text") and el.text and el.text.startswith("S32:"))
    assert float(t25.attrib["y"]) != float(s32.attrib["y"])


def test_parallel_branches_loopback_gutter_clears_neighbor_branch() -> None:
    import xml.etree.ElementTree as ET

    from open_awl.graph import GraphChain, GraphStep, GraphTransition, S7GraphSequence

    seq = S7GraphSequence(
        block_label="FB 8",
        title="LoopGutterSeq",
        steps=[
            GraphStep(index=1, number=1, name="Step_A1", is_initial=True),
            GraphStep(index=2, number=2, name="Step_A2"),
            GraphStep(index=3, number=3, name="Step_A3"),
            GraphStep(index=10, number=10, name="Step_B1"),
            GraphStep(index=11, number=11, name="Step_B2"),
        ],
        transitions=[
            GraphTransition(index=1, number=1, name="NextA", pred_step=1, next_step=2, condition_summary="A I 12.0"),
            GraphTransition(index=2, number=2, name="NextA2", pred_step=2, next_step=3, condition_summary="A I 12.3"),
            GraphTransition(index=10, number=10, name="Loop1", pred_step=2, next_step=1, is_loop=True, condition_summary="A I 12.1"),
            GraphTransition(index=11, number=11, name="Loop2", pred_step=3, next_step=1, is_loop=True, condition_summary="A I 12.2"),
            GraphTransition(index=20, number=20, name="NextB", pred_step=10, next_step=11, condition_summary="A I 14.0"),
        ],
        chains=[
            GraphChain(index=1, initial_step=1, step_indices=[1, 2, 3], transition_indices=[1, 2, 10, 11]),
            GraphChain(index=2, initial_step=10, step_indices=[10, 11], transition_indices=[20]),
        ],
    )
    svg = seq.to_svg()
    root = ET.fromstring(svg)

    step_rects = [
        el for el in root.iter()
        if el.tag.endswith("}rect") and float(el.attrib.get("height", "0")) == 44.0
    ]
    branch2_left = min(float(r.attrib["x"]) for r in step_rects if float(r.attrib["x"]) >= 400)

    texts = [el for el in root.iter() if el.tag.endswith("}text") and el.text]
    loop_labels = [el for el in texts if el.text.startswith("T10:") or el.text.startswith("T11:")]
    assert len(loop_labels) == 2
    for lbl in loop_labels:
        est_right = float(lbl.attrib["x"]) + len(lbl.text) * 6.6
        assert est_right < branch2_left
