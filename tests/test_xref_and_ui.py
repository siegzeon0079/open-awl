"""Tests for unified AWL+SCL tag cross-reference and localhost web_ui."""

from __future__ import annotations

from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import threading
import urllib.request

from open_awl.cli import main as cli_main
from open_awl.html_dossier import render_html_dossier
from open_awl.mc7 import disassemble
from open_awl.project import CompiledBlock, S7Project, VerbatimSource
from open_awl.symbols import SymbolEntry, SymbolTable
from open_awl.web_ui import make_handler
from open_awl.xref import build_xref


def test_build_xref_awl_and_comment_safe_scl() -> None:
    symbols = SymbolTable()
    symbols.add(SymbolEntry(symbol="StartPB", address="I 0.0", data_type="BOOL"))
    symbols.add(SymbolEntry(symbol="MotorOut", address="Q 0.0", data_type="BOOL"))

    mc7 = bytes([
        0xC0, 0x00,  # A I 0.0 (READ)
        0xD0, 0x80,  # S Q 0.0 (WRITE #1)
        0x65, 0x00,  # BE
    ])
    ob1 = CompiledBlock(
        block_type="OB",
        block_number=1,
        title="Main",
        language="STL",
        raw_mc7=mc7,
        disassembly=disassemble(mc7),
    )
    scl = VerbatimSource(
        filename="motor.SCL",
        relative_path="s7asrcom/00000001/motor.SCL",
        extension=".scl",
        content=(
            "// Comment mentioning \"StartPB\" and Q0.0\n"
            "(* Block comment with \"FakeTag\" *)\n"
            "\"MotorOut\" := \"StartPB\" AND 'I0.0';\n"
            "FC10();\n"
        ),
    )
    project = S7Project(
        name="XrefDemo",
        source_path="synthetic://xref",
        symbols=symbols,
        blocks=[ob1],
        verbatim_sources=[scl],
    )
    report = build_xref(project)
    assert "FakeTag" not in {e.tag for e in report.entries}
    # StartPB read in OB1 + SCL RHS
    reads = [e for e in report.entries if e.tag == "StartPB" and e.access == "READ"]
    assert len(reads) == 2
    # MotorOut written in OB1 + SCL LHS -> duplicate write tag!
    writes = [e for e in report.entries if e.tag == "MotorOut" and e.access == "WRITE"]
    assert len(writes) == 2
    assert "MotorOut" in report.duplicate_write_tags
    # FC10 call captured
    calls = [e for e in report.entries if e.tag == "FC 10" and e.access == "CALL"]
    assert len(calls) == 1

    # Dossier embeds Cross-Reference tab and jump links
    html = render_html_dossier(project, lang="en")
    assert "Cross-Reference" in html
    assert "Referencias Cruzadas" in html
    assert "xref-jump" in html
    assert "MotorOut" in html


def test_cli_xref_md_and_json(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    md_out = tmp_path / "xref.md"
    assert cli_main(["xref", str(synthetic_s7p_zip), "--format", "md", "-o", str(md_out)]) == 0
    assert "| Tag | Address |" in md_out.read_text(encoding="utf-8")

    json_out = tmp_path / "xref.json"
    assert cli_main(["xref", str(synthetic_s7p_zip), "--format", "json", "-o", str(json_out)]) == 0
    data = json.loads(json_out.read_text(encoding="utf-8"))
    assert data["total_references"] > 0
    assert "entries" in data


def test_web_ui_get_and_inspect_path(synthetic_s7p_zip: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler())
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp:
            assert resp.status == 200
            body = resp.read().decode("utf-8")
            assert "open-awl" in body

        req_data = json.dumps({"path": str(synthetic_s7p_zip), "lang": "es"}).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/inspect-path",
            data=req_data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            res = json.loads(resp.read().decode("utf-8"))
            assert res["name"] == "DemoPlant"
            assert 'lang="es"' in res["html"]
            assert len(res["bundleB64"]) > 0

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/download/dossier.html") as resp:
            assert resp.status == 200
            assert "DemoPlant" in resp.read().decode("utf-8")

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/download/lint.sarif") as resp:
            assert resp.status == 200
            sarif = json.loads(resp.read().decode("utf-8"))
            assert sarif["version"] == "2.1.0"

        # Multipart /api/diff with two archives
        boundary = "----openAwlTestBoundary"
        zip_bytes = synthetic_s7p_zip.read_bytes()
        mp_body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="old"; filename="old.zip"\r\n'
            f"Content-Type: application/zip\r\n\r\n"
        ).encode("utf-8") + zip_bytes + (
            f"\r\n--{boundary}\r\n"
            f'Content-Disposition: form-data; name="new"; filename="new.zip"\r\n'
            f"Content-Type: application/zip\r\n\r\n"
        ).encode("utf-8") + zip_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

        diff_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/diff",
            data=mp_body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with urllib.request.urlopen(diff_req) as resp:
            assert resp.status == 200
            diff_res = json.loads(resp.read().decode("utf-8"))
            assert "diff" in diff_res
            assert "markdown" in diff_res
    finally:
        server.shutdown()
        server.server_close()
