"""Unit tests for the shared AWL-to-Logic-AST parser (A5.1)."""

from __future__ import annotations

from open_awl.logic_ast import (
    And,
    Coil,
    CompareBox,
    Contact,
    CounterBox,
    EdgeContact,
    Not,
    Or,
    TimerBox,
    Xor,
    parse_awl_networks,
)


def test_series_parallel_bare_o_nested_parens_and_not() -> None:
    awl = """
FUNCTION FC 1 : VOID
VERSION : 0.1
BEGIN
NETWORK
TITLE = Combined Logic
      A      I 0.0
      AN     I 0.1
      O
      A(
      O      I 0.2
      O      I 0.3
      )
      A      I 0.4
      NOT
      =      Q 0.0
END_FUNCTION
"""
    nets = parse_awl_networks(awl)
    assert len(nets) == 1
    nw = nets[0]
    assert nw.is_graphical is True
    assert nw.unsupported_reason == ""
    assert nw.title == "Combined Logic"
    assert len(nw.rungs) == 1

    rung = nw.rungs[0]
    assert rung.outputs == (Coil("=", "Q 0.0"),)
    assert isinstance(rung.condition, Or)
    left, right = rung.condition.children
    assert left == And((Contact("I 0.0", False), Contact("I 0.1", True)))
    assert isinstance(right, Not)
    assert right.child == And((Or((Contact("I 0.2", False), Contact("I 0.3", False))), Contact("I 0.4", False)))


def test_multi_rung_chained_outputs_and_s5_timer() -> None:
    awl = """
NETWORK
TITLE = REPOSO
      A      M 1.0
      A      "TAG"
      R      M 1.0
      S      M 1.1
      L      S5T#2S
      SD     T 2
      A      M 1.1
      A      T 2
      R      M 1.1
      S      M 1.2
"""
    nets = parse_awl_networks(awl)
    assert len(nets) == 1
    nw = nets[0]
    assert nw.is_graphical is True
    assert len(nw.rungs) == 2

    r1, r2 = nw.rungs
    assert r1.condition == And((Contact("M 1.0"), Contact('"TAG"')))
    assert r1.outputs == (
        Coil("R", "M 1.0"),
        Coil("S", "M 1.1"),
        TimerBox("SD", "T 2", "S5T#2S"),
    )
    assert r2.condition == And((Contact("M 1.1"), Contact("T 2")))
    assert r2.outputs == (
        Coil("R", "M 1.1"),
        Coil("S", "M 1.2"),
    )


def test_ignores_bld_nop_be_and_comments() -> None:
    awl = """
NETWORK
TITLE = Benign markers
      // Leading comment
      A      I 0.0
      BLD    100
      X      I 0.1   // inline xor
      NOP    0
      =      Q 0.1
      BE
"""
    nets = parse_awl_networks(awl)
    assert len(nets) == 1
    nw = nets[0]
    assert nw.is_graphical is True
    assert len(nw.rungs) == 1
    assert nw.rungs[0].condition == Xor((Contact("I 0.0"), Contact("I 0.1")))
    assert nw.rungs[0].outputs == (Coil("=", "Q 0.1"),)


def test_graceful_fallback_on_stl_only_instructions() -> None:
    for snippet, expected_op in [
        ("      LAR1   P#0.0\n", "LAR1"),
        ("      A      I 0.0\n      JC     M001\n", "JC"),
        ("      LOOP   L001\n", "LOOP"),
    ]:
        awl = f"NETWORK\nTITLE = STL\n{snippet}"
        nets = parse_awl_networks(awl)
        assert len(nets) == 1
        nw = nets[0]
        assert nw.is_graphical is False
        assert nw.rungs == []
        assert expected_op in nw.unsupported_reason


def test_edge_contacts_fp_and_fn() -> None:
    awl = """
NETWORK
TITLE = Edge Detection
      A      I 0.0
      FP     M 10.0
      =      M 10.1
      A      I 0.1
      FN     M 10.2
      =      M 10.3
"""
    nw = parse_awl_networks(awl)[0]
    assert nw.is_graphical is True
    assert len(nw.rungs) == 2
    assert nw.rungs[0].condition == And((Contact("I 0.0"), EdgeContact("FP", "M 10.0")))
    assert nw.rungs[0].outputs == (Coil("=", "M 10.1"),)
    assert nw.rungs[1].condition == And((Contact("I 0.1"), EdgeContact("FN", "M 10.2")))
    assert nw.rungs[1].outputs == (Coil("=", "M 10.3"),)


def test_comparators_int_dint_real_standalone_and_nested() -> None:
    awl = """
NETWORK
TITLE = Comparisons
      L      MW 10
      L      100
      >I
      A(
      L      MD 20
      L      L#50000
      <=D
      O(
      L      MD 30
      L      2.500000e+001
      <>R
      )
      )
      =      Q 0.0
"""
    nw = parse_awl_networks(awl)[0]
    assert nw.is_graphical is True
    assert len(nw.rungs) == 1
    rung = nw.rungs[0]
    assert rung.outputs == (Coil("=", "Q 0.0"),)
    assert rung.condition == And(
        (
            CompareBox(">I", "MW 10", "100"),
            Or(
                (
                    CompareBox("<=D", "MD 20", "L#50000"),
                    CompareBox("<>R", "MD 30", "2.500000e+001"),
                )
            ),
        )
    )


def test_s7_counters_cu_cd_preset_set_and_reset() -> None:
    awl = """
NETWORK
TITLE = Part Counter
      A      I 0.0
      CU     C 1
      A      I 0.1
      CD     C 1
      A      I 0.2
      L      C#5
      S      C 1
      A      I 0.3
      R      C 1
"""
    nw = parse_awl_networks(awl)[0]
    assert nw.is_graphical is True
    assert len(nw.rungs) == 4
    assert nw.rungs[0].outputs == (CounterBox("CU", "C 1"),)
    assert nw.rungs[1].outputs == (CounterBox("CD", "C 1"),)
    assert nw.rungs[2].outputs == (CounterBox("S", "C 1", "C#5"),)
    assert nw.rungs[3].outputs == (Coil("R", "C 1"),)


def test_unsupported_loads_and_transfers_stay_non_graphical() -> None:
    for snippet in [
        "      L      MW 10\n      T      MW 20\n",
        "      L      P#0.0\n",
        "      L      10\n      L      20\n",
    ]:
        nw = parse_awl_networks(f"NETWORK\nTITLE = NonGraph\n{snippet}")[0]
        assert nw.is_graphical is False
        assert nw.rungs == []
        assert "L " in nw.unsupported_reason
