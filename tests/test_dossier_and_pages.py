"""Tests for the bilingual ISA-101 HTML dossier, CLI command, and Pages builder."""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

from open_awl.cli import main as cli_main
from open_awl.html_dossier import render_html_dossier
from open_awl.project import load_project

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from build_pages import build_site


def test_render_html_dossier_self_contained_and_bilingual(synthetic_s7p_zip: Path) -> None:
    project = load_project(synthetic_s7p_zip)
    html_en = render_html_dossier(project, lang="en")
    assert 'lang="en"' in html_en
    assert "open-awl-theme" in html_en
    assert "open-awl-lang" in html_en
    assert "html.embedded" in html_en
    assert "open-awl-ready" in html_en
    assert ".in-iframe footer" in html_en
    assert "window.self !== window.top" in html_en
    assert "open-awl is an independent clean-room open-source project and is not affiliated with or endorsed by Siemens AG, OMRON Corporation, or PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio, and PLCopen are trademarks of their respective owners." in html_en
    assert "open-awl es un proyecto independiente de código abierto (clean-room) y no está afiliado ni respaldado por Siemens AG, OMRON Corporation ni PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio y PLCopen son marcas comerciales de sus respectivos propietarios." in html_en
    assert "Blocks & Sources" in html_en
    assert "Bloques y Fuentes" in html_en
    assert "global-search" in html_en
    assert "EN / ES" in html_en
    assert "#ECEEF2" in html_en
    assert "#1C2026" in html_en
    assert "S7-GRAPH SFC" in html_en
    assert "Secuencias S7-GRAPH" in html_en
    assert "open-awl ISA-101 Dossier" in html_en
    assert "sev-error" in html_en
    assert "sev-warn" in html_en
    assert "sev-info" in html_en
    assert "renderTabCounts" in html_en
    assert "https://cdn." not in html_en
    assert "http://" not in (
        html_en
        .replace("http://www.w3.org/2000/svg", "")
        .replace("http://www.plcopen.org/xml/tc6_0201", "")
        .replace("http://www.w3.org/1999/xhtml", "")
    )

    html_es = render_html_dossier(project, lang="es")
    assert 'lang="es"' in html_es


