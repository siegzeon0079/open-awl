"""Unit tests for dual IEC 61131-3 LAD and FBD SVG renderers (A5.2)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_awl.logic_ast import ParsedNetwork, parse_awl_networks
from open_awl.logic_svg import render_block_logic_svgs, render_fbd_svg, render_lad_svg


def _assert_valid_standalone_svg(svg: str) -> ET.Element:
    assert 'width="100%"' not in svg
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    vb = root.attrib["viewBox"].split()
    assert len(vb) == 4
    assert root.attrib["width"].isdigit()
    assert root.attrib["height"].isdigit()
    assert root.attrib["width"] == vb[2]
    assert root.attrib["height"] == vb[3]
    for el in root.iter():
        if el.tag.endswith("}text") and "x" in el.attrib:
            assert float(el.attrib["x"]) >= 0.0
    return root


def test_lad_and_fbd_series_parallel_not_and_themes() -> None:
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
"""
    nw = parse_awl_networks(awl)[0]
    for theme in ("light", "dark"):
        lad = render_lad_svg(nw, theme=theme)
        _assert_valid_standalone_svg(lad)
        assert "LAD" in lad
        assert "Interlock Logic" in lad

        fbd = render_fbd_svg(nw, theme=theme)
        _assert_valid_standalone_svg(fbd)
        assert "FBD" in fbd
        assert 'class="neg-dot"' in fbd
        assert "&amp;" in fbd
        assert "&gt;=1" in fbd
        assert 'class="rail"' not in fbd


def test_multi_rung_chained_outputs_timer_and_long_symbol() -> None:
    long_sym = '"DB_SortationController.BranchAConveyorRun"'
    awl = f"""
NETWORK
TITLE = REPOSO
      A      {long_sym}
      A      M 1.0
      R      M 1.0
      S      M 1.1
      L      S5T#2S
      SD     T 2
      A      M 1.1
      A      T 2
      R      M 1.1
      S      M 1.2
"""
    nw = parse_awl_networks(awl)[0]
    assert len(nw.rungs) == 2

    lad = render_lad_svg(nw)
    lad_root = _assert_valid_standalone_svg(lad)
    assert "S5T#2S" in lad
    assert "T 2" in lad
    assert "BranchAConveyorRun" in lad
    assert any(el.attrib.get("class") == "sep" for el in lad_root.iter())

    fbd = render_fbd_svg(nw)
    fbd_root = _assert_valid_standalone_svg(fbd)
    assert "S5T#2S" in fbd
    assert "T 2" in fbd
    assert "BranchAConveyorRun" in fbd
    assert any(el.attrib.get("class") == "sep" for el in fbd_root.iter())


def test_non_graphical_stl_returns_empty_and_block_helper() -> None:
    awl = """
NETWORK
TITLE = Pointer STL
      LAR1   P#0.0
NETWORK
TITLE = Simple Coil
      A      I 0.0
      =      Q 0.0
"""
    stl_net = ParsedNetwork(index=1, title="Bad", is_graphical=False, unsupported_reason="STL-only instruction: LAR1")
    assert render_lad_svg(stl_net) == ""
    assert render_fbd_svg(stl_net) == ""

    lad_res = render_block_logic_svgs(awl, mode="lad")
    assert len(lad_res) == 2
    assert lad_res[0][1] is None
    assert lad_res[1][1] is not None
    _assert_valid_standalone_svg(lad_res[1][1])
    fbd_res = render_block_logic_svgs(awl, mode="fbd")
    assert fbd_res[0][1] is None
    assert fbd_res[1][1] is not None
    _assert_valid_standalone_svg(fbd_res[1][1])


