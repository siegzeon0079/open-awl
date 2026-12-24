"""Tests for interface parsing, DATA_BLOCK emission, NETWORK splitting, and TIA XML tags."""

from __future__ import annotations

import json
from pathlib import Path
import struct
from xml.etree import ElementTree as ET
import zipfile

from conftest import build_dbf, build_dbt

from open_awl.emitter import export_project
from open_awl.interface import (
    detect_instance_db_parent,
    parse_interface_text,
    parse_network_comments,
    parse_network_lengths,
)
from open_awl.project import load_project
from open_awl.symbols import SymbolEntry, SymbolTable


def test_parse_interface_text_sections_and_ret_val() -> None:
    raw = (
        b"\r\nVAR_INPUT\r\n"
        b"  Start : BOOL ;\t\r\n"
        b"END_VAR\r\n"
        b"VAR_OUTPUT\r\n"
        b"  RET_VAL : INT ;\r\n"
        b"END_VAR\r\n"
        b"VAR_TEMP\r\n"
        b"  Tmp : WORD ;\r\n"
        b"END_VAR\r\n\x00"
    )
    iface = parse_interface_text(raw)
    assert not iface.is_empty
    assert iface.return_type == "INT"
    assert [s.kind for s in iface.sections] == ["VAR_INPUT", "VAR_OUTPUT", "VAR_TEMP"]
    rendered = iface.render_awl()
    assert "VAR_INPUT" in rendered
    assert "  Start : BOOL ;" in rendered
    assert "END_VAR" in rendered


def test_parse_interface_text_handles_empty_or_garbage() -> None:
    assert parse_interface_text(b"").is_empty
    assert parse_interface_text(b"\x00\x01\x02").is_empty


def test_detect_instance_db_parent_and_network_metadata() -> None:
    assert detect_instance_db_parent(bytes([0x0A, 0x01, 0x00, 0x1C])) == 1
    assert detect_instance_db_parent(bytes([0x0A, 0x00, 0x00, 0x00])) is None
    assert detect_instance_db_parent(b"") is None

    addinfo = struct.pack("<HHH", 2, 4, 4)
    assert parse_network_lengths(addinfo, mc5_len=10) == [4, 4]
    assert parse_network_lengths(addinfo, mc5_len=4) == []

    cmt_raw = b"\x06\x07\x00\x08\x80(Init State\x00\x00\x00\x04\x00\x80(Run Motor\x00\x00"
    assert parse_network_comments(cmt_raw) == ["Init State", "Run Motor"]


def test_export_tia_xml_filters_to_tags_and_escapes(tmp_path: Path) -> None:
    symtab = SymbolTable()
    symtab.add(SymbolEntry(symbol="Start_PB", address="I 0.0", data_type="BOOL", comment="Start & Run"))
    symtab.add(SymbolEntry(symbol="Motor_Q", address="Q 0.0", data_type="BOOL", comment="Main output"))
    symtab.add(SymbolEntry(symbol="MainOB", address="OB 1", data_type="OB 1", comment="Skip block"))

    xml_path = symtab.export_tia_xml(tmp_path / "tags_tia.xml", table_name="Line1")
    root = ET.parse(xml_path).getroot()
    assert root.tag == "Document"
    tags = root.findall(".//SW.Tags.PlcTag")
    assert len(tags) == 2
    names = [t.findtext("./AttributeList/Name") for t in tags]
    addrs = [t.findtext("./AttributeList/LogicalAddress") for t in tags]
    assert names == ["Start_PB", "Motor_Q"]
    assert addrs == ["%I0.0", "%Q0.0"]
    assert tags[0].findtext(".//Text") == "Start & Run"