def test_disclaimer_footer_and_iframe_dedup(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    project = load_project(synthetic_s7p_zip)
    dossier_en = render_html_dossier(project, lang="en")
    dossier_es = render_html_dossier(project, lang="es")

    for dossier_html in (dossier_en, dossier_es):
        assert "Siemens AG" in dossier_html
        assert "OMRON Corporation" in dossier_html
        assert "Sysmac Studio" in dossier_html
        assert "PLCopen" in dossier_html
        assert ".in-iframe footer" in dossier_html
        assert "display: none" in dossier_html
        assert "window.self !== window.top" in dossier_html

    en_footer = "open-awl is an independent clean-room open-source project and is not affiliated with or endorsed by Siemens AG, OMRON Corporation, or PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio, and PLCopen are trademarks of their respective owners."
    es_footer = "open-awl es un proyecto independiente de código abierto (clean-room) y no está afiliado ni respaldado por Siemens AG, OMRON Corporation ni PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio y PLCopen son marcas comerciales de sus respectivos propietarios."
    assert en_footer in dossier_en
    assert es_footer in dossier_es

    build_pages_source = (REPO_ROOT / "scripts" / "build_pages.py").read_text(encoding="utf-8")
    assert en_footer in build_pages_source
    assert es_footer in build_pages_source

    site = build_site(tmp_path / "_site")
    index_html = (site / "index.html").read_text(encoding="utf-8")
    assert en_footer in index_html
    assert es_footer in index_html


def test_cli_dossier_and_export_html_flag(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    dossier_out = tmp_path / "report.html"
    rc = cli_main(["dossier", str(synthetic_s7p_zip), "-o", str(dossier_out), "--lang", "es"])
    assert rc == 0
    content = dossier_out.read_text(encoding="utf-8")
    assert 'lang="es"' in content
    assert "DemoPlant" in content

    export_dir = tmp_path / "exp"
    rc = cli_main(["export", str(synthetic_s7p_zip), "-o", str(export_dir), "--html"])
    assert rc == 0
    assert (export_dir / "dossier.html").exists()


def test_build_pages_generates_expected_site(tmp_path: Path) -> None:
    site = build_site(tmp_path / "_site")
    assert (site / "index.html").exists()
    assert (site / "open_awl.zip").exists()
    assert (site / "demos" / "traffic_light_demo.html").exists()
    assert (site / "demos" / "conveyor_fb_demo.html").exists()
    assert (site / "demos" / "s7graph_sequencer_demo.html").exists()
    assert (site / "demos" / "s7300_station_demo.html").exists()
    assert (site / "demos" / "analog_tank_fbd_demo.html").exists()

    index_txt = (site / "index.html").read_text(encoding="utf-8")
    assert "pyodide" in index_txt.lower()
    assert "never leave your device" in index_txt.lower()
    assert "Showing instant demo: Traffic Light" in index_txt
    assert "dossier.html" in index_txt
    assert "graph_all.svg" in index_txt
    assert "lint.sarif" in index_txt
    assert "export.zip" in index_txt
    assert 'cache: "no-store"' in index_txt
    assert "let loadSeq = 0;" in index_txt
    assert "if (seq !== loadSeq) return;" in index_txt
    assert 'py.FS.unlink("/input.zip")' in index_txt
    assert 'fileInput.value = "";' in index_txt
    assert "Unable to load project: " in index_txt
    import re
    assert re.search(r"open_awl\.zip\?v=[0-9a-f]{8}", index_txt)
    assert "open-awl-ready" in index_txt
    assert "s7graph_sequencer_demo.html" in index_txt
    assert re.search(r'data-demo="demos/traffic_light_demo\.html\?v=[0-9a-f]{8}"', index_txt)
    assert re.search(r'data-demo="demos/conveyor_fb_demo\.html\?v=[0-9a-f]{8}"', index_txt)
    assert re.search(r'data-demo="demos/s7graph_sequencer_demo\.html\?v=[0-9a-f]{8}"', index_txt)
    assert re.search(r'data-demo="demos/s7300_station_demo\.html\?v=[0-9a-f]{8}"', index_txt)
    assert re.search(r'data-demo="demos/analog_tank_fbd_demo\.html\?v=[0-9a-f]{8}"', index_txt)
    assert 'id="demo-s7300"' in index_txt
    assert 'id="demo-tank"' in index_txt
    assert "S7-300 Station (HW + Lint)" in index_txt
    assert "Estación S7-300 (HW + Lint)" in index_txt
    assert "Analog Tank (FBD / Math)" in index_txt
    assert "Tanque Analógico (FBD / Math)" in index_txt
    assert re.search(r'<iframe id="viewer" src="demos/traffic_light_demo\.html\?v=[0-9a-f]{8}"', index_txt)
    assert "btn-toggle-diff" in index_txt
    assert "diff-panel" in index_txt
    assert "diff_projects" in index_txt
    assert 'id="demo-select"' in index_txt
    assert 'id="export-select"' in index_txt
    assert ".shell-select" in index_txt
    assert ".shell-select-export" in index_txt
    assert "dl-graph-svg" in index_txt
    assert "dl-sarif" in index_txt
    assert "dl-plcopen" in index_txt
    assert "dl-sysmac-zip" in index_txt
    assert "sysmac_migration.zip" in index_txt
    assert "export_sysmac_bundle" in index_txt
    assert "UPLOADED_FILENAME" in index_txt
    assert "open-awl is an independent clean-room open-source project and is not affiliated with or endorsed by Siemens AG, OMRON Corporation, or PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio, and PLCopen are trademarks of their respective owners." in index_txt
    assert "open-awl es un proyecto independiente de código abierto (clean-room) y no está afiliado ni respaldado por Siemens AG, OMRON Corporation ni PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio y PLCopen son marcas comerciales de sus respectivos propietarios." in index_txt

    graph_demo = (site / "demos" / "s7graph_sequencer_demo.html").read_text(encoding="utf-8")
    assert '"defaultTab": "graph"' in graph_demo

    s7300_demo = (site / "demos" / "s7300_station_demo.html").read_text(encoding="utf-8")
    assert "6ES7 315-2EH14-0AB0" in s7300_demo
    assert "6GK7 343-1EX30-0XE0" in s7300_demo
    assert "6ES7 321-1BL00-0AA0" in s7300_demo
    assert "6ES7 322-1BL00-0AA0" in s7300_demo
    assert "6AV6 642-0AA11-0AX1" in s7300_demo
    assert "OA001" in s7300_demo
    assert "OA002" in s7300_demo

    tank_demo = (site / "demos" / "analog_tank_fbd_demo.html").read_text(encoding="utf-8")
    assert "AnalogTankFBD_Demo" in tank_demo
    assert "SUB_R" in tank_demo
    assert "MUL_R" in tank_demo
    assert "ADD_R" in tank_demo
    lc_match = re.search(r"\.logic-card\s*\{([^}]*)\}", tank_demo)
    assert lc_match is not None
    assert "flex-shrink: 0;" in lc_match.group(1)

    with zipfile.ZipFile(site / "open_awl.zip", "r") as zf:
        names = set(zf.namelist())
        assert "open_awl/__init__.py" in names
        assert "open_awl/html_dossier.py" in names
        assert "open_awl/mc7.py" in names
        assert "open_awl/graph.py" in names
        assert "open_awl/logic_ast.py" in names
        assert "open_awl/logic_svg.py" in names


def test_dossier_lad_fbd_awl_toggle_and_stl_fallback() -> None:
    import json
    import re

    from open_awl.mc7 import DisassemblyResult, Instruction
    from open_awl.project import CompiledBlock, S7Project
    from open_awl.symbols import SymbolEntry, SymbolTable

    symbols = SymbolTable()
    symbols.add(SymbolEntry(symbol="StartPB", address="I 0.0", data_type="BOOL"))
    symbols.add(SymbolEntry(symbol="MotorQ", address="Q 0.0", data_type="BOOL"))

    lad_ins = [
        Instruction(offset=0, raw=b"\x80\x00", mnemonic="A", operand="I 0.0"),
        Instruction(offset=2, raw=b"\xA0\x00", mnemonic="=", operand="Q 0.0"),
        Instruction(offset=4, raw=b"\x65\x00", mnemonic="BE"),
    ]
    lad_blk = CompiledBlock(
        block_type="FC",
        block_number=1,
        title="LadMotor",
        language="LAD",
        disassembly=DisassemblyResult(instructions=lad_ins, decoded_count=3, unknown_count=0),
        network_lengths=[6],
    )
    stl_ins = [
        Instruction(offset=0, raw=b"\xFE\x03\x00\x00\x00\x00", mnemonic="LAR1", operand="P#0.0"),
        Instruction(offset=6, raw=b"\x65\x00", mnemonic="BE"),
    ]
    stl_blk = CompiledBlock(
        block_type="FC",
        block_number=2,
        title="StlPtr",
        language="STL",
        disassembly=DisassemblyResult(instructions=stl_ins, decoded_count=2, unknown_count=0),
        network_lengths=[8],
    )
    proj = S7Project(name="ToggleDemo", source_path="synthetic://toggle", symbols=symbols, blocks=[lad_blk, stl_blk])
    doc = render_html_dossier(proj, lang="en")

    assert "logic-view-toggle" in doc
    assert "btn-view-lad" in doc
    assert "btn-view-fbd" in doc
    assert "btn-view-st" in doc
    assert "btn-view-awl" in doc
    assert "bulk-view-toggle" in doc
    assert "data-bulk-view=\"default\"" in doc
    assert "data-bulk-view=\"lad\"" in doc
    assert "data-bulk-view=\"fbd\"" in doc
    assert "data-bulk-view=\"st\"" in doc
    assert "data-bulk-view=\"awl\"" in doc
    assert "All LAD" in doc
    assert "All FBD" in doc
    assert "All ST" in doc
    assert "All AWL" in doc
    assert "Todo LAD" in doc
    assert "Todo FBD" in doc
    assert "Todo ST" in doc
    assert "Todo AWL" in doc
    assert "Por defecto" in doc
    assert "logic-copy-st" in doc
    assert "logic-dl-st" in doc
    assert "highlightSt" in doc
    assert "resolveLogicView" in doc
    assert "syncBulkToggle" in doc
    assert "blockViewOverrides" in doc
    assert "--svg-bg: #2D3540;" in doc
    assert '[data-theme="dark"] .logic-svg-wrap svg .bg' in doc
    assert '[data-theme="dark"] .logic-svg-wrap svg .wire' in doc
    assert "flex-wrap: wrap;" in doc
    assert ".bulk-view-toggle .seg-btn" in doc
    assert "Solo STL" in doc

    m = re.search(r"const DATA = (\{.*?\});\nconst I18N", doc, re.DOTALL)
    assert m is not None
    payload = json.loads(m.group(1))
    b_lad, b_stl = payload["blocks"][0], payload["blocks"][1]

    assert b_lad["hasGraphicalLogic"] is True
    assert b_lad["defaultView"] == "lad"
    assert len(b_lad["logicNetworks"]) == 1
    nw_lad = b_lad["logicNetworks"][0]
    assert nw_lad["isGraphical"] is True
    assert "<svg" in nw_lad["ladSvg"]
    assert "<svg" in nw_lad["fbdSvg"]
    assert "MotorQ := StartPB;" in nw_lad["stCode"]
    assert "MotorQ := StartPB;" in b_lad["stCode"]

    assert b_stl["hasGraphicalLogic"] is False
    assert b_stl["defaultView"] == "awl"
    assert len(b_stl["logicNetworks"]) == 1
    nw_stl = b_stl["logicNetworks"][0]
    assert nw_stl["isGraphical"] is False
    assert "LAR1" in nw_stl["unsupportedReason"]
    assert "Non-graphical STL network" in nw_stl["stCode"]
    assert "Non-graphical STL network" in b_stl["stCode"]


def test_dossier_block_lad_width_ignores_extreme_outlier() -> None:
    import json
    import re

    from open_awl.mc7 import DisassemblyResult, Instruction
    from open_awl.project import CompiledBlock, S7Project
    from open_awl.symbols import SymbolTable

    outlier_operand = '"' + ("SyntheticOutlier" * 16) + '"'
    instructions = [
        Instruction(offset=0, raw=b"\x80\x00", mnemonic="A", operand="I 0.0"),
        Instruction(offset=2, raw=b"\xA0\x00", mnemonic="=", operand="Q 0.0"),
        Instruction(offset=4, raw=b"\x81\x00", mnemonic="A", operand="I 0.1"),
        Instruction(offset=6, raw=b"\xA0\x00", mnemonic="=", operand="Q 0.1"),
        Instruction(offset=8, raw=b"\x80\x00", mnemonic="A", operand=outlier_operand),
        Instruction(offset=10, raw=b"\xA0\x00", mnemonic="=", operand="Q 0.2"),
    ]
    block = CompiledBlock(
        block_type="FC",
        block_number=1,
        title="Synthetic LAD widths",
        language="LAD",
        disassembly=DisassemblyResult(instructions=instructions, decoded_count=6, unknown_count=0),
        network_lengths=[4, 4, 4],
        network_comments=["Short one", "Short two", "Extreme outlier"],
    )
    project = S7Project(
        name="SyntheticWidthDemo",
        source_path="synthetic://width",
        symbols=SymbolTable(),
        blocks=[block],
    )

    doc = render_html_dossier(project, lang="en")
    match = re.search(r"const DATA = (\{.*?\});\nconst I18N", doc, re.DOTALL)
    assert match is not None
    payload = json.loads(match.group(1))
    networks = payload["blocks"][0]["logicNetworks"]
    widths = [
        int(re.search(r'<svg[^>]* width="([0-9]+)"', net["ladSvg"]).group(1))
        for net in networks
    ]

    assert widths[0] == widths[1] == 960
    assert widths[2] > 1400


def test_dossier_svg_classes_and_wide_layout_css() -> None:
    from open_awl.logic_ast import parse_awl_networks
    from open_awl.logic_svg import render_fbd_svg, render_lad_svg
    from open_awl.project import S7Project
    from open_awl.symbols import SymbolTable

    normal = parse_awl_networks(
        "NETWORK\nTITLE = Normal\n      A      I 0.0\n      =      Q 0.0\n"
    )[0]
    wide = parse_awl_networks(
        "NETWORK\nTITLE = Wide\n"
        + "".join(f'      A      "Synthetic_Wide_{idx}"\n' for idx in range(30))
        + "      =      Q 0.0\n"
    )[0]

    normal_svg = render_lad_svg(normal)
    wide_svg = render_lad_svg(wide)
    fbd_svg = render_fbd_svg(normal)
    assert 'class="logic-svg lad-svg"' in normal_svg
    assert 'class="logic-svg lad-svg wide-svg"' in wide_svg
    assert 'class="logic-svg fbd-svg"' in fbd_svg

    project = S7Project(
        name="SyntheticLayoutDemo",
        source_path="synthetic://layout",
        symbols=SymbolTable(),
        blocks=[],
    )
    doc = render_html_dossier(project, lang="en")
    assert ".logic-svg-wrap svg.lad-svg { display: block; width: 100%; height: auto; }" in doc
    assert ".logic-svg-wrap svg.lad-svg.wide-svg" in doc
    assert "max-width: none" in doc


def test_cli_export_sysmac_dir_flag(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    export_dir = tmp_path / "exp"
    sysmac_dir = tmp_path / "sysmac_bundle"
    rc = cli_main([
        "export",
        str(synthetic_s7p_zip),
        "-o",
        str(export_dir),
        "--sysmac-dir",
        str(sysmac_dir),
    ])
    assert rc == 0
    assert (sysmac_dir / "variables.csv").exists()
    st_dir = sysmac_dir / "st"
    assert st_dir.exists()
    st_files = list(st_dir.glob("*.st"))
    assert len(st_files) >= 1
    csv_txt = (sysmac_dir / "variables.csv").read_text(encoding="utf-8")
    assert csv_txt.startswith("Name,DataType,AT,Retain,Comment")


def test_dossier_sysmac_and_plcopen_tabs(synthetic_s7p_zip: Path) -> None:
    import json
    import re

    project = load_project(synthetic_s7p_zip)
    doc = render_html_dossier(project, lang="en")

    # Tab buttons and bilingual EN/ES labels
    assert 'data-tab="sysmac"' in doc
    assert 'data-tab="plcopen"' in doc
    assert "Sysmac Migration" in doc
    assert "Migración Sysmac" in doc
    assert "PLCopen XML" in doc

    # Sub-tabs and Copy/Download buttons
    assert "sysmac-subtabs" in doc
    assert "sysmac_program.st" in doc
    assert "variables.csv" in doc
    assert "migration_checklist.md" in doc
    assert "btn-sysmac-copy" in doc
    assert "btn-sysmac-dl" in doc
    assert "btn-plcopen-copy" in doc
    assert "btn-plcopen-dl" in doc
    assert "view-sysmac" in doc
    assert "view-plcopen" in doc

    # Embedded payload artifacts
    m = re.search(r"const DATA = (\{.*?\});\nconst I18N", doc, re.DOTALL)
    assert m is not None
    payload = json.loads(m.group(1))
    assert payload["sysmacVariablesCsv"].startswith("Name,DataType,AT,Retain,Comment")
    assert payload["sysmacProgramSt"].strip() != ""
    assert "# Sysmac Migration Checklist" in payload["sysmacChecklistMd"]
    assert payload["plcopenXml"].startswith("<?xml")
    assert "http://www.plcopen.org/xml/tc6_0201" in payload["plcopenXml"]


def test_compact_sidebar_layout_mode_and_pages_toggle(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    import subprocess
    import sys

    project = load_project(synthetic_s7p_zip)
    doc = render_html_dossier(project, lang="en")
    assert 'data-layout="classic"' in doc
    assert 'class="compact-sidebar"' in doc
    assert 'class="kpi-grid"' in doc
    assert '[data-layout="compact"] .compact-shell {' in doc
    assert '[data-layout="compact"] body > main' in doc
    assert '[data-layout="compact"] > main' not in doc
    assert "max-width: none;" in doc
    assert "html.embedded .compact-theme-btn { display: none; }" in doc
    assert "msg.layout === \"compact\" || msg.layout === \"classic\"" in doc
    assert "function renderCompact()" in doc

    script = Path(__file__).resolve().parent.parent / "scripts" / "build_pages.py"
    out_dir = tmp_path / "_site"
    subprocess.run([sys.executable, str(script), "--out", str(out_dir)], capture_output=True, text=True, check=True)
    index_txt = (out_dir / "index.html").read_text(encoding="utf-8")
    assert 'data-layout="classic"' in index_txt
    assert 'data-layout-btn="classic"' in index_txt
    assert 'data-layout-btn="compact"' in index_txt
    assert "open-awl-layout" in index_txt
    assert "height: 100vh;" in index_txt
    assert "overflow: hidden;" in index_txt
    assert "postMessage({ lang, theme, layout }, \"*\")" in index_txt
    assert '[data-layout="compact"] .subbar {' in index_txt
    assert 'id="btn-lang-en"' in index_txt
    assert 'id="btn-lang-es"' in index_txt
    assert ".pill-group .btn.active" in index_txt
    assert "#2563EB" in index_txt
    assert "#FFFFFF" in index_txt
    assert "font-size: 12px;" in index_txt
    assert "#7DD3FC" in index_txt
    assert "#172554" in index_txt
    assert "#93C5FD" in index_txt
    assert "height: 26px;" in doc
    assert "#FCA5A5" in doc
    assert "#FCD34D" in doc
    assert "#93C5FD" in doc
    # A5.18 Block Explorer, header padding, and unified dark SVG shade assertions
    assert "padding: 8px 18px;" in doc
    assert "grid-template-columns: 260px minmax(0, 1fr);" in doc
    assert "border-bottom: 1px solid var(--border);" in doc
    assert ".block-item:last-child" not in doc
    _bi_start = doc.index(".block-item {")
    _bi_block = doc[_bi_start:doc.index("}", _bi_start)]
    assert "border-bottom" not in _bi_block
    assert '[data-theme="dark"] .block-item:hover { background: #333C48; }' in doc
    assert ".block-item .badge {" in doc
    assert "font-size: 11px;" in doc
    assert "font-weight: 600;" in doc
    assert "color: #CBD5E1;" in doc
    assert "main { padding: 12px; }" in doc
    assert "padding: 8px 12px;" in doc
    assert "color: #93C5FD;" in doc
    assert "padding: 12px 14px;" in doc
    assert "padding: 5px 10px;" in doc
    assert "min-height: 44px;" in doc
    assert "padding: 8px 14px;" in doc
    assert '[data-theme="dark"] .code-head .btn-primary' in doc
    assert "Copy PNG" in doc
    assert "Copiar PNG" in doc
    assert "function copySvgAsPng(" in doc
    assert "function cropSvgHdr(" in doc
    assert "--svg-box: #252B33;" in doc
    assert "--svg-box-hdr: #333C48;" in doc
    assert "--svg-box-stroke: #98A2B3;" in doc
    assert "text-transform: uppercase;" in doc
    assert "letter-spacing: 0.05em;" in doc
    assert "border-left: 3px solid #2563EB;" in doc
    assert '[data-theme="dark"] .block-item.active' in doc
    assert "color: #E2E6EC;" in doc
    assert "--svg-bg: #2D3540;" in doc
    assert "--svg-hdr-bg: #252B33;" in doc


