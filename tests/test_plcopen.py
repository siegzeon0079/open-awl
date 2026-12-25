"""Unit tests for PLCopen TC6 XML exporter (A5.9.1)."""

from __future__ import annotations

from pathlib import Path
import sys
from xml.etree import ElementTree as ET

from open_awl import __version__, export_plcopen_xml
from open_awl.cli import main as cli_main
from open_awl.mc7 import DisassemblyResult, Instruction
from open_awl.project import CompiledBlock, S7Project
from open_awl.symbols import SymbolEntry, SymbolTable

TC6_NS = "http://www.plcopen.org/xml/tc6_0201"
XHTML_NS = "http://www.w3.org/1999/xhtml"
NS = {"tc6": TC6_NS, "xhtml": XHTML_NS}

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from build_pages import build_site


def test_export_plcopen_xml_structure_types_and_escaping() -> None:
    symbols = SymbolTable()
    for sym, addr, dtype, cmt in [
        ("StartPB", "I 0.0", "BOOL", "Start & Go <now>"),
        ("MotorQ", "Q 0.0", "BOOL", "Motor coil"),
        ("RawWord", "MW 2", "WORD", "Status word"),
        ("CycleTime", "T 1", "S5TIME", "Timer preset"),
        ("LegacyTimer", "T 2", "TIMER", "Legacy S7 timer"),
        ("PartCount", "C 1", "COUNTER", "Part counter"),
        ("CustomUdt", "DB 5", "UDT10", "Derived type"),
    ]:
        symbols.add(SymbolEntry(symbol=sym, address=addr, data_type=dtype, comment=cmt))

    ob1 = CompiledBlock(
        block_type="OB",
        block_number=1,
        title="Main <Cycle> & Init",
        language="LAD",
        disassembly=DisassemblyResult(
            instructions=[
                Instruction(offset=0, raw=b"\x80\x00", mnemonic="A", operand="I 0.0"),
                Instruction(offset=2, raw=b"\xA0\x00", mnemonic="=", operand="Q 0.0"),
                Instruction(offset=4, raw=b"\x65\x00", mnemonic="BE"),
            ],
            decoded_count=3,
            unknown_count=0,
        ),
        network_lengths=[6],
    )
    fc2 = CompiledBlock(
        block_type="FC",
        block_number=2,
        title="Pointer STL",
        language="STL",
        disassembly=DisassemblyResult(
            instructions=[
                Instruction(offset=0, raw=b"\xFE\x03\x00\x00\x00\x00", mnemonic="LAR1", operand="P#0.0"),
                Instruction(offset=6, raw=b"\x65\x00", mnemonic="BE"),
            ],
            decoded_count=2,
            unknown_count=0,
        ),
        network_lengths=[8],
    )
    proj = S7Project(name="PlcOpenDemo", source_path="synthetic://plcopen", symbols=symbols, blocks=[ob1, fc2])

    xml_text = export_plcopen_xml(proj)
    assert xml_text.startswith("<?xml")
    root = ET.fromstring(xml_text)
    assert root.tag == f"{{{TC6_NS}}}project"

    fh = root.find("tc6:fileHeader", NS)
    assert fh is not None
    assert fh.attrib["companyName"] == "open-awl"
    assert fh.attrib["productName"] == "open-awl"
    assert fh.attrib["productVersion"] == __version__
    assert fh.attrib["creationDateTime"] == "2026-01-01T00:00:00"

    ch = root.find("tc6:contentHeader", NS)
    assert ch is not None
    assert ch.attrib["name"] == "PlcOpenDemo"

    pous = root.findall("tc6:types/tc6:pous/tc6:pou", NS)
    assert len(pous) == 2
    by_name = {p.attrib["name"]: p for p in pous}
    assert by_name["OB_1"].attrib["pouType"] == "program"
    assert by_name["FC_2"].attrib["pouType"] == "function"

    ob1_st = by_name["OB_1"].find("tc6:body/tc6:ST/xhtml:p", NS)
    assert ob1_st is not None and ob1_st.text is not None
    assert "MotorQ := StartPB;" in ob1_st.text

    ob1_doc = by_name["OB_1"].find("tc6:documentation/xhtml:p", NS)
    assert ob1_doc is not None and ob1_doc.text == "Main <Cycle> & Init"

    fc2_st = by_name["FC_2"].find("tc6:body/tc6:ST/xhtml:p", NS)
    assert fc2_st is not None and fc2_st.text is not None
    assert "Non-graphical STL network" in fc2_st.text

    gvars = root.findall("tc6:instances/tc6:configurations/tc6:configuration[@name='S7_Config']/tc6:globalVars/tc6:variable", NS)
    gvar_map = {v.attrib["name"]: v for v in gvars}
    assert gvar_map["StartPB"].attrib["address"] == "I 0.0"
    assert gvar_map["StartPB"].find("tc6:type/tc6:BOOL", NS) is not None
    assert gvar_map["StartPB"].find("tc6:documentation/xhtml:p", NS).text == "Start & Go <now>"
    assert gvar_map["RawWord"].find("tc6:type/tc6:WORD", NS) is not None
    assert gvar_map["CycleTime"].find("tc6:type/tc6:TIME", NS) is not None
    assert gvar_map["LegacyTimer"].find("tc6:type/tc6:TIME", NS) is not None
    assert gvar_map["PartCount"].find("tc6:type/tc6:UINT", NS) is not None
    derived = gvar_map["CustomUdt"].find("tc6:type/tc6:derived", NS)
    assert derived is not None and derived.attrib["name"] == "UDT10"


def test_cli_export_plcopen_flag_and_pages_button(synthetic_s7p_zip: Path, tmp_path: Path) -> None:
    export_dir = tmp_path / "exp"
    plcopen_out = tmp_path / "out_plcopen.xml"
    rc = cli_main(["export", str(synthetic_s7p_zip), "-o", str(export_dir), "--plcopen", str(plcopen_out)])
    assert rc == 0
    assert plcopen_out.exists()
    root = ET.fromstring(plcopen_out.read_text(encoding="utf-8"))
    assert root.tag == f"{{{TC6_NS}}}project"

    site = build_site(tmp_path / "_site")
    index_txt = (site / "index.html").read_text(encoding="utf-8")
    assert 'id="dl-plcopen"' in index_txt
    assert "plcopen.xml" in index_txt
    assert "export_plcopen_xml" in index_txt
    assert "_plcopen.xml" in index_txt
