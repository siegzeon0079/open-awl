"""PLCopen TC6 XML (v2.01) exporter for open-awl (A5.9.1).

Exports Classic STEP 7 V5.x projects (symbol table + blocks/networks translated
to IEC 61131-3 ST) into well-formed, stdlib-only PLCopen TC6 XML.
"""

from __future__ import annotations

import re
from xml.etree import ElementTree as ET

from . import __version__
from .project import CompiledBlock, S7Project
from .st_export import render_block_st

__all__ = [
    "TC6_NS",
    "XHTML_NS",
    "export_plcopen_xml",
]

TC6_NS = "http://www.plcopen.org/xml/tc6_0201"
XHTML_NS = "http://www.w3.org/1999/xhtml"

ET.register_namespace("", TC6_NS)
ET.register_namespace("xhtml", XHTML_NS)

_POU_TYPE_MAP: dict[str, str] = {
    "OB": "program",
    "FB": "functionBlock",
    "FC": "function",
}

_INTERFACE_SECTION_MAP: dict[str, str] = {
    "VAR_INPUT": "inputVars",
    "VAR_OUTPUT": "outputVars",
    "VAR_IN_OUT": "inOutVars",
    "VAR": "localVars",
    "VAR_TEMP": "tempVars",
}

_ELEMENTARY_TYPE_MAP: dict[str, str] = {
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
    "STRING": "string",
}

_BLOCK_TABLE_ADDR_RE = re.compile(r"^(?:OB|FB|FC|DB|SFC|SFB|UDT|VAT)\s*\d+$", re.IGNORECASE)
_IEC_ADDR_RE = re.compile(r"^%[IQM][XBWDL]?\d+(?:\.\d+)?$", re.IGNORECASE)
_S7_BIT_ADDR_RE = re.compile(r"^([IQM])\s*(\d+\.\d+)$", re.IGNORECASE)
_S7_MULTI_ADDR_RE = re.compile(r"^([IQM])([BWD])\s*(\d+)$", re.IGNORECASE)
_S7_PERIPH_ADDR_RE = re.compile(r"^P([IQ])([BWD])\s*(\d+)$", re.IGNORECASE)

_INLINE_PERIPH_RE = re.compile(r"\bP([IQ])([BWD])\s+(\d+)\b", re.IGNORECASE)
_INLINE_MULTI_RE = re.compile(r"\b([IQM])([BWD])\s+(\d+)\b", re.IGNORECASE)
_INLINE_BIT_RE = re.compile(r"\b([IQM])\s+(\d+)\.(\d+)\b", re.IGNORECASE)
_INLINE_DB_BIT_RE = re.compile(r"\b(DI|DB)([XBWD])\s+(\d+)\.(\d+)\b", re.IGNORECASE)
_INLINE_DB_WORD_RE = re.compile(r"\b(DI|DB)([XBWD])\s+(\d+)\b", re.IGNORECASE)

_DEFAULT_CREATION_TIME = "2026-01-01T00:00:00"


def _tc6(tag: str) -> str:
    return f"{{{TC6_NS}}}{tag}"


def _xhtml(tag: str) -> str:
    return f"{{{XHTML_NS}}}{tag}"


def _append_type(parent: ET.Element, raw_data_type: str) -> None:
    type_el = ET.SubElement(parent, _tc6("type"))
    cleaned = (raw_data_type or "").strip()
    upper = cleaned.upper()
    if upper in _ELEMENTARY_TYPE_MAP:
        ET.SubElement(type_el, _tc6(_ELEMENTARY_TYPE_MAP[upper]))
    else:
        ET.SubElement(type_el, _tc6("derived"), {"name": cleaned or "BOOL"})


def _append_doc(parent: ET.Element, text: str) -> None:
    doc_el = ET.SubElement(parent, _tc6("documentation"))
    p_el = ET.SubElement(doc_el, _xhtml("p"))
    p_el.text = text


def _is_block_table_address(raw_addr: str) -> bool:
    return bool(_BLOCK_TABLE_ADDR_RE.match((raw_addr or "").strip()))


