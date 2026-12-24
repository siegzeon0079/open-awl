"""Tests for semantic project diff and static PLC linter (OA001-OA006 + SARIF 2.1.0)."""

from __future__ import annotations

import json
from pathlib import Path
import re

from open_awl.cli import main as cli_main
from open_awl.diff import diff_projects, format_diff_markdown
from open_awl.html_dossier import render_html_dossier
from open_awl.linter import (
    LINT_RULES,
    format_lint_markdown,
    format_lint_sarif,
    lint_project,
    summarize_lint,
)
from open_awl.mc7 import DisassemblyResult, Instruction, disassemble
from open_awl.project import CompiledBlock, S7Project, VerbatimSource
from open_awl.symbols import SymbolEntry, SymbolTable


def _make_diff_pair() -> tuple[S7Project, S7Project]:
    old_syms = SymbolTable()
    old_syms.add(SymbolEntry(symbol="StartPB", address="I 0.0", data_type="BOOL", comment="Start"))
    old_syms.add(SymbolEntry(symbol="OldTag", address="M 0.0", data_type="BOOL", comment="Drop"))
    old_syms.add(SymbolEntry(symbol="SpeedSP", address="MW 10", data_type="INT", comment="v1"))

    new_syms = SymbolTable()
    new_syms.add(SymbolEntry(symbol="StartPB", address="I 0.0", data_type="BOOL", comment="Start"))
    new_syms.add(SymbolEntry(symbol="NewTag", address="M 0.1", data_type="BOOL", comment="Add"))
    new_syms.add(SymbolEntry(symbol="SpeedSP", address="MW 12", data_type="INT", comment="v2"))

    ob1_old_mc7 = bytes([0xC0, 0x00, 0x98, 0x00, 0x65, 0x00])  # A I 0.0; = M 0.0; BE
    ob1_new_mc7 = bytes([0xC0, 0x00, 0x99, 0x00, 0x65, 0x00])  # A I 0.0; = M 0.1; BE

    old_proj = S7Project(
        name="PlantV1",
        source_path="synthetic://v1",
        symbols=old_syms,
        blocks=[
            CompiledBlock(block_type="OB", block_number=1, title="Main", raw_mc7=ob1_old_mc7, disassembly=disassemble(ob1_old_mc7)),
            CompiledBlock(block_type="FC", block_number=1, title="OldFn", raw_mc7=bytes([0x65, 0x00]), disassembly=disassemble(bytes([0x65, 0x00]))),
        ],
        verbatim_sources=[
            VerbatimSource(filename="common.SCL", relative_path="s7asrcom/01/common.SCL", content="x := 1;\n", extension=".scl"),
            VerbatimSource(filename="removed.SCL", relative_path="s7asrcom/01/removed.SCL", content="y := 2;\n", extension=".scl"),
        ],
    )
    new_proj = S7Project(
        name="PlantV2",
        source_path="synthetic://v2",
        symbols=new_syms,
        blocks=[
            CompiledBlock(block_type="OB", block_number=1, title="Main", raw_mc7=ob1_new_mc7, disassembly=disassemble(ob1_new_mc7)),
            CompiledBlock(block_type="DB", block_number=10, title="Inst", parent_fb=1),
        ],
        verbatim_sources=[
            VerbatimSource(filename="common.SCL", relative_path="s7asrcom/02/common.SCL", content="x := 2;\n", extension=".scl"),
            VerbatimSource(filename="added.SCL", relative_path="s7asrcom/02/added.SCL", content="z := 3;\n", extension=".scl"),
        ],
    )
    return old_proj, new_proj


