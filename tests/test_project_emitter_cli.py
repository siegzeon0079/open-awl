"""Tests for project loading, emitting, and CLI commands."""

from __future__ import annotations

import json
from pathlib import Path
import zipfile

from open_awl.cli import main as cli_main
from open_awl.emitter import export_project
from open_awl.project import load_project


def test_load_project_from_zip_and_export(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    project = load_project(synthetic_s7p_zip)
    assert project.name == "DemoPlant"
    assert len(project.symbols) == 3
    assert len(project.blocks) == 2
    assert len(project.verbatim_sources) == 1
    assert project.verbatim_sources[0].filename == "calc.SCL"

    graph_blocks = [b for b in project.blocks if b.is_s7_graph]
    assert len(graph_blocks) == 1
    assert graph_blocks[0].label == "FB 10"
    assert "S7-GRAPH" in graph_blocks[0].flags

    out_dir = tmp_path / "exported"
    summary = export_project(project, out_dir)
    assert (out_dir / "awl" / "OB_1.awl").exists()
    assert (out_dir / "awl" / "FB_10.awl").exists()
    assert (out_dir / "sources" / "calc.SCL").exists()
    assert summary.symbols_csv.exists()
    assert summary.report_json.exists()
    assert summary.readme_md.exists()

    ob1_text = (out_dir / "awl" / "OB_1.awl").read_text(encoding="utf-8")
    assert 'ORGANIZATION_BLOCK "MainCycle"' in ob1_text
    assert 'A      "StartBtn"' in ob1_text
    assert '=      "MotorRun"' in ob1_text
    assert "BE" in ob1_text

    fb10_text = (out_dir / "awl" / "FB_10.awl").read_text(encoding="utf-8")
    assert "FLAGGED: S7-GRAPH" in fb10_text

    report = json.loads(summary.report_json.read_text(encoding="utf-8"))
    assert report["symbol_count"] == 3
    assert report["block_count"] == 2
    assert report["unknown_instructions"] == 1
    assert report["flagged_blocks"] == [{"label": "FB 10", "flags": ["S7-GRAPH"]}]


def test_load_project_from_extracted_dir(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    extracted = tmp_path / "extracted"
    with zipfile.ZipFile(synthetic_s7p_zip, "r") as zf:
        zf.extractall(extracted)

    project = load_project(extracted / "DemoPlant.s7p")
    assert len(project.blocks) == 2
    assert len(project.symbols) == 3
    assert len(project.verbatim_sources) == 1


def test_cli_inspect_export_and_batch(
    synthetic_s7p_zip: Path, tmp_path: Path, capsys
) -> None:
    # inspect
    rc = cli_main(["inspect", str(synthetic_s7p_zip)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Project: DemoPlant" in out
    assert "S7-GRAPH" in out

    # export
    single_out = tmp_path / "single"
    rc = cli_main(["export", str(synthetic_s7p_zip), "-o", str(single_out)])
    assert rc == 0
    assert (single_out / "migration_report.json").exists()

    # batch
    batch_out = tmp_path / "batch"
    rc = cli_main(["batch", str(synthetic_s7p_zip.parent), "-o", str(batch_out)])
    assert rc == 0
    batch_summary = json.loads((batch_out / "batch_summary.json").read_text(encoding="utf-8"))
    assert batch_summary["projects_found"] == 1
    assert batch_summary["projects_succeeded"] == 1
    assert (batch_out / "DemoPlant" / "awl" / "OB_1.awl").exists()
