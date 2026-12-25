"""Synthetic unit tests for MoveBox, MathBox, ConvertBox, and TimerBox (A5.11.1)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_awl.logic_ast import (
    And,
    Coil,
    Contact,
    ConvertBox,
    MathBox,
    MoveBox,
    Rung,
    TimerBox,
    parse_awl_networks,
)
from open_awl.logic_svg import render_fbd_svg, render_lad_svg
from open_awl.st_export import render_network_st


def _assert_valid_svg(svg: str) -> ET.Element:
    assert svg
    assert 'width="100%"' not in svg
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    vb = root.attrib["viewBox"].split()
    assert root.attrib["width"] == vb[2]
    assert root.attrib["height"] == vb[3]
    return root


def _texts(root: ET.Element) -> list[str]:
    return [el.text for el in root.iter() if el.tag.endswith("}text") and el.text]


def test_unconditional_move_math_and_convert() -> None:
    awl = """
NETWORK
TITLE = Move
      L      MW 10
      T      MW 20
NETWORK
TITLE = Math
      L      MW 10
      L      MW 12
      +I
      T      MW 14
NETWORK
TITLE = Convert
      L      MW 10
      ITD
      T      MD 20
"""
    nets = parse_awl_networks(awl)
    assert len(nets) == 3
    assert all(n.is_graphical for n in nets)

    assert nets[0].rungs == [Rung(condition=None, outputs=(MoveBox(src="MW 10", dst="MW 20"),))]
    assert nets[1].rungs == [
        Rung(condition=None, outputs=(MathBox(op="+I", left="MW 10", right="MW 12", out="MW 14"),))
    ]
    assert nets[2].rungs == [
        Rung(condition=None, outputs=(ConvertBox(op="ITD", src="MW 10", dst="MD 20"),))
    ]

    for n in nets:
        _assert_valid_svg(render_lad_svg(n, theme="light"))
        _assert_valid_svg(render_lad_svg(n, theme="dark"))
        _assert_valid_svg(render_fbd_svg(n, theme="light"))
        _assert_valid_svg(render_fbd_svg(n, theme="dark"))
        st = render_network_st(n)
        assert st


def test_en_gated_move_math_convert_with_eno_tail() -> None:
    awl = """
NETWORK
TITLE = EN Move
      A      I 0.0
      JNB    _001
      L      MW 10
      T      MW 20
      SET
      SAVE
      CLR
_001: A      BR
      =      M 0.0
NETWORK
TITLE = EN Math
      A      I 0.1
      A      I 0.2
      JNB    _002
      L      MD 10
      L      2.5
      *R
      T      MD 20
_002: NOP    0
NETWORK
TITLE = EN Convert
      A      I 0.3
      JNB    _003
      L      MD 20
      RND
      T      MD 24
_003: NOP    0
"""
    nets = parse_awl_networks(awl)
    assert len(nets) == 3
    assert all(n.is_graphical for n in nets)

    assert nets[0].rungs[0].condition == Contact("I 0.0")
    assert nets[0].rungs[0].outputs == (
        MoveBox(src="MW 10", dst="MW 20", en_gated=True, eno_target="M 0.0"),
    )
    assert nets[1].rungs[0].condition == And((Contact("I 0.1"), Contact("I 0.2")))
    assert nets[1].rungs[0].outputs == (
        MathBox(op="*R", left="MD 10", right="2.5", out="MD 20", en_gated=True),
    )
    assert nets[2].rungs[0].outputs == (
        ConvertBox(op="RND", src="MD 20", dst="MD 24", en_gated=True),
    )

    lad_move = _texts(_assert_valid_svg(render_lad_svg(nets[0])))
    assert "MOVE" in lad_move and "EN" in lad_move and "ENO" in lad_move
    assert "IN" in lad_move and "OUT" in lad_move and "M 0.0" in lad_move

    fbd_math = _texts(_assert_valid_svg(render_fbd_svg(nets[1])))
    assert "*R" in fbd_math and "EN" in fbd_math and "IN1" in fbd_math and "IN2" in fbd_math and "OUT" in fbd_math

    lad_conv = _texts(_assert_valid_svg(render_lad_svg(nets[2])))
    assert "RND" in lad_conv and "EN" in lad_conv and "IN" in lad_conv and "OUT" in lad_conv


def test_timer_box_with_optional_reset_and_q_pins_and_lc() -> None:
    awl = """
NETWORK
TITLE = Timer Read
      A      I 0.0
      L      S5T#5S
      SD     T 1
      LC     T 1
      T      MW 30
"""
    nw = parse_awl_networks(awl)[0]
    assert nw.is_graphical is True
    assert nw.rungs[0].outputs == (TimerBox(kind="SD", timer="T 1", preset="S5T#5S"),)
    assert nw.rungs[1].outputs == (MoveBox(src="T 1", dst="MW 30"),)

    # Render TimerBox directly with optional reset & q_out pins.
    from open_awl.logic_ast import ParsedNetwork

    tnet = ParsedNetwork(
        index=1,
        title="Full Timer",
        rungs=[Rung(condition=Contact("I 0.0"), outputs=(TimerBox("SD", "T 1", "S5T#3S", reset="I 0.1", q_out="Q 0.0"),))],
        is_graphical=True,
    )
    lad_t = _texts(_assert_valid_svg(render_lad_svg(tnet)))
    assert {"SD", "S", "TV", "R", "Q", "I 0.1", "Q 0.0", "S5T#3S"}.issubset(set(lad_t))
    fbd_t = _texts(_assert_valid_svg(render_fbd_svg(tnet)))
    assert {"SD", "S", "TV", "R", "Q", "I 0.1", "Q 0.0", "S5T#3S"}.issubset(set(fbd_t))


def test_negative_stl_jumps_and_pointers_stay_non_graphical() -> None:
    cases = [
        "      JU     M001\nM001: NOP    0\n",
        "      A      I 0.0\n      JC     M001\nM001: NOP    0\n",
        "      LAR2   P#DBX 0.0\n      L      MW 10\n      T      MW 20\n",
        "      A      I 0.0\n      JNB    _001\n      LAR1   P#0.0\n_001: NOP    0\n",
        "      A      I 0.0\n      JNB    _001\n      L      MW 10\n      T      MW 20\n",  # missing label
        "      L      MW 10\n",  # dangling load
        "      T      MW 20\n",  # store without load
    ]
    for idx, body in enumerate(cases, start=1):
        awl = f"NETWORK\nTITLE = Bad {idx}\n{body}"
        nw = parse_awl_networks(awl)[0]
        assert nw.is_graphical is False, f"Expected non-graphical for case {idx}: {body!r}"
        assert nw.rungs == []