def test_diff_projects_and_markdown() -> None:
    old_proj, new_proj = _make_diff_pair()
    diff = diff_projects(old_proj, new_proj)
    s = diff["summary"]
    assert s == {
        "symbols_added": 1,
        "symbols_removed": 1,
        "symbols_modified": 1,
        "blocks_added": 1,
        "blocks_removed": 1,
        "blocks_modified": 1,
        "sources_added": 1,
        "sources_removed": 1,
        "sources_modified": 1,
    }
    assert diff["symbols"]["modified"][0]["changes"] == ["address", "comment"]
    assert diff["blocks"]["modified"][0]["label"] == "OB 1"
    assert any(line.startswith("-") for line in diff["blocks"]["modified"][0]["unified_diff"])
    assert any(line.startswith("+") for line in diff["blocks"]["modified"][0]["unified_diff"])

    md = format_diff_markdown(diff)
    assert "# Project Diff: PlantV1 → PlantV2" in md
    assert "```diff" in md
    assert "`common.SCL`" in md


def test_cli_diff_json_and_md(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    md_out = tmp_path / "diff.md"
    assert cli_main(["diff", str(synthetic_s7p_zip), str(synthetic_s7p_zip), "--format", "md", "-o", str(md_out)]) == 0
    assert "No semantic differences detected." in md_out.read_text(encoding="utf-8")

    json_out = tmp_path / "diff.json"
    assert cli_main(["diff", str(synthetic_s7p_zip), str(synthetic_s7p_zip), "--format", "json", "-o", str(json_out)]) == 0
    data = json.loads(json_out.read_text(encoding="utf-8"))
    assert data["summary"]["blocks_modified"] == 0


def test_lint_rules_oa001_through_oa006() -> None:
    symbols = SymbolTable()
    symbols.add(SymbolEntry(symbol="MotorOut", address="Q 0.0", data_type="BOOL"))

    # Synthetic disassembly covering OA001 (duplicate =), OA002 (unpaired S and R),
    # OA003 (duplicate CALL FB 1, DB 10), OA004 (unknown opcode in user block)
    ob1_dis = DisassemblyResult(
        instructions=[
            Instruction(0, b"\x98\x00", "=", "Q 0.0", True),              # OA001 site 1
            Instruction(2, b"\x98\x00", "=", "Q 0.0", True),              # OA001 site 2
            Instruction(4, b"\x90\x01", "S", "M 1.0", True),              # OA002 (no R)
            Instruction(6, b"\xB0\x02", "R", "M 2.0", True),              # OA002 (no S)
            Instruction(8, b"\x90\x03", "S", "M 3.0", True),              # paired with R below
            Instruction(10, b"\xB0\x03", "R", "M 3.0", True),             # paired -> OK
            Instruction(12, b"\x3D\x01", "CALL", "FB 1, DB 10", True),    # OA003 site 1
            Instruction(14, b"\x3D\x01", "CALL", "FB 1, DB 10", True),    # OA003 site 2
            Instruction(16, b"\x00\x01", "", "", False),                  # OA004 user block
            Instruction(18, b"\x65\x00", "BE", "", True),
        ],
        decoded_count=9,
        unknown_count=1,
    )
    ob1 = CompiledBlock(block_type="OB", block_number=1, title="Main", raw_mc7=b"\x00" * 20, disassembly=ob1_dis)

    # Flagged S7-GRAPH block must NOT trigger OA004
    graph_dis = DisassemblyResult(
        instructions=[Instruction(0, b"\x00\x01", "", "", False)],
        decoded_count=0,
        unknown_count=1,
    )
    graph_fb = CompiledBlock(
        block_type="FB",
        block_number=99,
        title="Seq",
        is_s7_graph=True,
        flags=["S7-GRAPH"],
        disassembly=graph_dis,
    )

    # SCL source: comments/strings with CASE/WHILE must NOT trigger false positives
    scl = VerbatimSource(
        filename="logic.SCL",
        relative_path="s7asrcom/01/logic.SCL",
        extension=".scl",
        content=(
            "// CASE x OF 1: y := 1; END_CASE; WHILE TRUE DO END_WHILE;\n"
            "(* 'REPEAT UNTIL FALSE' *)\n"
            "CASE state OF\n"
            "  1: IF ok THEN a := 1; ELSE a := 2; END_IF;\n"  # inner IF ELSE does NOT satisfy CASE ELSE!
            "END_CASE;\n"
            "CASE mode OF\n"
            "  1: b := 1;\n"
            "ELSE\n"
            "  b := 0;\n"
            "END_CASE;\n"
            "WHILE TRUE DO\n"
            "  counter := counter + 1;\n"
            "END_WHILE;\n"
            "WHILE TRUE DO\n"
            "  IF done THEN EXIT; END_IF;\n"
            "END_WHILE;\n"
            "REPEAT\n"
            "  step := step + 1;\n"
            "UNTIL FALSE;\n"
        ),
    )

    project = S7Project(
        name="LintDemo",
        source_path="synthetic://lint",
        symbols=symbols,
        blocks=[ob1, graph_fb],
        verbatim_sources=[scl],
    )
    findings = lint_project(project)
    summary = summarize_lint(findings)

    assert set(LINT_RULES.keys()) == {"OA001", "OA002", "OA003", "OA004", "OA005", "OA006"}
    assert summary["by_rule"]["OA001"] == 2
    assert summary["by_rule"]["OA002"] == 2  # M 1.0 (S only) and M 2.0 (R only); M 3.0 paired
    assert summary["by_rule"]["OA003"] == 2
    assert summary["by_rule"]["OA004"] == 1  # only OB 1; graph_fb excluded!
    assert summary["by_rule"]["OA005"] == 1  # only `CASE state OF` missing ELSE
    assert summary["by_rule"]["OA006"] == 2  # WHILE TRUE without EXIT + REPEAT..UNTIL FALSE

    # Markdown & HTML dossier Lint tab rendering
    md = format_lint_markdown(findings, project.name)
    assert "# Lint Report: LintDemo" in md
    assert "`OA001`" in md

    html = render_html_dossier(project, lang="en")
    assert 'data-tab="lint"' in html
    assert "Diagnóstico" in html
    assert "lint-jump" in html
    assert "OA001" in html


def test_sarif_210_and_cli_lint(tmp_path: Path) -> None:
    sarif = format_lint_sarif(
        [
            {
                "rule_id": "OA001",
                "severity": "ERROR",
                "block": "OB 1",
                "block_id": "blk-OB_1",
                "network": "NW 1",
                "line": 3,
                "symbol": "MotorOut",
                "message": "Duplicate coil write",
            }
        ],
        source_uri=r"C:\Users\secret\Projects\DemoPlant.zip",
    )
    assert sarif["version"] == "2.1.0"
    assert sarif["$schema"] == "https://json.schemastore.org/sarif-2.1.0.json"
    driver = sarif["runs"][0]["tool"]["driver"]
    assert driver["name"] == "open-awl"
    assert len(driver["rules"]) == 6
    result = sarif["runs"][0]["results"][0]
    uri = result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri == "DemoPlant.zip"
    assert not re.match(r"^[A-Za-z]:", uri)
    assert "primaryLocationLineHash" in result["partialFingerprints"]

    # Also verify Unix absolute paths are sanitized
    unix_sarif = format_lint_sarif(
        [
            {
                "rule_id": "OA004",
                "severity": "INFO",
                "block": "FC 1",
                "block_id": "blk-FC_1",
                "network": "NW 1",
                "line": 1,
                "symbol": "",
                "message": "Unknown",
            }
        ],
        source_uri="/home/dev/private/plant.zip",
    )
    assert unix_sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "plant.zip"


def test_cli_lint_sarif_and_fail_on_error(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    sarif_out = tmp_path / "lint.sarif"
    rc = cli_main(["lint", str(synthetic_s7p_zip), "--format", "sarif", "-o", str(sarif_out)])
    assert rc == 0
    payload = json.loads(sarif_out.read_text(encoding="utf-8"))
    assert payload["version"] == "2.1.0"

    # Synthetic project has no ERROR findings -> --fail-on-error returns 0
    assert cli_main(["lint", str(synthetic_s7p_zip), "--format", "json", "--fail-on-error"]) == 0
