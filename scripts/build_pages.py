"""Build static GitHub Pages Pyodide inspector site under _site/."""

from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from open_awl.graph import parse_s7_graph
from open_awl.hardware import HardwareDevice
from open_awl.html_dossier import render_html_dossier
from open_awl.interface import parse_interface_text
from open_awl.mc7 import DisassemblyResult, Instruction, disassemble
from open_awl.project import CompiledBlock, S7Project, VerbatimSource
from open_awl.symbols import SymbolEntry, SymbolTable


def _build_traffic_light_demo() -> S7Project:
    symbols = SymbolTable()
    for sym, addr, dtype, cmt in [
        ("Start_PB", "I 0.0", "BOOL", "Start sequence pushbutton"),
        ("Stop_PB", "I 0.1", "BOOL", "Stop pushbutton"),
        ("NS_Green", "Q 0.0", "BOOL", "North-South green lamp"),
        ("NS_Yellow", "Q 0.1", "BOOL", "North-South yellow lamp"),
        ("NS_Red", "Q 0.2", "BOOL", "North-South red lamp"),
        ("EW_Green", "Q 1.0", "BOOL", "East-West green lamp"),
        ("Run_Latch", "M 10.0", "BOOL", "Cycle active flag"),
        ("Phase_Timer", "T 1", "TIMER", "Phase transition timer"),
        ("Traffic_Ctrl", "FC 1", "FC 1", "Main traffic light state logic"),
    ]:
        symbols.add(SymbolEntry(symbol=sym, address=addr, data_type=dtype, comment=cmt))

    ob1_mc7 = bytes([0x3D, 0x01, 0x70, 0x0B, 0x00, 0x02, 0x65, 0x00])
    fc1_mc7 = bytes([
        0xC0, 0x00, 0x90, 0x0A,                          # Net 1: A I0.0; S M10.0
        0x80, 0x0A, 0x30, 0x0C, 0x20, 0x05, 0x1C, 0x01,  # Net 2: A M10.0; L S5T#5S; SD T1
        0xF8, 0x01, 0xD0, 0x80,                          # Net 3: A T1; S Q0.0
        0x65, 0x00,                                      # BE
    ])
    ob1 = CompiledBlock(
        block_type="OB",
        block_number=1,
        title="Main Cycle",
        author="open-awl",
        family="DEMO",
        language="STL",
        raw_mc7=ob1_mc7,
        disassembly=disassemble(ob1_mc7),
    )
    fc1 = CompiledBlock(
        block_type="FC",
        block_number=1,
        title="Traffic Light Controller",
        author="open-awl",
        family="DEMO",
        language="STL",
        raw_mc7=fc1_mc7,
        disassembly=disassemble(fc1_mc7),
        interface=parse_interface_text(
            "VAR_INPUT\n  Enable : BOOL ;\nEND_VAR\nVAR_TEMP\n  StepDone : BOOL ;\nEND_VAR\n"
        ),
        network_lengths=[4, 8, 4],
        network_comments=["Latch Start Command", "Phase Timer Delay", "Drive Green Lamp"],
    )
    return S7Project(
        name="TrafficLight_Demo",
        source_path="synthetic://traffic_light_demo",
        symbols=symbols,
        blocks=[ob1, fc1],
    )


def _build_conveyor_fb_demo() -> S7Project:
    symbols = SymbolTable()
    for sym, addr, dtype, cmt in [
        ("PhotoEye_In", "I 0.2", "BOOL", "Entry photoeye sensor"),
        ("Belt_Motor", "Q 0.4", "BOOL", "Conveyor drive contactor"),
        ("Auto_Mode", "M 100.0", "BOOL", "Automatic mode enabled"),
        ("ConveyorCtrl", "FB 1", "FB 1", "Reusable conveyor control FB"),
        ("Conv_Line1_DB", "DB 10", "DB 10", "Instance DB for Conveyor 1"),
        ("Conv_Line2_DB", "DB 11", "DB 11", "Instance DB for Conveyor 2"),
    ]:
        symbols.add(SymbolEntry(symbol=sym, address=addr, data_type=dtype, comment=cmt))

    fb1_mc7 = bytes([
        0x79, 0x58, 0x00, 0x00,  # A DIX 0.0
        0x79, 0xD8, 0x00, 0x20,  # = DIX 32.0
        0x65, 0x00,              # BE
    ])
    fb1 = CompiledBlock(
        block_type="FB",
        block_number=1,
        title="Conveyor Control FB",
        author="open-awl",
        family="DEMO",
        language="STL",
        raw_mc7=fb1_mc7,
        disassembly=disassemble(fb1_mc7),
        interface=parse_interface_text(
            "VAR_INPUT\n  AutoEnable : BOOL ;\n  PartSensor : BOOL ;\nEND_VAR\n"
            "VAR_OUTPUT\n  MotorCmd : BOOL ;\nEND_VAR\n"
        ),
        network_comments=["Drive conveyor motor from instance enable"],
    )
    db10 = CompiledBlock(
        block_type="DB",
        block_number=10,
        title="Line 1 Instance",
        language="DB",
        parent_fb=1,
    )
    db11 = CompiledBlock(
        block_type="DB",
        block_number=11,
        title="Line 2 Instance",
        language="DB",
        parent_fb=1,
    )
    scl = VerbatimSource(
        filename="speed_scale.SCL",
        relative_path="s7asrcom/00000001/speed_scale.SCL",
        extension=".scl",
        content=(
            "FUNCTION FC20 : REAL\n"
            "VAR_INPUT\n"
            "  RawSpeed : INT;\n"
            "END_VAR\n"
            "BEGIN\n"
            "  FC20 := INT_TO_REAL(RawSpeed) * 0.01;\n"
            "END_FUNCTION\n"
        ),
    )
    return S7Project(
        name="ConveyorFB_Demo",
        source_path="synthetic://conveyor_fb_demo",
        symbols=symbols,
        blocks=[fb1, db10, db11],
        verbatim_sources=[scl],
    )


