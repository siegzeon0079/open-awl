"""Tests for project loading, emitting, and CLI commands."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import open_awl
from open_awl.cli import main as cli_main
from open_awl.emitter import export_project
from open_awl.project import load_project


def test_cli_version_flag(capsys) -> None:
    for flag in ("--version", "-V"):
        rc = cli_main([flag])
        captured = capsys.readouterr()
        assert rc == 0
        assert captured.out.strip() == f"open-awl {open_awl.__version__}"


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
    assert 'S      "MotorRun"' in ob1_text
    assert "BE" in ob1_text

    fb10_text = (out_dir / "awl" / "FB_10.awl").read_text(encoding="utf-8")
    assert "FLAGGED: S7-GRAPH" in fb10_text

    report = json.loads(summary.report_json.read_text(encoding="utf-8"))
    assert report["symbol_count"] == 3
    assert report["block_count"] == 2
    assert report["unknown_instructions"] == 1
    assert report["user_code_coverage_pct"] == 100.0
    assert report["total_coverage_pct"] < 100.0
    assert report["flagged_blocks"] == [{"label": "FB 10", "flags": ["S7-GRAPH"]}]


def test_load_project_from_extracted_dir(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    extracted = tmp_path / "extracted"
    with zipfile.ZipFile(synthetic_s7p_zip, "r") as zf:
        zf.extractall(extracted)

    project = load_project(extracted / "DemoPlant.s7p")
    assert len(project.blocks) == 2
    assert len(project.symbols) == 3
    assert len(project.verbatim_sources) == 1


def test_project_directory_symlink_sources_are_not_loaded_or_emitted(
    tmp_path: Path, monkeypatch
) -> None:
    project_dir = tmp_path / "project"
    source_dir = project_dir / "s7asrcom"
    source_dir.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    external_sources = {
        "secret.awl": "EXTERNAL_AWL_SECRET",
        "secret.scl": "EXTERNAL_SCL_SECRET",
    }
    for filename, content in external_sources.items():
        target = outside / filename
        target.write_text(content, encoding="utf-8")
        (source_dir / filename).symlink_to(target)

    (source_dir / "oversized.awl").write_text("OVERSIZED", encoding="utf-8")
    monkeypatch.setattr("open_awl.project.MAX_DECOMPRESSED_BYTES", 4)
    project = load_project(project_dir)
    assert project.verbatim_sources == []

    summary = export_project(project, tmp_path / "exported")
    emitted = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in summary.out_dir.rglob("*")
        if path.is_file()
    )
    assert "EXTERNAL_AWL_SECRET" not in emitted
    assert "EXTERNAL_SCL_SECRET" not in emitted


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


def test_step7_v5_blklang_mc5len_and_metadata(tmp_path: Path) -> None:
    from conftest import build_dbf, build_dbt

    subblk = build_dbf(
        fields=[
            ("SUBBLKTYP", "C", 5, 0),
            ("BLKNUMBER", "C", 5, 0),
            ("BLKLANG", "C", 5, 0),
            ("MC5LEN", "N", 11, 0),
            ("BLOCKNAME", "C", 8, 0),
            ("BLOCKFNAME", "C", 8, 0),
            ("USERNAME", "C", 8, 0),
            ("MC5CODE", "M", 10, 0),
        ],
        rows=[
            (
                False,
                {
                    "SUBBLKTYP": "00014",
                    "BLKNUMBER": "00001",
                    "BLKLANG": "00006",
                    "MC5LEN": 2,
                    "BLOCKNAME": "SEQ_FB",
                    "BLOCKFNAME": "CELL",
                    "USERNAME": "ENG",
                    "MC5CODE": 1,
                },
            ),
            (
                False,
                {
                    "SUBBLKTYP": "00012",
                    "BLKNUMBER": "00002",
                    "BLKLANG": "00004",
                    "MC5LEN": 2,
                    "BLOCKNAME": "CALC_FC",
                    "BLOCKFNAME": "MATH",
                    "USERNAME": "ENG",
                    "MC5CODE": 2,
                },
            ),
        ],
    )
    # Append 2 trailing garbage bytes beyond MC5LEN=2 to verify slicing
    dbt = build_dbt({1: bytes([0x65, 0x00, 0xDE, 0xAD]), 2: bytes([0x65, 0x00, 0xBE, 0xEF])})

    zip_path = tmp_path / "V5Proj.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("V5Proj/ombstx/offline/00000001/SUBBLK.DBF", subblk)
        zf.writestr("V5Proj/ombstx/offline/00000001/SUBBLK.DBT", dbt)

    project = load_project(zip_path)
    assert len(project.blocks) == 2

    fb1 = next(b for b in project.blocks if b.label == "FB 1")
    assert fb1.language == "S7-GRAPH"
    assert fb1.is_s7_graph is True
    assert fb1.title == "SEQ_FB"
    assert fb1.family == "CELL"
    assert fb1.author == "ENG"
    assert len(fb1.raw_mc7) == 2
    assert fb1.unknown_count == 0

    fc2 = next(b for b in project.blocks if b.label == "FC 2")
    assert fc2.language == "SCL"
    assert fc2.is_s7_graph is False
    assert len(fc2.raw_mc7) == 2
    assert fc2.unknown_count == 0


def test_blklang_zero_maps_to_stl(tmp_path: Path) -> None:
    from conftest import build_dbf, build_dbt

    subblk = build_dbf(
        fields=[
            ("SUBBLKTYP", "C", 5, 0),
            ("BLKNUMBER", "C", 5, 0),
            ("BLKLANG", "C", 5, 0),
            ("MC5LEN", "N", 11, 0),
            ("MC5CODE", "M", 10, 0),
        ],
        rows=[
            (
                False,
                {
                    "SUBBLKTYP": "00008",
                    "BLKNUMBER": "00001",
                    "BLKLANG": "00000",
                    "MC5LEN": 2,
                    "MC5CODE": 1,
                },
            ),
        ],
    )
    dbt = build_dbt({1: bytes([0x65, 0x00])})

    zip_path = tmp_path / "EmptyOb1.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("EmptyOb1/ombstx/offline/00000001/SUBBLK.DBF", subblk)
        zf.writestr("EmptyOb1/ombstx/offline/00000001/SUBBLK.DBT", dbt)

    project = load_project(zip_path)
    assert len(project.blocks) == 1

    ob1 = project.blocks[0]
    assert ob1.label == "OB 1"
    assert ob1.language == "STL"
    assert ob1.is_s7_graph is False


def test_fc72_sfmulti_classified_as_system_runtime(tmp_path: Path) -> None:
    from conftest import build_dbf, build_dbt

    from open_awl.html_dossier import render_html_dossier

    subblk = build_dbf(
        fields=[
            ("SUBBLKTYP", "C", 5, 0),
            ("BLKNUMBER", "C", 5, 0),
            ("BLKLANG", "C", 5, 0),
            ("MC5LEN", "N", 11, 0),
            ("BLOCKNAME", "C", 8, 0),
            ("BLOCKFNAME", "C", 8, 0),
            ("MC5CODE", "M", 10, 0),
        ],
        rows=[
            (
                False,
                {
                    "SUBBLKTYP": "00012",
                    "BLKNUMBER": "00072",
                    "BLKLANG": "00001",
                    "MC5LEN": 4,
                    "BLOCKNAME": "SFMULTI",
                    "BLOCKFNAME": "S7GRAPH",
                    "MC5CODE": 1,
                },
            ),
            (
                False,
                {
                    "SUBBLKTYP": "00008",
                    "BLKNUMBER": "00001",
                    "BLKLANG": "00001",
                    "MC5LEN": 2,
                    "BLOCKNAME": "MAIN",
                    "BLOCKFNAME": "USER",
                    "MC5CODE": 2,
                },
            ),
        ],
    )
    dbt = build_dbt({1: bytes([0xFF, 0xFF, 0xFF, 0xFF]), 2: bytes([0x65, 0x00])})

    zip_path = tmp_path / "RuntimeProj.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("RuntimeProj/ombstx/offline/00000001/SUBBLK.DBF", subblk)
        zf.writestr("RuntimeProj/ombstx/offline/00000001/SUBBLK.DBT", dbt)

    project = load_project(zip_path)
    fc72 = next(b for b in project.blocks if b.label == "FC 72")
    assert fc72.is_system_runtime is True
    assert fc72.is_s7_graph is False
    assert fc72.language == "RUNTIME"
    assert fc72.flags == ["SYSTEM-RUNTIME"]
    assert fc72 not in project.user_blocks
    # Excluded from user-code MC7 coverage
    assert project.user_code_coverage == 1.0

    dossier = render_html_dossier(project, lang="en")
    assert "Siemens S7-GRAPH Standard Runtime Block" in dossier
    assert "runtime-panel" in dossier
    assert "runtime-details" in dossier
    assert '"flagged": 0' in dossier
