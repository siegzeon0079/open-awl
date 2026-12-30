"""Clean-room IEC 61131-3 Structured Text (ST) translator and Sysmac Studio exporter (A5.8.1).

Converts parsed :class:`open_awl.logic_ast.ParsedNetwork` ASTs into readable
IEC 61131-3 ST statements, emits honest commented fallbacks for non-graphical
STL networks, and exports Sysmac Studio-compatible variable CSV tables.
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any

from .db_decoder import decode_db_layout
from .emitter import render_block_awl
from .limits import sanitize_csv_cell
from .logic_ast import (
    And,
    Coil,
    CompareBox,
    Contact,
    ConvertBox,
    EdgeContact,
    LogicNode,
    MathBox,
    MoveBox,
    Not,
    Or,
    OutputNode,
    ParsedNetwork,
    TimerBox,
    Xor,
    parse_awl_networks,
)
from .project import CompiledBlock, S7Project
from .symbols import SymbolTable

__all__ = [
    "export_sysmac_bundle",
    "export_sysmac_variables_csv",
    "render_block_st",
    "render_network_st",
    "render_project_st",
]

_CMP_OP_MAP: dict[str, str] = {
    "==I": "=",
    "<>I": "<>",
    ">I": ">",
    "<I": "<",
    ">=I": ">=",
    "<=I": "<=",
    "==D": "=",
    "<>D": "<>",
    ">D": ">",
    "<D": "<",
    ">=D": ">=",
    "<=D": "<=",
    "==R": "=",
    "<>R": "<>",
    ">R": ">",
    "<R": "<",
    ">=R": ">=",
    "<=R": "<=",
}

_TIMER_MAP: dict[str, tuple[str, str]] = {
    "SD": ("TON", ""),
    "SE": ("TON", "S7 SE (extended pulse) — verify latching/retrigger behavior"),
    "SS": ("TON", "S7 SS (retentive on-delay) — requires manual latching/reset review"),
    "SF": ("TOF", ""),
    "SP": ("TP", ""),
}

_MATH_OP_MAP: dict[str, str] = {
    "+I": "+",
    "-I": "-",
    "*I": "*",
    "/I": "/",
    "+D": "+",
    "-D": "-",
    "*D": "*",
    "/D": "/",
    "+R": "+",
    "-R": "-",
    "*R": "*",
    "/R": "/",
    "MOD": "MOD",
}

_CONVERT_FN_MAP: dict[str, tuple[str, str]] = {
    "ITD": ("INT_TO_DINT(", ")"),
    "DTR": ("DINT_TO_REAL(", ")"),
    "RND": ("REAL_TO_DINT(", ")"),
    "TRUNC": ("TRUNC(", ")"),
    "BTI": ("BCD_TO_INT(", ")"),
    "ITB": ("INT_TO_BCD(", ")"),
    "BTD": ("BCD_TO_DINT(", ")"),
    "DTB": ("DINT_TO_BCD(", ")"),
    "INVI": ("NOT (", ")"),
    "INVD": ("NOT (", ")"),
    "NEGI": ("-(", ")"),
    "NEGD": ("-(", ")"),
    "NEGR": ("-(", ")"),
    "ABS": ("ABS(", ")"),
}

_SYSMAC_TYPE_MAP: dict[str, str] = {
    "BOOL": "BOOL",
    "BYTE": "BYTE",
    "WORD": "WORD",
    "DWORD": "DWORD",
    "INT": "INT",
    "DINT": "DINT",
    "REAL": "REAL",
    "TIME": "TIME",
    "S5TIME": "TIME",
    "TIMER": "TIME",
    "COUNTER": "UINT",
    "CHAR": "STRING[1]",
    "STRING": "STRING",
}

_S5T_PREFIX_RE = re.compile(r"^S5T#", re.IGNORECASE)
_C_PREFIX_RE = re.compile(r"^C#", re.IGNORECASE)
_NON_IDENT_RE = re.compile(r"[^A-Za-z0-9]+")


def _fmt_var(raw: str) -> str:
    text = raw.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1]
    return text


def _clean_id(raw: str) -> str:
    cleaned = _NON_IDENT_RE.sub("_", _fmt_var(raw)).strip("_")
    return cleaned or "Inst"


def _s5t_to_iec_time(literal: str) -> str:
    text = literal.strip()
    if not text:
        return "T#0S"
    if _S5T_PREFIX_RE.match(text):
        return "T#" + text[4:].upper()
    return text


def _c_preset_to_int(literal: str) -> str:
    text = literal.strip()
    if _C_PREFIX_RE.match(text):
        return text[2:].strip() or "0"
    return text or "0"


def _escape_st_comment(text: str) -> str:
    return text.replace("*)", "* )")


def _prec(node: LogicNode) -> int:
    if isinstance(node, Or):
        return 1
    if isinstance(node, Xor):
        return 2
    if isinstance(node, And):
        return 3
    if isinstance(node, Not):
        return 4
    return 5


def _render_expr(
    node: LogicNode,
    pre_stmts: list[str],
    seen_edges: dict[tuple[str, str], str],
) -> str:
    if isinstance(node, Contact):
        var = _fmt_var(node.operand)
        return f"NOT {var}" if node.negated else var

    if isinstance(node, EdgeContact):
        key = (node.kind, node.operand)
        if key not in seen_edges:
            fb_type = "R_TRIG" if node.kind == "FP" else "F_TRIG"
            inst = f"{fb_type}_{_clean_id(node.operand)}"
            seen_edges[key] = inst
            pre_stmts.append(
                f"{inst}(CLK := {_fmt_var(node.operand)}); (* {node.kind} edge detection *)"
            )
        return f"{seen_edges[key]}.Q"

    if isinstance(node, CompareBox):
        op = _CMP_OP_MAP.get(node.op.upper(), node.op)
        return f"{_fmt_var(node.left)} {op} {_fmt_var(node.right)}"

    if isinstance(node, Not):
        child = node.child
        if isinstance(child, Contact):
            return _render_expr(Contact(child.operand, not child.negated), pre_stmts, seen_edges)
        inner = _render_expr(child, pre_stmts, seen_edges)
        if _prec(child) < _prec(node):
            return f"NOT ({inner})"
        return f"NOT {inner}"

    if isinstance(node, (And, Or, Xor)):
        op_kw = "AND" if isinstance(node, And) else ("OR" if isinstance(node, Or) else "XOR")
        my_prec = _prec(node)
        parts: list[str] = []
        for ch in node.children:
            rendered = _render_expr(ch, pre_stmts, seen_edges)
            if (isinstance(node, Or) and isinstance(ch, And)) or _prec(ch) < my_prec:
                parts.append(f"({rendered})")
            else:
                parts.append(rendered)
        return f" {op_kw} ".join(parts) if parts else "TRUE"

    return "TRUE"


def _wrap_en_gated(stmt: str, cond_expr: str, en_gated: bool, eno_target: str) -> list[str]:
    if not en_gated:
        return [stmt]
    out = [f"IF {cond_expr} THEN", f"    {stmt}"]
    if eno_target:
        out.append(f"    {_fmt_var(eno_target)} := TRUE;")
        out.append("ELSE")
        out.append(f"    {_fmt_var(eno_target)} := FALSE;")
    out.append("END_IF;")
    return out


def _render_output(out_node: OutputNode, cond_expr: str) -> list[str]:
    if isinstance(out_node, Coil):
        target = _fmt_var(out_node.operand)
        if out_node.kind == "=":
            return [f"{target} := {cond_expr};"]
        if out_node.kind == "S":
            return [
                f"IF {cond_expr} THEN",
                f"    {target} := TRUE;",
                "END_IF;",
            ]
        return [
            f"IF {cond_expr} THEN",
            f"    {target} := FALSE;",
            "END_IF;",
        ]

    if isinstance(out_node, TimerBox):
        fb_type, note = _TIMER_MAP.get(out_node.kind.upper(), ("TON", f"Review S7 timer kind '{out_node.kind}'"))
        inst = f"{fb_type}_{_clean_id(out_node.timer)}"
        pt = _s5t_to_iec_time(out_node.preset)
        in_expr = f"({cond_expr}) AND NOT {_fmt_var(out_node.reset)}" if out_node.reset else cond_expr
        if out_node.q_out:
            call = f"{inst}(IN := {in_expr}, PT := {pt}, Q => {_fmt_var(out_node.q_out)});"
        else:
            call = f"{inst}(IN := {in_expr}, PT := {pt});"
        if note:
            return [f"(* NOTE: {note} *)", call]
        return [call]

    if isinstance(out_node, MoveBox):
        stmt = f"{_fmt_var(out_node.dst)} := {_fmt_var(out_node.src)};"
        return _wrap_en_gated(stmt, cond_expr, out_node.en_gated, out_node.eno_target)

    if isinstance(out_node, MathBox):
        iec_op = _MATH_OP_MAP.get(out_node.op.upper(), out_node.op)
        stmt = f"{_fmt_var(out_node.out)} := {_fmt_var(out_node.left)} {iec_op} {_fmt_var(out_node.right)};"
        return _wrap_en_gated(stmt, cond_expr, out_node.en_gated, out_node.eno_target)

    if isinstance(out_node, ConvertBox):
        prefix, suffix = _CONVERT_FN_MAP.get(out_node.op.upper(), (f"{out_node.op}(", ")"))
        stmt = f"{_fmt_var(out_node.dst)} := {prefix}{_fmt_var(out_node.src)}{suffix};"
        return _wrap_en_gated(stmt, cond_expr, out_node.en_gated, out_node.eno_target)

    # CounterBox
    kind = out_node.kind.upper()
    cnt_name = _clean_id(out_node.counter)
    if kind == "CU":
        pv = _c_preset_to_int(out_node.preset) if out_node.preset else "0"
        return [
            f"(* NOTE: wire reset (R) and preset (PV) for S7 counter {_fmt_var(out_node.counter)} *)",
            f"CTU_{cnt_name}(CU := {cond_expr}, R := FALSE, PV := {pv});",
        ]
    if kind == "CD":
        pv = _c_preset_to_int(out_node.preset) if out_node.preset else "0"
        return [
            f"(* NOTE: wire load (LD) and preset (PV) for S7 counter {_fmt_var(out_node.counter)} *)",
            f"CTD_{cnt_name}(CD := {cond_expr}, LD := FALSE, PV := {pv});",
        ]
    # Preset set: L C#...; S C...
    pv = _c_preset_to_int(out_node.preset)
    return [
        f"IF {cond_expr} THEN",
        f"    {_fmt_var(out_node.counter)}.CV := {pv}; (* S7 counter preset set *)",
        "END_IF;",
    ]


def render_network_st(net: ParsedNetwork) -> str:
    """Translate a :class:`ParsedNetwork` into IEC 61131-3 Structured Text."""
    title_suffix = f" — {net.title}" if net.title else ""
    lines: list[str] = [f"(* Network {net.index:02d}{_escape_st_comment(title_suffix)} *)"]

    if not net.is_graphical or not net.rungs:
        reason = f" ({net.unsupported_reason})" if net.unsupported_reason else ""
        lines.append(f"(* Non-graphical STL network — review manually{_escape_st_comment(reason)} *)")
        raw = (net.raw_awl or "").strip()
        if raw:
            lines.append("(*")
            for ln in raw.splitlines():
                lines.append(_escape_st_comment(ln))
            lines.append("*)")
        return "\n".join(lines) + "\n"

    for rung in net.rungs:
        pre_stmts: list[str] = []
        seen_edges: dict[tuple[str, str], str] = {}
        cond_expr = (
            _render_expr(rung.condition, pre_stmts, seen_edges)
            if rung.condition is not None
            else "TRUE"
        )
        lines.extend(pre_stmts)
        if not rung.outputs:
            lines.append(f"(* Unassigned condition: {cond_expr} *)")
        else:
            for out_node in rung.outputs:
                lines.extend(_render_output(out_node, cond_expr))

    return "\n".join(lines) + "\n"


def render_block_st(block: CompiledBlock, symbols: SymbolTable | None = None) -> str:
    """Render all networks of a :class:`CompiledBlock` as a formatted IEC 61131-3 ``.st`` file."""
    sym_table = symbols if symbols is not None else SymbolTable()
    awl_text = render_block_awl(block, sym_table)
    networks = parse_awl_networks(awl_text)
    title_text = block.title or block.label
    header = [
        "(* =================================================================== *)",
        f"(* Block: {block.label} — {_escape_st_comment(title_text)} *)",
        "(* Generated by open-awl IEC 61131-3 ST Exporter (clean-room) *)",
        "(* =================================================================== *)",
        "",
    ]
    if not networks:
        header.append("(* No networks parsed from block. *)")
        return "\n".join(header) + "\n"
    body = [render_network_st(net).rstrip("\n") for net in networks]
    return "\n".join(header) + "\n\n".join(body) + "\n"


def export_sysmac_variables_csv(symbols: SymbolTable) -> str:
    """Emit a UTF-8 Sysmac Studio-compatible variable CSV from a :class:`SymbolTable`."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["Name", "DataType", "AT", "Retain", "Comment"])
    for entry in symbols.entries:
        raw_type = (entry.data_type or "").strip().upper()
        iec_type = _SYSMAC_TYPE_MAP.get(raw_type, entry.data_type.strip() or "BOOL")
        writer.writerow([
            sanitize_csv_cell(c)
            for c in [entry.symbol, iec_type, entry.address, "FALSE", entry.comment]
        ])
    return buf.getvalue()


