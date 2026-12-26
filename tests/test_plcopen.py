"""Unit tests for PLCopen TC6 XML exporter (A5.9.1)."""

from __future__ import annotations

from pathlib import Path
import sys
from xml.etree import ElementTree as ET

from open_awl import __version__, export_plcopen_xml
from open_awl.cli import main as cli_main
from open_awl.graph import GraphStep, GraphTransition, S7GraphSequence
from open_awl.interface import BlockInterface, InterfaceSection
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

    gvars = root.findall("tc6:instances/tc6:configurations/tc6:configuration[@name='Config0']/tc6:globalVars/tc6:variable", NS)
    gvar_map = {v.attrib["name"]: v for v in gvars}
    assert gvar_map["StartPB"].attrib["address"] == "%IX0.0"
    assert gvar_map["StartPB"].find("tc6:type/tc6:BOOL", NS) is not None
    assert gvar_map["StartPB"].find("tc6:documentation/xhtml:p", NS).text == "Start & Go <now>"
    assert gvar_map["MotorQ"].attrib["address"] == "%QX0.0"
    assert gvar_map["RawWord"].attrib["address"] == "%MW2"
    assert gvar_map["RawWord"].find("tc6:type/tc6:WORD", NS) is not None
    assert gvar_map["CycleTime"].find("tc6:type/tc6:TIME", NS) is not None
    assert gvar_map["LegacyTimer"].find("tc6:type/tc6:TIME", NS) is not None
    assert gvar_map["PartCount"].find("tc6:type/tc6:UINT", NS) is not None
    assert "CustomUdt" not in gvar_map

    # Resource / task / pouInstance entry point
    res = root.find("tc6:instances/tc6:configurations/tc6:configuration[@name='Config0']/tc6:resource[@name='Res0']", NS)
    assert res is not None
    task = res.find("tc6:task[@name='MainTask']", NS)
    assert task is not None
    assert task.attrib["priority"] == "0"
    assert task.attrib["interval"] == "T#20ms"
    pou_inst = task.find("tc6:pouInstance[@name='Inst0']", NS)
    assert pou_inst is not None
    assert pou_inst.attrib["typeName"] == "OB_1"