def _build_s7graph_sequencer_demo() -> S7Project:
    import struct

    symbols = SymbolTable()
    for sym, addr, dtype, cmt in [
        ("Part_Present", "I 0.0", "BOOL", "Infeed part detection sensor"),
        ("Clamp_Closed", "I 0.1", "BOOL", "Pneumatic clamp closed switch"),
        ("Reject_Part", "I 0.2", "BOOL", "Vision reject signal"),
        ("Pack_Done", "I 0.3", "BOOL", "Outfeed pack complete"),
        ("Safety_OK", "I 1.0", "BOOL", "Safety relay healthy"),
        ("Clamp_Valve", "Q 0.0", "BOOL", "Close gripper clamp"),
        ("Pick_Arm", "Q 0.1", "BOOL", "Move pick-and-place arm"),
        ("Reject_Diverter", "Q 0.2", "BOOL", "Divert rejected part"),
        ("Pack_Conveyor", "Q 1.0", "BOOL", "Run packaging conveyor"),
        ("Cycle_Flag", "M 10.0", "BOOL", "Packaging cycle running"),
        ("Pack_Seq_FB", "FB 1", "FB 1", "2-chain Packaging S7-GRAPH FB"),
    ]:
        symbols.add(SymbolEntry(symbol=sym, address=addr, data_type=dtype, comment=cmt))

    # 2 chains, 6 steps, 7 transitions (T2/T4 alt branch from S2, T3/T4 loops)
    iface = """
VAR
  SINI : ARRAY [0 .. 3] OF BYTE := B#16#3, B#16#1, B#16#5;
  PSTT : ARRAY [0 .. 7] OF BYTE := B#16#0, B#16#1, B#16#2, B#16#3, B#16#2, B#16#4, B#16#5, B#16#6;
  NSTT : ARRAY [0 .. 7] OF BYTE := B#16#0, B#16#2, B#16#3, B#16#1, B#16#4, B#16#1, B#16#6, B#16#5;
  LSTT : ARRAY [0 .. 7] OF BYTE := B#16#0, B#16#0, B#16#0, B#16#1, B#16#0, B#16#1, B#16#0, B#16#5;
  ATAB : ARRAY [0 .. 7] OF BYTE := B#16#0, B#16#1, B#16#4, B#16#3, B#16#2, B#16#5, B#16#6, B#16#7;
  PTTS : ARRAY [0 .. 6] OF BYTE := B#16#0, B#16#0, B#16#1, B#16#2, B#16#4, B#16#0, B#16#6;
  NTTS : ARRAY [0 .. 6] OF BYTE := B#16#0, B#16#1, B#16#2, B#16#3, B#16#5, B#16#6, B#16#7;
  T_CNT : BYTE := B#16#7;
  S_CNT : BYTE := B#16#6;
  SQ_CNT : BYTE := B#16#2;
END_VAR
"""

    def _nrec(name: str, num: int) -> bytes:
        p = f"( {name} {num:04d}".encode("cp1252")
        return b"\x06\x07\x00\x08\x00\x06\x00\x00" + bytes([0x00, len(p), 0x00, 0x01, 0x00, 0x80]) + p

    def _crec(name: str, comment: str) -> bytes:
        body = f"{name}@{comment}".encode("cp1252")
        return b"\x07\x00" + bytes([len(body)]) + b"\x00\x06\x00" + body

    names_mc5 = b"".join([
        _nrec("G7T_0", 0),
        _nrec("PartReady", 1),
        _nrec("Clamped", 2),
        _nrec("CycleEnd", 3),
        _nrec("BadPart", 4),
        _nrec("Cleared", 5),
        _nrec("SafeRun", 6),
        _nrec("PackFin", 7),
        _nrec("G7S_0", 0),
        _crec("WaitPart", "Infeed idle"),
        _nrec("WaitPart", 1),
        _crec("ClampPart", "Close pneumatic gripper"),
        _nrec("ClampPart", 2),
        _crec("PlaceGood", "Move to pack lane"),
        _nrec("PlaceGood", 3),
        _crec("RejectBin", "Divert to reject chute"),
        _nrec("RejectBin", 4),
        _crec("ConvIdle", "Outfeed standby"),
        _nrec("ConvIdle", 5),
        _crec("ConvRun", "Advance carton"),
        _nrec("ConvRun", 6),
    ])
    names_ssb = b"\x03\x11\x00S7GRAPH V4 FB\x00Packaging & Pick-and-Place\x00"

    buf = bytearray()
    buf += struct.pack(">HH", 0x7009, 8)  # 7 transitions + 1
    t_epos = [len(buf) + i * 4 for i in range(8)]
    buf += b"\x00" * (8 * 4)
    buf += struct.pack(">HH", 0x7009, 7)  # 6 steps + 1
    s_epos = [len(buf) + i * 4 for i in range(7)]
    buf += b"\x00" * (7 * 4)
    exit_pos = len(buf)
    buf += bytes([0x65, 0x00])

    trans_code = [
        bytes([0xC0, 0x00, 0x65, 0x00]),  # T1: A I 0.0
        bytes([0xC1, 0x00, 0x65, 0x00]),  # T2: A I 0.1
        bytes([0xC3, 0x00, 0x65, 0x00]),  # T3: A I 0.3
        bytes([0xC2, 0x00, 0x65, 0x00]),  # T4: A I 0.2
        bytes([0xE2, 0x00, 0x65, 0x00]),  # T5: AN I 0.2
        bytes([0xC0, 0x01, 0x65, 0x00]),  # T6: A I 1.0
        bytes([0xC3, 0x00, 0x65, 0x00]),  # T7: A I 0.3
    ]
    t_targets = [exit_pos]
    for code in trans_code:
        t_targets.append(len(buf))
        buf += code

    step_code = [
        bytes([0x68, 0x1C, 0x65, 0x00]),  # S1: idle
        bytes([0xD0, 0x80, 0x65, 0x00]),  # S2: S Q 0.0
        bytes([0xD1, 0x80, 0x65, 0x00]),  # S3: S Q 0.1
        bytes([0xD2, 0x80, 0x65, 0x00]),  # S4: S Q 0.2
        bytes([0x68, 0x1C, 0x65, 0x00]),  # S5: idle
        bytes([0xD0, 0x81, 0x90, 0x0A, 0x65, 0x00]),  # S6: S Q 1.0; S M 10.0
    ]
    s_targets = [exit_pos]
    for code in step_code:
        s_targets.append(len(buf))
        buf += code

    for e_pos, tgt in zip(t_epos, t_targets):
        struct.pack_into(">Hh", buf, e_pos, 0x700B, (tgt - e_pos) // 2)
    for e_pos, tgt in zip(s_epos, s_targets):
        struct.pack_into(">Hh", buf, e_pos, 0x700B, (tgt - e_pos) // 2)

    raw_mc7 = bytes(buf)
    seq = parse_s7_graph(
        iface,
        names_mc5=names_mc5,
        names_ssb=names_ssb,
        raw_mc7=raw_mc7,
        symbols=symbols,
        block_label="FB 1",
    )
    fb1 = CompiledBlock(
        block_type="FB",
        block_number=1,
        title="Packaging & Pick-and-Place",
        author="open-awl",
        family="DEMO",
        language="S7-GRAPH",
        is_s7_graph=True,
        flags=["S7-GRAPH"],
        raw_mc7=raw_mc7,
        disassembly=disassemble(raw_mc7),
        s7_graph=seq,
    )
    return S7Project(
        name="S7GraphSequencer_Demo",
        source_path="synthetic://s7graph_sequencer_demo",
        symbols=symbols,
        blocks=[fb1],
    )


def _build_s7300_station_demo() -> S7Project:
    symbols = SymbolTable()
    for sym, addr, dtype, cmt in [
        ("Auto_Start", "I 0.0", "BOOL", "Station auto start pushbutton"),
        ("Guard_OK", "I 0.1", "BOOL", "Safety gate closed switch"),
        ("Fault_In", "I 0.2", "BOOL", "Overload relay input"),
        ("Pump_Run", "Q 0.0", "BOOL", "Main hydraulic pump contactor"),
        ("Horn_Out", "Q 0.1", "BOOL", "Audible warning beacon"),
        ("Alarm_Latch", "M 20.0", "BOOL", "Latched station fault flag"),
        ("Spare_Flag", "M 20.7", "BOOL", "Unreferenced spare marker"),
        ("Station_Main", "OB 1", "OB 1", "Main cyclic organization block"),
        ("Pump_Ctrl", "FC 10", "FC 10", "Primary pump start logic"),
        ("Safety_Override", "FC 11", "FC 11", "Secondary pump & alarm handler"),
        ("Valve_Driver", "FB 10", "FB 10", "Reusable valve actuation FB"),
        ("Valve_Inst_DB", "DB 20", "DB 20", "Shared valve instance DB"),
    ]:
        symbols.add(SymbolEntry(symbol=sym, address=addr, data_type=dtype, comment=cmt))

    hardware = [
        HardwareDevice(
            name="CPU_315_2PNDP",
            model="6ES7 315-2EH14-0AB0",
            category="CPU",
            location="Rack 0 / Slot 2",
            details="CPU 315-2 PN/DP (PROFINET + PROFIBUS)",
            source="SDB",
        ),
        HardwareDevice(
            name="CP_343_1_Lean",
            model="6GK7 343-1EX30-0XE0",
            category="CP",
            location="Rack 0 / Slot 4",
            details="CP 343-1 Lean Industrial Ethernet",
            source="SDB",
        ),
        HardwareDevice(
            name="DI32xDC24V",
            model="6ES7 321-1BL00-0AA0",
            category="I/O",
            location="Rack 0 / Slot 5",
            details="SM 321 Digital Input 32xDC24V (I 0.0..I 3.7)",
            source="SDB",
        ),
        HardwareDevice(
            name="DO32xDC24V",
            model="6ES7 322-1BL00-0AA0",
            category="I/O",
            location="Rack 0 / Slot 6",
            details="SM 322 Digital Output 32xDC24V (Q 0.0..Q 3.7)",
            source="SDB",
        ),
        HardwareDevice(
            name="TP177B_HMI",
            model="6AV6 642-0AA11-0AX1",
            category="HMI",
            location="PROFINET / Node 3",
            details="SIMATIC TP177B 6-inch Color PN/DP",
            source="SDB",
        ),
    ]

    # OB 1: calls FC 10, FC 11, and intentionally reuses DB 20 across two FB 10 calls (OA003 WARNING)
    ob1_ins = [
        Instruction(offset=0, raw=b"\x3D\x0A", mnemonic="CALL", operand="FC 10"),
        Instruction(offset=2, raw=b"\x3D\x0B", mnemonic="CALL", operand="FC 11"),
        Instruction(offset=4, raw=b"\x70\x0A", mnemonic="CALL", operand="FB 10, DB 20"),
        Instruction(offset=6, raw=b"\x70\x0A", mnemonic="CALL", operand="FB 10, DB 20"),
        Instruction(offset=8, raw=b"\x65\x00", mnemonic="BE"),
    ]
    ob1 = CompiledBlock(
        block_type="OB",
        block_number=1,
        title="Station Main Cycle",
        author="open-awl",
        family="DEMO",
        language="STL",
        disassembly=DisassemblyResult(instructions=ob1_ins, decoded_count=len(ob1_ins), unknown_count=0),
        network_lengths=[4, 6],
        network_comments=["Call station control FCs", "Call valve driver instances"],
    )

    # FC 10: writes Q 0.0 (first coil write) and sets M 20.0 without matching Reset (OA002 WARNING)
    fc10_ins = [
        Instruction(offset=0, raw=b"\xC0\x00", mnemonic="A", operand="I 0.0"),
        Instruction(offset=2, raw=b"\xC1\x00", mnemonic="A", operand="I 0.1"),
        Instruction(offset=4, raw=b"\xC8\x00", mnemonic="=", operand="Q 0.0"),
        Instruction(offset=6, raw=b"\xC2\x00", mnemonic="A", operand="I 0.2"),
        Instruction(offset=8, raw=b"\x90\x14", mnemonic="S", operand="M 20.0"),
        Instruction(offset=10, raw=b"\x65\x00", mnemonic="BE"),
    ]
    fc10 = CompiledBlock(
        block_type="FC",
        block_number=10,
        title="Pump Control",
        author="open-awl",
        family="DEMO",
        language="LAD",
        disassembly=DisassemblyResult(instructions=fc10_ins, decoded_count=len(fc10_ins), unknown_count=0),
        interface=parse_interface_text(
            "VAR_INPUT\n  Enable : BOOL ;\nEND_VAR\nVAR_TEMP\n  UnusedTmp : INT ;\nEND_VAR\n"
        ),
        network_lengths=[6, 6],
        network_comments=["Drive hydraulic pump", "Latch station fault"],
    )

    # FC 11: duplicate '=' coil write to Q 0.0 (OA001 ERROR) + 1 unknown opcode (OA004 INFO)
    fc11_ins = [
        Instruction(offset=0, raw=b"\xC1\x00", mnemonic="A", operand="I 0.1"),
        Instruction(offset=2, raw=b"\xC8\x00", mnemonic="=", operand="Q 0.0"),
        Instruction(offset=4, raw=b"\x80\x14", mnemonic="A", operand="M 20.0"),
        Instruction(offset=6, raw=b"\xC9\x00", mnemonic="=", operand="Q 0.1"),
        Instruction(offset=8, raw=b"\xDE\xAD", mnemonic="UNKNOWN", known=False),
        Instruction(offset=10, raw=b"\x65\x00", mnemonic="BE"),
    ]
    fc11 = CompiledBlock(
        block_type="FC",
        block_number=11,
        title="Safety Override & Alarm",
        author="open-awl",
        family="DEMO",
        language="STL",
        disassembly=DisassemblyResult(instructions=fc11_ins, decoded_count=5, unknown_count=1),
        network_lengths=[4, 8],
        network_comments=["Duplicate pump coil write (lint demo)", "Alarm horn & legacy opcode"],
    )

    fb10_ins = [
        Instruction(offset=0, raw=b"\xC0\x00", mnemonic="A", operand="I 0.0"),
        Instruction(offset=2, raw=b"\xC9\x00", mnemonic="=", operand="Q 0.1"),
        Instruction(offset=4, raw=b"\x65\x00", mnemonic="BE"),
    ]
    fb10 = CompiledBlock(
        block_type="FB",
        block_number=10,
        title="Valve Driver FB",
        author="open-awl",
        family="DEMO",
        language="LAD",
        disassembly=DisassemblyResult(instructions=fb10_ins, decoded_count=len(fb10_ins), unknown_count=0),
        interface=parse_interface_text(
            "VAR_INPUT\n  CmdOpen : BOOL ;\nEND_VAR\nVAR_OUTPUT\n  ValveOut : BOOL ;\nEND_VAR\n"
        ),
        network_lengths=[6],
        network_comments=["Drive output solenoid"],
    )

    db20 = CompiledBlock(
        block_type="DB",
        block_number=20,
        title="Valve Instance DB",
        language="DB",
        parent_fb=10,
    )

    scl_mode = VerbatimSource(
        filename="station_mode.SCL",
        relative_path="s7asrcom/00000001/station_mode.SCL",
        extension=".scl",
        content=(
            "FUNCTION FC12 : INT\n"
            "VAR_INPUT\n"
            "  ModeSel : INT;\n"
            "END_VAR\n"
            "BEGIN\n"
            "  CASE ModeSel OF\n"
            "    1: FC12 := 10;\n"
            "    2: FC12 := 20;\n"
            "  END_CASE;\n"
            "END_FUNCTION\n"
        ),
    )

    return S7Project(
        name="S7300Station_Demo",
        source_path="synthetic://s7300_station_demo",
        symbols=symbols,
        blocks=[ob1, fc10, fc11, fb10, db20],
        verbatim_sources=[scl_mode],
        hardware=hardware,
    )


def _build_analog_tank_fbd_demo() -> S7Project:
    symbols = SymbolTable()
    for sym, addr, dtype, cmt in [
        ("Level_Enable", "I 0.0", "BOOL", "Enable tank level control loop"),
        ("Dose_Pulse", "I 0.1", "BOOL", "Dosing stroke pulse sensor"),
        ("Inlet_Valve", "Q 0.0", "BOOL", "Tank inlet fill valve"),
        ("High_Alarm", "Q 0.1", "BOOL", "High tank level alarm lamp"),
        ("Dose_Ready", "M 30.0", "BOOL", "Dosing settle timer elapsed"),
        ("Settle_TON", "T 1", "TIMER", "Level settle on-delay timer"),
        ("Batch_CTU", "C 1", "COUNTER", "Completed dosing batch counter"),
        ("Raw_Level", "MD 40", "REAL", "Raw transducer value"),
        ("Zero_Offset", "MD 44", "REAL", "Transducer zero offset"),
        ("Net_Raw", "MD 48", "REAL", "Zero-adjusted level reading"),
        ("Scale_Gain", "MD 52", "REAL", "Engineering unit scale factor"),
        ("Scaled_Lvl", "MD 56", "REAL", "Scaled tank level (liters)"),
        ("Trim_Bias", "MD 60", "REAL", "Calibration trim bias"),
        ("Final_Lvl", "MD 64", "REAL", "Final compensated tank level"),
        ("High_SP", "MD 68", "REAL", "High level alarm setpoint"),
        ("Low_SP", "MD 72", "REAL", "Low level refill setpoint"),
        ("Tank_Scale_FC", "FC 30", "FC 30", "Analog tank scaling & dosing FBD"),
        ("Tank_Params_DB", "DB 30", "DB 30", "Tank scaling & setpoint parameters"),
    ]:
        symbols.add(SymbolEntry(symbol=sym, address=addr, data_type=dtype, comment=cmt))

    # Clean graphical FBD/LAD/ST/AWL networks showcasing SUB_R (-R), MUL_R (*R), ADD_R (+R),
    # comparators (>=R, <=R), TON (SD T 1), and CTU (CU C 1).
    fc30_ins = [
        # Net 1 (8 bytes): SUB_R -> Net_Raw := Raw_Level - Zero_Offset
        Instruction(offset=0, raw=b"\x00\x00", mnemonic="L", operand="MD 40"),
        Instruction(offset=2, raw=b"\x00\x00", mnemonic="L", operand="MD 44"),
        Instruction(offset=4, raw=b"\x59\x02", mnemonic="-R"),
        Instruction(offset=6, raw=b"\x00\x00", mnemonic="T", operand="MD 48"),
        # Net 2 (8 bytes): MUL_R -> Scaled_Lvl := Net_Raw * Scale_Gain
        Instruction(offset=8, raw=b"\x00\x00", mnemonic="L", operand="MD 48"),
        Instruction(offset=10, raw=b"\x00\x00", mnemonic="L", operand="MD 52"),
        Instruction(offset=12, raw=b"\x69\x02", mnemonic="*R"),
        Instruction(offset=14, raw=b"\x00\x00", mnemonic="T", operand="MD 56"),
        # Net 3 (8 bytes): ADD_R -> Final_Lvl := Scaled_Lvl + Trim_Bias
        Instruction(offset=16, raw=b"\x00\x00", mnemonic="L", operand="MD 56"),
        Instruction(offset=18, raw=b"\x00\x00", mnemonic="L", operand="MD 60"),
        Instruction(offset=20, raw=b"\x79\x02", mnemonic="+R"),
        Instruction(offset=22, raw=b"\x00\x00", mnemonic="T", operand="MD 64"),
        # Net 4 (10 bytes): Comparator <=R + Enable -> Inlet_Valve
        Instruction(offset=24, raw=b"\xC0\x00", mnemonic="A", operand="I 0.0"),
        Instruction(offset=26, raw=b"\x00\x00", mnemonic="L", operand="MD 64"),
        Instruction(offset=28, raw=b"\x00\x00", mnemonic="L", operand="MD 72"),
        Instruction(offset=30, raw=b"\x00\x00", mnemonic="<=R"),
        Instruction(offset=32, raw=b"\xC8\x00", mnemonic="=", operand="Q 0.0"),
        # Net 5 (10 bytes): Comparator >=R -> High_Alarm + TON settle timer
        Instruction(offset=34, raw=b"\x00\x00", mnemonic="L", operand="MD 64"),
        Instruction(offset=36, raw=b"\x00\x00", mnemonic="L", operand="MD 68"),
        Instruction(offset=38, raw=b"\x00\x00", mnemonic=">=R"),
        Instruction(offset=40, raw=b"\xC9\x00", mnemonic="=", operand="Q 0.1"),
        Instruction(offset=42, raw=b"\x30\x0C", mnemonic="L", operand="S5T#3S"),
        Instruction(offset=44, raw=b"\x1C\x01", mnemonic="SD", operand="T 1"),
        # Net 6 (8 bytes): Settle timer done + CTU dosing pulse counter
        Instruction(offset=46, raw=b"\xF8\x01", mnemonic="A", operand="T 1"),
        Instruction(offset=48, raw=b"\x88\x1E", mnemonic="=", operand="M 30.0"),
        Instruction(offset=50, raw=b"\xC1\x00", mnemonic="A", operand="I 0.1"),
        Instruction(offset=52, raw=b"\x00\x00", mnemonic="CU", operand="C 1"),
        Instruction(offset=54, raw=b"\x65\x00", mnemonic="BE"),
    ]
    fc30 = CompiledBlock(
        block_type="FC",
        block_number=30,
        title="Analog Tank Level & Dosing",
        author="open-awl",
        family="DEMO",
        language="FBD",
        disassembly=DisassemblyResult(instructions=fc30_ins, decoded_count=len(fc30_ins), unknown_count=0),
        interface=parse_interface_text(
            "VAR_INPUT\n  EnableLoop : BOOL ;\n  RawSensor : REAL ;\nEND_VAR\n"
            "VAR_OUTPUT\n  ScaledLevel : REAL ;\n  FillActive : BOOL ;\nEND_VAR\n"
        ),
        network_lengths=[8, 8, 8, 10, 12, 10],
        network_comments=[
            "SUB_R: Subtract zero offset",
            "MUL_R: Scale to engineering units",
            "ADD_R: Apply calibration trim bias",
            "Low-level comparator drives inlet valve",
            "High-level comparator & TON settle timer",
            "Settle flag & CTU dosing batch counter",
        ],
    )

    db30 = CompiledBlock(
        block_type="DB",
        block_number=30,
        title="Tank Scaling Parameters",
        author="open-awl",
        family="DEMO",
        language="DB",
        interface=parse_interface_text(
            "STRUCT\n"
            "  ZeroOffset : REAL := 4.0 ;\n"
            "  ScaleGain : REAL := 62.5 ;\n"
            "  TrimBias : REAL := 0.5 ;\n"
            "  LowSetpoint : REAL := 250.0 ;\n"
            "  HighSetpoint : REAL := 900.0 ;\n"
            "END_STRUCT ;\n"
        ),
    )

    return S7Project(
        name="AnalogTankFBD_Demo",
        source_path="synthetic://analog_tank_fbd_demo",
        symbols=symbols,
        blocks=[fc30, db30],
    )


def _package_open_awl_zip(out_zip: Path) -> None:
    pkg_dir = SRC_DIR / "open_awl"
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for py_file in sorted(pkg_dir.glob("*.py")):
            zf.write(py_file, arcname=f"open_awl/{py_file.name}")


_INDEX_HTML = """<!DOCTYPE html>
<html lang="en" data-theme="light" data-layout="classic">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>open-awl — Client-Side STEP 7 (.s7p) Inspector</title>
<style>
  :root, [data-theme="light"] {
    --bg-canvas: #ECEEF2;
    --bg-surface: #F7F8FA;
    --bg-elevated: #FFFFFF;
    --ink-primary: #1E242B;
    --ink-secondary: #525D6B;
    --border: #CFD5DE;
    --accent-active: #2563EB;
    --accent-active-bg: #DBEAFE;
    --accent-error: #DC2626;
    --accent-error-bg: #FEE2E2;
    --accent-warn: #D97706;
    --accent-info: #0369A1;
    --accent-info-bg: #E0F2FE;
  }
  [data-theme="dark"] {
    --bg-canvas: #1C2026;
    --bg-surface: #252B33;
    --bg-elevated: #2D3540;
    --ink-primary: #E2E6EC;
    --ink-secondary: #98A2B3;
    --border: #38414D;
    --accent-active: #2563EB;
    --accent-active-bg: rgba(37, 99, 235, 0.24);
    --accent-error: #DC2626;
    --accent-error-bg: rgba(220, 38, 38, 0.22);
    --accent-warn: #D97706;
    --accent-info: #0369A1;
    --accent-info-bg: rgba(3, 105, 161, 0.24);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
    font-size: 14px;
    line-height: 1.5;
    background: var(--bg-canvas);
    color: var(--ink-primary);
    display: flex;
    flex-direction: column;
    height: 100vh;
    overflow: hidden;
  }
  header {
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    padding: 0 16px;
    height: 49px;
    flex-shrink: 0;
    display: flex;
    flex-wrap: nowrap;
    gap: 10px;
    align-items: center;
    justify-content: space-between;
  }
  .brand { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  .brand h1 { margin: 0; font-size: 16px; font-weight: 700; }
  .brand a { color: var(--accent-active); font-size: 12px; font-weight: 600; text-decoration: none; }
  .brand a:hover { text-decoration: underline; }
  .privacy-pill {
    font-size: 12px;
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 4px;
    box-shadow: none;
    background: #E0F2FE;
    color: #0369A1;
    border: 1px solid #7DD3FC;
    white-space: nowrap;
  }
  [data-theme="dark"] .privacy-pill {
    background: #172554;
    color: #93C5FD;
    border: 1px solid #1D4ED8;
  }
  .toolbar { display: flex; flex-wrap: nowrap; gap: 6px; align-items: center; }
  .btn {
    padding: 4px 9px;
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 4px;
    cursor: pointer;
    text-decoration: none;
    white-space: nowrap;
  }
  .btn:hover:not(:disabled) { border-color: var(--accent-active); }
  .btn.active { border-color: var(--accent-active); background: var(--accent-active-bg); }
  .btn.primary { background: var(--accent-active); color: #fff; border-color: var(--accent-active); }
  .btn:disabled { opacity: 0.45; cursor: not-allowed; }
  .pill-group {
    display: inline-flex;
    border: 1px solid var(--border);
    border-radius: 4px;
    overflow: hidden;
    flex-shrink: 0;
  }
  .pill-group .btn {
    background: var(--bg-elevated);
    color: var(--ink-primary);
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 9px;
    border: 0;
    border-radius: 0;
  }
  .pill-group .btn + .btn { border-left: 1px solid var(--border); }
  .pill-group .btn.active {
    background: #2563EB;
    color: #FFFFFF;
  }
  .shell-label {
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--ink-secondary);
    white-space: nowrap;
  }
  .shell-select {
    height: 28px;
    padding: 0 26px 0 10px;
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    border-radius: 4px;
    border: 1px solid var(--border);
    background-color: var(--bg-elevated);
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23525D6B' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
    background-repeat: no-repeat;
    background-position: right 9px center;
    color: var(--ink-primary);
    cursor: pointer;
    appearance: none;
    -webkit-appearance: none;
    white-space: nowrap;
  }
  [data-theme="dark"] .shell-select {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%2398A2B3' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  }
  .shell-select:hover:not(:disabled) { border-color: #2563EB; }
  .shell-select:focus-visible { outline: 2px solid #2563EB; outline-offset: 1px; border-color: #2563EB; }
  .shell-select:disabled { opacity: 0.45; cursor: not-allowed; }
  .shell-select-export:not(:disabled) {
    border-color: #2563EB;
    background-color: #2563EB;
    color: #FFFFFF;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23FFFFFF' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  }
  .shell-select-export option {
    background-color: var(--bg-elevated);
    color: var(--ink-primary);
  }
  .subbar {
    padding: 6px 14px;
    min-height: 44px;
    flex-shrink: 0;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: nowrap;
    gap: 12px;
    align-items: center;
    justify-content: space-between;
  }
  .subbar-status {
    display: none;
  }
  [data-layout="compact"] .subbar {
    flex-wrap: nowrap;
    min-height: 44px;
    padding: 6px 14px;
    gap: 12px;
  }
  [data-layout="compact"] .demo-group {
    flex-wrap: nowrap;
    gap: 6px;
    flex-shrink: 0;
  }
  [data-layout="compact"] .drop-zone {
    flex: 1;
    min-width: 240px;
    padding: 5px 12px;
    font-size: 12px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  [data-layout="compact"] .subbar .toolbar {
    flex-wrap: nowrap;
    gap: 6px;
    flex-shrink: 0;
  }
  .demo-group { display: flex; flex-wrap: nowrap; gap: 6px; align-items: center; flex-shrink: 0; }
  .drop-zone {
    flex: 1;
    min-width: 240px;
    padding: 5px 12px;
    border: 1px dashed var(--border);
    border-radius: 4px;
    font-size: 12px;
    color: var(--ink-secondary);
    text-align: center;
    background: var(--bg-elevated);
    cursor: pointer;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .drop-zone.dragover { border-color: var(--accent-active); color: var(--ink-primary); }
  .status-line { font-size: 12px; color: var(--ink-secondary); font-weight: 600; }
  @media (max-width: 1440px) {
    header { padding: 8px 10px; }
    .subbar { padding: 6px 10px; gap: 6px; }
    .subbar .toolbar { gap: 4px; }
    .subbar .btn { padding: 5px 7px; }
    .subbar .demo-group { gap: 4px; }
    .drop-zone { min-width: 180px; padding: 7px 8px; }
  }
  .diff-panel {
    display: none;
    padding: 12px 16px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
  }
  .diff-panel.visible { display: block; }
  .diff-controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; font-size: 12.5px; }
  pre.diff-out {
    margin: 0;
    padding: 10px;
    max-height: 260px;
    overflow: auto;
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 4px;
    font-family: Consolas, monospace;
    font-size: 12px;
  }
  iframe#viewer {
    flex: 1;
    min-height: 0;
    width: 100%;
    border: none;
    background: var(--bg-canvas);
  }
  footer {
    flex-shrink: 0;
    padding: 6px 14px;
    font-size: 10.5px;
    line-height: 1.3;
    white-space: nowrap;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    color: var(--ink-secondary);
    background: var(--bg-surface);
    border-top: 1px solid var(--border);
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>open-awl</h1>
    <a href="https://github.com/siegzeon0079/open-awl" target="_blank" rel="noopener noreferrer">GitHub</a>
    <span class="privacy-pill" data-i18n="privacy">100% Local in Your Browser (WebAssembly) — Files Never Leave Your Device</span>
  </div>
  <div class="toolbar">
    <button type="button" class="btn" id="btn-toggle-diff" data-i18n="toggleDiff">Semantic Diff (2 Files)</button>
    <div class="pill-group" role="group" aria-label="Layout">
      <button type="button" class="btn active" id="btn-layout-classic" data-layout-btn="classic" data-i18n="layoutClassic">Classic</button>
      <button type="button" class="btn" id="btn-layout-compact" data-layout-btn="compact" data-i18n="layoutCompact">Compact</button>
    </div>
    <div class="pill-group" id="btn-lang" role="group" aria-label="Language">
      <button type="button" class="btn active" id="btn-lang-en" data-lang-btn="en">EN</button>
      <button type="button" class="btn" id="btn-lang-es" data-lang-btn="es">ES</button>
    </div>
    <button type="button" class="btn" id="btn-theme" data-i18n="toggleTheme">Toggle Theme</button>
  </div>
</header>

<div class="subbar">
  <div class="demo-group">
    <label for="demo-select" class="shell-label" data-i18n="demosLabel">Demos</label>
    <select id="demo-select" class="shell-select" aria-label="Instant Demos">
      <option value="" disabled data-i18n="demoPlaceholder">Instant Demos…</option>
      <option id="demo-traffic" value="demos/traffic_light_demo.html?v=__DEMO_BUILD_HASH__" data-demo="demos/traffic_light_demo.html?v=__DEMO_BUILD_HASH__" data-i18n="demoTraffic" selected>Traffic Light</option>
      <option id="demo-conveyor" value="demos/conveyor_fb_demo.html?v=__DEMO_BUILD_HASH__" data-demo="demos/conveyor_fb_demo.html?v=__DEMO_BUILD_HASH__" data-i18n="demoConveyor">Conveyor FB</option>
      <option id="demo-graph" value="demos/s7graph_sequencer_demo.html?v=__DEMO_BUILD_HASH__" data-demo="demos/s7graph_sequencer_demo.html?v=__DEMO_BUILD_HASH__" data-i18n="demoGraph">S7-GRAPH Sequencer</option>
      <option id="demo-s7300" value="demos/s7300_station_demo.html?v=__DEMO_BUILD_HASH__" data-demo="demos/s7300_station_demo.html?v=__DEMO_BUILD_HASH__" data-i18n="demoS7300">S7-300 Station (HW + Lint)</option>
      <option id="demo-tank" value="demos/analog_tank_fbd_demo.html?v=__DEMO_BUILD_HASH__" data-demo="demos/analog_tank_fbd_demo.html?v=__DEMO_BUILD_HASH__" data-i18n="demoTank">Analog Tank (FBD / Math)</option>
    </select>
  </div>
  <div class="drop-zone" id="dropzone">
    <input type="file" id="file-input" accept=".zip" hidden />
    <span data-i18n="dropTitle">Drop a Classic STEP 7 .zip archive here, or click to select</span>
  </div>
  <div class="toolbar">
    <select id="export-select" class="shell-select shell-select-export" aria-label="Export" disabled>
      <option value="" data-i18n="exportPlaceholder">Export…</option>
      <option id="dl-html" value="html">dossier.html</option>
      <option id="dl-graph-svg" value="graph_svg">graph_all.svg</option>
      <option id="dl-sarif" value="sarif">lint.sarif</option>
      <option id="dl-plcopen" value="plcopen">plcopen.xml</option>
      <option id="dl-sysmac-zip" value="sysmac_zip">sysmac_migration.zip</option>
      <option id="btn-bundle" value="bundle">export.zip</option>
    </select>
  </div>
</div>

<div class="subbar subbar-status">
  <span class="status-line" id="status">Showing instant demo: Traffic Light</span>
</div>

<section class="diff-panel" id="diff-panel">
  <div class="diff-controls">
    <label><span data-i18n="diffOld">Old:</span> <input type="file" id="diff-old" accept=".zip"></label>
    <label><span data-i18n="diffNew">New:</span> <input type="file" id="diff-new" accept=".zip"></label>
    <button type="button" class="btn primary" id="btn-run-diff" data-i18n="runDiff">Run Diff</button>
    <button type="button" class="btn" id="btn-copy-diff" data-i18n="copyMd">Copy Markdown</button>
  </div>
  <pre class="diff-out" id="diff-output" data-i18n="diffPlaceholder">Select two .zip archives and click Run Diff.</pre>
</section>

<iframe id="viewer" src="demos/traffic_light_demo.html?v=__DEMO_BUILD_HASH__" title="open-awl dossier viewer"></iframe>

<footer data-i18n="footer"></footer>

<script>
const I18N = {
  en: {
    privacy: "100% Local in Your Browser (WebAssembly) — Files Never Leave Your Device",
    toggleDiff: "Semantic Diff (2 Files)",
    layoutClassic: "Classic",
    layoutCompact: "Compact",
    toggleTheme: "Toggle Theme",
    demosLabel: "Demos",
    demoPlaceholder: "Instant Demos…",
    exportPlaceholder: "Export…",
    demoTraffic: "Traffic Light",
    demoConveyor: "Conveyor FB",
    demoGraph: "S7-GRAPH Sequencer",
    demoS7300: "S7-300 Station (HW + Lint)",
    demoTank: "Analog Tank (FBD / Math)",
    dropTitle: "Drop a Classic STEP 7 .zip archive here, or click to select",
    showingDemo: "Showing instant demo: ",
    diffOld: "Old:",
    diffNew: "New:",
    runDiff: "Run Diff",
    copyMd: "Copy Markdown",
    copied: "Copied",
    diffPlaceholder: "Select two .zip archives and click Run Diff.",
    diffNeedTwo: "Please select both Old and New .zip archives.",
    diffRunning: "Computing semantic diff locally...",
    loadingPy: "Loading Pyodide WASM runtime...",
    parsing: "Parsing project archive locally...",
    loadError: "Unable to load project: ",
    ready: "Ready",
    footer: "open-awl is an independent clean-room open-source project and is not affiliated with or endorsed by Siemens AG, OMRON Corporation, or PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio, and PLCopen are trademarks of their respective owners."
  },
  es: {
    privacy: "100% Local en tu Navegador (WebAssembly) — Tus Archivos Nunca Salen de tu Dispositivo",
    toggleDiff: "Diff Semántico (2 Archivos)",
    layoutClassic: "Clásico",
    layoutCompact: "Compacto",
    toggleTheme: "Cambiar Tema",
    demosLabel: "Demos",
    demoPlaceholder: "Demos rápidos…",
    exportPlaceholder: "Exportar…",
    demoTraffic: "Semáforo",
    demoConveyor: "Cinta FB + SCL",
    demoGraph: "Secuenciador S7-GRAPH",
    demoS7300: "Estación S7-300 (HW + Lint)",
    demoTank: "Tanque Analógico (FBD / Math)",
    dropTitle: "Arrastra un archivo .zip de STEP 7 Clásico aquí, o haz clic para seleccionar",
    showingDemo: "Mostrando demo instantánea: ",
    diffOld: "Anterior:",
    diffNew: "Nuevo:",
    runDiff: "Ejecutar Diff",
    copyMd: "Copiar Markdown",
    copied: "Copiado",
    diffPlaceholder: "Selecciona dos archivos .zip y haz clic en Ejecutar Diff.",
    diffNeedTwo: "Selecciona ambos archivos .zip (Anterior y Nuevo).",
    diffRunning: "Calculando diff semántico localmente...",
    loadingPy: "Cargando entorno Pyodide WASM...",
    parsing: "Analizando archivo localmente...",
    loadError: "No se pudo cargar el proyecto: ",
    ready: "Listo",
    footer: "open-awl es un proyecto independiente de código abierto (clean-room) y no está afiliado ni respaldado por Siemens AG, OMRON Corporation ni PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio y PLCopen son marcas comerciales de sus respectivos propietarios."
  }
};

let lang = localStorage.getItem("open-awl-lang") === "es" ? "es" : "en";
let theme = localStorage.getItem("open-awl-theme") === "dark" ? "dark" : "light";
let layout = localStorage.getItem("open-awl-layout") === "compact" ? "compact" : "classic";
let pyodideReady = null;
let lastExports = null;
let lastProjectName = "export";
let loadSeq = 0;
let inputZipLoadSeq = 0;

function syncIframe() {
  const frame = document.getElementById("viewer");
  frame.contentWindow?.postMessage({ lang, theme, layout }, "*");
}

function applyUi() {
  document.documentElement.lang = lang;
  document.documentElement.setAttribute("data-theme", theme);
  document.documentElement.setAttribute("data-layout", layout);
  document.querySelectorAll("[data-layout-btn]").forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-layout-btn") === layout);
  });
  const d = I18N[lang];
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const k = el.getAttribute("data-i18n");
    if (d[k]) el.textContent = d[k];
  });
  document.querySelectorAll("[data-lang-btn]").forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-lang-btn") === lang);
  });
  const statusEl = document.getElementById("status");
  const demoSel = document.getElementById("demo-select");
  const activeOpt = demoSel && demoSel.selectedOptions && demoSel.selectedOptions[0];
  if (statusEl && activeOpt && activeOpt.value && !statusEl.dataset.custom) {
    statusEl.textContent = d.showingDemo + activeOpt.textContent;
  }
  syncIframe();
}

function downloadText(filename, content, mime) {
  const url = URL.createObjectURL(new Blob([content], { type: mime }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function ensurePyodide(seq) {
  if (pyodideReady) return pyodideReady;
  const statusEl = document.getElementById("status");
  if (seq === loadSeq) {
    statusEl.dataset.custom = "1";
    statusEl.textContent = I18N[lang].loadingPy;
  }
  pyodideReady = (async () => {
    await new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js";
      s.onload = resolve;
      s.onerror = reject;
      document.head.appendChild(s);
    });
    const py = await loadPyodide();
    const pkgBuf = await (await fetch("open_awl.zip?v=__OPEN_AWL_ZIP_HASH__", { cache: "no-store" })).arrayBuffer();
    py.FS.writeFile("/open_awl.zip", new Uint8Array(pkgBuf));
    await py.runPythonAsync(`
import sys, zipfile
with zipfile.ZipFile("/open_awl.zip", "r") as zf:
    zf.extractall("/pkg")
if "/pkg" not in sys.path:
    sys.path.insert(0, "/pkg")
`);
    if (seq === loadSeq) statusEl.textContent = I18N[lang].ready;
    return py;
  })();
  return pyodideReady;
}

async function handleZipFile(file) {
  const seq = ++loadSeq;
  let py = null;
  const statusEl = document.getElementById("status");
  statusEl.dataset.custom = "1";
  try {
    py = await ensurePyodide(seq);
    if (seq !== loadSeq) return;
    statusEl.textContent = I18N[lang].parsing;
    const buf = new Uint8Array(await file.arrayBuffer());
    if (seq !== loadSeq) return;
    inputZipLoadSeq = seq;
    py.FS.writeFile("/input.zip", buf);
    py.globals.set("UI_LANG", lang);
    py.globals.set("UPLOADED_FILENAME", file.name);
    const resultJson = await py.runPythonAsync(`
import base64, json, shutil, zipfile
from pathlib import Path
from open_awl.project import load_project
from open_awl.emitter import export_project
from open_awl.graph import render_graph_sheet_svg
from open_awl.html_dossier import render_html_dossier
from open_awl.linter import format_lint_sarif, lint_project
from open_awl.plcopen import export_plcopen_xml
from open_awl.st_export import export_sysmac_bundle

out_dir = Path("/out_export")
if out_dir.exists():
    shutil.rmtree(out_dir)
sysmac_dir = Path("/out_sysmac")
if sysmac_dir.exists():
    shutil.rmtree(sysmac_dir)
project = load_project("/input.zip")
if UPLOADED_FILENAME:
    project.name = Path(UPLOADED_FILENAME).stem or project.name
export_project(project, out_dir)
export_sysmac_bundle(project, sysmac_dir)
dossier_html = render_html_dossier(project, lang=UI_LANG)
has_graph = any(b.s7_graph is not None for b in project.blocks)
graph_svg = render_graph_sheet_svg(project) if has_graph else ""
sarif_txt = json.dumps(format_lint_sarif(lint_project(project), source_uri=project.name), indent=2)
plcopen_xml = export_plcopen_xml(project)

bundle_path = Path("/bundle.zip")
with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for p in sorted(out_dir.rglob("*")):
        if p.is_file():
            zf.write(p, arcname=p.relative_to(out_dir).as_posix())

sysmac_zip_path = Path("/sysmac_migration.zip")
with zipfile.ZipFile(sysmac_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for p in sorted(sysmac_dir.rglob("*")):
        if p.is_file():
            zf.write(p, arcname=p.relative_to(sysmac_dir).as_posix())

json.dumps({
    "name": project.name,
    "html": dossier_html,
    "hasGraph": has_graph,
    "graphSvg": graph_svg,
    "sarif": sarif_txt,
    "plcopenXml": plcopen_xml,
    "sysmacZipB64": base64.b64encode(sysmac_zip_path.read_bytes()).decode("ascii"),
    "bundleB64": base64.b64encode(bundle_path.read_bytes()).decode("ascii"),
})
`);
    if (seq !== loadSeq) return;
    const res = JSON.parse(resultJson);
    lastExports = res;
    lastProjectName = res.name || "export";
    const exportSel = document.getElementById("export-select");
    exportSel.disabled = false;
    exportSel.value = "";
    document.getElementById("dl-graph-svg").disabled = !res.hasGraph;
    document.getElementById("demo-select").value = "";
    const frame = document.getElementById("viewer");
    frame.dataset.loadSeq = String(seq);
    frame.removeAttribute("src");
    frame.srcdoc = res.html;
    statusEl.textContent = I18N[lang].ready + " — " + lastProjectName;
  } catch (error) {
    if (seq !== loadSeq) return;
    statusEl.dataset.custom = "1";
    statusEl.textContent = I18N[lang].loadError + (error && error.message ? error.message : String(error));
  } finally {
    if (py && inputZipLoadSeq === seq) {
      try {
        py.FS.unlink("/input.zip");
      } catch {
      }
      inputZipLoadSeq = 0;
    }
  }
}

document.querySelectorAll("[data-lang-btn]").forEach(btn => {
  btn.addEventListener("click", () => {
    const next = btn.getAttribute("data-lang-btn");
    lang = next === "es" ? "es" : "en";
    localStorage.setItem("open-awl-lang", lang);
    applyUi();
  });
});
document.getElementById("btn-theme").addEventListener("click", () => {
  theme = theme === "dark" ? "light" : "dark";
  localStorage.setItem("open-awl-theme", theme);
  applyUi();
});
document.querySelectorAll("[data-layout-btn]").forEach(btn => {
  btn.addEventListener("click", () => {
    const next = btn.getAttribute("data-layout-btn");
    layout = next === "compact" ? "compact" : "classic";
    localStorage.setItem("open-awl-layout", layout);
    applyUi();
  });
});
const viewer = document.getElementById("viewer");
viewer.dataset.loadSeq = String(loadSeq);
viewer.addEventListener("load", () => {
  if (Number(viewer.dataset.loadSeq) === loadSeq) syncIframe();
});
document.getElementById("demo-select").addEventListener("change", ev => {
  const sel = ev.target;
  if (!sel.value) return;
  const seq = ++loadSeq;
  const frame = document.getElementById("viewer");
  frame.dataset.loadSeq = String(seq);
  frame.removeAttribute("srcdoc");
  frame.src = sel.value;
  const exportSel = document.getElementById("export-select");
  exportSel.disabled = true;
  exportSel.value = "";
  const statusEl = document.getElementById("status");
  delete statusEl.dataset.custom;
  const opt = sel.selectedOptions && sel.selectedOptions[0];
  statusEl.textContent = I18N[lang].showingDemo + (opt ? opt.textContent : "");
});
function downloadBase64Zip(b64, filename) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const url = URL.createObjectURL(new Blob([bytes], { type: "application/zip" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
document.getElementById("export-select").addEventListener("change", ev => {
  const sel = ev.target;
  const kind = sel.value;
  sel.value = "";
  if (!kind || !lastExports) return;
  if (kind === "html" && lastExports.html) {
    downloadText(lastProjectName + "_dossier.html", lastExports.html, "text/html;charset=utf-8");
  } else if (kind === "graph_svg" && lastExports.graphSvg) {
    downloadText("graph_all.svg", lastExports.graphSvg, "image/svg+xml;charset=utf-8");
  } else if (kind === "sarif" && lastExports.sarif) {
    downloadText("lint.sarif", lastExports.sarif, "application/sarif+json;charset=utf-8");
  } else if (kind === "plcopen" && lastExports.plcopenXml) {
    downloadText(lastProjectName + "_plcopen.xml", lastExports.plcopenXml, "application/xml;charset=utf-8");
  } else if (kind === "sysmac_zip" && lastExports.sysmacZipB64) {
    downloadBase64Zip(lastExports.sysmacZipB64, lastProjectName + "_sysmac_migration.zip");
  } else if (kind === "bundle" && lastExports.bundleB64) {
    downloadBase64Zip(lastExports.bundleB64, lastProjectName + "_open_awl_export.zip");
  }
});

document.getElementById("btn-toggle-diff").addEventListener("click", () => {
  const panel = document.getElementById("diff-panel");
  const btn = document.getElementById("btn-toggle-diff");
  const vis = panel.classList.toggle("visible");
  btn.classList.toggle("active", vis);
});
document.getElementById("btn-run-diff").addEventListener("click", async () => {
  const oldFile = document.getElementById("diff-old").files?.[0];
  const newFile = document.getElementById("diff-new").files?.[0];
  const out = document.getElementById("diff-output");
  if (!oldFile || !newFile) {
    out.textContent = I18N[lang].diffNeedTwo;
    return;
  }
  out.textContent = I18N[lang].diffRunning;
  const py = await ensurePyodide();
  py.FS.writeFile("/diff_old.zip", new Uint8Array(await oldFile.arrayBuffer()));
  py.FS.writeFile("/diff_new.zip", new Uint8Array(await newFile.arrayBuffer()));
  py.globals.set("OLD_FILENAME", oldFile.name);
  py.globals.set("NEW_FILENAME", newFile.name);
  const md = await py.runPythonAsync(`
from pathlib import Path
from open_awl.project import load_project
from open_awl.diff import diff_projects, format_diff_markdown
old_p = load_project("/diff_old.zip")
new_p = load_project("/diff_new.zip")
if OLD_FILENAME:
    old_p.name = Path(OLD_FILENAME).stem or old_p.name
if NEW_FILENAME:
    new_p.name = Path(NEW_FILENAME).stem or new_p.name
format_diff_markdown(diff_projects(old_p, new_p))
`);
  out.textContent = md;
});
document.getElementById("btn-copy-diff").addEventListener("click", () => {
  const txt = document.getElementById("diff-output").textContent || "";
  navigator.clipboard?.writeText(txt);
  const btn = document.getElementById("btn-copy-diff");
  btn.textContent = I18N[lang].copied;
  setTimeout(() => { btn.textContent = I18N[lang].copyMd; }, 1200);
});

const dropzone = document.getElementById("dropzone");
const fileInput = document.getElementById("file-input");
dropzone.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => {
  const file = fileInput.files?.[0];
  fileInput.value = "";
  if (file) handleZipFile(file);
});
dropzone.addEventListener("dragover", e => { e.preventDefault(); dropzone.classList.add("dragover"); });
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", e => {
  e.preventDefault();
  dropzone.classList.remove("dragover");
  const file = e.dataTransfer?.files?.[0];
  if (file) handleZipFile(file);
});

window.addEventListener("message", ev => {
  if (ev.data && ev.data.type === "open-awl-ready") syncIframe();
});

applyUi();
</script>
</body>
</html>
"""


def build_site(out_dir: str | Path = REPO_ROOT / "_site") -> Path:
    site = Path(out_dir)
    demos = site / "demos"
    demos.mkdir(parents=True, exist_ok=True)

    zip_path = site / "open_awl.zip"
    _package_open_awl_zip(zip_path)
    zip_bytes = zip_path.read_bytes()
    zip_hash = hashlib.sha256(zip_bytes).hexdigest()[:8]

    demo_files = [
        ("traffic_light_demo.html", render_html_dossier(_build_traffic_light_demo(), lang="en")),
        ("conveyor_fb_demo.html", render_html_dossier(_build_conveyor_fb_demo(), lang="en")),
        ("s7graph_sequencer_demo.html", render_html_dossier(_build_s7graph_sequencer_demo(), lang="en")),
        ("s7300_station_demo.html", render_html_dossier(_build_s7300_station_demo(), lang="en")),
        ("analog_tank_fbd_demo.html", render_html_dossier(_build_analog_tank_fbd_demo(), lang="en")),
    ]
    h = hashlib.sha256(zip_bytes)
    for fname, content in demo_files:
        (demos / fname).write_text(content, encoding="utf-8")
        h.update(content.encode("utf-8"))
    demo_hash = h.hexdigest()[:8]

    (site / "index.html").write_text(
        _INDEX_HTML.replace("__OPEN_AWL_ZIP_HASH__", zip_hash).replace("__DEMO_BUILD_HASH__", demo_hash),
        encoding="utf-8",
    )
    return site


def main() -> int:
    parser = argparse.ArgumentParser(description="Build static GitHub Pages Pyodide site.")
    parser.add_argument("-o", "--output", "--out", default=str(REPO_ROOT / "_site"))
    args = parser.parse_args()
    site = build_site(args.output)
    print(f"Built static site -> {site}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