def render_project_st(project: S7Project) -> str:
    """Render executable project blocks and verbatim STEP 7 SCL sources."""
    parts: list[str] = []
    for blk in project.blocks:
        if blk.block_type in ("OB", "FC", "FB") and blk.s7_graph is None and not blk.is_system_runtime:
            rendered = render_block_st(blk, project.symbols).rstrip()
            if rendered:
                parts.append(rendered)
    for source in project.verbatim_sources:
        if source.extension.lower() != ".scl":
            continue
        parts.append(
            f"(* Verbatim STEP 7 SCL Source: {source.filename} *)\n{source.content.rstrip()}"
        )
    return "\n\n".join(parts) + ("\n" if parts else "")


def export_sysmac_bundle(project: S7Project, out_dir: str | Path) -> dict[str, Any]:
    """Export IEC 61131-3 ``.st`` files, Sysmac ``variables.csv``, and optional ``db_values.csv``."""
    dest = Path(out_dir)
    st_dir = dest / "st"
    st_dir.mkdir(parents=True, exist_ok=True)

    variables_csv = dest / "variables.csv"
    variables_csv.write_text(export_sysmac_variables_csv(project.symbols), encoding="utf-8")

    st_files: list[Path] = []
    for blk in project.blocks:
        if blk.block_type in ("OB", "FC", "FB") and blk.s7_graph is None and not blk.is_system_runtime:
            out_path = st_dir / f"{blk.filename_stem}.st"
            out_path.write_text(render_block_st(blk, project.symbols), encoding="utf-8")
            st_files.append(out_path)

    scl_sources = [source for source in project.verbatim_sources if source.extension.lower() == ".scl"]
    scl_dir: Path | None = None
    scl_files: list[Path] = []
    sysmac_program_st: Path | None = None
    if scl_sources:
        sysmac_program_st = dest / "sysmac_program.st"
        sysmac_program_st.write_text(render_project_st(project), encoding="utf-8")
        scl_dir = dest / "scl"
        scl_dir.mkdir(parents=True, exist_ok=True)
        used_names: set[str] = set()
        for source in scl_sources:
            filename = Path(source.filename).name or "source.scl"
            candidate = filename
            suffix = 2
            while candidate.lower() in used_names:
                stem = Path(filename).stem
                candidate = f"{stem}_{suffix}{Path(filename).suffix}"
                suffix += 1
            used_names.add(candidate.lower())
            out_path = scl_dir / candidate
            out_path.write_text(source.content, encoding="utf-8")
            scl_files.append(out_path)

    fb_by_num = {b.block_number: b for b in project.blocks if b.block_type == "FB"}
    db_rows: list[list[str]] = []
    for blk in project.blocks:
        if blk.block_type != "DB":
            continue
        parent_fb = fb_by_num.get(blk.parent_fb) if blk.parent_fb is not None else None
        for f in decode_db_layout(blk, parent_fb=parent_fb):
            db_rows.append(
                [blk.label, f.address, f.section, f.name, f.data_type, f.initial_value, f.actual_value]
            )

    db_values_csv: Path | None = None
    if db_rows:
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(["Block", "Address", "Section", "Name", "Type", "Initial", "Actual"])
        writer.writerows([[sanitize_csv_cell(c) for c in row] for row in db_rows])
        db_values_csv = dest / "db_values.csv"
        db_values_csv.write_text(buf.getvalue(), encoding="utf-8")

    result: dict[str, Any] = {
        "out_dir": dest,
        "variables_csv": variables_csv,
        "st_files": st_files,
        "db_values_csv": db_values_csv,
    }
    if scl_sources:
        result["sysmac_program_st"] = sysmac_program_st
        result["scl_files"] = scl_files
    return result