def test_plcopen_sanitization_interface_and_s7_graph() -> None:
    symbols = SymbolTable()
    for sym, addr, dtype, cmt in [
        ("COMPLETE RESTART", "OB 100", "OB", "Startup OB"),
        ("MY_FB", "FB 1", "FB", "FB entry"),
        ("UTIL_FC", "FC 72", "FC", "Runtime FC"),
        ("TIME_SFC", "SFC 64", "SFC", "System FC"),
        ("SENS_IN", "I 16.2", "BOOL", "Sensor"),
        ("VALVE_OUT", "Q 0.3", "BOOL", "Valve"),
        ("FLAG_MEM", "M 128.1", "BOOL", "Flag"),
        ("ANA_IN", "PIW 256", "WORD", "Analog in"),
        ("ANA_OUT", "PQW 258", "WORD", "Analog out"),
        ("BYTE_IN", "IB 4", "BYTE", "Byte in"),
        ("WORD_IN", "IW 6", "WORD", "Word in"),
        ("DWORD_IN", "ID 8", "DWORD", "Dword in"),
        ("BYTE_OUT", "QB 4", "BYTE", "Byte out"),
        ("WORD_OUT", "QW 6", "WORD", "Word out"),
        ("DWORD_OUT", "QD 8", "DWORD", "Dword out"),
        ("BYTE_MEM", "MB 10", "BYTE", "Byte mem"),
        ("WORD_MEM", "MW 12", "WORD", "Word mem"),
        ("DWORD_MEM", "MD 14", "DWORD", "Dword mem"),
        ("123_FC", "FC 5", "FC", "Leading digit"),
    ]:
        symbols.add(SymbolEntry(symbol=sym, address=addr, data_type=dtype, comment=cmt))

    ob100 = CompiledBlock(
        block_type="OB",
        block_number=100,
        title="Startup",
        language="STL",
        interface=BlockInterface(
            sections=[
                InterfaceSection(kind="VAR_INPUT", declarations=["Enable : BOOL := TRUE; // Run enable"]),
                InterfaceSection(kind="VAR_OUTPUT", declarations=["Ready : BOOL; // Ready flag"]),
                InterfaceSection(kind="VAR", declarations=["Counter : INT := 0;"]),
                InterfaceSection(kind="VAR_TEMP", declarations=["TmpVal : WORD;"]),
            ]
        ),
        disassembly=DisassemblyResult(
            instructions=[
                Instruction(offset=0, raw=b"\x80\x00", mnemonic="A", operand="I 16.2"),
                Instruction(offset=2, raw=b"\xA0\x00", mnemonic="=", operand="Q 0.3"),
                Instruction(offset=4, raw=b"\x65\x00", mnemonic="BE"),
            ],
            decoded_count=3,
            unknown_count=0,
        ),
        network_lengths=[6],
    )
    fc5 = CompiledBlock(
        block_type="FC",
        block_number=5,
        title="Inline normalize",
        language="STL",
        disassembly=DisassemblyResult(
            instructions=[
                Instruction(offset=0, raw=b"\x80\x00", mnemonic="A", operand="M 129.4"),
                Instruction(offset=2, raw=b"\x80\x00", mnemonic="A", operand="DIX 2294.0"),
                Instruction(offset=4, raw=b"\x65\x00", mnemonic="BE"),
            ],
            decoded_count=3,
            unknown_count=0,
        ),
        network_lengths=[6],
    )
    fb10 = CompiledBlock(
        block_type="FB",
        block_number=10,
        title="Sequencer",
        language="S7-GRAPH",
        is_s7_graph=True,
        s7_graph=S7GraphSequence(
            block_label="FB 10",
            title="Sequencer",
            step_count=2,
            transition_count=2,
            chain_count=1,
            initial_steps=[1],
            steps=[
                GraphStep(index=1, number=1, name="Idle", is_initial=True, actions_summary=["Q 0.3 := FALSE"]),
                GraphStep(index=2, number=2, name="Run", actions_summary=["Q 0.3 := TRUE"]),
            ],
            transitions=[
                GraphTransition(index=1, number=1, name="T1", pred_step=1, next_step=2, condition_summary="I 16.2"),
                GraphTransition(index=2, number=2, name="T2", pred_step=2, next_step=1, is_loop=True, condition_summary="M 128.1"),
            ],
        ),
    )

    proj = S7Project(name="SanitizeTest", source_path="synthetic://sanitize", symbols=symbols, blocks=[ob100, fc5, fb10])
    xml_text = export_plcopen_xml(proj)
    root = ET.fromstring(xml_text)

    # Global vars filter out block-table entries and normalize IEC addresses
    gvars = root.findall("tc6:instances/tc6:configurations/tc6:configuration[@name='Config0']/tc6:globalVars/tc6:variable", NS)
    gvar_map = {v.attrib["name"]: v.attrib.get("address") for v in gvars}
    for excluded in ("COMPLETE_RESTART", "MY_FB", "UTIL_FC", "TIME_SFC", "123_FC", "POU_123_FC"):
        assert excluded not in gvar_map
    assert gvar_map["SENS_IN"] == "%IX16.2"
    assert gvar_map["VALVE_OUT"] == "%QX0.3"
    assert gvar_map["FLAG_MEM"] == "%MX128.1"
    assert gvar_map["ANA_IN"] == "%IW256"
    assert gvar_map["ANA_OUT"] == "%QW258"
    assert gvar_map["BYTE_IN"] == "%IB4"
    assert gvar_map["WORD_IN"] == "%IW6"
    assert gvar_map["DWORD_IN"] == "%ID8"
    assert gvar_map["BYTE_OUT"] == "%QB4"
    assert gvar_map["WORD_OUT"] == "%QW6"
    assert gvar_map["DWORD_OUT"] == "%QD8"
    assert gvar_map["BYTE_MEM"] == "%MB10"
    assert gvar_map["WORD_MEM"] == "%MW12"
    assert gvar_map["DWORD_MEM"] == "%MD14"

    # Sanitized POU names and preserved original label in documentation
    pous = {p.attrib["name"]: p for p in root.findall("tc6:types/tc6:pous/tc6:pou", NS)}
    assert "COMPLETE_RESTART" in pous
    assert "POU_123_FC" in pous
    ob_doc = pous["COMPLETE_RESTART"].find("tc6:documentation/xhtml:p", NS)
    assert ob_doc is not None and "COMPLETE RESTART" in (ob_doc.text or "")

    # Entry pouInstance picks first program (COMPLETE_RESTART)
    pou_inst = root.find("tc6:instances/tc6:configurations/tc6:configuration[@name='Config0']/tc6:resource[@name='Res0']/tc6:task/tc6:pouInstance", NS)
    assert pou_inst is not None and pou_inst.attrib["typeName"] == "COMPLETE_RESTART"

    # Interface variables populated
    iface = pous["COMPLETE_RESTART"].find("tc6:interface", NS)
    assert iface is not None
    assert iface.find("tc6:inputVars/tc6:variable[@name='Enable']/tc6:type/tc6:BOOL", NS) is not None
    assert iface.find("tc6:outputVars/tc6:variable[@name='Ready']/tc6:type/tc6:BOOL", NS) is not None
    assert iface.find("tc6:localVars/tc6:variable[@name='Counter']/tc6:type/tc6:INT", NS) is not None
    assert iface.find("tc6:tempVars/tc6:variable[@name='TmpVal']/tc6:type/tc6:WORD", NS) is not None

    # Inline ST addresses normalized
    fc5_st = pous["POU_123_FC"].find("tc6:body/tc6:ST/xhtml:p", NS)
    assert fc5_st is not None and fc5_st.text is not None
    assert "M 129.4" not in fc5_st.text
    assert "DIX 2294.0" not in fc5_st.text
    assert "%MX129.4" in fc5_st.text
    assert "DIX_2294_0" in fc5_st.text

    # S7-GRAPH exports CASE _step OF state machine
    fb10_st = pous["FB_10"].find("tc6:body/tc6:ST/xhtml:p", NS)
    assert fb10_st is not None and fb10_st.text is not None
    assert "CASE _step OF" in fb10_st.text
    assert "END_CASE;" in fb10_st.text
    assert "Idle" in fb10_st.text
    assert "Run" in fb10_st.text
    assert "%QX0.3" in fb10_st.text
    assert "%IX16.2" in fb10_st.text
    assert "_step := 2;" in fb10_st.text
    assert "_step := 1;" in fb10_st.text
    fb10_local_step = pous["FB_10"].find("tc6:interface/tc6:localVars/tc6:variable[@name='_step']", NS)
    assert fb10_local_step is not None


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