def _normalize_iec_address(raw_addr: str) -> str | None:
    cleaned = (raw_addr or "").strip()
    if not cleaned:
        return None
    compact = re.sub(r"\s+", "", cleaned)
    if _IEC_ADDR_RE.match(compact):
        return compact.upper()
    m = _S7_PERIPH_ADDR_RE.match(cleaned)
    if m:
        return f"%{m.group(1).upper()}{m.group(2).upper()}{m.group(3)}"
    m = _S7_MULTI_ADDR_RE.match(cleaned)
    if m:
        return f"%{m.group(1).upper()}{m.group(2).upper()}{m.group(3)}"
    m = _S7_BIT_ADDR_RE.match(cleaned)
    if m:
        return f"%{m.group(1).upper()}X{m.group(2)}"
    return None


def _normalize_inline_st_addresses(text: str) -> str:
    text = _INLINE_PERIPH_RE.sub(lambda m: f"%{m.group(1).upper()}{m.group(2).upper()}{m.group(3)}", text)
    text = _INLINE_MULTI_RE.sub(lambda m: f"%{m.group(1).upper()}{m.group(2).upper()}{m.group(3)}", text)
    text = _INLINE_BIT_RE.sub(lambda m: f"%{m.group(1).upper()}X{m.group(2)}.{m.group(3)}", text)
    text = _INLINE_DB_BIT_RE.sub(lambda m: f"{m.group(1).upper()}{m.group(2).upper()}_{m.group(3)}_{m.group(4)}", text)
    text = _INLINE_DB_WORD_RE.sub(lambda m: f"{m.group(1).upper()}{m.group(2).upper()}_{m.group(3)}", text)
    return text


def _sanitize_iec_identifier(raw_name: str, fallback: str = "POU") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", (raw_name or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        return fallback
    if cleaned[0].isdigit():
        return f"{fallback}_{cleaned}"
    return cleaned


def _sanitize_scl_pou_name(filename: str) -> str:
    stem = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    stem = re.sub(r"\.[Ss][Cc][Ll]$", "", stem)
    return f"SCL_{_sanitize_iec_identifier(stem, fallback='SCL')}"


def _unique_name(base: str, used: set[str]) -> str:
    name = base
    suffix = 2
    while name in used:
        name = f"{base}_{suffix}"
        suffix += 1
    used.add(name)
    return name


def _parse_interface_decl(line: str) -> tuple[str, str, str, str] | None:
    comment = ""
    code = line
    if "//" in code:
        code, comment = code.split("//", 1)
        comment = comment.strip()
    code = code.strip()
    if not code or ":" not in code:
        return None
    raw_name, rest = code.split(":", 1)
    rest = rest.strip().rstrip(";").strip()
    if not rest:
        return None
    init_val = ""
    if ":=" in rest:
        raw_type, init_val = rest.split(":=", 1)
        raw_type = raw_type.strip()
        init_val = init_val.strip()
    else:
        raw_type = rest
    var_name = _sanitize_iec_identifier(raw_name, fallback="VAR")
    return var_name, raw_type, init_val, comment


def _populate_interface(
    interface_el: ET.Element,
    blk: CompiledBlock,
    *,
    is_graph_sm: bool = False,
) -> None:
    section_els: dict[str, ET.Element] = {}
    has_step_var = False

    if blk.interface is not None and not blk.interface.is_empty:
        for section in blk.interface.sections:
            tc6_section = _INTERFACE_SECTION_MAP.get(section.kind.upper())
            if not tc6_section:
                continue
            parsed_vars: list[tuple[str, str, str, str]] = []
            for decl in section.declarations:
                parsed = _parse_interface_decl(decl)
                if parsed is not None:
                    parsed_vars.append(parsed)
            if not parsed_vars:
                continue
            sec_el = section_els.get(tc6_section)
            if sec_el is None:
                sec_el = ET.SubElement(interface_el, _tc6(tc6_section))
                section_els[tc6_section] = sec_el
            for var_name, raw_type, init_val, comment in parsed_vars:
                if tc6_section == "localVars" and var_name == "_step":
                    has_step_var = True
                var_el = ET.SubElement(sec_el, _tc6("variable"), {"name": var_name})
                _append_type(var_el, raw_type)
                if init_val:
                    iv_el = ET.SubElement(var_el, _tc6("initialValue"))
                    ET.SubElement(iv_el, _tc6("simpleValue"), {"value": init_val})
                if comment:
                    _append_doc(var_el, comment)

    if is_graph_sm and not has_step_var:
        sec_el = section_els.get("localVars")
        if sec_el is None:
            sec_el = ET.SubElement(interface_el, _tc6("localVars"))
        var_el = ET.SubElement(sec_el, _tc6("variable"), {"name": "_step"})
        _append_type(var_el, "INT")


