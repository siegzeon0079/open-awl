"""Tests for the bilingual ISA-101 HTML dossier, CLI command, and Pages builder."""

from __future__ import annotations

from pathlib import Path
import sys
import zipfile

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
    assert "http://" not in html_en

    html_es = render_html_dossier(project, lang="es")
    assert 'lang="es"' in html_es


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

    index_txt = (site / "index.html").read_text(encoding="utf-8")
    assert "pyodide" in index_txt.lower()
    assert "never leave your device" in index_txt.lower()
    assert "Showing instant demo: Traffic Light" in index_txt
    assert "dossier.html" in index_txt
    assert "graph_all.svg" in index_txt
    assert "lint.sarif" in index_txt
    assert "export.zip" in index_txt
    assert 'cache: "no-store"' in index_txt
    import re
    assert re.search(r"open_awl\.zip\?v=[0-9a-f]{8}", index_txt)
    assert "open-awl-ready" in index_txt
    assert "s7graph_sequencer_demo.html" in index_txt
    assert "btn-toggle-diff" in index_txt
    assert "diff-panel" in index_txt
    assert "diff_projects" in index_txt
    assert "dl-graph-svg" in index_txt
    assert "dl-sarif" in index_txt
    assert "UPLOADED_FILENAME" in index_txt

    graph_demo = (site / "demos" / "s7graph_sequencer_demo.html").read_text(encoding="utf-8")
    assert '"defaultTab": "graph"' in graph_demo

    with zipfile.ZipFile(site / "open_awl.zip", "r") as zf:
        names = set(zf.namelist())
        assert "open_awl/__init__.py" in names
        assert "open_awl/html_dossier.py" in names
        assert "open_awl/mc7.py" in names
        assert "open_awl/graph.py" in names