def test_block_lad_networks_share_width_and_right_rails() -> None:
    awl = """
NETWORK
TITLE = Short synthetic rung
      A      I 0.0
      =      Q 0.0
NETWORK
TITLE = Long synthetic rung
      A      "Synthetic_Controller.LongOperandOne"
      A      "Synthetic_Controller.LongOperandTwo"
      AN     "Synthetic_Controller.LongCondition"
      =      "Synthetic_Controller.LongOutput"
"""
    results = render_block_logic_svgs(awl, mode="lad")
    svgs = [svg for _net, svg in results if svg is not None]
    assert len(svgs) == 2

    roots = [_assert_valid_standalone_svg(svg) for svg in svgs]
    widths = [root.attrib["width"] for root in roots]
    assert len(set(widths)) == 1

    rail_xs: list[list[str]] = []
    for root in roots:
        rail_xs.append([
            el.attrib["x1"]
            for el in root.iter()
            if el.attrib.get("class") == "rail"
        ])
    assert all(len(xs) == 2 for xs in rail_xs)
    assert all(xs[1] == rail_xs[0][1] for xs in rail_xs)


def test_fbd_single_contact_to_coil_continuous_straight_wire() -> None:
    awl = """
NETWORK
TITLE = Single Contact Latch
      A      "Start_PB"
      S      "Run_Latch"
"""
    nw = parse_awl_networks(awl)[0]
    svg = render_fbd_svg(nw)
    root = _assert_valid_standalone_svg(svg)

    wires = [
        (float(el.attrib["x1"]), float(el.attrib["y1"]), float(el.attrib["x2"]), float(el.attrib["y2"]))
        for el in root.iter()
        if el.tag.endswith("}line") and el.attrib.get("class") == "wire"
    ]
    box = next(el for el in root.iter() if el.tag.endswith("}rect") and el.attrib.get("class") == "box")
    box_x = float(box.attrib["x"])

    # Two horizontal wire segments: leaf stub and connector wire
    assert len(wires) == 2
    wires.sort(key=lambda w: w[0])
    stub, conn = wires
    # Zero gap between leaf stub end and connector start
    assert abs(stub[2] - conn[0]) < 1e-6
    # Zero gap between connector end and coil box left edge
    assert abs(conn[2] - box_x) < 1e-6
    # Straight horizontal alignment (no Z-jog)
    assert abs(conn[1] - conn[3]) < 1e-6
    assert abs(stub[1] - conn[1]) < 1e-6
    assert not any(el.tag.endswith("}polyline") for el in root.iter())


def test_fbd_single_contact_to_timer_reaches_box_edge() -> None:
    awl = """
NETWORK
TITLE = Phase Timer
      A      "Run_Latch"
      L      S5T#5S
      SD     "Phase_Timer"
"""
    nw = parse_awl_networks(awl)[0]
    svg = render_fbd_svg(nw)
    root = _assert_valid_standalone_svg(svg)

    box = next(el for el in root.iter() if el.tag.endswith("}rect") and el.attrib.get("class") == "box")
    box_x = float(box.attrib["x"])

    wires = [
        (float(el.attrib["x1"]), float(el.attrib["y1"]), float(el.attrib["x2"]), float(el.attrib["y2"]))
        for el in root.iter()
        if el.tag.endswith("}line") and el.attrib.get("class") == "wire"
    ]
    # Find the S-pin wire (upper y compared to TV stub)
    wires.sort(key=lambda w: (w[1], w[0]))
    top_y = wires[0][1]
    s_wires = [w for w in wires if abs(w[1] - top_y) < 1e-6]
    assert len(s_wires) == 2
    stub, conn = s_wires
    assert abs(stub[2] - conn[0]) < 1e-6
    assert abs(conn[2] - box_x) < 1e-6
    assert abs(conn[1] - conn[3]) < 1e-6


def test_edge_contact_fp_fn_lad_and_fbd() -> None:
    awl = """
NETWORK
TITLE = Edge Detection
      A      I 0.0
      FP     M 10.0
      =      Q 0.0
      A      I 0.1
      FN     M 10.1
      =      Q 0.1
"""
    nw = parse_awl_networks(awl)[0]
    assert len(nw.rungs) == 2

    for theme in ("light", "dark"):
        lad = render_lad_svg(nw, theme=theme)
        lad_root = _assert_valid_standalone_svg(lad)
        lad_texts = [el.text for el in lad_root.iter() if el.tag.endswith("}text") and el.text]
        assert "P" in lad_texts
        assert "N" in lad_texts
        assert "M 10.0" in lad_texts
        assert "M 10.1" in lad_texts

        fbd = render_fbd_svg(nw, theme=theme)
        fbd_root = _assert_valid_standalone_svg(fbd)
        fbd_texts = [el.text for el in fbd_root.iter() if el.tag.endswith("}text") and el.text]
        assert "P" in fbd_texts
        assert "N" in fbd_texts
        assert "M 10.0" in fbd_texts
        assert "M 10.1" in fbd_texts