def test_project_interface_instance_db_and_network_splitting(tmp_path: Path) -> None:
    symlist = build_dbf(
        fields=[("_SKZ", "C", 20, 0), ("_OPIEC", "C", 12, 0), ("_DATATYP", "C", 8, 0), ("_COMMENT", "C", 24, 0)],
        rows=[
            (False, {"_SKZ": "CtrlFB", "_OPIEC": "FB 1", "_DATATYP": "FB 1", "_COMMENT": ""}),
            (False, {"_SKZ": "Start", "_OPIEC": "I 0.0", "_DATATYP": "BOOL", "_COMMENT": "Start PB"}),
        ],
    )
    subblk = build_dbf(
        fields=[
            ("SUBBLKTYP", "C", 5, 0),
            ("BLKNUMBER", "C", 5, 0),
            ("BLKLANG", "C", 5, 0),
            ("MC5LEN", "N", 11, 0),
            ("ADDLEN", "N", 11, 0),
            ("MC5CODE", "M", 10, 0),
            ("SSBPART", "M", 10, 0),
            ("ADDINFO", "M", 10, 0),
        ],
        rows=[
            # FC 1 code (2 networks: 4B + 2B, trailing BE = 2B -> total 8B)
            (False, {"SUBBLKTYP": "00012", "BLKNUMBER": "00001", "BLKLANG": "00001", "MC5LEN": 8, "ADDLEN": 6, "MC5CODE": 1, "SSBPART": 0, "ADDINFO": 2}),
            # FC 1 interface (00005)
            (False, {"SUBBLKTYP": "00005", "BLKNUMBER": "00001", "BLKLANG": "00001", "MC5LEN": 40, "ADDLEN": 0, "MC5CODE": 3, "SSBPART": 0, "ADDINFO": 0}),
            # FC 1 comments (00019)
            (False, {"SUBBLKTYP": "00019", "BLKNUMBER": "00001", "BLKLANG": "00001", "MC5LEN": 32, "ADDLEN": 0, "MC5CODE": 4, "SSBPART": 0, "ADDINFO": 0}),
            # Instance DB 10 -> FB 1
            (False, {"SUBBLKTYP": "00010", "BLKNUMBER": "00010", "BLKLANG": "00005", "MC5LEN": 6, "ADDLEN": 0, "MC5CODE": 0, "SSBPART": 5, "ADDINFO": 0}),
            # Shared DB 20 with STRUCT interface
            (False, {"SUBBLKTYP": "00010", "BLKNUMBER": "00020", "BLKLANG": "00005", "MC5LEN": 4, "ADDLEN": 0, "MC5CODE": 0, "SSBPART": 0, "ADDINFO": 0}),
            (False, {"SUBBLKTYP": "00006", "BLKNUMBER": "00020", "BLKLANG": "00005", "MC5LEN": 32, "ADDLEN": 0, "MC5CODE": 6, "SSBPART": 0, "ADDINFO": 0}),
        ],
    )
    dbt = build_dbt(
        {
            1: bytes([0xC0, 0x00, 0x90, 0x00, 0x80, 0x00, 0x65, 0x00]),  # Net1: A I0.0; S M0.0 | Net2: A M0.0; BE
            2: struct.pack("<HHH", 2, 4, 2),
            3: b"\r\nVAR_INPUT\r\n  En : BOOL ;\r\nEND_VAR\r\n",
            4: b"\x00(First Net\x00\x00\x00(Second Net\x00\x00",
            5: bytes([0x0A, 0x01, 0x00, 0x1C]),
            6: b"\r\nSTRUCT\r\n  Speed : INT ;\r\nEND_STRUCT;\r\n",
        }
    )

    zpath = tmp_path / "A2Test.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("A2Test/YDBs/SYMLIST.DBF", symlist)
        zf.writestr("A2Test/ombstx/offline/00000001/SUBBLK.DBF", subblk)
        zf.writestr("A2Test/ombstx/offline/00000001/SUBBLK.DBT", dbt)

    project = load_project(zpath)
    out = tmp_path / "out"
    summary = export_project(project, out)

    fc1_awl = (out / "awl" / "FC_1.awl").read_text(encoding="utf-8")
    assert "VAR_INPUT" in fc1_awl
    assert "  En : BOOL ;" in fc1_awl
    assert fc1_awl.count("NETWORK") == 2
    assert "TITLE = First Net" in fc1_awl
    assert "TITLE = Second Net" in fc1_awl

    db10_awl = (out / "awl" / "DB_10.awl").read_text(encoding="utf-8")
    assert "DATA_BLOCK DB 10" in db10_awl
    assert '"CtrlFB"' in db10_awl

    db20_awl = (out / "awl" / "DB_20.awl").read_text(encoding="utf-8")
    assert "STRUCT" in db20_awl
    assert "  Speed : INT ;" in db20_awl

    assert summary.tags_xml.exists()
    report = json.loads(summary.report_json.read_text(encoding="utf-8"))
    assert report["interfaces_extracted"] == 2
    assert report["instance_db_count"] == 1
    assert report["shared_db_count"] == 1
    assert report["tia_tag_table_xml"] == "tags_tia.xml"