def _safe_st_comment(text: str) -> str:
    return text.replace("(*", "( *").replace("*)", "* )")


def _render_s7_graph_st(blk: CompiledBlock) -> str:
    graph = blk.s7_graph
    assert graph is not None
    step_by_idx = {s.index: s for s in graph.steps}
    trans_by_pred: dict[int, list] = {}
    for t in graph.transitions:
        trans_by_pred.setdefault(t.pred_step, []).append(t)

    init_num = 1
    if graph.initial_steps and graph.initial_steps[0] in step_by_idx:
        s0 = step_by_idx[graph.initial_steps[0]]
        init_num = s0.number if s0.number else s0.index
    elif graph.steps:
        s0 = graph.steps[0]
        init_num = s0.number if s0.number else s0.index

    lines = [
        (
            f"(* S7-GRAPH State Machine: {_safe_st_comment(blk.label)} "
            f"({len(graph.steps)} steps, {len(graph.transitions)} transitions) *)"
        ),
        "CASE _step OF",
    ]
    for step in graph.steps:
        step_num = step.number if step.number else step.index
        label_parts = [p for p in (step.name, "INITIAL" if step.is_initial else "", step.comment) if p]
        label_comment = _safe_st_comment(" — ".join(label_parts)) if label_parts else f"Step {step_num}"
        lines.append(f"  {step_num}: (* {label_comment} *)")
        if step.actions_summary:
            for act in step.actions_summary:
                lines.append(f"    (* Action: {_safe_st_comment(act)} *)")
        elif step.actions_awl:
            for act in step.actions_awl:
                lines.append(f"    (* Action: {_safe_st_comment(act)} *)")
        outgoing = trans_by_pred.get(step.index, [])
        if outgoing:
            for tr in outgoing:
                target = step_by_idx.get(tr.next_step)
                target_num = (target.number if target.number else target.index) if target else tr.next_step
                cond = tr.condition_summary or "unconditional"
                lines.append(f"    IF TRUE (* {_safe_st_comment(tr.name)}: {_safe_st_comment(cond)} *) THEN")
                lines.append(f"      _step := {target_num};")
                lines.append("    END_IF;")
        else:
            lines.append("    ;")
    lines.extend([
        "  ELSE",
        f"    _step := {init_num};",
        "END_CASE;",
    ])
    return _normalize_inline_st_addresses("\n".join(lines))