def test_compare_box_standalone_and_nested_lad_and_fbd() -> None:
    standalone_awl = """
NETWORK
TITLE = Standalone Compare
      L      MW 10
      L      100
      ==I
      =      Q 0.0
"""
    nested_awl = """
NETWORK
TITLE = Nested Compare
      A(
      A      I 0.0
      L      MD 20
      L      1000
      >=D
      )
      O
      L      "DB1.TempReal"
      L      50.5
      >=R
      =      Q 0.1
"""
    for awl, expected_tokens in (
        (standalone_awl, ("==I", "MW 10", "100", "IN1", "IN2")),
        (nested_awl, (">=D", "MD 20", "1000", ">=R", "DB1.TempReal", "50.5", "IN1", "IN2")),
    ):
        nw = parse_awl_networks(awl)[0]
        for theme in ("light", "dark"):
            lad = render_lad_svg(nw, theme=theme)
            lad_root = _assert_valid_standalone_svg(lad)
            svg_h = float(lad_root.attrib["height"])
            svg_w = float(lad_root.attrib["width"])
            lad_texts = " ".join(el.text for el in lad_root.iter() if el.tag.endswith("}text") and el.text)
            for tok in expected_tokens:
                assert tok in lad_texts
            assert "ENO" not in lad_texts
            for el in lad_root.iter():
                if el.tag.endswith("}rect") and el.attrib.get("class") == "box":
                    assert float(el.attrib["x"]) >= 0.0
                    assert float(el.attrib["y"]) >= 0.0
                    assert float(el.attrib["x"]) + float(el.attrib["width"]) <= svg_w
                    assert float(el.attrib["y"]) + float(el.attrib["height"]) <= svg_h

            fbd = render_fbd_svg(nw, theme=theme)
            fbd_root = _assert_valid_standalone_svg(fbd)
            fbd_h = float(fbd_root.attrib["height"])
            fbd_w = float(fbd_root.attrib["width"])
            fbd_texts = " ".join(el.text for el in fbd_root.iter() if el.tag.endswith("}text") and el.text)
            for tok in expected_tokens:
                assert tok in fbd_texts
            for el in fbd_root.iter():
                if el.tag.endswith("}rect") and el.attrib.get("class") == "box":
                    assert float(el.attrib["x"]) >= 0.0
                    assert float(el.attrib["y"]) >= 0.0
                    assert float(el.attrib["x"]) + float(el.attrib["width"]) <= fbd_w
                    assert float(el.attrib["y"]) + float(el.attrib["height"]) <= fbd_h


def test_counter_box_cu_cd_s_preset_lad_and_fbd() -> None:
    awl = """
NETWORK
TITLE = Part Counter
      A      I 0.0
      CU     C 1
      A      I 0.1
      CD     C 2
      A      I 0.2
      L      C#25
      S      C 3
"""
    nw = parse_awl_networks(awl)[0]
    assert len(nw.rungs) == 3

    for theme in ("light", "dark"):
        lad = render_lad_svg(nw, theme=theme)
        lad_root = _assert_valid_standalone_svg(lad)
        for tok in ("CU", "CD", "S", "C 1", "C 2", "C 3", "PV", "C#25"):
            assert tok in lad
        lad_h = float(lad_root.attrib["height"])
        for el in lad_root.iter():
            if el.tag.endswith("}rect") and el.attrib.get("class") == "box":
                assert float(el.attrib["y"]) + float(el.attrib["height"]) <= lad_h

        fbd = render_fbd_svg(nw, theme=theme)
        fbd_root = _assert_valid_standalone_svg(fbd)
        for tok in ("CU", "CD", "S", "C 1", "C 2", "C 3", "PV", "C#25"):
            assert tok in fbd
        fbd_h = float(fbd_root.attrib["height"])
        for el in fbd_root.iter():
            if el.tag.endswith("}rect") and el.attrib.get("class") == "box":
                assert float(el.attrib["y"]) + float(el.attrib["height"]) <= fbd_h


def test_fbd_single_contact_to_counter_with_preset_reaches_box_edge() -> None:
    awl = """
NETWORK
TITLE = Counter Preset
      A      "Load_Btn"
      L      C#100
      S      "Part_Cnt"
"""
    nw = parse_awl_networks(awl)[0]
    svg = render_fbd_svg(nw)
    root = _assert_valid_standalone_svg(svg)

    box = next(el for el in root.iter() if el.tag.endswith("}rect") and el.attrib.get("class") == "box")
    box_x = float(box.attrib["x"])

    wires = [
        (float(el.attrib["x1"]), float(el.attrib["y1"]), float(el.attrib["x2"]), float(el.attrib["y2"]))
        for el in root.iter()
        if el.tag.endswith("}line") and el.attrib.get("class") == "wire"
    ]
    wires.sort(key=lambda w: (w[1], w[0]))
    top_y = wires[0][1]
    s_wires = [w for w in wires if abs(w[1] - top_y) < 1e-6]
    assert len(s_wires) == 2
    stub, conn = s_wires
    assert abs(stub[2] - conn[0]) < 1e-6
    assert abs(conn[2] - box_x) < 1e-6
    assert abs(conn[1] - conn[3]) < 1e-6


def test_lad_or_branch_coil_aligns_straight_on_main_rail() -> None:
    awl = """
NETWORK
TITLE = Parallel Latch
      O      I 0.0
      O      I 0.1
      O      I 0.2
      =      M 177.0
"""
    nw = parse_awl_networks(awl)[0]
    svg = render_lad_svg(nw, theme="light")
    root = _assert_valid_standalone_svg(svg)

    # Light theme uses CSS custom properties with light fallbacks
    assert "var(--svg-bg,#FFFFFF)" in svg
    assert '<g class="svg-hdr">' in svg
    assert "var(--svg-wire,#525D6B)" in svg

    # No vertical jog polyline between the OR block and the output coil
    assert not any(el.tag.endswith("}polyline") for el in root.iter())

    # Top horizontal wire from left rail and right rail share the exact same y
    h_wires = [
        (float(el.attrib["x1"]), float(el.attrib["y1"]), float(el.attrib["x2"]), float(el.attrib["y2"]))
        for el in root.iter()
        if el.tag.endswith("}line")
        and el.attrib.get("class") == "wire"
        and abs(float(el.attrib["y1"]) - float(el.attrib["y2"])) < 1e-6
    ]
    left_rail = min(float(el.attrib["x1"]) for el in root.iter() if el.tag.endswith("}line") and el.attrib.get("class") == "rail")
    right_rail = max(float(el.attrib["x1"]) for el in root.iter() if el.tag.endswith("}line") and el.attrib.get("class") == "rail")
    left_stub = next(w for w in h_wires if abs(w[0] - left_rail) < 1e-6)
    right_stub = next(w for w in h_wires if abs(w[2] - right_rail) < 1e-6)
    assert abs(left_stub[1] - right_stub[1]) < 1e-6


def test_long_fbd_header_title_clears_badge() -> None:
    long_title = "Very Long English Analog Tank Level Control Dosing Header Title 123"
    assert len(long_title) >= 65
    awl = f"""
NETWORK
TITLE = {long_title}
      A      I 0.0
      =      Q 0.0
"""
    nw = parse_awl_networks(awl)[0]
    svg = render_fbd_svg(nw, theme="light")
    root = _assert_valid_standalone_svg(svg)

    title_el = next(el for el in root.iter() if el.tag.endswith("}text") and el.attrib.get("class") == "hdr-title")
    badge_el = next(el for el in root.iter() if el.tag.endswith("}rect") and el.attrib.get("class") == "badge-bg")
    title_x = float(title_el.attrib["x"])
    badge_x = float(badge_el.attrib["x"])
    est_title_right = title_x + len(title_el.text or "") * 7.8
    assert est_title_right < badge_x