def export_plcopen_xml(project: S7Project) -> str:
    """Export an :class:`S7Project` to well-formed PLCopen TC6 XML (``tc6_0201``)."""
    root = ET.Element(_tc6("project"))

    ET.SubElement(
        root,
        _tc6("fileHeader"),
        {
            "companyName": "open-awl",
            "productName": "open-awl",
            "productVersion": __version__,
            "creationDateTime": _DEFAULT_CREATION_TIME,
        },
    )

    content_hdr = ET.SubElement(root, _tc6("contentHeader"), {"name": project.name or "S7_Project"})
    coord = ET.SubElement(content_hdr, _tc6("coordinateInfo"))
    for lang in ("fbd", "ld", "sfc"):
        lang_el = ET.SubElement(coord, _tc6(lang))
        ET.SubElement(lang_el, _tc6("scaling"), {"x": "1", "y": "1"})

    types_el = ET.SubElement(root, _tc6("types"))
    ET.SubElement(types_el, _tc6("dataTypes"))
    pous_el = ET.SubElement(types_el, _tc6("pous"))

    used_pou_names: set[str] = set()
    exported_pous: list[tuple[str, str, int, str]] = []  # (block_type, pou_type, block_number, pou_name)

    for blk in project.blocks:
        if blk.block_type not in _POU_TYPE_MAP or blk.is_system_runtime:
            continue
        sym_entry = project.symbols.lookup_address(blk.label)
        raw_pou_name = sym_entry.symbol if (sym_entry and sym_entry.symbol) else blk.filename_stem
        sanitized = _sanitize_iec_identifier(raw_pou_name, fallback="POU")
        pou_name = _unique_name(sanitized, used_pou_names)
        pou_type = _POU_TYPE_MAP[blk.block_type]
        exported_pous.append((blk.block_type, pou_type, blk.block_number, pou_name))

        pou_el = ET.SubElement(
            pous_el,
            _tc6("pou"),
            {"name": pou_name, "pouType": pou_type},
        )
        interface_el = ET.SubElement(pou_el, _tc6("interface"))
        is_graph_sm = blk.s7_graph is not None
        _populate_interface(interface_el, blk, is_graph_sm=is_graph_sm)

        body_el = ET.SubElement(pou_el, _tc6("body"))
        st_el = ET.SubElement(body_el, _tc6("ST"))
        p_el = ET.SubElement(st_el, _xhtml("p"))
        if is_graph_sm:
            p_el.text = _render_s7_graph_st(blk)
        else:
            p_el.text = _normalize_inline_st_addresses(render_block_st(blk, project.symbols))

        doc_parts: list[str] = []
        if raw_pou_name and raw_pou_name != pou_name:
            doc_parts.append(raw_pou_name.strip())
        for part in (blk.title, blk.comment):
            if part and part.strip():
                doc_parts.append(part.strip())
        if doc_parts:
            _append_doc(pou_el, " — ".join(doc_parts))

    for source in project.verbatim_sources:
        if source.extension.lower() != ".scl":
            continue
        pou_name = _unique_name(_sanitize_scl_pou_name(source.filename), used_pou_names)
        exported_pous.append(("SCL", "program", 0, pou_name))

        pou_el = ET.SubElement(
            pous_el,
            _tc6("pou"),
            {"name": pou_name, "pouType": "program"},
        )
        ET.SubElement(pou_el, _tc6("interface"))
        body_el = ET.SubElement(pou_el, _tc6("body"))
        st_el = ET.SubElement(body_el, _tc6("ST"))
        p_el = ET.SubElement(st_el, _xhtml("p"))
        p_el.text = (
            f"(* Verbatim STEP 7 SCL Source: {source.filename} *)\n"
            f"{source.content}"
        )

    entry_pou: str | None = None
    for btype, _ptype, bnum, pname in exported_pous:
        if btype == "OB" and bnum == 1:
            entry_pou = pname
            break
    if entry_pou is None:
        for _btype, ptype, _bnum, pname in exported_pous:
            if ptype == "program":
                entry_pou = pname
                break
    if entry_pou is None and exported_pous:
        entry_pou = exported_pous[0][3]

    instances_el = ET.SubElement(root, _tc6("instances"))
    configs_el = ET.SubElement(instances_el, _tc6("configurations"))
    config_el = ET.SubElement(configs_el, _tc6("configuration"), {"name": "Config0"})
    resource_el = ET.SubElement(config_el, _tc6("resource"), {"name": "Res0"})
    task_el = ET.SubElement(
        resource_el,
        _tc6("task"),
        {"name": "MainTask", "priority": "0", "interval": "T#20ms"},
    )
    if entry_pou is not None:
        ET.SubElement(task_el, _tc6("pouInstance"), {"name": "Inst0", "typeName": entry_pou})

    global_vars_el = ET.SubElement(config_el, _tc6("globalVars"))

    for entry in project.symbols.entries:
        if entry.address and _is_block_table_address(entry.address):
            continue
        attrs: dict[str, str] = {"name": _sanitize_iec_identifier(entry.symbol or entry.address, fallback="VAR")}
        if entry.address:
            norm_addr = _normalize_iec_address(entry.address)
            if norm_addr is not None:
                attrs["address"] = norm_addr
        var_el = ET.SubElement(global_vars_el, _tc6("variable"), attrs)
        _append_type(var_el, entry.data_type)
        if entry.comment:
            _append_doc(var_el, entry.comment)

    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8") + "\n"
